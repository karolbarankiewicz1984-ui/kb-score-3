"""Fake transport, exact old partial source, real SQLite new suffix receipts."""
import unittest
from unittest.mock import patch
from collections import Counter
from contextlib import redirect_stdout
import io,json
import kb3_t15_3c_suffix_execute as e
import test_t15_3c_suffix_plan_readonly as base

NORMAL_GUARD=e.a.check_local

class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.f=base.SuffixTests("test_exact_suffix_no_retry")
        self.addCleanup(self.f.doCleanups)
        self.f.setUp()
        self.b=self.f.b
        self.db=self.b.db
        self.directory=self.b.store/"new-suffix"
        self.original=self.f.plan
        # The synthetic prior fixture has different field distribution; put
        # exact-period flags on untouched fixtures to match the real plan cap.
        for i,field in [(17,"fouls"),(26,"yellow_cards")]:
            t=self.original["targets"][i]
            ep=t["endpoint"]+"/stats"
            saved=e.b.b0.receipt(self.db,ep)
            payload=saved[0]
            payload["data"]["overview"][field]={"all":{"home":10,"away":8},
                                                "first_half":{"home":4,"away":3},
                                                "second_half":{"home":6,"away":5}}
            raw=json.dumps(payload).encode();digest=e.c.digest(raw)
            self.db.execute("INSERT OR IGNORE INTO raw VALUES(?,?)",(digest,raw))
            rid=self.db.execute("SELECT receipt_id FROM checkpoints WHERE endpoint=?",(ep,)).fetchone()[0]
            self.db.execute("UPDATE receipts SET sha=?,raw_sha=? WHERE id=?",(digest,digest,rid))
            self.db.execute("UPDATE checkpoints SET normalized=? WHERE endpoint=?",
                            (json.dumps(e.schema.stats(payload["data"])),ep))
            t["stats_sha256"]=digest;t["period_sum_available"][field]=True
        self.state=self.f.state
        def preflight(db,now):
            state=dict(self.state)
            last=db.execute("SELECT r.status FROM attempts a LEFT JOIN receipts r ON r.request_id=a.id ORDER BY a.id DESC LIMIT 1").fetchone()[0]
            state["POL_LOCAL_LATEST_ATTEMPT_HTTP"]=last
            return state
        patches=[(e.old,"PLAN_SHA",{"new":e.sha(self.original)}),
                 (e,"original_marker",{"return_value":self.original}),
                 (e.a,"check_local",{"new":NORMAL_GUARD}),
                 (e.pre,"preflight",{"side_effect":preflight})]
        for obj,name,kw in patches:
            p=patch.object(obj,name,**kw);p.start();self.addCleanup(p.stop)
        plan,_,ok=e.planner.make_plan(self.db,self.original,self.b.store,self.b.now)
        self.assertTrue(ok)
        self.plan=plan
        p=patch.object(e,"PLAN_SHA",e.sha(plan));p.start();self.addCleanup(p.stop)
        p=patch.object(e.time,"time",return_value=self.b.epo);p.start();self.addCleanup(p.stop)
        self.calls=[]
        self.remaining=[918,60]
        self.before=dict(self.db.execute("SELECT endpoint,receipt_id FROM checkpoints"))
    def clock(self):return self.b.epo
    def send(self,ep,key):
        self.assertEqual(key,self.b.key)
        self.calls.append(ep)
        self.assertLessEqual(len(self.calls),11)
        self.remaining=[v-1 for v in self.remaining]
        headers=[]
        for prefix,limit,remaining,reset in (
            ("X-Daily-Quota",1000,self.remaining[0],int(self.b.epo-self.b.epo%86400+86400)),
            ("X-RateLimit",60,self.remaining[1],int(self.b.epo)+60)):
            headers.extend((prefix+"-"+k,str(v)) for k,v in (
                ("Limit",limit),("Remaining",remaining),("Reset",reset)))
        return 200,headers,json.dumps(self.b.payload[ep]).encode()
    def execute(self,send=None):
        with redirect_stdout(io.StringIO()):
            return e.run(self.db,self.directory,self.b.key,send=send or self.send,clock=self.clock)
    def test_exact11_and_readonly_audit(self):
        out=self.execute()
        self.assertEqual(out["status"],"COMPLETE")
        self.assertEqual(out["attempts"],11)
        self.assertEqual(len(out["accepted"]),10)
        self.assertEqual(len(out["prior_accepted"]),16)
        self.assertEqual(self.calls,[e.pilot.PROBE]+[t["endpoint"] for t in self.plan["targets"]])
        self.assertNotIn(self.plan["excluded"]["endpoint"],self.calls)
        after=dict(self.db.execute("SELECT endpoint,receipt_id FROM checkpoints"))
        self.assertEqual({k:after[k] for k in self.before},self.before)
        self.assertEqual(len(after)-len(self.before),10)
        with patch.object(e.c,"transport",side_effect=AssertionError("network forbidden")):
            before=self.b.path.read_bytes()
            self.assertEqual(e.read_audit(self.b.store,self.directory),out)
            self.assertEqual(self.b.path.read_bytes(),before)
        with redirect_stdout(io.StringIO()) as o:e.report(out)
        self.assertIn("COMBINED_PILOT_DETAILS 26",o.getvalue())
        self.assertNotIn("match_",o.getvalue())
        self.assertNotIn("referee_0",o.getvalue())
    def test_repeat_blocked(self):
        self.execute()
        with self.assertRaisesRegex(e.schema.Stop,"APPROVAL_ALREADY_USED"):self.execute()
        self.assertEqual(len(self.calls),11)
    def test_probe_transport_failure_only_one(self):
        def stop(ep,key):
            self.calls.append(ep);return 0,[],b""
        with self.assertRaisesRegex(e.schema.Stop,"HTTP_STOP"):self.execute(stop)
        self.assertEqual(self.calls,[e.pilot.PROBE])
        self.assertEqual(e.audit_receipts(self.db,self.plan)["status"],"INCOMPLETE_REVIEW_REQUIRED")
    def test_probe_insufficient_quota_only_one(self):
        self.remaining=[10,60]
        with self.assertRaisesRegex(e.schema.Stop,"PROVIDER_QUOTA_INSUFFICIENT_OR_EXPIRED"):self.execute()
        self.assertEqual(self.calls,[e.pilot.PROBE])
    def test_ordinary_guard_rechecked_after_probe(self):
        def send(ep,key):
            result=self.send(ep,key)
            self.state["POL_LOCAL_PENDING_PROBES"]=1
            return result
        with self.assertRaisesRegex(e.schema.Stop,"LOCAL_ACCOUNT_REVIEW_REQUIRED"):self.execute(send)
        self.assertEqual(self.calls,[e.pilot.PROBE])
    def test_different_latest_attempt_no_probe(self):
        self.db.execute("INSERT INTO attempts(endpoint,started,approval_sha) VALUES(?,?,?)",
             (e.pilot.PROBE,self.b.epo,"other"))
        with self.assertRaisesRegex(e.schema.Stop,"SCOPED_RECOVERY_PREREQUISITES_STOP"):self.execute()
        self.assertEqual(self.calls,[])
    def test_wrong_approval_sha_no_calls(self):
        with patch.object(e,"PLAN_SHA","0"*64):
            with self.assertRaisesRegex(e.schema.Stop,"APPROVED_PLAN_CHANGED"):self.execute()
        self.assertEqual(self.calls,[])
    def test_excluded_target_cannot_reappear(self):
        p=json.loads(json.dumps(self.plan))
        p["targets"][0]["endpoint"]=p["excluded"]["endpoint"]
        with patch.object(e,"PLAN_SHA",e.sha(p)):
            with self.assertRaisesRegex(e.schema.Stop,"APPROVED_TARGETS_CHANGED"):e.validate(p)
    def test_http_failure_after_probe_stops(self):
        def send(ep,key):
            if ep!=e.pilot.PROBE:
                self.calls.append(ep);return 503,[],b"failure"
            return self.send(ep,key)
        with self.assertRaisesRegex(e.schema.Stop,"HTTP_STOP"):self.execute(send)
        self.assertEqual(len(self.calls),2)
    def test_stats_drift_no_calls(self):
        self.db.execute("UPDATE checkpoints SET normalized='{}' WHERE endpoint=?",
                        (self.plan["targets"][0]["endpoint"]+"/stats",))
        with self.assertRaisesRegex(e.schema.Stop,"STATS_NORMALIZED_DRIFT"):self.execute()
        self.assertEqual(self.calls,[])

if __name__=="__main__":unittest.main()
