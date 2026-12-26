"""Synthetic verified prefix + real SQLite untouched targets, no API."""
import unittest
from unittest.mock import patch
from copy import deepcopy
from contextlib import redirect_stdout
import io
import kb3_t15_3c_suffix_plan_readonly as x
import test_t15_3b_stop_review as base

class SuffixTests(unittest.TestCase):
    def setUp(self):
        self.f=base.ReviewTests("test_transport_status_zero")
        self.addCleanup(self.f.doCleanups)
        self.f.setUp()
        self.f.stop(0)
        self.b=self.f.f
        self.db=self.b.db
        self.plan=self.b.plan
        self.out={"accepted":[{"shape":"ID","ref_id":"referee_"+str(i%13),
                  "fields":{"fouls":i<2,"yellow_cards":i!=12,"red_cards":True}} for i in range(16)],
                  "quota":{"day":{"remaining":918},"minute":{"remaining":43}}}
        self.review={"http_status":0,"history_exact":True,
                     "recorded_utc":"2026-12-26T12:16:08.657742+00:00",
                     "retry_not_before_utc":"NONE_RECORDED","unattempted_in_approval":10,
                     "suffix_already_seen_elsewhere":0,"suffix_no_history":10}
        self.state={"POL_LOCAL_ACCOUNT_BINDING_PRESENT":True,"POL_LOCAL_PENDING_ATTEMPTS":0,
                    "POL_LOCAL_PENDING_PROBES":0,"POL_LOCAL_LATEST_ATTEMPT_HTTP":0,
                    "POL_LOCAL_LATEST_PROBE_HTTP":200,"POL_LOCAL_UTC_DAY_CAP":800,
                    "POL_LOCAL_ROLLING_MINUTE_CAP":30,"POL_LOCAL_UTC_DAY_RESERVATIONS":100,
                    "POL_LOCAL_ROLLING_MINUTE_RESERVATIONS":0}
        for obj,name,kwargs in [(x.s,"verify_stop",{"return_value":(self.out,self.review)}),
                                (x.e.pre,"preflight",{"return_value":self.state}),
                                (x.c,"transport",{"side_effect":AssertionError("network forbidden")})]:
            p=patch.object(obj,name,**kwargs);p.start();self.addCleanup(p.stop)
    def make(self):
        before=self.b.path.read_bytes()
        plan,state,ok=x.make_plan(self.db,self.plan,self.b.store,self.b.now)
        self.assertEqual(self.b.path.read_bytes(),before)
        self.assertEqual(len(self.b.calls),18)
        return plan,state,ok
    def test_exact_suffix_no_retry(self):
        p,state,ok=self.make()
        self.assertTrue(ok)
        self.assertEqual(p["targets"],self.plan["targets"][17:])
        self.assertEqual(p["max_http_attempts"],11)
        self.assertEqual(p["excluded"]["endpoint"],self.plan["targets"][16]["endpoint"])
        self.assertNotIn(p["excluded"]["endpoint"],[t["endpoint"] for t in p["targets"]])
        self.assertTrue(p["requires_separate_owner_guard_review_and_approval"])
        with redirect_stdout(io.StringIO()) as o:x.report(p,state,ok)
        self.assertIn("T15_3C_AUTHORIZED_HTTP_ATTEMPTS 0",o.getvalue())
        self.assertIn("T15_3C_ORDINARY_HISTORY_GUARD_OK False",o.getvalue())
        self.assertNotIn("match_",o.getvalue())
    def test_history_drift(self):
        self.review["history_exact"]=False
        with self.assertRaisesRegex(x.schema.Stop,"OWNER_TRANSPORT_STOP_DRIFT"):self.make()
    def test_accepted_support_drift(self):
        self.out["accepted"][0]["fields"]["fouls"]=False
        with self.assertRaisesRegex(x.schema.Stop,"OWNER_ACCEPTED_AGGREGATE_DRIFT"):self.make()
    def test_other_status(self):
        self.review["http_status"]=429
        with self.assertRaisesRegex(x.schema.Stop,"OWNER_TRANSPORT_STOP_DRIFT"):self.make()
    def test_other_history_in_suffix(self):
        self.review["suffix_no_history"]=9
        with self.assertRaisesRegex(x.schema.Stop,"UNTOUCHED_SUFFIX_CHANGED"):self.make()
    def test_fresh_limit_not_known(self):
        self.state["POL_LOCAL_ROLLING_MINUTE_RESERVATIONS"]=20
        _,_,ok=self.make()
        self.assertFalse(ok)
    def test_new_attempt_blocks_prerequisite(self):
        self.db.execute("INSERT INTO attempts(endpoint,started,approval_sha) VALUES(?,?,?)",
             (x.e.pilot.PROBE,self.b.epo,"other"))
        _,_,ok=self.make()
        self.assertFalse(ok)
    def test_target_receipt_drift(self):
        ep=self.plan["targets"][17]["endpoint"]+"/stats"
        self.db.execute("UPDATE checkpoints SET normalized='{}' WHERE endpoint=?",(ep,))
        with self.assertRaisesRegex(x.schema.Stop,"STATS_NORMALIZED_DRIFT"):self.make()

if __name__=="__main__":unittest.main()
