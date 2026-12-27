"""Offline synthetic J-failure ledger and one-use diagnostic L executor."""
from copy import deepcopy
from contextlib import redirect_stdout
import io
import http.client
import socket
import ssl
import unittest
from unittest.mock import patch

import kb3_t15_3l_pol_oldest_suffix_execute as l
import test_t15_3k_pol_probe_stop_plan as kt

class ExecuteTests(unittest.TestCase):
    def setUp(self):
        k=kt.PlanTests(methodName="test_exact_untouched_and_budget")
        self.addCleanup(k.doCleanups);k.setUp();self.k=k
        self.f=k.f.f;self.db=k.db;self.directory=k.store/"l-stage"
        self.plan=k.plan()[1]
        self.patch(l,"PLAN_SHA",new=l.sha(self.plan))
        self.patch(l.b.pre,"preflight",side_effect=self.preflight)
        self.patch(l.b.auto,"unresolved_attempts",side_effect=self.unresolved)
        self.prefix=list(self.f.calls)
        self.checkpoints=dict(self.db.execute("SELECT endpoint,receipt_id FROM checkpoints"))
    def patch(self,obj,name,**kwargs):
        p=patch.object(obj,name,**kwargs);p.start();self.addCleanup(p.stop)
    def unresolved(self,db):
        return self.k.reviewed+[(r[0],) for r in l.arows(db) if r[4:6]!=(200,"ACCEPTED")]
    def preflight(self,db,now):
        state=self.k.f.preflight(db,now);rows=l.arows(db)
        state["POL_LOCAL_UTC_DAY_RESERVATIONS"]+=len(rows)
        state["POL_LOCAL_ROLLING_MINUTE_RESERVATIONS"]+=sum(r[2]>self.f.epoch-60 for r in rows)
        if rows:state["POL_LOCAL_LATEST_ATTEMPT_HTTP"]=rows[-1][4]
        return state
    def execute(self,send=None):
        with redirect_stdout(io.StringIO()):
            return l.run(self.k.store,self.directory,send=send or self.f.send,clock=self.f.clock,
                         sleep=self.f.sleep,account=self.f.account)
    def audit(self):
        return l.read_audit(self.k.store,self.directory,clock=self.f.clock)
    def new_calls(self):return self.f.calls[22:]
    def test_exact_296_cumulative318_and_readonly_audit(self):
        out=self.execute()
        self.assertEqual(out["status"],"COMPLETE")
        self.assertEqual((out["attempts"],out["probes"],out["completed_batches"],len(out["accepted"])),
                         (296,12,12,284))
        self.assertEqual(self.new_calls(),[l.endpoint(t) for t in l.validate(self.plan)])
        self.assertEqual(self.f.waits,[65]*11)
        self.assertNotIn(self.k.f.r.failed["endpoint"],self.new_calls())
        self.assertEqual(self.f.calls[:22],self.prefix)
        after=dict(self.db.execute("SELECT endpoint,receipt_id FROM checkpoints"))
        self.assertEqual({k:after[k] for k in self.checkpoints},self.checkpoints)
        self.assertEqual(len(after)-len(self.checkpoints),284)
        before=self.f.path.read_bytes()
        self.assertEqual(self.audit(),out)
        self.assertEqual(self.f.path.read_bytes(),before)
        self.assertIsNone(out["transport_diagnostic"])
        with redirect_stdout(io.StringIO()) as o:l.report(out)
        self.assertIn("T15_3L_EXEC_STATUS COMPLETE",o.getvalue())
        self.assertIn("T15_3L_EXEC_CUMULATIVE_ATTEMPTS 318",o.getvalue())
        self.assertNotIn("referee_0",o.getvalue());self.assertNotIn("match_",o.getvalue())
        with self.assertRaisesRegex(l.schema.Stop,"APPROVAL_ALREADY_USED"):self.execute()
        self.assertEqual(len(self.new_calls()),296)
    def test_first_probe_transport_failure_persisted_and_no_retry(self):
        events=[]
        factory=FakeFactory(events,"RESPONSE_HEADERS",http.client.RemoteDisconnected("SECRET"))
        send=l.DiagnosticTransport(factory)
        with self.assertRaisesRegex(l.schema.Stop,"HTTP_STOP"):self.execute(send)
        self.assertEqual(events.count("GET"),1)
        out=self.audit()
        self.assertEqual((out["attempts"],out["probes"],out["completed_batches"]),(1,0,0))
        self.assertFalse(out["history_exact"])
        self.assertEqual(out["transport_diagnostic"],{"stage":"RESPONSE_HEADERS",
                         "exception_class":"RemoteDisconnected","errno":None})
        before=self.f.path.read_bytes()
        with redirect_stdout(io.StringIO()) as o:l.report(out)
        self.assertIn("RESPONSE_HEADERS RemoteDisconnected NONE",o.getvalue())
        self.assertNotIn("SECRET",o.getvalue())
        self.assertNotIn("SECRET",(self.directory/l.DIAG_FILE).read_text())
        self.assertEqual(self.f.path.read_bytes(),before)
        with self.assertRaisesRegex(l.schema.Stop,"APPROVAL_ALREADY_USED"):self.execute(send)
        self.assertEqual(events.count("GET"),1)
    def test_diagnostic_tamper_fails_audit(self):
        send=l.DiagnosticTransport(FakeFactory([],"RESPONSE_BODY",http.client.IncompleteRead(b"x")))
        with self.assertRaisesRegex(l.schema.Stop,"HTTP_STOP"):self.execute(send)
        path=self.directory/l.DIAG_FILE
        path.write_text(path.read_text().replace("RESPONSE_BODY","INVALID_STAGE"))
        with self.assertRaisesRegex(l.schema.Stop,"TRANSPORT_DIAGNOSTIC_INVALID"):self.audit()
    def test_provider_headroom_exact_full_plan_required(self):
        self.f.remaining=295
        with self.assertRaisesRegex(l.schema.Stop,"FULL_PLAN_PROVIDER_DAY_HEADROOM_STOP"):self.execute()
        self.assertEqual(self.new_calls(),[l.pilot.PROBE])
        self.assertEqual(self.audit()["attempts"],1)
    def test_ordinary_guard_rechecked_after_first_probe(self):
        def send(ep,key):
            result=self.f.send(ep,key);self.f.guard_fail=True;return result
        with self.assertRaisesRegex(l.schema.Stop,"LOCAL_ACCOUNT_REVIEW_REQUIRED"):self.execute(send)
        self.assertEqual(self.new_calls(),[l.pilot.PROBE])
    def test_second_batch_probe_failure_is_not_recovered_again(self):
        def stop(ep,key):
            if len(self.new_calls())==26:
                self.f.calls.append(ep);return 0,[],b""
            return self.f.send(ep,key)
        with self.assertRaisesRegex(l.schema.Stop,"HTTP_STOP"):self.execute(stop)
        self.assertEqual(len(self.new_calls()),27)
        out=self.audit()
        self.assertEqual((out["attempts"],out["probes"],out["completed_batches"],len(out["accepted"])),
                         (27,1,1,25))
        with self.assertRaisesRegex(l.schema.Stop,"APPROVAL_ALREADY_USED"):self.execute()
    def test_detail_transport_failure_no_retry(self):
        def stop(ep,key):
            if len(self.new_calls())==2:
                self.f.calls.append(ep);return 0,[],b""
            return self.f.send(ep,key)
        with self.assertRaisesRegex(l.schema.Stop,"HTTP_STOP"):self.execute(stop)
        out=self.audit()
        self.assertEqual((out["attempts"],out["probes"],len(out["accepted"])),(3,1,1))
        self.assertNotIn(self.k.f.r.failed["endpoint"],self.new_calls())
        with self.assertRaisesRegex(l.schema.Stop,"APPROVAL_ALREADY_USED"):self.execute()
    def test_j_attempt_drift_stops_before_marker(self):
        self.db.execute("UPDATE receipts SET sha=? WHERE id=?",("0"*64,self.k.last[3]))
        with self.assertRaisesRegex(l.schema.Stop,"J_PROBE_TRANSPORT_RECEIPT_DRIFT"):self.execute()
        self.assertFalse(self.directory.exists());self.assertEqual(self.new_calls(),[])
    def test_wrong_actual_plan_digest_stops(self):
        with patch.object(l,"PLAN_SHA","0"*64):
            with self.assertRaisesRegex(l.schema.Stop,"APPROVED_PLAN_CHANGED"):self.execute()
        self.assertFalse(self.directory.exists());self.assertEqual(self.new_calls(),[])
    def test_new_unresolved_stops_before_probe(self):
        with patch.object(l.b.auto,"unresolved_attempts",return_value=self.k.reviewed+[(999,)]):
            with self.assertRaisesRegex(l.schema.Stop,"OTHER_UNRESOLVED_HISTORY_REVIEW_REQUIRED"):self.execute()
        self.assertEqual(self.new_calls(),[])
    def test_local_day_or_minute_headroom_blocks_before_probe(self):
        for key,value in (("POL_LOCAL_UTC_DAY_RESERVATIONS",505),("POL_LOCAL_ROLLING_MINUTE_RESERVATIONS",5)):
            def pre(db,now):
                state=self.preflight(db,now);state[key]=value;return state
            with patch.object(l.b.pre,"preflight",side_effect=pre):
                with self.assertRaisesRegex(l.schema.Stop,"SCOPED_RECOVERY_PREREQUISITES_STOP"):self.execute()
            self.assertFalse(self.directory.exists());self.assertEqual(self.new_calls(),[])
    def test_future_suffix_target_seen_stops_preflight(self):
        self.db.execute("INSERT INTO attempts(endpoint,started,approval_sha) VALUES(?,?,?)",
                        (self.plan["targets"][-1]["endpoint"],self.f.clock(),"unexpected"))
        with self.assertRaisesRegex(l.schema.Stop,"DETAIL_ALREADY_OBSERVED"):self.execute()
        self.assertEqual(self.new_calls(),[])
    def test_non_target_drift_stops_before_next_probe(self):
        def changed(db,now,bad):
            by,block,plan,ok=self.k.f.r.inventory(db,now,bad)
            if len(self.new_calls())>=26:by["2025/2026"][0]["ref_id"]="referee_changed"
            return by,block,plan,ok
        with patch.object(l.a,"make_plan",side_effect=changed):
            with self.assertRaisesRegex(l.schema.Stop,"NON_TARGET_INVENTORY_DRIFT"):self.execute()
        self.assertEqual(len(self.new_calls()),26)
    def test_scope_and_budget_rejected_even_with_rehashed_plan(self):
        for mutate in (lambda p:p.update(batch_detail_sizes=[25]*12),
                       lambda p:p.update(proposed_cumulative_cap=319),
                       lambda p:p["targets"][0]["fixture"].update(season="2025/2026"),
                       lambda p:p["source_anchor"]["prior_anchor"]["excluded"].update(endpoint=p["targets"][0]["endpoint"])):
            p=deepcopy(self.plan);mutate(p)
            with patch.object(l,"PLAN_SHA",l.sha(p)),self.assertRaises(l.schema.Stop):l.validate(p)
    def test_later_minute_window_expiry_no_extra_probe(self):
        def send(ep,key):
            result=self.f.send(ep,key);self.f.epoch+=61;return result
        with self.assertRaisesRegex(l.schema.Stop,"UNKNOWN_MINUTE_RESET"):self.execute(send)
        self.assertEqual(self.new_calls(),[l.pilot.PROBE])

