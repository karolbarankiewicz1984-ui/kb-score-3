import copy
import unittest
from datetime import datetime, timedelta, timezone

from scripts.kb3_r13_existing_data_reuse import (
    AS_OF, CACHE_PIN, MISSING, TARGETS, receipt_parts, reconcile,
)
from src.kb3_p2_source_contract import Fixture

AT = datetime.fromisoformat(AS_OF)
def fake_report():
    private, leagues = {}, {}
    next_id = 0
    for scope in MISSING:
        a = [f"m_{n:06d}" for n in range(next_id,next_id+MISSING[scope])]
        next_id += len(a)
        b = [f"m_{n:06d}" for n in range(next_id,next_id+TARGETS[scope])]
        next_id += len(b)
        private[scope] = {"missing_predecessor_ids":a,"future_settlement_ids":b,
                          "unverified_predecessor_ids":[]}
        leagues[scope]={"distinct_mature_predecessors_missing_stats":len(a),
                        "distinct_visible_future_settlements":len(b)}
    return {"summary":{"schema":"kb3-r13-multileague-feasibility-v1",
                      "status":"FEASIBILITY_ONLY_REVIEW_REQUIRED",
                      "cache_commitment_sha256":CACHE_PIN,"as_of_utc":AS_OF,
                      "verified_cached_archives":15,"provider_api_calls":0,"new_calls_authorized":0,
                      "protected_eng_test_accessed":False,"production_changes":False,
                      "fit_or_freeze_executed":False,"leagues":leagues},
            "private_missing_and_settlement_ids":private}

class Receipt(unittest.TestCase):
    def test_receipt(self):
        _,p=receipt_parts(fake_report())
        self.assertEqual(sum(len(x["missing_predecessor_ids"]) for x in p.values()),230)
    def test_wrong_fingerprint(self):
        r=fake_report()
        r["summary"]["cache_commitment_sha256"]="0"*64
        with self.assertRaisesRegex(ValueError,"ORIGINAL_RECEIPT"):
            receipt_parts(r)
    def test_duplicate(self):
        r=fake_report()
        p=r["private_missing_and_settlement_ids"]
        p["ESP"]["missing_predecessor_ids"][1]=p["ESP"]["missing_predecessor_ids"][0]
        with self.assertRaisesRegex(ValueError,"ID_OR_COUNT"):
            receipt_parts(r)
    def test_cross_scope_duplicate(self):
        r=fake_report()
        p=r["private_missing_and_settlement_ids"]
        p["GER"]["missing_predecessor_ids"][0]=p["ESP"]["missing_predecessor_ids"][0]
        with self.assertRaisesRegex(ValueError,"ID_OR_COUNT"):
            receipt_parts(r)
    def test_eng_rejected(self):
        r=fake_report()
        r["private_missing_and_settlement_ids"]["ENG"]={}
        with self.assertRaisesRegex(ValueError,"SCOPE"):
            receipt_parts(r)

class Reconcile(unittest.TestCase):
    def setUp(self):
        self.p={"ESP":{"missing_predecessor_ids":["m_000001"],"future_settlement_ids":[]}}
        self.f=Fixture("ESP","m_000001","t_000001","t_000002",
                       (AT-timedelta(days=5)).isoformat(),"finished")
        self.index={("ESP","m_000001"):self.f}
        self.row={"scope":"ESP","match_id":"m_000001","home_id":"t_000001",
                  "away_id":"t_000002","kickoff_utc":self.f.kickoff_utc,
                  "observed_at_utc":(AT-timedelta(days=4)).isoformat(),
                  "host":{"created_at_utc":(AT-timedelta(days=3)).isoformat()}}
    def run_reconcile(self, rows):
        return reconcile(self.p,self.index,{},rows,AT)[0]["ESP"]
    def test_missing(self):
        self.assertEqual(self.run_reconcile([])["missing_in_step17_and_a7"],1)
    def test_exact_reuse(self):
        self.assertEqual(self.run_reconcile([self.row])["a7_exact_identity_clock_matches"],1)
    def test_team_drift(self):
        self.row["away_id"]="t_000003"
        self.assertEqual(self.run_reconcile([self.row])["a7_overlap_requires_review"],1)
    def test_future_host(self):
        self.row["host"]["created_at_utc"]=AT.isoformat()
        self.assertEqual(self.run_reconcile([self.row])["a7_overlap_requires_review"],1)
    def test_no_index(self):
        self.index={}
        with self.assertRaisesRegex(ValueError,"PINNED_INDEX"):
            self.run_reconcile([])
    def test_future_schedule_drift(self):
        self.p["ESP"]["future_settlement_ids"]=["m_000002"]
        with self.assertRaisesRegex(ValueError,"TARGET_DRIFT"):
            self.run_reconcile([])
if __name__=="__main__":
    unittest.main()
