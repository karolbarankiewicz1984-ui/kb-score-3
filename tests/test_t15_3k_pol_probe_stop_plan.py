"""Read-only recovery plan with actual synthetic J probe failure ledger."""
import unittest
from unittest.mock import patch
from contextlib import redirect_stdout
from copy import deepcopy
import io

import kb3_t15_3k_pol_probe_stop_plan as k
import test_t15_3j_pol_oldest_suffix_execute as jt

class PlanTests(unittest.TestCase):
    def setUp(self):
        f=jt.ExecuteTests(methodName="test_first_probe_transport_failure_single_attempt")
        self.addCleanup(f.doCleanups);f.setUp();self.f=f
        def stop(ep,key):
            f.f.calls.append(ep);return 0,[],b""
        with self.assertRaisesRegex(k.schema.Stop,"HTTP_STOP"):f.execute(stop)
        self.db=f.db;self.store=f.r.store
        self.last=k.j.arows(self.db)[0];r=self.last
        self.reviewed=f.r.reviewed+[(r[0],r[1],r[4],r[5],r[6],r[3],r[8])]
        self.f.f.epoch+=65
        self.now=k.pilot.now_utc(f.f.clock())
        self.patch(k.j,"DIRNAME",new=f.directory.name)
        self.patch(k.b.auto,"unresolved_attempts",return_value=self.reviewed)
        self.patch(k.c,"transport",side_effect=AssertionError("network forbidden"))
    def patch(self,obj,name,**kwargs):
        p=patch.object(obj,name,**kwargs);p.start();self.addCleanup(p.stop)
    def plan(self):return k.make_plan(self.db,self.store,self.now)
    def test_exact_untouched_and_budget(self):
        by,p,state,day,minute,ok=self.plan()
        self.assertEqual(p["targets"],self.f.plan["targets"])
        self.assertEqual(len(p["targets"]),284)
        self.assertEqual(p["batch_detail_sizes"],[25]*11+[9])
        self.assertEqual((p["previous_attempts"],p["max_http_attempts"],p["original_total_cap"],
                         p["proposed_cumulative_cap"],p["additional_over_original_cap"]),(22,296,317,318,1))
        self.assertEqual(p["source_anchor"]["reviewed_exclusions"],self.reviewed)
        self.assertEqual(p["source_anchor"]["failed_probe"]["attempt_id"],self.last[0])
        self.assertEqual((day,minute,ok),(True,True,True))
        self.assertEqual(len(self.f.new_calls()),1)
    def test_readonly_and_stable_digest(self):
        before=self.f.f.path.read_bytes()
        first=k.read_plan(self.store,self.now)
        second=k.read_plan(self.store,self.now)
        self.assertEqual(k.p.sha(first[1]),k.p.sha(second[1]))
        self.assertEqual(self.f.f.path.read_bytes(),before)
        with redirect_stdout(io.StringIO()) as out:k.report(*first)
        self.assertIn("T15_3K_AUTHORIZED_HTTP 0",out.getvalue())
        self.assertIn("T15_3K_PROPOSED_CUMULATIVE_CAP 318",out.getvalue())
        self.assertIn("BLOCKED_SEPARATE_SCOPED_GUARD_AND_BUDGET_APPROVAL_REQUIRED",out.getvalue())
        self.assertNotIn("match_",out.getvalue());self.assertNotIn("referee_",out.getvalue())
    def test_j_wrong_status(self):
        self.db.execute("UPDATE receipts SET status=503 WHERE id=?",(self.last[3],))
        with self.assertRaisesRegex(k.schema.Stop,"J_OWNER_PROBE_STOP_DRIFT"):self.plan()
    def test_j_wrong_body_digest(self):
        self.db.execute("UPDATE receipts SET sha=? WHERE id=?",("0"*64,self.last[3]))
        with self.assertRaisesRegex(k.schema.Stop,"J_PROBE_TRANSPORT_RECEIPT_DRIFT"):self.plan()
    def test_j_wrong_observation_time(self):
        self.db.execute("UPDATE receipts SET observed_utc=recorded_utc WHERE id=?",(self.last[3],))
        with self.assertRaisesRegex(k.schema.Stop,"J_PROBE_TRANSPORT_RECEIPT_DRIFT"):self.plan()
    def test_j_retry_deadline_present(self):
        self.db.execute("UPDATE receipts SET retry_not_before=recorded_utc WHERE id=?",(self.last[3],))
        with self.assertRaisesRegex(k.schema.Stop,"J_FAILED_PROBE_CHECKPOINT_OR_RECEIPT_DRIFT"):self.plan()
    def test_j_attempt_added(self):
        self.db.execute("INSERT INTO attempts(endpoint,started,approval_sha) VALUES(?,?,?)",
                        (k.pilot.PROBE,self.f.f.clock()-1,k.j.APPROVAL_SHA))
        with self.assertRaises(k.schema.Stop):self.plan()
    def test_more_unresolved_history_blocks(self):
        with patch.object(k.b.auto,"unresolved_attempts",return_value=self.reviewed+[(999,)]):
            with self.assertRaisesRegex(k.schema.Stop,"OTHER_UNRESOLVED_HISTORY_REVIEW_REQUIRED"):self.plan()
    def test_pending_probe_blocks(self):
        with patch.object(k.b.auto,"unresolved_probes",return_value=[(999,)]):
            with self.assertRaisesRegex(k.schema.Stop,"OTHER_UNRESOLVED_HISTORY_REVIEW_REQUIRED"):self.plan()
    def test_latest_attempt_mismatch_wait(self):
        self.db.execute("INSERT INTO attempts(endpoint,started,approval_sha) VALUES(?,?,?)",
                        ("/v1/matches/match_unrelated",self.f.f.clock()-1,"unrelated"))
        self.assertFalse(self.plan()[-1])
    def test_local_headroom_wait(self):
        state=self.f.preflight(self.db,self.now)
        state.update(POL_LOCAL_UTC_DAY_RESERVATIONS=505,POL_LOCAL_ROLLING_MINUTE_RESERVATIONS=5)
        with patch.object(k.b.pre,"preflight",return_value=state):
            self.assertEqual(self.plan()[-3:],(False,False,False))
    def test_detail_previously_queried_blocks(self):
        self.db.execute("INSERT INTO attempts(endpoint,started,approval_sha) VALUES(?,?,?)",
                        (self.f.plan["targets"][0]["endpoint"],self.f.f.clock()-1,"other"))
        with self.assertRaisesRegex(k.schema.Stop,"DETAIL_ALREADY_OBSERVED"):self.plan()
    def test_non_target_drift(self):
        def changed(db,now,bad):
            by,block,p,ok=self.f.r.inventory(db,now,bad)
            by["2025/2026"][0]["ref_id"]="referee_changed"
            return by,block,p,ok
        with patch.object(k.a,"make_plan",side_effect=changed):
            with self.assertRaisesRegex(k.schema.Stop,"NON_TARGET_INVENTORY_DRIFT"):self.plan()

if __name__=="__main__":unittest.main()
