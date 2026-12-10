"""Offline regression tests for the owner-only display projection."""
import unittest
from scripts.kb3_owner_history import history, pending_history
from scripts.kb3_settle_snapshot import MODEL, sha

class OwnerHistoryTest(unittest.TestCase):
    def setUp(self):
        self.f = {"league_country":"POL","provider_match_id":"synthetic_match",
                  "home_team_id":"synthetic_h","away_team_id":"synthetic_a",
                  "model_version":MODEL,"phase":"EARLY",
                  "kickoff_utc":"2026-12-03T20:00:00Z",
                  "generated_at_utc":"2026-12-03T16:00:00Z",
                  "p_1x2":{"1":0.6,"X":0.2,"2":0.2}}
        self.fid = sha(self.f)
        self.f["forecast_sha256"] = self.fid
        self.o = {"fid":self.fid,"league":"POL","kick":self.f["kickoff_utc"],
                  "captured":self.f["generated_at_utc"],"p":self.f["p_1x2"].copy(),
                  "y":"1","score":(2,0),"settled":"2026-12-04T00:00:00Z",
                  "settlement":"b"*64}
        self.proof = {"host":"2026-12-03T17:00:00Z"}
    def run_history(self):
        return history({self.fid:self.f},{self.fid:self.o},{self.fid:self.proof},
                       {"receipt_path":"synthetic"},"2026-12-04T10:00:00Z")
    def test_correct_projection(self):
        result = self.run_history()
        self.assertEqual(result["row_count"],1)
        self.assertTrue(result["rows"][0]["correct"])
        self.assertEqual(result["rows"][0]["forecast_sha256"],self.fid)
    def test_invalid_result(self):
        self.o["y"]="X"
        with self.assertRaises(ValueError): self.run_history()
    def test_late_proof(self):
        self.proof["host"]=self.f["kickoff_utc"]
        with self.assertRaises(ValueError): self.run_history()
    def test_changed_frozen_payload(self):
        self.f["home_team_id"]="wrong"
        with self.assertRaises(ValueError): self.run_history()
    def test_changed_probability(self):
        self.o["p"]={"1":0.7,"X":0.2,"2":0.1}
        with self.assertRaises(ValueError): self.run_history()
    def test_immature_outcome(self):
        self.o["settled"]=self.f["kickoff_utc"]
        with self.assertRaises(ValueError): self.run_history()
    def test_empty(self):
        self.assertEqual(history({}, {}, {}, {"receipt_path":"synthetic"},
                               "2026-12-04T10:00:00Z")["rows"], [])
    def test_pending_requires_original_fixture_identity(self):
        decision = {"forecast_id": self.fid, "native_match_id": self.f["provider_match_id"],
                    "league": self.f["league_country"], "reason": "KICKOFF_CHANGED_REVIEW_REQUIRED"}
        receipt = {"run_utc": "2026-12-04T10:00:00Z", "not_yet_settled": 1,
                   "settlement_decisions": [decision]}
        forecasts = {self.fid: self.f}
        self.assertEqual(pending_history(forecasts, {}, receipt)["rows"][0]["reason"], decision["reason"])
        self.assertEqual(pending_history(forecasts, {self.fid: self.o}, receipt)["rows"], [])
        decision["native_match_id"] = "different"
        with self.assertRaisesRegex(ValueError, "PENDING_IDENTITY_DRIFT"):
            pending_history(forecasts, {}, receipt)
