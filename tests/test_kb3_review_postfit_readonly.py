"""Offline regressions for the existing HOLDOUT50 audit and exact-pair inference."""
from collections import Counter
from datetime import datetime, timedelta, timezone
import math
import random
import unittest

from scripts.kb3_review_postfit_readonly import (
    FIRST_HOLDOUT_REVIEW_UTC, FROZEN_TEMPERATURE, LEAGUES, metrics,
    post_holdout_followup, revised_maturity_diagnostic, valid_paired_ci_evidence,
)
from src.kb3_step17_engine_comparison import (
    ENGINES, FORWARD_TRIO, LEGACY_MIN_BLOCKS, MIN_BLOCKS, MIN_FUTURE_PAIRED, compare, iso_week,
)


FIT_AT = "2026-11-08T01:28:23.555622Z"
PROBABILITIES = {"1": 0.6, "X": 0.3, "2": 0.1}


def audit_row(captured, kickoff="2026-11-27T17:00:00Z", league="POL", outcome="1"):
    return {"captured": captured, "kick": kickoff, "p": PROBABILITIES,
            "y": outcome, "league": league}


def report_at_first_review(rows, *, holdout_ids=()):
    return post_holdout_followup(
        rows, ["fit"], holdout_ids, fitted_at_utc=FIT_AT,
        reviewed_at_utc=FIRST_HOLDOUT_REVIEW_UTC, temperature=FROZEN_TEMPERATURE,
    )


class RevisedMaturityTests(unittest.TestCase):
    def test_old_clock_mature_revised_date_future(self):
        a = revised_maturity_diagnostic("2026-12-06T15:45:00Z", "2027-02-05T20:00:00Z",
                                        "2026-12-28T02:10:51Z", source_checks_pass=True)
        self.assertTrue(a["original_clock_mature_at_receipt"])
        self.assertFalse(a["provider_reported_clock_mature_at_receipt"])
        self.assertTrue(a["original_clock_mature_but_revised_not_mature"])
        self.assertEqual(a["provider_reported_clock_status"], "MATURITY_NOT_REACHED")
        self.assertTrue(a["diagnostic_only_not_official_kickoff"])

    def test_three_hour_boundary_is_inclusive_not_result_proof(self):
        for at, expected in (("2026-12-06T20:59:59Z", False), ("2026-12-06T21:00:00Z", True)):
            with self.subTest(at=at):
                a = revised_maturity_diagnostic("2026-12-06T16:00:00Z", "2026-12-06T18:00:00Z",
                                                at, source_checks_pass=True)
                self.assertEqual(a["provider_reported_clock_mature_at_receipt"], expected)
                self.assertEqual(a["provider_reported_clock_status"],
                    "MATURITY_REACHED_RESULT_NOT_VERIFIED" if expected else "MATURITY_NOT_REACHED")

    def test_missing_or_unverified_revised_clock_is_not_a_result(self):
        for revised in (None, "2027-02-05T20:00:00Z"):
            a = revised_maturity_diagnostic("2026-12-06T16:00:00Z", revised,
                                            "2026-12-28T02:10:51Z", source_checks_pass=False)
            self.assertIsNone(a["provider_reported_clock_mature_at_receipt"])
            self.assertEqual(a["provider_reported_clock_status"], "UNKNOWN_SOURCE_REVIEW_REQUIRED")
            self.assertFalse(a["original_clock_mature_but_revised_not_mature"])


