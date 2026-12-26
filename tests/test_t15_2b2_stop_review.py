"""Synthetic original stop; fake transport only."""
from unittest.mock import patch
import unittest
import test_t15_2b2_execute as fixtures
import kb3_t15_2b2_stop_review as r


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.f=fixtures.ExecuteTests("test_complete_and_no_pollution")
        self.addCleanup(self.f.doCleanups)
        self.f.setUp()
        ep=self.f.plan["targets"][2]["endpoint"]
        self.f.payload[ep]["data"][0]["score"]["went_to_extra_time"]=True
        with self.assertRaisesRegex(r.schema.Stop,"NON_REGULATION_MATCH"):self.f.run_b()
        self.assertEqual(len(self.f.calls),4)

    def review(self):
        return r.verify_stop(self.f.db,self.f.plan,self.f.db and r.pilot.now_utc(self.f.clock()+1))

    def test_exact_suffix(self):
        p,result,q,ok,s=self.review()
        self.assertEqual(len(result["samples"]),2)
        self.assertEqual(p["targets"],self.f.plan["targets"][3:])
        self.assertEqual(p["proposed_max_http_attempts"],19)
        self.assertEqual(p["excluded"]["scope"],"BEL")
        self.assertEqual(p["excluded"]["season"],"2025/2026")
        self.assertFalse(p["excluded"]["raw_retained"])
        self.assertTrue(ok)
        self.assertEqual(len(r.auto.unresolved_attempts(self.f.db)),1)
        self.assertEqual(len(self.f.calls),4)

    def test_no_further_call_or_write(self):
        before=self.f.db.total_changes
        self.review()
        self.assertEqual(self.f.db.total_changes,before)
        self.assertEqual(len(self.f.calls),4)

    def test_other_unresolved_blocks(self):
        self.f.db.execute("INSERT INTO attempts(endpoint,started,approval_sha) VALUES(?,?,?)",
                          ("/unrelated",0,"other"))
        with self.assertRaisesRegex(r.schema.Stop,"OTHER_UNRESOLVED_HISTORY"):self.review()

    def test_missing_failed_receipt(self):
        self.f.db.execute("UPDATE receipts SET quota=NULL WHERE decision='NON_REGULATION_MATCH'")
        with self.assertRaisesRegex(r.schema.Stop,"B2_REJECTED_RECEIPT_MISMATCH"):self.review()

    def test_reuse_suffix_blocks(self):
        ep=self.f.plan["targets"][3]["endpoint"]
        self.f.db.execute("INSERT INTO checkpoints VALUES(?,?,?)",(ep,1,"{}"))
        with self.assertRaisesRegex(r.schema.Stop,"B2_SUFFIX_CHANGED"):self.review()

    def test_local_cap_blocks(self):
        self.f.guard["POL_LOCAL_ROLLING_MINUTE_RESERVATIONS"]=12
        self.assertFalse(self.review()[3])

    def test_no_rejected_checkpoint(self):
        ep=self.f.plan["targets"][2]["endpoint"]
        self.f.db.execute("INSERT INTO checkpoints VALUES(?,?,?)",(ep,1,"{}"))
        with self.assertRaisesRegex(r.schema.Stop,"B2_REJECTED_CHECKPOINT_CONFLICT"):self.review()

    def test_invalid_quota_seq(self):
        self.f.db.execute("UPDATE receipts SET quota=(SELECT quota FROM receipts WHERE request_id=3) WHERE decision='NON_REGULATION_MATCH'")
        with self.assertRaisesRegex(r.schema.Stop,"B2_QUOTA_SEQUENCE_INVALID"):self.review()

if __name__=="__main__":unittest.main()
