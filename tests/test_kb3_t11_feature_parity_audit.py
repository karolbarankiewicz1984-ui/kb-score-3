import copy
from datetime import datetime, timedelta, timezone
import unittest

from src.kb3_p1_shared_asof_features_v2 import SharedAsOfError
from src.kb3_t11_feature_parity_audit import audit_pair
from src.kb3_catboost_research_v3 import contract
from scripts.kb3_catboost_feature_semantics_gate import assess


def z(dt):
    return dt.isoformat().replace("+00:00", "Z")


def inputs():
    cutoff = datetime(2026, 12, 1, 16, tzinfo=timezone.utc)
    target = dict(league="ESP", fixture_id="target", home_team_id="A",
                  away_team_id="B", season_start_year=2026,
                  kickoff_utc=z(cutoff + timedelta(hours=2)))
    rows, index = [], []
    # Two distinct clubs play at the same time (allowed), 16 matches each.
    for i in range(16):
        ko = cutoff - timedelta(days=32-2*i)
        for side, home, away in (("A", "A", "X"), ("B", "Y", "B")):
            fixture = dict(league="ESP", fixture_id=f"{side}{i}",
                           home_team_id=home, away_team_id=away, season_start_year=2026,
                           kickoff_utc=z(ko), status="FINISHED")
            index.append(fixture)
            receipt = dict(source_class="NETWORK_OBSERVED",
                           observed_completed_at_utc=z(ko+timedelta(hours=3)),
                           captured_at_utc=z(ko+timedelta(hours=4)), source_sha256="a"*64)
            rows.append(dict(fixture, goals_home_90=i%4, goals_away_90=1,
                             result_receipt=receipt))
    inp = dict(target=target, cutoff_utc=z(cutoff),
               target_receipt=dict(source_class="NETWORK_OBSERVED",
                                   observed_completed_at_utc=z(cutoff),
                                   source_sha256="b"*64),
               predecessor_rows=rows)
    return inp, index


def run(inp, index, forward=None):
    return audit_pair(train_input=inp,
                      forward_input=copy.deepcopy(inp) if forward is None else forward,
                      reference_index=index)


