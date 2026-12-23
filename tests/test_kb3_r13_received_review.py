from datetime import datetime, timedelta, timezone
from dataclasses import replace
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from scripts import kb3_r13_received_review as m
from scripts import kb3_r13_backfill_once as r
from test_kb3_r13_backfill_once import plan, payload
from src.kb3_pit_ledger import canonical, hexdigest

NOW = datetime(2026,12,20,8,56,tzinfo=timezone.utc)
AFTER = datetime(2026,12,20,9,10,tzinfo=timezone.utc)
FIELDS = {k:{"home":4,"away":4} for k in r.FIELDS}

class ReceiptTests(unittest.TestCase):
    def make(self):
        p = plan()
        fixtures = r.validate_plan(p)
        byid = {f.match_id:f for f in fixtures}
        rows = r.collect(fixtures,"not-real",lambda host,method,path,headers:
                         (200,canonical(payload(byid[path.split("/")[3]]))),
                         lambda:NOW,NOW+timedelta(hours=1),lambda _:None)
        report = {"schema":"kb3-r13-predecessor-stats-result-v1","research_only":True,
                  "production_changes":False,"protected_eng_test_accessed":False,
                  "plan_sha256":hexdigest(canonical(p)),"workflow_run_id":m.RUN,
                  "expected":173,"attempts":173,"observed":173,"rows":rows,
                  "exact_native_pairs_by_field":dict.fromkeys(r.FIELDS,173),"exact_all_four":173}
        return p,report
    def replay(self,p,report):
        raw=canonical(report)
        with patch.object(m,"PLAN_SHA",hexdigest(canonical(p))),patch.object(m,"REPORT_SHA",hexdigest(raw)):
            return m.replay(p,raw)
    def test_exact_173(self):
        p,report=self.make()
        result=self.replay(p,report)
        self.assertEqual(len(result),173)
        self.assertEqual(result[0].values,FIELDS)
    def test_source_value_replay(self):
        p,report=self.make()
        report["rows"][0]["fields"]["fouls"]["home"]=5
        with self.assertRaisesRegex(ValueError,"PERIOD_OR_FIELD_MISMATCH"):
            self.replay(p,report)
    def test_raw_hash(self):
        p,report=self.make()
        report["rows"][0]["raw_sha256"]="0"*64
        with self.assertRaisesRegex(ValueError,"PAYLOAD_SHA"):
            self.replay(p,report)
    def test_wrong_identity(self):
        p,report=self.make()
        report["rows"][0]["fixture"]=report["rows"][1]["fixture"]
        with self.assertRaisesRegex(ValueError,"ID_OR_STATUS"):
            self.replay(p,report)
    def test_observation_after_host(self):
        p,report=self.make()
        report["rows"][0]["observed_at_utc"]=AFTER.isoformat()
        with self.assertRaisesRegex(ValueError,"OBSERVATION_CLOCK"):
            self.replay(p,report)
    def test_cannot_backdate_observation(self):
        p,report=self.make()
        report["rows"][0]["observed_at_utc"]=r.AS_OF
        with self.assertRaisesRegex(ValueError,"OBSERVATION_CLOCK"):
            self.replay(p,report)
    def test_archive_ciphertext_integrity(self):
        with tempfile.TemporaryDirectory() as d:
            archive=Path(d)/"a.zip"; ciphertext=Path(d)/"r13-predecessors.json.gpg"
            ciphertext.write_bytes(b"synthetic ciphertext")
            with zipfile.ZipFile(archive,"w") as z:
                z.writestr(ciphertext.name,ciphertext.read_bytes())
            with patch.object(m,"ZIP_SHA",hexdigest(archive.read_bytes())):
                self.assertEqual(m.verify_archive(archive,ciphertext),hexdigest(ciphertext.read_bytes()))
                ciphertext.write_bytes(b"tamper")
                with self.assertRaisesRegex(ValueError,"CIPHERTEXT_MISMATCH"):
                    m.verify_archive(archive,ciphertext)

class CheckerTests(unittest.TestCase):
    def setUp(self):
        self.s = m.Supplement(r.validate_plan(plan())[0],FIELDS,NOW.isoformat(),m.HOST,"R13")
    def test_future_host_blocked(self):
        checker=m.supplement_checker(None,lambda *_:None)
        self.assertEqual(checker("fouls",[self.s],NOW),"PREDECESSOR_CLOCK_OR_HOST_UNVERIFIED")
    def test_receipt_host_must_precede(self):
        checker=m.supplement_checker(None,lambda *_:None)
        self.assertEqual(checker("fouls",[self.s],m.as_utc(m.HOST)),"PREDECESSOR_CLOCK_OR_HOST_UNVERIFIED")
        self.assertIsNone(checker("fouls",[self.s],AFTER))
    def test_differing_supplements_blocked(self):
        other=replace(self.s,values={**FIELDS,"fouls":{"home":9,"away":4}})
        checker=m.supplement_checker(None,lambda *_:None)
        self.assertEqual(checker("fouls",[self.s,other],AFTER),"PREDECESSOR_SUPPLEMENT_CONFLICT")
    def test_existing_unverified_not_overwritten(self):
        checker=m.supplement_checker(None,lambda *_:"PREDECESSOR_STATS_QUARANTINED")
        self.assertEqual(checker("fouls",[self.s,object()],AFTER),"PREDECESSOR_STATS_QUARANTINED")

if __name__=="__main__":
    unittest.main()