class FakeFactory:
    def __init__(self,events,fail=None,exc=None):
        self.events=events;self.fail=fail;self.exc=exc
    def __call__(self,host,timeout):
        assert host==l.c.HOST and timeout==20
        self.events.append("FACTORY")
        if self.fail=="CONNECTION_SETUP":raise self.exc
        return FakeConn(self)

class FakeConn:
    def __init__(self,factory):
        self.f=factory;self.diagnostic_stage="DNS_TCP_CONNECT";self.auto_open=1
    def connect(self):
        self.f.events.append("CONNECT")
        if self.f.fail in ("DNS","DNS_TCP_CONNECT","TLS_HANDSHAKE"):
            self.diagnostic_stage=self.f.fail
            raise self.f.exc
    def request(self,method,endpoint,headers):
        assert method=="GET" and endpoint==l.pilot.PROBE
        assert headers["Accept"]=="application/json" and self.auto_open==0
        self.f.events.append("GET")
        if self.f.fail=="REQUEST_SEND":raise self.f.exc
    def getresponse(self):
        self.f.events.append("HEADERS")
        if self.f.fail=="RESPONSE_HEADERS":raise self.f.exc
        return self
    status=200
    def read(self,n):
        assert n==l.c.MAX_BODY+1
        self.f.events.append("BODY")
        if self.f.fail=="RESPONSE_BODY":raise self.f.exc
        return b"{}"
    def getheaders(self):return [("X-Dummy","1")]
    def close(self):self.f.events.append("CLOSE")

