"""Synthetic and actual read-only SQLite checks; no sports transport."""
import unittest
from unittest.mock import patch, Mock
from datetime import datetime, timezone, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from copy import deepcopy
from contextlib import closing, redirect_stdout, ExitStack
import io
import sqlite3

import kb3_t15_3d_pol_season_plan as d

class PlanTests(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,26,21,tzinfo=timezone.utc)
        self.store=Path("/synthetic/no-private-store")
        self.db=Mock()
        self.by={}
        for i,s in enumerate(d.a.SEASONS):
            rows=[]
            for j in range(306):
                m={"id":"match_%d_%03d"%(i,j),"season":s,
                   "kickoff_utc":d.schema.stamp((datetime(int(s[:4]),8,1,tzinfo=timezone.utc)+timedelta(days=j)).timestamp())}
                # First 27 already consumed, 4 more cached outside block.
                cached=s==d.TARGET_SEASON and (j<27 and j!=16 or j in (27,29,100,200))
                failed=s==d.TARGET_SEASON and j==16
                flags={f:True for f in d.a.FIELDS}
                flags["fouls"]=s==d.TARGET_SEASON and j%4!=0
                t={"fixture":m,"season_id":"season_%d"%i,"endpoint":"/v1/matches/"+m["id"],
                   "stats_sha256":"a"*64,"period_sum_available":flags}
                rows.append({"target":t,"stats_accepted":True,"stats_ok":True,"detail_cached":cached,
                             "prior_detail_history":failed,"ref_conflict":False,
                             "ref_id":"referee_%d"%(j%15) if cached else None,
                             "eligible":not cached and not failed})
            self.by[s]=list(reversed(rows))
        group=sorted(self.by[d.TARGET_SEASON],key=lambda r:r["target"]["fixture"]["id"])
        self.original=[r["target"]["fixture"]["id"] for r in group[:27]]
        self.excluded=group[16]["target"]["endpoint"]
        self.bad=[("synthetic-exclusion",i) for i in range(6)]
        self.anchor={"coverage_sha256":"b"*64,"list_pins":[["list","c"*64]],
                    "original_block_ids":self.original,"excluded_endpoint":self.excluded,
                    "reviewed_exclusions":self.bad}
        self.base_plan={"coverage_sha256":"b"*64,"list_pins":[["list","c"*64]]}
        self.state={"POL_LOCAL_ACCOUNT_BINDING_PRESENT":True,"POL_LOCAL_PENDING_ATTEMPTS":0,
                    "POL_LOCAL_PENDING_PROBES":0,"POL_LOCAL_LATEST_ATTEMPT_HTTP":200,
                    "POL_LOCAL_LATEST_PROBE_HTTP":200,"POL_LOCAL_UTC_DAY_CAP":800,
                    "POL_LOCAL_ROLLING_MINUTE_CAP":30,"POL_LOCAL_UTC_DAY_RESERVATIONS":100,
                    "POL_LOCAL_ROLLING_MINUTE_RESERVATIONS":0}

    def targets(self,by=None):
        return d.select_targets(self.by if by is None else by,self.original,self.excluded)

    def dependencies(self):
        stack=ExitStack()
        stack.enter_context(patch.object(d,"verify_previous",return_value=(self.bad,self.anchor)))
        stack.enter_context(patch.object(d.a,"make_plan",return_value=(self.by,[],self.base_plan,True)))
        stack.enter_context(patch.object(d.e,"request"))
        stack.enter_context(patch.object(d.b.pre,"preflight",return_value=self.state))
        stack.enter_context(patch.object(d.b.auto,"unresolved_attempts",return_value=self.bad))
        stack.enter_context(patch.object(d.b.auto,"unresolved_probes",return_value=[]))
        stack.enter_context(patch.object(d.c,"transport",side_effect=AssertionError("network forbidden")))
        return stack

    def test_entire_season_exact286(self):
        targets=self.targets()
        self.assertEqual(len(targets),275)
        self.assertEqual(d.partition(targets),([25]*11,286))
        self.assertTrue(all(t["fixture"]["season"]==d.TARGET_SEASON for t in targets))
        self.assertTrue(all(t["fixture"]["id"] not in self.original for t in targets))
        self.assertNotIn(self.excluded,[t["endpoint"] for t in targets])
        self.assertEqual(targets,sorted(targets,key=lambda t:t["fixture"]["kickoff_utc"]))

    def test_no_replacements_and_existing_stats_only(self):
        r=next(r for r in self.by[d.TARGET_SEASON] if r["eligible"])
        r.update(eligible=False,prior_detail_history=True)
        s=next(r for r in self.by[d.TARGET_SEASON] if r["eligible"])
        s.update(eligible=False,stats_ok=False,stats_accepted=False)
        s["target"]["period_sum_available"]={f:False for f in d.a.FIELDS}
        targets=self.targets()
        self.assertEqual(len(targets),273)
        self.assertEqual(d.partition(targets),([25]*10+[23],284))
        self.assertNotIn(r["target"],targets)
        self.assertNotIn(s["target"],targets)

    def test_chronological_not_sorted_by_field(self):
        targets=self.targets()
        absent=next(t for t in targets if not t["period_sum_available"]["fouls"])
        self.assertLess(targets.index(absent),len(targets)-1)
        self.assertTrue(any(t["period_sum_available"]["fouls"] for t in targets[targets.index(absent)+1:]))

    def test_old_stop_cannot_reappear(self):
        r=next(r for r in self.by[d.TARGET_SEASON] if r["target"]["endpoint"]==self.excluded)
        r["eligible"]=True
        with self.assertRaisesRegex(d.schema.Stop,"ORIGINAL_BLOCK_NOT_CLOSED"):self.targets()

    def test_duplicate_fixture_rejected(self):
        self.by[d.TARGET_SEASON][0]=deepcopy(self.by[d.TARGET_SEASON][1])
        with self.assertRaisesRegex(d.schema.Stop,"CROSS_SEASON_ID_CONFLICT"):self.targets()

    def test_incomplete_inventory_rejected(self):
        self.by[d.TARGET_SEASON].pop()
        with self.assertRaisesRegex(d.schema.Stop,"INCOMPLETE_POL_INVENTORY"):self.targets()

    def test_scope_and_nonexact_rejected(self):
        t=self.targets()[0]
        t["fixture"]["season"]="2024/2025"
        with self.assertRaisesRegex(d.schema.Stop,"SCOPE_DRIFT"):self.targets()
        t["fixture"]["season"]=d.TARGET_SEASON
        t["period_sum_available"]={f:False for f in d.a.FIELDS}
        with self.assertRaisesRegex(d.schema.Stop,"TARGET_ELIGIBILITY_DRIFT"):self.targets()

    def test_partition_empty_and_too_many(self):
        self.assertEqual(d.partition([]),([],0))
        with self.assertRaisesRegex(d.schema.Stop,"BATCH_CAP"):d.partition([None]*276)

    def test_plan_pins_sha_and_day_minute_guards(self):
        with self.dependencies():
            _,plan,_,day,first=d.make_plan(self.db,self.store,self.now)
            self.assertTrue(day and first)
            self.assertEqual(plan["max_http_attempts"],286)
            h=d.p.sha(plan)
            self.state["POL_LOCAL_ROLLING_MINUTE_RESERVATIONS"]=5
            _,again,_,day,first=d.make_plan(self.db,self.store,self.now)
            self.assertEqual(h,d.p.sha(again));self.assertTrue(day);self.assertFalse(first)
            self.state["POL_LOCAL_UTC_DAY_RESERVATIONS"]=600
            _,again,_,day,first=d.make_plan(self.db,self.store,self.now)
            self.assertEqual(h,d.p.sha(again));self.assertFalse(day)
            with redirect_stdout(io.StringIO()) as o:
                d.report(self.by,again,self.state,day,first)
            output=o.getvalue()
            self.assertIn("T15_3D_STATUS PLAN_WAIT_LOCAL_QUOTA_OR_REVIEW",output)
            self.assertIn("T15_3D_PROPOSED_HTTP_CAP 286",output)
            self.assertNotIn("match_",output)
            self.assertNotIn("referee_",output)
            self.assertNotIn("synthetic-exclusion",output)

    def test_source_pin_drift(self):
        self.base_plan["coverage_sha256"]="f"*64
        with self.dependencies(),self.assertRaisesRegex(d.schema.Stop,"T15_3C_SOURCE_PIN_DRIFT"):
            d.make_plan(self.db,self.store,self.now)

    def test_actual_readonly_connection_no_byte_change(self):
        with TemporaryDirectory() as tmp:
            store=Path(tmp);path=store/"history.sqlite"
            with closing(sqlite3.connect(path)) as db:db.execute("CREATE TABLE t(x)")
            path.chmod(0o600);store.chmod(0o700)
            before=path.read_bytes()
            seen=[]
            def snap(db,store,now):
                self.assertEqual(db.execute("PRAGMA query_only").fetchone(),(1,))
                with self.assertRaises(sqlite3.OperationalError):db.execute("INSERT INTO t VALUES(1)")
                seen.append(True)
                return "read-only"
            with patch.object(d,"make_plan",side_effect=snap):
                self.assertEqual(d.read_plan(store,self.now),"read-only")
            self.assertEqual(seen,[True]);self.assertEqual(path.read_bytes(),before)

    def test_exact_owner_support_gate(self):
        def row(i,foul=False,yellow=True):
            return {"shape":"ID","ref_id":"referee_%d"%i,
                    "fields":{"fouls":foul,"yellow_cards":yellow,"red_cards":True}}
        new=[row(i,foul=i==0) for i in range(10)]
        prior=[row(i,foul=i in (11,12),yellow=i!=14) for i in [*range(8),10,11,12,13,14,0,1,10]]
        out={"status":"COMPLETE","attempts":11,"accepted":new,"plan_sha256":d.e.PLAN_SHA}
        d.verify_owner_out(out,prior)
        out["accepted"][0]["fields"]["fouls"]=False
        with self.assertRaisesRegex(d.schema.Stop,"T15_3C_OWNER_SUPPORT_DRIFT"):
            d.verify_owner_out(out,prior)

if __name__=="__main__":unittest.main()