class T11AuditTests(unittest.TestCase):
    def test_equal_87_vector_full_index_windows_and_units(self):
        inp, idx = inputs()
        result = run(inp, idx)
        self.assertTrue(result["same_asof_feature_parity"])
        self.assertEqual(result["feature_count"], 87)
        self.assertEqual(sum(result["feature_units"].values()), 87)
        self.assertEqual(result["exact_complete_windows"], 12)
        self.assertTrue(result["elo_all_supplied_reference_results_available"])
        self.assertFalse(result["training_allowed"])
        self.assertFalse(result["reference_index_completeness_independently_verified"])
        self.assertFalse(result["independent_source_bytes_verified"])
        self.assertFalse(result["production_approved"])

    def test_equal_vectors_but_missing_latest_replaced_by_older(self):
        inp, idx = inputs()
        inp["predecessor_rows"] = [r for r in inp["predecessor_rows"] if r["fixture_id"] != "A15"]
        result = run(inp, idx)
        self.assertTrue(result["same_asof_feature_parity"])
        self.assertEqual(result["exact_complete_windows"], 6)
        for n in (5,10,15):
            w = result["windows"][f"home_all_{n}"]
            self.assertEqual((w["eligible_n"], w["missing_from_reference_window"],
                              w["substituted_older_n"]), (n,1,1))
        self.assertFalse(result["last_kickoff_matches_reference"]["home"])
        self.assertFalse(result["elo_all_supplied_reference_results_available"])

    def test_late_receipt_same_gap_not_future_leak(self):
        inp, idx = inputs()
        row = next(r for r in inp["predecessor_rows"] if r["fixture_id"]=="A15")
        row["result_receipt"]["captured_at_utc"] = "2026-12-01T16:01:00Z"
        self.assertEqual(run(inp, idx)["windows"]["home_venue_5"]["missing_from_reference_window"], 1)

    def test_old_missing_prefix_not_visible_in_windows_but_elo_block(self):
        inp, idx = inputs()
        inp["predecessor_rows"] = [r for r in inp["predecessor_rows"] if r["fixture_id"]!="A0"]
        result = run(inp, idx)
        self.assertEqual(result["exact_complete_windows"], 12)
        self.assertFalse(result["elo_all_supplied_reference_results_available"])

    def test_changed_forward_score_drift(self):
        inp, idx = inputs()
        f = copy.deepcopy(inp)
        f["predecessor_rows"][-1]["goals_home_90"] = 9
        with self.assertRaisesRegex(SharedAsOfError, "TRAIN_FORWARD_FEATURE_CONTRACT_DRIFT"):
            run(inp, idx, f)

    def test_reordered_inputs_and_reference_are_stable(self):
        inp, idx = inputs()
        f = copy.deepcopy(inp)
        f["predecessor_rows"].reverse()
        self.assertEqual(run(inp, idx), run(inp, list(reversed(idx)), f))

    def test_postponed_identity_changed(self):
        inp, idx = inputs()
        idx[-1]["kickoff_utc"] = z(datetime(2026,11,30,12,tzinfo=timezone.utc))
        with self.assertRaisesRegex(SharedAsOfError, "T11_INDEX_IDENTITY_OR_KICKOFF_DRIFT"):
            run(inp, idx)

    def test_unfinished_index_not_silently_removed(self):
        inp, idx = inputs()
        idx[-1]["status"] = "POSTPONED"
        with self.assertRaisesRegex(SharedAsOfError, "T11_INDEX_NOT_FINISHED"):
            run(inp, idx)

    def test_duplicate_reference_rejected(self):
        inp, idx = inputs()
        with self.assertRaisesRegex(SharedAsOfError, "T11_INDEX_DUPLICATE_OR_TARGET"):
            run(inp, idx+[dict(idx[0])])

    def test_same_team_simultaneous_rejected(self):
        inp, idx = inputs()
        extra = dict(idx[-1], fixture_id="extra", home_team_id="Z")
        with self.assertRaisesRegex(SharedAsOfError, "T11_INDEX_SIMULTANEOUS_TEAM"):
            run(inp, idx+[extra])

    def test_accepted_missing_from_reference_rejected(self):
        inp, idx = inputs()
        with self.assertRaisesRegex(SharedAsOfError, "T11_ACCEPTED_FIXTURE_ABSENT_FROM_INDEX"):
            run(inp, idx[:-1])

    def test_cutoff_and_maturity(self):
        inp, idx = inputs()
        f = copy.deepcopy(inp)
        f["cutoff_utc"] = "2026-12-01T15:59:00Z"
        with self.assertRaisesRegex(SharedAsOfError, "T11_PAIR_CUTOFF_DRIFT"):
            run(inp, idx, f)
        idx[-1]["kickoff_utc"] = "2026-12-01T14:00:00Z"
        with self.assertRaisesRegex(SharedAsOfError, "T11_INDEX_NOT_MATURE_AT_CUTOFF"):
            run(inp, idx)

    def test_protected_scope_and_v3_no_xg(self):
        inp, idx = inputs()
        f = copy.deepcopy(inp)
        f["target"]["league"] = "ENG"
        with self.assertRaisesRegex(SharedAsOfError, "T11_CROSS_OR_PROTECTED_LEAGUE"):
            run(inp, idx, f)
        inp["predecessor_rows"][-1]["xgh"] = 0.0
        with self.assertRaisesRegex(SharedAsOfError, "T11_V3_NO_XG"):
            run(inp, idx)

    def test_venue_window_distinct_from_all_matches(self):
        inp, idx = inputs()
        # A played eight of the sixteen matches away: no substitution into
        # home-only history, despite a complete all-games last 15.
        for rows in (inp["predecessor_rows"], idx):
            for r in rows:
                if r["fixture_id"].startswith("A") and int(r["fixture_id"][1:])%2:
                    r["home_team_id"], r["away_team_id"] = r["away_team_id"], r["home_team_id"]
        result = run(inp, idx)
        self.assertTrue(result["windows"]["home_all_15"]["exact_complete"])
        self.assertTrue(result["windows"]["home_venue_5"]["exact_complete"])
        self.assertEqual(result["windows"]["home_venue_10"]["reference_n"], 8)
        self.assertFalse(result["windows"]["home_venue_10"]["exact_complete"])
        self.assertFalse(result["windows"]["home_venue_15"]["exact_complete"])

    def test_no_history_never_certifies_coverage(self):
        inp, _ = inputs()
        inp["predecessor_rows"] = []
        result = run(inp, [])
        self.assertEqual(result["exact_complete_windows"], 0)
        self.assertFalse(result["elo_all_supplied_reference_results_available"])
        self.assertFalse(result["last_kickoff_matches_reference"]["home"])

    def test_contract_unchanged_old_m1r_still_blocked(self):
        self.assertEqual(contract()["feature_count"], 87)
        self.assertFalse(assess()["same_asof_semantics_proven"])
        self.assertFalse(assess()["champion_eligible"])


if __name__ == "__main__":
    unittest.main()