class DiagnosticTests(unittest.TestCase):
    def test_stage_connection_uses_standard_verified_tls_and_sni(self):
        from unittest.mock import Mock
        conn=l.StageConnection(l.c.HOST,timeout=20)
        self.assertTrue(conn._context.check_hostname)
        self.assertEqual(conn._context.verify_mode,ssl.CERT_REQUIRED)
        raw,wrapped=Mock(),Mock()
        def fake_connect(self):
            self.sock=raw
            self.assertion_marker=self.diagnostic_stage
        try:
            with patch.object(http.client.HTTPConnection,"connect",fake_connect), \
                 patch.object(conn._context,"wrap_socket",return_value=wrapped) as wrap:
                conn.connect()
                wrap.assert_called_once_with(raw,server_hostname=l.c.HOST)
            self.assertEqual(conn.assertion_marker,"DNS_TCP_CONNECT")
            self.assertEqual(conn.diagnostic_stage,"TLS_HANDSHAKE")
            self.assertIs(conn.sock,wrapped)
        finally:conn.close()
    def test_success_uses_one_get_and_closes(self):
        events=[];send=l.DiagnosticTransport(FakeFactory(events))
        self.assertEqual(send(l.pilot.PROBE,"test-key"),(200,[("X-Dummy","1")],b"{}"))
        self.assertIsNone(send.last_failure)
        self.assertEqual(events,["FACTORY","CONNECT","GET","HEADERS","BODY","CLOSE"])
    def test_errors_by_stage_and_no_secret_or_retry(self):
        for stage,exc,kind in (
            ("CONNECTION_SETUP",OSError(5,"SECRET"),"OSError"),
            ("DNS",socket.gaierror(-2,"SECRET"),"gaierror"),
            ("DNS_TCP_CONNECT",TimeoutError("SECRET"),"TimeoutError"),
            ("TLS_HANDSHAKE",ssl.SSLError("SECRET"),"SSLError"),
            ("REQUEST_SEND",BrokenPipeError("SECRET"),"BrokenPipeError"),
            ("RESPONSE_HEADERS",http.client.RemoteDisconnected("SECRET"),"RemoteDisconnected"),
            ("RESPONSE_BODY",http.client.IncompleteRead(b"SECRET"),"IncompleteRead")):
            with self.subTest(stage=stage):
                events=[];send=l.DiagnosticTransport(FakeFactory(events,stage,exc))
                with redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(send(l.pilot.PROBE,"SECRET"),(0,[],b""))
                self.assertEqual(send.last_failure["stage"],stage)
                self.assertEqual(send.last_failure["exception_class"],kind)
                self.assertNotIn("SECRET",out.getvalue());self.assertLessEqual(events.count("GET"),1)
                self.assertEqual(events.count("FACTORY"),1)
                if stage!="CONNECTION_SETUP":self.assertEqual(events[-1],"CLOSE")

if __name__=="__main__":unittest.main()
