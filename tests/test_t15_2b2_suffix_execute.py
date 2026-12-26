"""Offline-only; fake transport; synthetic prefix and suffix receipts."""
from pathlib import Path
import json
import unittest
from unittest.mock import patch
import test_t15_2b2_execute as fixtures
import kb3_t15_2b2_suffix_execute as s


class SuffixTests(unittest.TestCase):
    def setUp(self):
        self.f=fixtures.ExecuteTests("test_complete_and_no_pollution")
        self.addCleanup(self.f.doCleanups)
        self.f.setUp()
        self.db=self.f.db
        ep=self.f.plan["targets"][2]["endpoint"]
        self.f.payload[ep]["data"][0]["score"]["went_to_extra_time"]=True
        with self.assertRaisesRegex(s.schema.Stop,"NON_REGULATION_MATCH"):
            self.f.run_b()
        self.assertEqual(len(self.f.calls),4)
        self.original=self.f.plan
        self.p=s.review.verify_stop(self.db,self.original,s.pilot.now_utc(self.f.clock()+1))[0]
        self.directory=self.f.directory.parent/"suffix"
        self.calls=[]
        self.remaining=[988,60]
        a=patch.object(s,"PLAN_SHA",s.pilot.plan.sha(self.p));a.start();self.addCleanup(a.stop)
        a=patch.object(s,"original_marker",return_value=self.original);a.start();self.addCleanup(a.stop)

    def send(self,ep,key):
        self.assertEqual(key,fixtures.KEY)
        self.calls.append(ep)
        self.assertLessEqual(len(self.calls),19)
        self.remaining=[n-1 for n in self.remaining]
        h=[]
        epoch=fixtures.EPOCH
        for prefix,limit,remaining,reset in (
            ("X-Daily-Quota",1000,self.remaining[0],int(epoch-epoch%86400+86400)),
            ("X-RateLimit",60,self.remaining[1],int(epoch)+60)):
            h.extend((prefix+"-"+k,str(v)) for k,v in (
                ("Limit",limit),("Remaining",remaining),("Reset",reset)))
        return 200,h,json.dumps(self.f.payload[ep]).encode()

    def run_s(self,send=None):
        return s.run(self.db,self.directory,fixtures.KEY,send=send or self.send,clock=self.f.clock)

    def test_complete_suffix_without_repeat(self):
        out=self.run_s()
        self.assertEqual(self.calls,[s.b1.PROBE]+[t["endpoint"] for t in self.p["targets"]])
        self.assertTrue(set(self.calls[1:]).isdisjoint(self.f.calls[1:]))
        self.assertEqual(out["status"],"COMPLETE_WITH_EXCLUSIONS")
        self.assertEqual(len(out["accepted"]),18)
        self.assertEqual(len(out["original_accepted"]),2)
        self.assertEqual(len(out["negatives"]),0)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM fixtures").fetchone()[0],0)
        self.assertEqual(len(s.auto.unresolved_attempts(self.db)),1)
        self.assertEqual(s.audit(self.db,self.p,self.original),out)

    def test_domain_rejection_is_negative_and_continues(self):
        ep=self.p["targets"][0]["endpoint"]
        self.f.payload[ep]["data"][0]["score"]["went_to_extra_time"]=True
        self.f.payload[ep]["data"][0]["score"]["after_extra_time"]={"home":3,"away":1}
        out=self.run_s()
        self.assertEqual(len(self.calls),19)
        self.assertEqual(len(out["accepted"]),17)
        self.assertEqual(len(out["negatives"]),1)
        self.assertEqual(out["negatives"][0]["classification"],s.EXCLUDED)
        self.assertEqual(self.db.execute("SELECT decision FROM receipts WHERE endpoint=?",(ep,)).fetchone(),(s.EXCLUDED,))
        self.assertIsNone(self.db.execute("SELECT 1 FROM checkpoints WHERE endpoint=?",(ep,)).fetchone())
        self.assertIsNotNone(self.db.execute("SELECT raw_sha FROM receipts WHERE endpoint=?",(ep,)).fetchone()[0])
        self.assertEqual(len(s.auto.unresolved_attempts(self.db)),2)

    def test_false_flag_nonnull_segment_excluded_not_asserted(self):
        ep=self.p["targets"][0]["endpoint"]
        self.f.payload[ep]["data"][0]["score"]["after_extra_time"]={}
        out=self.run_s()
        self.assertEqual(out["negatives"][0]["reasons"],["after_extra_time"])
        self.assertEqual(len(self.calls),19)

    def test_incomplete_flags_stop(self):
        ep=self.p["targets"][0]["endpoint"]
        score=self.f.payload[ep]["data"][0]["score"]
        score["went_to_extra_time"]=True
        score.pop("went_to_penalties")
        with self.assertRaisesRegex(s.schema.Stop,"REGULATION_SCOPE_UNVERIFIED"):self.run_s()
        self.assertEqual(len(self.calls),2)

    def test_other_scope_error_stops(self):
        ep=self.p["targets"][0]["endpoint"]
        self.f.payload[ep]["data"][0]["season_id"]="season_wrong"
        with self.assertRaisesRegex(s.schema.Stop,"LIST_SCOPE_MISMATCH"):self.run_s()
        self.assertEqual(len(self.calls),2)

    def test_duplicate_original_accepted_stops(self):
        ep=self.p["targets"][0]["endpoint"]
        self.f.payload[ep]["data"][0]["id"]="match_0"
        with self.assertRaisesRegex(s.schema.Stop,"DUPLICATE_SAMPLE_MATCH"):self.run_s()
        self.assertEqual(len(self.calls),2)

    def test_actual_history_guard_still_blocks(self):
        self.run_s()
        with self.assertRaisesRegex(s.schema.Stop,"ATTEMPT_REVIEW_REQUIRED"):
            s.auto.check_history(self.db)

    def test_other_unresolved_blocks_before_probe(self):
        self.db.execute("INSERT INTO attempts(endpoint,started,approval_sha) VALUES(?,?,?)",
                          ("/unrelated",0,"other"))
        with self.assertRaisesRegex(s.schema.Stop,"OTHER_UNRESOLVED_HISTORY"):self.run_s()
        self.assertEqual(self.calls,[])

    def test_reuse_suffix_blocks(self):
        ep=self.p["targets"][0]["endpoint"]
        self.db.execute("INSERT INTO checkpoints VALUES(?,?,?)",(ep,1,"{}"))
        with self.assertRaisesRegex(s.schema.Stop,"B2_SUFFIX_CHANGED"):self.run_s()
        self.assertEqual(self.calls,[])

    def test_local_cap_stops(self):
        self.f.guard["POL_LOCAL_ROLLING_MINUTE_RESERVATIONS"]=12
        with self.assertRaisesRegex(s.schema.Stop,"ORIGINAL_LOCAL_GUARDS_STOP"):self.run_s()
        self.assertEqual(self.calls,[])

    def test_provider_insufficient_stops(self):
        self.remaining=[18,60]
        with self.assertRaisesRegex(s.schema.Stop,"PROVIDER_QUOTA_INSUFFICIENT"):self.run_s()
        self.assertEqual(self.calls,[s.b1.PROBE])

    def test_no_retry_after_success(self):
        self.run_s()
        with self.assertRaisesRegex(s.schema.Stop,"APPROVAL_ALREADY_USED"):self.run_s()
        self.assertEqual(len(self.calls),19)

    def test_interruption_no_retry(self):
        def send(ep,key):
            self.calls.append(ep)
            raise OSError("interruption")
        with self.assertRaises(OSError):self.run_s(send)
        self.assertEqual(s.used(self.db),1)
        with self.assertRaisesRegex(s.schema.Stop,"APPROVAL_ALREADY_USED"):self.run_s()
        self.assertEqual(len(self.calls),1)

    def test_corrupted_exclusion_stops_audit(self):
        ep=self.p["targets"][0]["endpoint"]
        self.f.payload[ep]["data"][0]["score"]["went_to_extra_time"]=True
        self.run_s()
        self.db.execute("UPDATE raw SET body=? WHERE sha=(SELECT raw_sha FROM receipts WHERE endpoint=?)",
                        (b"{}",ep))
        with self.assertRaisesRegex(s.schema.Stop,"SUFFIX_RECEIPT_SHA_MISMATCH"):
            s.audit(self.db,self.p,self.original)

if __name__=="__main__":unittest.main()
