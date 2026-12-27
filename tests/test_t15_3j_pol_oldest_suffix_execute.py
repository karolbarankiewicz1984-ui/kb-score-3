"""One-use suffix executor with synthetic H stop and actual SQLite J receipts."""
from copy import deepcopy
from contextlib import redirect_stdout
import io
import unittest
from unittest.mock import patch

import kb3_t15_3j_pol_oldest_suffix_execute as j
import test_t15_3i_pol_oldest_suffix_plan as it

class ExecuteTests(unittest.TestCase):
    def setUp(self):
        r=it.RecoveryTests(methodName="test_exact_suffix_and_budget")
        self.addCleanup(r.doCleanups);r.setUp();self.r=r
        self.f=r.f;self.db=r.db;self.directory=r.store/"j-stage"
        self.plan=r.plan()[1]
        self.patch(j,"PLAN_SHA",new=j.sha(self.plan))
        self.patch(j.b.pre,"preflight",side_effect=self.preflight)
        self.patch(j.b.auto,"unresolved_attempts",side_effect=self.unresolved)
        self.prefix=list(self.f.calls)
        self.checkpoints=dict(self.db.execute("SELECT endpoint,receipt_id FROM checkpoints"))
    def patch(self,obj,name,**kwargs):
        p=patch.object(obj,name,**kwargs);p.start();self.addCleanup(p.stop)
    def unresolved(self,db):
        return self.r.reviewed+[(r[0],) for r in j.arows(db) if r[4:6]!=(200,"ACCEPTED")]
    def preflight(self,db,now):
        state=self.f.preflight(db,now);rows=j.arows(db)
        state["POL_LOCAL_UTC_DAY_RESERVATIONS"]+=len(rows)
        state["POL_LOCAL_ROLLING_MINUTE_RESERVATIONS"]+=sum(r[2]>self.f.epoch-60 for r in rows)
        if rows:state["POL_LOCAL_LATEST_ATTEMPT_HTTP"]=rows[-1][4]
        return state
    def execute(self,send=None):
        with redirect_stdout(io.StringIO()):
            return j.run(self.r.store,self.directory,send=send or self.f.send,clock=self.f.clock,
                         sleep=self.f.sleep,account=self.f.account)
    def audit(self):
        return j.read_audit(self.r.store,self.directory,clock=self.f.clock)
    def new_calls(self):return self.f.calls[21:]
    def test_exact_296_and_readonly_audit(self):
        out=self.execute()
        self.assertEqual(out["status"],"COMPLETE")
        self.assertEqual((out["attempts"],out["probes"],out["completed_batches"],len(out["accepted"])),
                         (296,12,12,284))
        self.assertEqual(self.new_calls(),[j.endpoint(t) for t in j.validate(self.plan)])
        self.assertEqual(self.f.waits,[65]*11)
        self.assertNotIn(self.r.failed["endpoint"],self.new_calls())
        self.assertEqual(self.f.calls[:21],self.prefix)
        after=dict(self.db.execute("SELECT endpoint,receipt_id FROM checkpoints"))
        self.assertEqual({k:after[k] for k in self.checkpoints},self.checkpoints)
        self.assertEqual(len(after)-len(self.checkpoints),284)
        before=self.f.path.read_bytes()
        self.assertEqual(self.audit(),out)
        self.assertEqual(self.f.path.read_bytes(),before)
        with redirect_stdout(io.StringIO()) as o:j.report(out)
        self.assertIn("T15_3J_EXEC_STATUS COMPLETE",o.getvalue())
        self.assertNotIn("match_",o.getvalue());self.assertNotIn("referee_0",o.getvalue())
        with self.assertRaisesRegex(j.schema.Stop,"APPROVAL_ALREADY_USED"):self.execute()
        self.assertEqual(len(self.new_calls()),296)
    def test_first_probe_transport_failure_single_attempt(self):
        def stop(ep,key):
            self.f.calls.append(ep);return 0,[],b""
        with self.assertRaisesRegex(j.schema.Stop,"HTTP_STOP"):self.execute(stop)
        self.assertEqual(self.new_calls(),[j.pilot.PROBE])
        out=self.audit()
        self.assertEqual((out["attempts"],out["probes"],out["completed_batches"]),(1,0,0))
        self.assertFalse(out["history_exact"])
        with self.assertRaisesRegex(j.schema.Stop,"APPROVAL_ALREADY_USED"):self.execute()
        self.assertEqual(len(self.new_calls()),1)
    def test_provider_headroom_exact_full_plan_required(self):
        self.f.remaining=295
        with self.assertRaisesRegex(j.schema.Stop,"FULL_PLAN_PROVIDER_DAY_HEADROOM_STOP"):self.execute()
        self.assertEqual(self.new_calls(),[j.pilot.PROBE])
        self.assertEqual(self.audit()["attempts"],1)
    def test_ordinary_guard_rechecked_after_first_probe(self):
        def send(ep,key):
            out=self.f.send(ep,key);self.f.guard_fail=True;return out
        with self.assertRaisesRegex(j.schema.Stop,"LOCAL_ACCOUNT_REVIEW_REQUIRED"):self.execute(send)
        self.assertEqual(self.new_calls(),[j.pilot.PROBE])
    def test_second_batch_probe_failure_is_not_recovered_again(self):
        def stop(ep,key):
            if len(self.new_calls())==26:
                self.f.calls.append(ep);return 0,[],b""
            return self.f.send(ep,key)
        with self.assertRaisesRegex(j.schema.Stop,"HTTP_STOP"):self.execute(stop)
        self.assertEqual(len(self.new_calls()),27)
        out=self.audit()
        self.assertEqual((out["attempts"],out["probes"],out["completed_batches"],len(out["accepted"])),
                         (27,1,1,25))
        with self.assertRaisesRegex(j.schema.Stop,"APPROVAL_ALREADY_USED"):self.execute()
    def test_detail_transport_failure_no_retry(self):
        def stop(ep,key):
            if len(self.new_calls())==2:
                self.f.calls.append(ep);return 0,[],b""
            return self.f.send(ep,key)
        with self.assertRaisesRegex(j.schema.Stop,"HTTP_STOP"):self.execute(stop)
        out=self.audit()
        self.assertEqual((out["attempts"],out["probes"],len(out["accepted"])),(3,1,1))
        self.assertNotIn(self.r.failed["endpoint"],self.new_calls())
        with self.assertRaisesRegex(j.schema.Stop,"APPROVAL_ALREADY_USED"):self.execute()
    def test_historical_attempt_drift_stops_before_marker(self):
        self.db.execute("UPDATE receipts SET sha=? WHERE id=?",("0"*64,self.r.last[3]))
        with self.assertRaisesRegex(j.schema.Stop,"H_TRANSPORT_FAILURE_DRIFT"):self.execute()
        self.assertFalse(self.directory.exists());self.assertEqual(self.new_calls(),[])
    def test_wrong_actual_plan_digest_stops(self):
        with patch.object(j,"PLAN_SHA","0"*64):
            with self.assertRaisesRegex(j.schema.Stop,"APPROVED_PLAN_CHANGED"):self.execute()
        self.assertFalse(self.directory.exists());self.assertEqual(self.new_calls(),[])
    def test_new_unresolved_stops_before_probe(self):
        with patch.object(j.b.auto,"unresolved_attempts",return_value=self.r.reviewed+[(999,)]):
            with self.assertRaisesRegex(j.schema.Stop,"OTHER_UNRESOLVED_HISTORY_REVIEW_REQUIRED"):self.execute()
        self.assertEqual(self.new_calls(),[])
    def test_local_day_or_minute_headroom_blocks_before_probe(self):
        for key,value in (("POL_LOCAL_UTC_DAY_RESERVATIONS",505),("POL_LOCAL_ROLLING_MINUTE_RESERVATIONS",5)):
            def pre(db,now):
                state=self.preflight(db,now);state[key]=value;return state
            with patch.object(j.b.pre,"preflight",side_effect=pre):
                with self.assertRaisesRegex(j.schema.Stop,"SCOPED_RECOVERY_PREREQUISITES_STOP"):self.execute()
            self.assertFalse(self.directory.exists());self.assertEqual(self.new_calls(),[])
    def test_future_suffix_target_seen_stops_preflight(self):
        self.db.execute("INSERT INTO attempts(endpoint,started,approval_sha) VALUES(?,?,?)",
                        (self.plan["targets"][-1]["endpoint"],self.f.clock(),"unexpected"))
        with self.assertRaisesRegex(j.schema.Stop,"DETAIL_ALREADY_OBSERVED"):self.execute()
        self.assertEqual(self.new_calls(),[])
    def test_non_target_drift_stops_before_next_probe(self):
        def changed(db,now,bad):
            by,block,plan,ok=self.r.inventory(db,now,bad)
            if len(self.new_calls())>=26:by["2025/2026"][0]["ref_id"]="referee_changed"
            return by,block,plan,ok
        with patch.object(j.a,"make_plan",side_effect=changed):
            with self.assertRaisesRegex(j.schema.Stop,"NON_TARGET_INVENTORY_DRIFT"):self.execute()
        self.assertEqual(len(self.new_calls()),26)
    def test_scope_and_order_rejected_even_with_rehashed_plan(self):
        for mutate in (lambda p:p.update(batch_detail_sizes=[25]*12),
                       lambda p:p["targets"][0]["fixture"].update(season="2025/2026"),
                       lambda p:p["source_anchor"]["excluded"].update(endpoint=p["targets"][0]["endpoint"])):
            p=deepcopy(self.plan);mutate(p)
            with patch.object(j,"PLAN_SHA",j.sha(p)),self.assertRaises(j.schema.Stop):j.validate(p)
    def test_later_minute_window_expiry_no_extra_probe(self):
        def send(ep,key):
            result=self.f.send(ep,key);self.f.epoch+=61;return result
        with self.assertRaisesRegex(j.schema.Stop,"UNKNOWN_MINUTE_RESET"):self.execute(send)
        self.assertEqual(self.new_calls(),[j.pilot.PROBE])

if __name__=="__main__":unittest.main()
