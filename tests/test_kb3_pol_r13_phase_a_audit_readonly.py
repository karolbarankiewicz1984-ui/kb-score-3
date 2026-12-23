import json
import unittest
from scripts import kb3_pol_r13_phase_a_audit_readonly as a
import test_kb3_pol_r13_phase_a_execute as fixture


class TestAudit(unittest.TestCase):
    def setUp(self):
        self.base=fixture.TestExecutor("test_candidate_and_exact_two")
        self.base.setUp()
        self.addCleanup(self.base.tearDown)
        self.db=self.base.db
        self.evidence=self.base.evidence

    def create_candidate(self):
        body=json.loads(fixture.payload())
        body["data"][0]["home_team"]["name"]="Synthetic Home"
        body["data"][0]["away_team"]["name"]="Synthetic Away"
        def send(endpoint,key):
            result=self.base.send(endpoint,key)
            return result if len(self.base.sent)==1 else (200,fixture.header(998,58),json.dumps(body).encode())
        self.base.execute(send)

    def test_audit_success(self):
        self.create_candidate()
        out=a.audit(self.db,self.evidence)
        self.assertEqual((out["POL_A_HOME"],out["POL_A_AWAY"]),("Synthetic Home","Synthetic Away"))
        self.assertEqual(out["POL_A_RESERVATIONS"],2)
        self.assertEqual(out["POL_A_ELIGIBLE_COUNT"],1)

    def test_corrupted_raw(self):
        self.create_candidate()
        sha=json.loads((self.evidence/"list.json").read_text())["body_sha256"]
        self.db.execute("UPDATE raw SET body=? WHERE sha=?",(b"{}",sha))
        with self.assertRaisesRegex(a.Stop,"LIST_BODY_SHA_MISMATCH"):
            a.audit(self.db,self.evidence)

    def test_wrong_candidate(self):
        self.create_candidate()
        path=self.evidence/"list.json"
        value=json.loads(path.read_text())
        value["candidate"]["match_id"]="match_other"
        path.write_text(json.dumps(value))
        with self.assertRaisesRegex(a.Stop,"CANDIDATE_EVIDENCE_MISMATCH"):
            a.audit(self.db,self.evidence)

    def test_wrong_receipt_identity(self):
        self.create_candidate()
        self.db.execute("UPDATE receipts SET decision='OTHER' WHERE origin=?",(a.ORIGIN,))
        with self.assertRaisesRegex(a.Stop,"RECEIPT_IDENTITY_MISMATCH"):
            a.audit(self.db,self.evidence)
