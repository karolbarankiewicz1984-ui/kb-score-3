"""Offline-only checks for T15.3G. All rows and ledger identities synthetic."""
from copy import deepcopy
from datetime import datetime, timezone, timedelta
from pathlib import Path
import unittest
from unittest.mock import patch, Mock
from contextlib import closing, ExitStack, redirect_stdout
import io
import sqlite3
from tempfile import TemporaryDirectory

import kb3_t15_3g_pol_oldest_season_plan as e

class PlanTests(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,27,12,tzinfo=timezone.utc)
        self.store=Path("/synthetic/no-private-store")
        self.db=Mock()
        self.by={}
        for i,(season,(known,distinct,pairs)) in enumerate(e.EXPECTED.items()):
            rows=[]
            for j in range(306):
                m={"id":"match_%d%03d"%(i,j),"season":season,
                   "kickoff_utc":e.schema.stamp((datetime(int(season[:4]),8,1,tzinfo=timezone.utc)+timedelta(days=j)).timestamp())}
                cached=j<known
                flags={f:(j<pairs[k] if cached else k!=0) for k,f in enumerate(e.a.FIELDS)}
                missing=season==e.TARGET and j==305
                if season==e.TARGET:
                    flags={"fouls":False,"yellow_cards":j<303,"red_cards":j<305}
                t={"fixture":m,"season_id":"season_%d"%i,"endpoint":"/v1/matches/"+m["id"],
                   "stats_sha256":None if missing else "a"*64,"period_sum_available":flags}
                rows.append({"target":t,"stats_accepted":not missing,"stats_ok":not missing,"detail_cached":cached,
                             "prior_detail_history":False,"ref_conflict":False,
                             "ref_id":"referee_%d"%(j%distinct) if cached else None,
                             "eligible":not cached and not missing})
            self.by[season]=list(reversed(rows))
        self.source={"coverage_sha256":"b"*64,"list_pins":[["list","c"*64]],
                     "prior_anchor":{"prior_anchor":{"excluded_endpoint":"/v1/matches/match_excluded"}}}
        self.bad=[("synthetic-exclusion",i) for i in range(6)]
        self.state={"POL_LOCAL_ACCOUNT_BINDING_PRESENT":True,"POL_LOCAL_PENDING_ATTEMPTS":0,
                    "POL_LOCAL_PENDING_PROBES":0,"POL_LOCAL_LATEST_ATTEMPT_HTTP":200,
                    "POL_LOCAL_LATEST_PROBE_HTTP":200,"POL_LOCAL_UTC_DAY_CAP":800,
                    "POL_LOCAL_ROLLING_MINUTE_CAP":30,"POL_LOCAL_UTC_DAY_RESERVATIONS":100,
                    "POL_LOCAL_ROLLING_MINUTE_RESERVATIONS":0}
    def targets(self):return e.select(self.by,self.source)
    def dependencies(self):
        s=ExitStack()
        s.enter_context(patch.object(e,"anchor",return_value=(self.bad,self.source,{},[])))
        s.enter_context(patch.object(e.a,"make_plan",return_value=(self.by,[],self.source,True)))
        s.enter_context(patch.object(e.x.e,"request"))
        s.enter_context(patch.object(e.x,"verify_inventory"))
        s.enter_context(patch.object(e.b.pre,"preflight",return_value=self.state))
        s.enter_context(patch.object(e.b.auto,"unresolved_attempts",return_value=self.bad))
        s.enter_context(patch.object(e.b.auto,"unresolved_probes",return_value=[]))
        s.enter_context(patch.object(e.c,"transport",side_effect=AssertionError("network forbidden")))
        return s
    def test_entire_older_season(self):
        ts=self.targets()
        self.assertEqual(len(ts),304)
        self.assertEqual(e.partition(ts),([25]*12+[4],317))
        self.assertEqual(tuple(sum(t["period_sum_available"][f] for t in ts) for f in e.a.FIELDS),(0,302,304))
        self.assertTrue(all(t["fixture"]["season"]==e.TARGET for t in ts))
        self.assertEqual(ts,sorted(ts,key=lambda t:t["fixture"]["kickoff_utc"]))
    def test_no_retry_or_replacement(self):
        r=next(r for r in self.by[e.TARGET] if r["eligible"])
        r.update(eligible=False,prior_detail_history=True)
        ts=self.targets()
        self.assertNotIn(r["target"],ts)
        self.assertEqual(len(ts),303)
        r["eligible"]=True
        with self.assertRaisesRegex(e.schema.Stop,"OLDER_TARGET_ELIGIBILITY_DRIFT"):self.targets()
    def test_missing_stats_not_selected(self):
        r=next(r for r in self.by[e.TARGET] if r["eligible"])
        r.update(eligible=False,stats_ok=False,stats_accepted=False)
        r["target"]["period_sum_available"]={f:False for f in e.a.FIELDS}
        self.assertEqual(len(self.targets()),303)
    def test_cached_is_not_selected(self):
        r=next(r for r in self.by[e.TARGET] if r["eligible"])
        r.update(eligible=False,detail_cached=True)
        self.assertNotIn(r["target"],self.targets())
        r["eligible"]=True
        with self.assertRaisesRegex(e.schema.Stop,"OLDER_TARGET_ELIGIBILITY_DRIFT"):self.targets()
    def test_conflict_rejected(self):
        next(r for r in self.by[e.TARGET] if r["eligible"])["ref_conflict"]=True
        with self.assertRaises(e.schema.Stop):self.targets()
    def test_duplicate_rejected(self):
        self.by[e.TARGET][0]=deepcopy(self.by[e.TARGET][1])
        with self.assertRaisesRegex(e.schema.Stop,"CROSS_SEASON_ID_CONFLICT"):self.targets()
    def test_baseline_drift_rejected(self):
        self.by[e.TARGET][-1]["ref_id"]=None
        with self.assertRaisesRegex(e.schema.Stop,"BASELINE_DRIFT"):self.targets()
    def test_incomplete_rejected(self):
        self.by["2023/2024"].pop()
        with self.assertRaisesRegex(e.schema.Stop,"INCOMPLETE_POL_INVENTORY"):self.targets()
    def test_target_bad_digest(self):
        next(r for r in self.by[e.TARGET] if r["eligible"])["target"]["stats_sha256"]="z"*64
        with self.assertRaises(e.schema.Stop):self.targets()
    def test_excluded_endpoint_rejected(self):
        self.source["prior_anchor"]["prior_anchor"]["excluded_endpoint"]=next(r for r in self.by[e.TARGET] if r["eligible"])["target"]["endpoint"]
        with self.assertRaises(e.schema.Stop):self.targets()
    def test_partition_empty_and_cap(self):
        self.assertEqual(e.partition([]),([],0))
        with self.assertRaisesRegex(e.schema.Stop,"OLDER_BATCH_CAP"):e.partition([None]*305)
    def test_plan_reproducible_no_transport(self):
        with self.dependencies():
            out=e.make_plan(self.db,self.store,self.now)
            p=out[1]
            self.assertEqual(p["max_http_attempts"],317)
            self.assertEqual(out[3:],(True,True))
            old=e.p.sha(p)
            for rows in self.by.values():rows.reverse()
            self.assertEqual(e.p.sha(e.make_plan(self.db,self.store,self.now)[1]),old)
            buf=io.StringIO()
            with redirect_stdout(buf):e.report(*out)
            result=buf.getvalue()
            self.assertIn("T15_3G_AUTHORIZED_HTTP 0",result)
            self.assertIn("T15_3G_STATUS PLAN_READY_FOR_SEPARATE_HTTP_APPROVAL",result)
            self.assertNotIn("match_",result)
    def test_guard_wait(self):
        self.state["POL_LOCAL_UTC_DAY_RESERVATIONS"]=490
        self.state["POL_LOCAL_ROLLING_MINUTE_RESERVATIONS"]=6
        with self.dependencies():
            out=e.make_plan(self.db,self.store,self.now)
            self.assertEqual(out[3:],(False,False))
            buf=io.StringIO()
            with redirect_stdout(buf):e.report(*out)
            self.assertIn("PLAN_WAIT_LOCAL_QUOTA_OR_REVIEW",buf.getvalue())
    def test_changed_limits_rejected(self):
        self.state["POL_LOCAL_UTC_DAY_CAP"]=1000
        with self.dependencies(),self.assertRaisesRegex(e.schema.Stop,"SHARED_GUARD_DRIFT"):
            e.make_plan(self.db,self.store,self.now)
    def test_prior_inventory_drift_blocks_plan(self):
        with self.dependencies(),patch.object(e.x,"verify_inventory",side_effect=e.schema.Stop("NON_TARGET_INVENTORY_DRIFT")):
            with self.assertRaisesRegex(e.schema.Stop,"NON_TARGET_INVENTORY_DRIFT"):
                e.make_plan(self.db,self.store,self.now)

    def test_anchor_rejects_incomplete_or_wrong_receipts(self):
        plan={"source_anchor":{"coverage_sha256":"b"*64,"list_pins":[]},"inventory_sha256":"d"*64}
        rows=[{"shape":"ID","ref_id":"referee_%d"%(i%26)} for i in range(304)]
        prior=[{"shape":"ID","ref_id":"referee_%d"%(5+i%23)} for i in range(301)]
        out={"status":"INCOMPLETE_REVIEW_REQUIRED","attempts":317,"accepted":rows,
             "probes":13,"completed_batches":13}
        with patch.object(e.x,"marker_plan",return_value=plan),patch.object(e.x,"immutable_anchor",return_value=(self.bad,prior)),patch.object(e.x.e.old,"check_pins"),patch.object(e.x,"audit_receipts",return_value=out):
            with self.assertRaisesRegex(e.schema.Stop,"OWNER_COMPLETION_DRIFT"):
                e.anchor(self.db,self.store,self.now)
            out["status"]="COMPLETE";rows[0]["shape"]="MISSING"
            with self.assertRaisesRegex(e.schema.Stop,"OWNER_COMPLETION_DRIFT"):
                e.anchor(self.db,self.store,self.now)
    def test_anchor_pins_completed_receipts(self):
        plan={"source_anchor":{"coverage_sha256":"b"*64,"list_pins":[],"prior_anchor":{"excluded_endpoint":"synthetic"}},"inventory_sha256":"d"*64}
        rows=[{"shape":"ID","ref_id":"referee_%d"%(i%26)} for i in range(304)]
        prior=[{"shape":"ID","ref_id":"referee_%d"%(5+i%23)} for i in range(301)]
        out={"status":"COMPLETE","attempts":317,"accepted":rows,"probes":13,"completed_batches":13}
        ledger=[(i,2,3,i+700,5,6,7,8,9,"a"*64) for i in range(317)]
        support=[((1,1,0,0,0),(299,25,19,17,16),(304,26,19,18,16)),
                 ((222,22,21,16,13),(597,27,23,19,17),(605,28,23,19,17))]
        with patch.object(e.x,"marker_plan",return_value=plan),patch.object(e.x,"immutable_anchor",return_value=(self.bad,prior)) as old,patch.object(e.x.e.old,"check_pins"),patch.object(e.x,"audit_receipts",return_value=out),patch.object(e.x,"arows",return_value=ledger),patch.object(e.x.d,"support",side_effect=support*2):
            bad,source,fp,fr=e.anchor(self.db,self.store,self.now)
            old.assert_called_once_with(self.db,plan,self.store,self.now,True)
            self.assertEqual(bad,self.bad)
            self.assertEqual(len(source["receipt_pins"]),317)
            self.assertEqual(source["receipt_pins"][0],[0,700,"a"*64])
            self.assertEqual(source["plan_sha256"],e.x.PLAN_SHA)
            self.assertEqual(source["prior_inventory_sha256"],"d"*64)
            self.assertEqual((fp,fr),(plan,rows))
            ledger.pop()
            with self.assertRaisesRegex(e.schema.Stop,"LEDGER_ANCHOR_DRIFT"):
                e.anchor(self.db,self.store,self.now)
    def test_ro_database(self):
        with TemporaryDirectory() as d:
            store=Path(d);path=store/"history.sqlite"
            with closing(sqlite3.connect(path)) as db:db.execute("CREATE TABLE sample(x)")
            before=path.read_bytes()
            def check(db,store,now):
                self.assertEqual(db.execute("PRAGMA query_only").fetchone(),(1,))
                with self.assertRaises(sqlite3.OperationalError):db.execute("INSERT INTO sample VALUES (1)")
                return "checked"
            with patch.object(e.c,"verify_private_dir"),patch.object(e.x.pilot,"secure_db_file"),patch.object(e,"make_plan",side_effect=check):
                self.assertEqual(e.read_plan(store,self.now),"checked")
            self.assertEqual(path.read_bytes(),before)

if __name__=="__main__":unittest.main()
