"""Fake transport, synthetic prior B2/B3a receipt chain. No sports API."""
from copy import deepcopy
from contextlib import redirect_stdout
import io
import json
import sqlite3
import os
import unittest
from unittest.mock import patch
import kb3_t15_2b3b_execute as e
import test_t15_2b3a_stats as stats
import test_t15_2b2_execute as base
from test_t15_2b3b_plan import OWNER_AUDIT

class DetailsTests(unittest.TestCase):
    def setUp(self):
        original_setup=base.ExecuteTests.setUp
        def setup_lists(instance):
            original_setup(instance)
            for i,t in enumerate(instance.plan["targets"]):
                row=instance.payload[t["endpoint"]]["data"][0]
                row["referee_id"]="referee_ned" if t["scope"]=="NED" else f"referee_{i}"
                row["matchday"]=1
        patcher=patch.object(base.ExecuteTests,"setUp",setup_lists);patcher.start()
        self.addCleanup(patcher.stop)
        self.f=stats.StatsTests("test_exact_16_stats")
        self.addCleanup(self.f.doCleanups)
        self.f.setUp()
        self.db=self.f.db
        self.store=self.f.store
        self.directory=self.store/"details"
        patcher=patch.object(e.a,"DIRNAME",self.f.directory.name);patcher.start();self.addCleanup(patcher.stop)
        groups={}
        for t in self.f.source:
            scope=t["sample"]["scope"]
            i=groups.get(scope,0);groups[scope]=i+1
            overview=self.f.payload[t["stats_endpoint"]]["data"]["overview"]
            for j,field in enumerate(e.a.FIELDS,1):
                if i>=OWNER_AUDIT[scope][j]:overview[field].pop("first_half")
        result=self.f.run_a()
        patcher=patch.object(e.p,"BOUND_PLAN",result["plan_sha256"]);patcher.start();self.addCleanup(patcher.stop)
        source,bad,result=e.p.read_b3a(self.db,self.store)
        self.plan,ok=e.p.make_plan(self.db,source,bad,result,self.clock())
        self.assertTrue(ok)
        self.assertEqual(len(self.plan["targets"]),16)
        patcher=patch.object(e,"PLAN_SHA",e.sha(self.plan));patcher.start();self.addCleanup(patcher.stop)
        self.payload={e.b1.PROBE:{"data":{"id":e.schema.COMPETITION}}}
        for t in self.plan["targets"]:
            row=deepcopy(e.b0.receipt(self.db,t["list_endpoint"])[0]["data"][0])
            row["referee"]={"id":row["referee_id"],"name":"Synthetic person"}
            self.payload[t["detail_endpoint"]]={"data":row}
        self.calls=[]
        self.remaining=[952,60]
        self.fixtures_before=self.db.execute("SELECT COUNT(*) FROM fixtures").fetchone()[0]
        self.checkpoints_before=dict(self.db.execute("SELECT endpoint,receipt_id FROM checkpoints"))
    def clock(self):
        return self.f.clock()
    def send(self,ep,key):
        self.assertEqual(key,base.KEY)
        self.calls.append(ep)
        self.assertLessEqual(len(self.calls),17)
        self.remaining=[v-1 for v in self.remaining]
        headers=[]
        for prefix,limit,remaining,reset in (
            ("X-Daily-Quota",1000,self.remaining[0],int(base.EPOCH-base.EPOCH%86400+86400)),
            ("X-RateLimit",60,self.remaining[1],int(base.EPOCH)+60)):
            headers.extend((prefix+"-"+k,str(v)) for k,v in (
                ("Limit",limit),("Remaining",remaining),("Reset",reset)))
        return 200,headers,json.dumps(self.payload[ep]).encode()
    def run_b(self,send=None):
        with redirect_stdout(io.StringIO()):
            return e.run(self.db,self.directory,base.KEY,send=send or self.send,clock=self.clock)
    def first(self):
        return self.plan["targets"][0]["detail_endpoint"]
    def test_exact_17_and_read_audit(self):
        out=self.run_b()
        self.assertEqual(out["status"],"COMPLETE")
        self.assertEqual(out["attempts"],17)
        self.assertEqual(len(out["accepted"]),16)
        self.assertEqual(out["distinct_corrob_referees"],15)
        self.assertEqual(self.calls,[e.b1.PROBE]+[t["detail_endpoint"] for t in self.plan["targets"]])
        self.assertTrue(all(v["phase_shared_equal_fields"]==["matchday"] for v in out["accepted"]))
        self.assertTrue(all(v["referee_agrees"] and v["referee_name_present"] for v in out["accepted"]))
        self.assertTrue(all(v["phase_scope"]=="UNVERIFIED" for v in out["accepted"]))
        after=dict(self.db.execute("SELECT endpoint,receipt_id FROM checkpoints"))
        self.assertEqual({k:after[k] for k in self.checkpoints_before},self.checkpoints_before)
        self.assertEqual(len(after)-len(self.checkpoints_before),16)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM fixtures").fetchone()[0],self.fixtures_before)
        self.assertEqual(len(e.auto.unresolved_attempts(self.db)),5)
        self.assertEqual(e.audit(self.db,self.plan,self.store),out)
        with redirect_stdout(io.StringIO()) as x:e.report(out)
        self.assertNotIn("Synthetic person",x.getvalue())
        self.assertNotIn("match_",x.getvalue())
    def test_readonly_audit_from_file(self):
        out=self.run_b()
        path=self.store/"history.sqlite"
        with sqlite3.connect(path) as dest:
            self.db.backup(dest)
        dest.close()
        os.chmod(path,0o600)
        before=path.read_bytes()
        with patch.object(e.c,"transport",side_effect=AssertionError("network forbidden")):
            self.assertEqual(e.read_audit(self.store,self.directory),out)
        self.assertEqual(before,path.read_bytes())
        self.assertEqual(len(self.calls),17)
    def test_wrong_approval_sha_no_calls(self):
        with patch.object(e,"PLAN_SHA","0"*64):
            with self.assertRaisesRegex(e.schema.Stop,"APPROVED_PLAN_CHANGED"):self.run_b()
        self.assertEqual(self.calls,[])
        self.assertFalse(self.directory.exists())
    def test_prior_detail_no_retry(self):
        self.db.execute("INSERT INTO attempts(endpoint,started,approval_sha) VALUES(?,?,?)",
             (self.first(),base.EPOCH-1,"unrelated"))
        with self.assertRaisesRegex(e.schema.Stop,"OTHER_UNRESOLVED_HISTORY_REVIEW_REQUIRED"):self.run_b()
        self.assertEqual(self.calls,[])
    def test_changed_cache_no_calls(self):
        ep=self.first()
        raw=json.dumps(self.payload[ep]).encode()
        digest=e.c.digest(raw)
        self.db.execute("INSERT INTO raw VALUES(?,?)",(digest,raw))
        rid=self.db.execute("""INSERT INTO receipts(endpoint,sha,raw_sha,recorded_utc,origin,decision)
             VALUES(?,?,?,?,?,?)""",(ep,digest,digest,e.schema.stamp(base.EPOCH-1),"LEGACY_LOCAL_FILE","ACCEPTED")).lastrowid
        self.db.execute("INSERT INTO checkpoints VALUES(?,?,?)",(ep,rid,"{}"))
        with self.assertRaisesRegex(e.schema.Stop,"APPROVED_PLAN_CHANGED"):self.run_b()
        self.assertEqual(self.calls,[])
    def test_referee_conflict_stops(self):
        self.payload[self.first()]["data"]["referee"]["id"]="referee_wrong"
        self.payload[self.first()]["data"]["referee_id"]="referee_wrong"
        with self.assertRaisesRegex(e.schema.Stop,"DETAIL_REFEREE_NOT_CORROBORATED"):self.run_b()
        self.assertEqual(len(self.calls),2)
        self.assertIsNone(self.db.execute("SELECT 1 FROM checkpoints WHERE endpoint=?",(self.first(),)).fetchone())
        self.assertEqual(e.audit(self.db,self.plan,self.store)["status"],"INCOMPLETE_REVIEW_REQUIRED")
    def test_wrong_match_stops(self):
        self.payload[self.first()]["data"]["id"]="match_wrong"
        with self.assertRaisesRegex(e.schema.Stop,"DETAIL_IDENTITY_CONFLICT"):self.run_b()
        self.assertEqual(len(self.calls),2)
    def test_wrong_team_stops(self):
        self.payload[self.first()]["data"]["home_team"]["id"]="team_other"
        with self.assertRaisesRegex(e.schema.Stop,"DETAIL_TEAM_CONFLICT"):self.run_b()
        self.assertEqual(len(self.calls),2)
    def test_nonregulation_stops(self):
        self.payload[self.first()]["data"]["score"]["went_to_extra_time"]=True
        with self.assertRaisesRegex(e.schema.Stop,"NON_REGULATION_MATCH"):self.run_b()
        self.assertEqual(len(self.calls),2)
    def test_phase_conflict_reported_not_certified(self):
        self.payload[self.first()]["data"]["matchday"]=2
        out=self.run_b()
        self.assertEqual(out["accepted"][0]["phase_shared_conflict_fields"],["matchday"])
        self.assertEqual(out["accepted"][0]["phase_scope"],"UNVERIFIED")
    def test_http_failure_stops(self):
        def send(ep,key):
            if ep!=e.b1.PROBE:
                self.calls.append(ep)
                return 404,[],b"{}"
            return self.send(ep,key)
        with self.assertRaisesRegex(e.schema.Stop,"HTTP_STOP"):self.run_b(send)
        self.assertEqual(len(self.calls),2)
        self.assertEqual(e.audit(self.db,self.plan,self.store)["status"],"INCOMPLETE_REVIEW_REQUIRED")
    def test_quota_insufficient_no_details(self):
        self.remaining=[16,60]
        with self.assertRaisesRegex(e.schema.Stop,"PROVIDER_QUOTA_INSUFFICIENT"):self.run_b()
        self.assertEqual(self.calls,[e.b1.PROBE])
    def test_local_guard_prevents_calls(self):
        self.f.f.f.guard["POL_LOCAL_ROLLING_MINUTE_RESERVATIONS"]=14
        with self.assertRaisesRegex(e.schema.Stop,"ORIGINAL_LOCAL_GUARDS_STOP"):self.run_b()
        self.assertEqual(self.calls,[])
    def test_interruption_no_retry(self):
        def send(ep,key):
            self.calls.append(ep)
            raise OSError("interruption")
        with self.assertRaises(OSError):self.run_b(send)
        self.assertEqual(e.used(self.db),1)
        with self.assertRaisesRegex(e.schema.Stop,"APPROVAL_ALREADY_USED"):self.run_b()
        self.assertEqual(self.calls,[e.b1.PROBE])
    def test_no_retry_after_success(self):
        self.run_b()
        with self.assertRaisesRegex(e.schema.Stop,"APPROVAL_ALREADY_USED"):self.run_b()
        self.assertEqual(len(self.calls),17)
    def test_secret_does_not_get_retained(self):
        self.payload[self.first()]["data"]["note"]=base.KEY
        with self.assertRaisesRegex(e.schema.Stop,"RESPONSE_BODY_WITHHELD"):self.run_b()
        self.assertFalse(any(base.KEY.encode() in row[0] for row in self.db.execute("SELECT body FROM raw")))
    def test_corrupted_checkpoint_audit_stops(self):
        self.run_b()
        self.db.execute("UPDATE checkpoints SET normalized='{}' WHERE endpoint=?",(self.first(),))
        with self.assertRaisesRegex(e.schema.Stop,"B3B_DETAIL_NORMALIZED_DRIFT"):e.audit(self.db,self.plan,self.store)
    def test_missing_referee_stops(self):
        self.payload[self.first()]["data"].pop("referee_id")
        self.payload[self.first()]["data"].pop("referee")
        with self.assertRaisesRegex(e.schema.Stop,"DETAIL_REFEREE_NOT_CORROBORATED"):self.run_b()
        self.assertEqual(len(self.calls),2)

if __name__=="__main__":unittest.main()
