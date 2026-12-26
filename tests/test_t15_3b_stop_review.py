"""Simulated STOP at request 18; real SQLite, no provider transport."""
import unittest
from unittest.mock import patch
from contextlib import redirect_stdout
import io
import kb3_t15_3b_stop_review as s
import test_t15_3b_pol_profile_execute as base
e=s.e

class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.f=base.BlockTests("test_exact28_native_and_reaudit")
        self.addCleanup(self.f.doCleanups)
        self.f.setUp()
        self.prior=[(i,"old",404,"OLD",None,i,None) for i in range(-5,0)]
        p=patch.object(e,"verified_history",return_value=self.prior)
        p.start();self.addCleanup(p.stop)
        self.unknown=[]
        def outstanding(db):
            r=e.arows(db)[-1]
            return self.prior+[(r[0],r[1],r[4],r[5],r[6],r[3],r[8])]+self.unknown
        for name,kwargs in [("unresolved_attempts",{"side_effect":outstanding}),("unresolved_probes",{"return_value":[]})]:
            p=patch.object(s.b.auto,name,**kwargs)
            p.start();self.addCleanup(p.stop)
    def stop(self,status=429,headers=None):
        def send(ep,key):
            if len(self.f.calls)==17:
                self.f.calls.append(ep)
                return status,headers or [],b"" if status==0 else b"failure"
            return self.f.send(ep,key)
        with self.assertRaisesRegex(e.schema.Stop,"HTTP_STOP"):self.f.execute(send)
        self.assertEqual(len(self.f.calls),18)
    def review(self):
        with patch.object(e.c,"transport",side_effect=AssertionError("network forbidden")):
            before=self.f.path.read_bytes()
            out,result=s.verify_stop(self.f.db,self.f.plan,self.f.store,self.f.now)
            self.assertEqual(before,self.f.path.read_bytes())
        return out,result
    def test_exact18_rate_limit_review(self):
        self.stop(429,[("Retry-After","30")])
        out,r=self.review()
        self.assertEqual(len(out["accepted"]),16)
        self.assertEqual(r["http_status"],429)
        self.assertEqual(r["unattempted_in_approval"],10)
        self.assertEqual(r["suffix_no_history"],10)
        self.assertTrue(r["history_exact"])
        self.assertEqual(r["unresolved_attempts"],6)
        self.assertEqual(r["retry_not_before_utc"],e.schema.stamp(self.f.epo+30))
        with redirect_stdout(io.StringIO()) as o:s.report(out,r)
        self.assertIn("NEW_AUTHORIZED_HTTP_ATTEMPTS 0",o.getvalue())
        self.assertNotIn("match_",o.getvalue())
    def test_transport_status_zero(self):
        self.stop(0)
        _,r=self.review()
        self.assertEqual(r["http_status"],0)
        self.assertEqual(r["retry_not_before_utc"],"NONE_RECORDED")
    def test_other_http_failure(self):
        self.stop(503)
        self.assertEqual(self.review()[1]["http_status"],503)
    def test_suffix_external_history(self):
        self.stop()
        self.f.db.execute("INSERT INTO attempts(endpoint,started,approval_sha) VALUES(?,?,?)",
             (self.f.plan["targets"][17]["endpoint"],self.f.epo,"other"))
        self.unknown.append((9999,"other",None,None,None,None,None))
        _,r=self.review()
        self.assertFalse(r["history_exact"])
        self.assertEqual(r["suffix_already_seen_elsewhere"],1)
        self.assertEqual(r["suffix_no_history"],9)
    def test_tampered_failed_receipt(self):
        self.stop()
        row=e.arows(self.f.db)[-1]
        self.f.db.execute("UPDATE receipts SET sha='invalid' WHERE id=?",(row[3],))
        with self.assertRaisesRegex(e.schema.Stop,"FAILED_HTTP_RECEIPT_MISMATCH"):self.review()
    def test_wrong_stop_prefix(self):
        self.stop()
        with patch.object(s,"EXPECTED_ATTEMPTS",19):
            with self.assertRaisesRegex(e.schema.Stop,"OWNER_STOP_PREFIX_MISMATCH"):self.review()

if __name__=="__main__":unittest.main()