class PostHoldoutAuditTests(unittest.TestCase):
    def test_post_fit_and_strict_review_scopes_on_the_exact_timestamp(self):
        rows = {
            "fit": audit_row("2026-11-07T01:00:00Z"),
            "pre_fit": audit_row(FIT_AT),
            "holdout": audit_row("2026-11-14T01:00:00Z", "2026-11-15T17:00:00Z", "FRA"),
            "at_review": audit_row(FIRST_HOLDOUT_REVIEW_UTC),
            "new": audit_row("2026-11-23T02:47:33.184435Z"),
        }
        result = report_at_first_review(rows, holdout_ids=["holdout"])

        self.assertEqual(result["unique_matches"], 1)
        self.assertEqual(result["strictly_new_after_review_n"], 1)
        self.assertEqual(result["raw"]["n"], result["fixed_T_calibrated"]["n"])
        self.assertEqual(result["raw"]["top1_accuracy"], 1)
        self.assertEqual(result["fixed_T_calibrated"]["top1_accuracy"], 1)
        self.assertLess(result["fixed_T_calibrated"]["log_loss"], result["raw"]["log_loss"])
        self.assertEqual(result["per_league"]["POL"]["unique_matches"], 1)
        self.assertEqual(result["per_league"]["FRA"]["unique_matches"], 0)
        self.assertEqual(result["per_iso_week"]["2026-W48"]["unique_matches"], 1)
        self.assertEqual(result["post_fit_all"]["unique_matches"], 3)
        self.assertEqual(result["post_fit_at_or_before_review_excluding_holdout"]["unique_matches"], 1)
        self.assertEqual(result["other_postfit_settlements_not_used_in_original_holdout50"], 2)
        self.assertEqual(result["temperature_reused_without_refit"], 0.7)
        self.assertFalse(result["new_calibrator_trained"])
        self.assertFalse(result["production_approved"])

    def test_empty_sample_has_null_metrics_and_explicit_reason(self):
        result = report_at_first_review({"at_review": audit_row(FIRST_HOLDOUT_REVIEW_UTC)})

        self.assertEqual(result["unique_matches"], 0)
        self.assertEqual(result["empty_reason"], "NO_QUALIFIED_STRICT_POST_REVIEW_MATCHES")
        self.assertIsNone(result["raw"])
        self.assertIsNone(result["fixed_T_calibrated"])
        self.assertEqual(result["per_iso_week"], {})
        self.assertEqual(set(result["per_league"]), LEAGUES)
        for group in result["per_league"].values():
            self.assertIsNone(group["raw"])
            self.assertIsNone(group["fixed_T_calibrated"])
            self.assertEqual(group["empty_reason"], "NO_QUALIFIED_MATCHES_IN_LEAGUE")

    def test_reliability_bins_account_for_all_matches_and_confidence_one(self):
        result = metrics([
            (PROBABILITIES, "1"),
            ({"1": 0.7, "X": 0.2, "2": 0.1}, "2"),
            ({"1": 1.0, "X": 0.0, "2": 0.0}, "2"),
        ])
        bins = result["top1_reliability_bins"]

        self.assertEqual(len(bins), 10)
        self.assertEqual(sum(bucket["count"] for bucket in bins), 3)
        self.assertIsNone(bins[0]["mean_confidence"])
        self.assertEqual(bins[6]["observed_top1_accuracy"], 1)
        self.assertEqual(bins[7]["observed_top1_accuracy"], 0)
        self.assertEqual(bins[9]["mean_confidence"], 1)
        self.assertAlmostEqual(result["top1_ece_10bins"], 0.7)
        self.assertAlmostEqual(result["brier_sum3"], (0.26 + 1.34 + 2) / 3)
        self.assertAlmostEqual(result["top1_accuracy"], 1 / 3)


def zulu(value):
    return value.isoformat().replace("+00:00", "Z")


def benchmark(weekly_matches):
    versions = {engine: f"{engine}_synthetic_version" if engine in FORWARD_TRIO else None
                for engine in ENGINES}
    base = datetime(2026, 9, 7, 19, tzinfo=timezone.utc)
    games = []
    for week, count in enumerate(weekly_matches):
        kickoff = base + timedelta(weeks=week)
        outcome = "1" if week % 2 else "2"
        for number in range(count):
            games.append({
                "fixture_id": f"synthetic-{week}-{number}", "league": "ESP",
                "kickoff_utc": zulu(kickoff), "outcome_1x2": outcome,
                "result_observed_utc": zulu(kickoff + timedelta(hours=3)),
                "predictions": {
                    engine: {"p_1x2": {"1": home, "X": 0.2, "2": 0.8 - home},
                             "model_version": versions[engine], "horizon": "EARLY_90MIN_OR_MORE",
                             "frozen_at_utc": zulu(kickoff - timedelta(hours=2)),
                             "github_server_artifact_verified": True, "forecast_hash_verified": True}
                    for engine, home in zip(FORWARD_TRIO, (0.2, 0.6, 0.4))
                },
            })
    return {"schema": "kb3-step17-paired-engine-input-v1",
            "evaluation_domain": "FORWARD_GITHUB_HOST_ATTESTED", "market": "1X2_90MIN",
            "horizon": "EARLY_90MIN_OR_MORE", "candidate_versions": versions, "games": games}


