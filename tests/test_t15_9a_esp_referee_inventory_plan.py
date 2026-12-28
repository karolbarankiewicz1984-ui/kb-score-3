"""Offline-only checks for T15.9A plan and actual synthetic B3b evidence chain."""
from contextlib import redirect_stdout, closing
from copy import deepcopy
from datetime import datetime, timezone, timedelta
import io
import json
import os
import sqlite3
import unittest
from unittest.mock import patch
from urllib.parse import urlencode

import kb3_t15_9a_esp_referee_inventory_plan as u
import test_t15_2b3b_execute as fixtures

class ScopeTests(unittest.TestCase):
    def setUp(self):
        self.sid="season_esp2025"
        self.sids={self.sid}
    def test_exact_pilot_and_canonical_pages(self):
        self.assertEqual(u.classify_endpoint(u.page_endpoint(self.sid,4),self.sids),
                         ("PAGE",self.sid,100,4))
        ep="/v1/matches?per_page=1&status=finished&season_id="+self.sid
        self.assertEqual(u.classify_endpoint(ep,self.sids),("PAGE",self.sid,1,1))
    def test_alias_page_query_order(self):
        ep="/v1/matches?per_page=100&page=3&season_id="+self.sid+"&status=finished"
        self.assertEqual(u.classify_endpoint(ep,self.sids),("PAGE",self.sid,100,3))
    def test_unrelated_or_unscoped_ignored(self):
        self.assertIsNone(u.classify_endpoint("/v1/matches?season_id=season_other&status=finished",self.sids))
        self.assertIsNone(u.classify_endpoint("/v1/matches?status=finished",self.sids))
        self.assertIsNone(u.classify_endpoint("/v1/matches/match_x",self.sids))
    def test_ambiguous_scoped_params_review(self):
        for suffix in ("&page=1&page=2","&date_from=2025-08-03","&competition_id=competition_other","&page=5"):
            ep="/v1/matches?per_page=100&status=finished&season_id="+self.sid+suffix
            self.assertEqual(u.classify_endpoint(ep,self.sids)[0],"REVIEW")
    def test_stage_selection_only_list_before_membership(self):
        inv=dict(review=[],blocked_pages=[],complete=False,missing_pages=[1,3,4])
        stage,req,block=u.choose_stage(inv,[],{"id":self.sid})
        self.assertEqual(stage,"CANONICAL_LISTS")
        self.assertEqual([x["page"] for x in req],[1,3,4]);self.assertEqual(block,[])
    def test_prior_history_blocks_missing_pages(self):
        inv=dict(review=[],blocked_pages=[2],complete=False,missing_pages=[1,3,4])
        self.assertEqual(u.choose_stage(inv,[],{"id":self.sid}),("LIST_HISTORY_REVIEW_REQUIRED",[],[]))
    def test_repeated_field_support_not_total_id_count(self):
        rows=[dict(ref_id="referee_a",fields={"fouls":True}) for _ in range(10)]
        rows+= [dict(ref_id="referee_b",fields={"fouls":False}),
                dict(ref_id=None,fields={"fouls":True})]
        self.assertEqual(u.support(rows,"fouls"),(10,1,1,1,1,0))

