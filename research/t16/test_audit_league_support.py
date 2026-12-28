"""Synthetic unit tests for T16.4; no data/API access."""
from datetime import datetime, timedelta, timezone
import unittest

from research.t16.audit_league_support import (
    check_manifest, support, summarize, MODEL, member_pin, sha,
)

FREEZE = "2025-06-01T00:00:00Z"


def rows(n, *, prefix, start, classes=("1", "X", "2"), days=1):
    out = []
    for i in range(n):
        d = start + timedelta(days=i*days)
        out.append({"fid": f"{prefix}-{i}", "native": f"{prefix}-{i}", "league": "BEL",
                    "y": classes[i % len(classes)], "kick": d.isoformat(),
                    "capture": (d-timedelta(hours=2)).isoformat(),
                    "settled": (d+timedelta(hours=3)).isoformat(),
                    "proof": f"proof-{prefix}-{i}", "settlement": f"s-{prefix}-{i}"})
    return out


class LeagueSupport(unittest.TestCase):
    def setUp(self):
        self.train = rows(100, prefix="train", start=datetime(2025, 1, 1, tzinfo=timezone.utc))
        self.eval = rows(100, prefix="eval", start=datetime(2025, 7, 1, tzinfo=timezone.utc))

    def test_sufficient_synthetic_design(self):
        r = support(self.train, self.eval, independent=True, candidate_frozen_at=FREEZE)
        self.assertTrue(r["eligible_for_separate_fit"])
        self.assertEqual(r["blockers"], [])

    def test_owner_train80_boundary(self):
        self.assertTrue(support(self.train[:80], self.eval, True, candidate_frozen_at=FREEZE)["eligible_for_separate_fit"])
        low = support(self.train[:79], self.eval, True)
        self.assertIn("TRAIN_N", low["blockers"])
        self.assertEqual(low["missing_train_n"], 1)

    def test_eval100_unchanged(self):
        r = support(self.train[:80], self.eval[:99], True, candidate_frozen_at=FREEZE)
        self.assertEqual(r["blockers"], ["EVAL_N"])

    def test_lack_future_test(self):
        r = support(self.train, self.eval)
        self.assertEqual(r["blockers"], ["NO_INDEPENDENT_FUTURE_EVAL"])

    def test_small_samples(self):
        r = support(self.train[:1], self.eval[:1])
        self.assertEqual(r["blockers"], ["TRAIN_N", "TRAIN_CLASS", "EVAL_N", "EVAL_WEEKS",
                                         "NO_INDEPENDENT_FUTURE_EVAL"])
        self.assertEqual(r["missing_train_n"], 79)

    def test_missing_draw_class(self):
        tr = [{**r, "y": "1" if i % 2 else "2"} for i, r in enumerate(self.train)]
        self.assertIn("TRAIN_CLASS", support(tr, self.eval, True)["blockers"])
        self.assertEqual(support(tr, self.eval, True)["missing_train_by_class"]["X"], 20)

    def test_empty_eval_has_no_weeks(self):
        self.assertEqual(summarize([])["weeks"], [])
        self.assertIsNone(summarize([])["last_observed"])
        self.assertIn("EVAL_WEEKS", support(self.train, [], True)["blockers"])

    def test_id_overlap_rejected(self):
        e = [{**self.eval[0], "fid": self.train[0]["fid"]}]
        with self.assertRaisesRegex(ValueError, "TRAIN_EVAL_ID_OVERLAP"):
            support(self.train, e, True)

    def test_fixture_overlap_rejected_across_forecasts(self):
        e = [{**self.eval[0], "native": self.train[0]["native"]}]
        with self.assertRaisesRegex(ValueError, "TRAIN_EVAL_FIXTURE_OVERLAP"):
            support(self.train, e, True)

    def test_training_result_not_known_before_eval(self):
        e = [{**self.eval[0], "capture": self.train[0]["capture"]}]
        with self.assertRaisesRegex(ValueError, "TRAIN_NOT_AVAILABLE_BEFORE_EVAL"):
            support(self.train, e, True)

    def test_future_eval_requires_candidate_freeze_after_training_and_before_eval(self):
        self.assertIn("CANDIDATE_FREEZE_PROOF_MISSING", support(self.train, self.eval, True)["blockers"])
        for freeze, error in ((self.train[-1]["settled"], "TRAIN_NOT_AVAILABLE_BEFORE_FREEZE"),
                              (self.eval[0]["capture"], "EVAL_NOT_AFTER_CANDIDATE_FREEZE")):
            with self.subTest(freeze=freeze), self.assertRaisesRegex(ValueError, error):
                support(self.train, self.eval, True, candidate_frozen_at=freeze)

    def test_duplicates_and_mixed_leagues_do_not_add_support(self):
        for duplicate in (self.train[0], {**self.train[0], "fid": "different"}):
            with self.assertRaisesRegex(ValueError, "DUPLICATE_SUPPORT_FIXTURE"):
                support(self.train + [duplicate], self.eval)
        with self.assertRaisesRegex(ValueError, "MIXED_LEAGUE_SUPPORT"):
            support(self.train, [{**self.eval[0], "league": "ESP"}])

    def test_minimum_seven_iso_weeks_and_twenty_per_class(self):
        def aligned(weeks):
            return [{**r, "kick": (datetime(2025, 7, 7, tzinfo=timezone.utc) +
                                   timedelta(days=i % (weeks*7))).isoformat()}
                    for i, r in enumerate(self.eval)]

        train = [{**r, "y": ("1" if i < 40 else "X" if i < 60 else "2")}
                 for i, r in enumerate(self.train[:80])]
        self.assertIn("EVAL_WEEKS", support(train, aligned(6), True, candidate_frozen_at=FREEZE)["blockers"])
        self.assertFalse(support(train, aligned(7), True, candidate_frozen_at=FREEZE)["blockers"])
        train[40]["y"] = "1"
        self.assertIn("TRAIN_CLASS", support(train, aligned(7), True, candidate_frozen_at=FREEZE)["blockers"])

    def test_invalid_outcome(self):
        with self.assertRaisesRegex(ValueError, "UNEXPECTED_CLASS"):
            summarize([{**self.train[0], "y": "unknown"}])

    def manifest(self):
        tr = self.train[:2]
        return tr, {"members": {r["fid"]: [r["proof"], r["settlement"]] for r in tr},
                    "dataset_sha256": member_pin(tr), "base_model": MODEL,
                    "market": "1X2_90MIN", "horizon": "EARLY_90MIN_OR_MORE",
                    "data_kind": "OBSERVED", "role": "RESEARCH_TRAIN_ONLY",
                    "network_calls_fit": 0, "fit": {"production_approved": False,
                    "calibration_rows": 2, "temperature": .7},
                    "train_cutoff": "2025-02-01T00:00:00Z"}

    def test_manifest_ok_and_wrong_pin(self):
        tr, body = self.manifest()
        check_manifest(body, sha(body), 2, tr, set())
        with self.assertRaisesRegex(ValueError, "MANIFEST_PIN"):
            check_manifest(body, "bad_pin", 2, tr, set())

    def test_manifest_scope_rejects_production(self):
        tr, body = self.manifest()
        body["fit"]["production_approved"] = True
        with self.assertRaisesRegex(ValueError, "MANIFEST_SCOPE"):
            check_manifest(body, sha(body), 2, tr, set())

    def test_manifest_rejects_protected_holdout(self):
        tr, body = self.manifest()
        with self.assertRaisesRegex(ValueError, "MANIFEST_MEMBERS"):
            check_manifest(body, sha(body), 2, tr, {tr[0]["fid"]})

    def test_manifest_rejects_wrong_member_proof(self):
        tr, body = self.manifest()
        tr[0]["proof"] = "drift"
        with self.assertRaisesRegex(ValueError, "MANIFEST_MEMBERS"):
            check_manifest(body, sha(body), 2, tr, set())

    def test_manifest_rejects_late_settlement(self):
        tr, body = self.manifest()
        body["train_cutoff"] = "2024-12-01T00:00:00Z"
        with self.assertRaisesRegex(ValueError, "MANIFEST_SETTLEMENT_CUTOFF"):
            check_manifest(body, sha(body), 2, tr, set())


if __name__ == "__main__":
    unittest.main()