class Gate17AuditTests(unittest.TestCase):
    def test_cluster_ci_uses_exact_intersection_and_resamples_whole_uneven_weeks(self):
        weeks = [17, 10, 18, 12, 21, 15, 11, 19]
        payload = benchmark(weeks)
        excluded = payload["games"][0]
        del excluded["predictions"][FORWARD_TRIO[2]]
        weeks[0] -= 1
        summary = compare(payload, replicates=200)
        trio = summary["exact_three_engine_comparison"]

        self.assertTrue(valid_paired_ci_evidence(trio))
        self.assertEqual(trio["common_n"], sum(weeks))
        self.assertEqual([v["common_n"] for v in trio["per_iso_week"].values()], weeks)
        self.assertFalse(summary["winner_auto_selected"])
        self.assertFalse(summary["enough_for_formal_step17"])
        pair = trio["paired_deltas"][f"{FORWARD_TRIO[0]}__vs__{FORWARD_TRIO[1]}"]
        log_loss = pair["deltas"]["log_loss"]
        game_counts = Counter(iso_week(g["kickoff_utc"]) for g in payload["games"][1:])
        self.assertEqual(list(game_counts.values()), weeks)

        rng = random.Random(20261029)
        estimates = []
        log_ratio = math.log(3)
        for _ in range(200):
            draw = [rng.randrange(8) for _ in range(8)]
            signed_count = sum(weeks[i] if i % 2 else -weeks[i] for i in draw)
            estimates.append(log_ratio * signed_count / sum(weeks[i] for i in draw))
        estimates.sort()
        self.assertAlmostEqual(log_loss["ci95"][0], estimates[4])
        self.assertAlmostEqual(log_loss["ci95"][1], estimates[194])

    def test_six_weeks_leave_ci_unavailable_even_with_more_than_100_pairs(self):
        self.assertEqual(MIN_BLOCKS, 7)
        trio = compare(benchmark([20] * 6), replicates=200)["exact_three_engine_comparison"]

        self.assertEqual(trio["common_n"], 120)
        self.assertFalse(valid_paired_ci_evidence(trio))
        for pair in trio["paired_deltas"].values():
            for result in pair["deltas"].values():
                self.assertIsNone(result["ci95"])
                self.assertEqual(result["status"], "INSUFFICIENT_INDEPENDENT_WEEKS")

    def test_seven_weeks_accept_real_ci_with_more_than_100_pairs(self):
        summary = compare(benchmark([20] * 7), replicates=200)
        trio = summary["exact_three_engine_comparison"]

        self.assertEqual(summary["minimum_independent_week_blocks_for_ci"], 7)
        self.assertEqual(trio["common_n"], 140)
        self.assertEqual(len(trio["per_iso_week"]), 7)
        self.assertEqual(len(trio["paired_deltas"]), 3)
        self.assertTrue(valid_paired_ci_evidence(trio))
        for pair in trio["paired_deltas"].values():
            self.assertEqual(len(pair["deltas"]), 3)
            for result in pair["deltas"].values():
                self.assertEqual(result["n"], 140)
                self.assertEqual(result["week_blocks"], 7)
                self.assertEqual(result["status"], "PAIRED_ISO_WEEK_BOOTSTRAP")
                self.assertEqual(len(result["ci95"]), 2)
                self.assertTrue(all(math.isfinite(x) for x in result["ci95"]))
                self.assertLessEqual(*result["ci95"])
        self.assertFalse(summary["winner_auto_selected"])
        self.assertFalse(summary["enough_for_formal_step17"])
        self.assertFalse(summary["production_model_changed"])

    def test_legacy_eight_week_replay_does_not_invent_ci_at_seven(self):
        self.assertEqual(LEGACY_MIN_BLOCKS, 8)
        payload = benchmark([20] * 7)
        current = compare(payload, replicates=200)
        legacy = compare(payload, replicates=200, min_blocks=LEGACY_MIN_BLOCKS)
        trio = current["exact_three_engine_comparison"]
        old = legacy["exact_three_engine_comparison"]

        self.assertEqual(current["input_sha256"], legacy["input_sha256"])
        self.assertEqual(legacy["minimum_independent_week_blocks_for_ci"], 8)
        for key in ("common_n", "scores", "per_league", "per_iso_week"):
            self.assertEqual(trio[key], old[key])
        self.assertFalse(valid_paired_ci_evidence(old))
        for pair in old["paired_deltas"].values():
            for result in pair["deltas"].values():
                self.assertIsNone(result["ci95"])
                self.assertEqual(result["status"], "INSUFFICIENT_INDEPENDENT_WEEKS")

    def test_seven_weeks_still_require_100_exact_paired_matches(self):
        self.assertEqual(MIN_FUTURE_PAIRED, 100)
        for n, last_week, ready in ((99, 15, False), (100, 16, True)):
            with self.subTest(n=n):
                trio = compare(benchmark([14] * 6 + [last_week]),
                               replicates=200)["exact_three_engine_comparison"]
                self.assertEqual(trio["common_n"], n)
                self.assertEqual(len(trio["per_iso_week"]), 7)
                self.assertEqual(valid_paired_ci_evidence(trio), ready)


if __name__ == "__main__":
    unittest.main()