class IntegrationTests(unittest.TestCase):
    def setUp(self):
        f=fixtures.DetailsTests("test_exact_17_and_read_audit")
        self.addCleanup(f.doCleanups);f.setUp();self.f=f
        result=f.run_b()
        self.assertEqual(result["status"],"COMPLETE")
        self.db=f.db;self.store=f.store
        a=patch.object(u.b3,"DIRNAME",f.directory.name);a.start();self.addCleanup(a.stop)
        self.now=datetime.fromtimestamp(f.clock()+100,timezone.utc)
        self.pil={t["sample"]["season"]:t for t in f.plan["targets"] if t["sample"]["scope"]=="ESP"}
        self.sid=self.pil[u.TARGET]["sample"]["season_id"]
        self.pilot_raw=deepcopy(u.b0.receipt(self.db,self.pil[u.TARGET]["list_endpoint"])[0]["data"][0])
    def plan(self):
        return u.make_plan(self.db,self.store,self.now)
    def save(self,ep,payload,norm,*,recorded=None):
        raw=json.dumps(payload).encode();digest=u.c.digest(raw)
        self.db.execute("INSERT OR IGNORE INTO raw(sha,body) VALUES(?,?)",(digest,raw))
        rid=self.db.execute("""INSERT INTO receipts(endpoint,sha,raw_sha,recorded_utc,origin,decision)
                          VALUES(?,?,?,?,?,?)""",(ep,digest,digest,recorded or u.schema.stamp(self.now.timestamp()-1),
                          "LEGACY_LOCAL_FILE","ACCEPTED")).lastrowid
        self.db.execute("INSERT INTO checkpoints VALUES(?,?,?)",(ep,rid,json.dumps(norm)))
    def build_rows(self):
        rows=[deepcopy(self.pilot_raw)]
        ko=datetime(2025,8,4,0,tzinfo=timezone.utc)
        for i in range(1,u.N):
            r=deepcopy(self.pilot_raw);r["id"]="match_espnew"+str(i)
            r["utc_date"]=u.schema.stamp((ko+timedelta(hours=i)).timestamp())
            r["referee_id"]="referee_esp"+str(i%20)
            r.pop("referee",None)
            rows.append(r)
        return rows
    def add_page(self,rows,page,*,ep=None,mutate=None):
        vals=deepcopy(rows[(page-1)*100:page*100])
        if mutate:mutate(vals)
        payload=dict(meta=dict(current_page=page,total_pages=4,per_page=100),data=vals)
        matches=[u.fixture(v,u.TARGET,self.sid,self.now) for v in vals]
        norm=dict(ids=sorted(v["id"] for v in matches),fixtures=[u.normalized_fixture(v) for v in matches])
        self.save(ep or u.page_endpoint(self.sid,page),payload,norm)
    def add_all(self):
        rows=self.build_rows()
        for i in range(1,5):self.add_page(rows,i)
        return rows
    def test_historical_pilot_reuse_real_ledger(self):
        by,invs,plan,state,ok,ordinary,bad,probes=self.plan()
        self.assertEqual([len(by[s]) for s in u.SEASONS],[1,1,1])
        self.assertEqual([sum(v["fields"][f] for g in by.values() for v in g) for f in u.FIELDS],[1,3,3])
        self.assertTrue(all(v["ref_id"] for g in by.values() for v in g))
        self.assertEqual(plan["stage"],"CANONICAL_LISTS")
        self.assertEqual(plan["max_http_attempts"],5)
        self.assertEqual([v["endpoint"] for v in plan["requests"]],[u.page_endpoint(self.sid,i) for i in range(1,5)])
        self.assertEqual(len(plan["block_ids"]),0)
        self.assertFalse(ordinary);self.assertEqual(bad,5)
        with redirect_stdout(io.StringIO()) as out:u.report(by,invs,plan,state,ok,ordinary,bad,probes)
        text=out.getvalue()
        self.assertIn("T15_9A_AUTHORIZED_HTTP 0",text)
        self.assertIn("PLAN_WAIT_SHARED_HISTORY_AND_SEPARATE_APPROVAL",text)
        self.assertNotIn("match_",text);self.assertNotIn("referee_",text)
    def test_partial_canonical_reuse(self):
        self.add_page(self.build_rows(),1)
        by,invs,plan,*_=self.plan()
        self.assertEqual(len(by[u.TARGET]),100)
        self.assertEqual(invs[u.TARGET]["canonical_pages"],1)
        self.assertFalse(invs[u.TARGET]["complete"])
        self.assertEqual([r["page"] for r in plan["requests"]],[2,3,4])
        self.assertEqual(plan["max_http_attempts"],4)
    def test_reordered_equivalent_page_not_requested(self):
        ep="/v1/matches?per_page=100&page=1&status=finished&season_id="+self.sid+"&competition_id="+u.CID
        self.add_page(self.build_rows(),1,ep=ep)
        self.assertEqual([r["page"] for r in self.plan()[2]["requests"]],[2,3,4])
    def test_failed_or_pending_canonical_never_retry(self):
        ep=u.page_endpoint(self.sid,1)
        self.db.execute("INSERT INTO attempts(endpoint,started,approval_sha) VALUES(?,?,?)",
                        (ep,self.now.timestamp()-5,"synthetic"))
        plan=self.plan()[2]
        self.assertEqual(plan["stage"],"LIST_HISTORY_REVIEW_REQUIRED")
        self.assertEqual(plan["requests"],[]);self.assertEqual(plan["max_http_attempts"],0)
    def test_ambiguous_list_metadata_blocks_no_body_read(self):
        ep=u.page_endpoint(self.sid,1)+"&date_from=2025-08-03"
        self.db.execute("INSERT INTO attempts(endpoint,started,approval_sha) VALUES(?,?,?)",
                        (ep,self.now.timestamp()-5,"synthetic"))
        plan=self.plan()[2]
        self.assertEqual(plan["stage"],"LIST_HISTORY_REVIEW_REQUIRED")
        self.assertEqual(plan["max_http_attempts"],0)
    def test_foreign_metadata_not_read(self):
        ep="/v1/matches?competition_id=competition_foreign&season_id=season_foreign&per_page=100&page=1&status=finished"
        self.db.execute("INSERT INTO attempts(endpoint,started,approval_sha) VALUES(?,?,?)",
                        (ep,self.now.timestamp()-5,"synthetic"))
        old=u.b0.receipt
        def checked(db,endpoint):
            self.assertNotEqual(endpoint,ep)
            return old(db,endpoint)
        with patch.object(u.b0,"receipt",side_effect=checked):
            self.assertEqual(self.plan()[2]["stage"],"CANONICAL_LISTS")
    def test_complete_season_small_pilot_only(self):
        self.add_all()
        by,invs,plan,*_=self.plan()
        self.assertEqual(len(by[u.TARGET]),380)
        self.assertTrue(invs[u.TARGET]["complete"])
        self.assertEqual(plan["stage"],"PILOT_STATS")
        self.assertEqual(len(plan["block_ids"]),27)
        self.assertEqual(len(plan["requests"]),26)
        self.assertEqual(plan["max_http_attempts"],27)
        self.assertTrue(all(t["endpoint"].endswith("/stats") for t in plan["requests"]))
    def test_duplicate_across_pages_stops(self):
        rows=self.build_rows();self.add_page(rows,1)
        rows[100]=deepcopy(rows[0]);self.add_page(rows,2)
        with self.assertRaisesRegex(u.schema.Stop,"ESP_CROSS_PAGE_DUPLICATE"):self.plan()
    def test_reconciled_pilot_ref_conflict_stops(self):
        self.add_page(self.build_rows(),1,mutate=lambda vals:vals[0].update(referee_id="referee_conflict"))
        with self.assertRaisesRegex(u.schema.Stop,"ESP_PILOT_PAIR_DRIFT"):self.plan()
    def test_prior_stats_excluded_no_replacements(self):
        self.add_all()
        plan=self.plan()[2];ep=plan["requests"][0]["endpoint"]
        self.db.execute("INSERT INTO attempts(endpoint,started,approval_sha) VALUES(?,?,?)",
                        (ep,self.now.timestamp()-5,"synthetic"))
        second=self.plan()[2]
        self.assertEqual(second["block_ids"],plan["block_ids"])
        self.assertNotIn(ep,[q["endpoint"] for q in second["requests"]])
        self.assertEqual(len(second["requests"]),len(plan["requests"])-1)
    def test_snapshot_no_private_write_no_network(self):
        path=self.store/"history.sqlite"
        with closing(sqlite3.connect(path)) as dest:self.db.backup(dest)
        os.chmod(path,0o600)
        before=path.read_bytes();calls=list(self.f.calls)
        with patch.object(u.c,"transport",side_effect=AssertionError("network forbidden")):
            plan=u.read(self.store,self.now)[2]
        self.assertEqual(path.read_bytes(),before)
        self.assertEqual(self.f.calls,calls)
        self.assertEqual(plan["max_http_attempts"],5)
    def test_main_fail_closed(self):
        with patch.object(u,"read",side_effect=u.schema.Stop("PIN_DRIFT")),patch.object(u,"report") as report:
            with redirect_stdout(io.StringIO()) as out:
                with self.assertRaises(SystemExit):u.main()
            report.assert_not_called();self.assertIn("T15_9A_STOP PIN_DRIFT",out.getvalue())

if __name__=="__main__":unittest.main()
