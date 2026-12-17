"""Synthetic-only tests for the frozen Soccer Data R11f benchmark."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import kb3_r11e_experiment as prior
from scripts import kb3_r11e_soccer_data as source
from scripts import kb3_r11f_experiment as experiment
from scripts import kb3_r11f_soccer_data as acquisition
from scripts import kb3_soccer_data_collector as collector
from scripts import kb3_soccer_data_schema as schema
from test_kb3_r11e_experiment import make_archive, record
from test_kb3_soccer_data_collector import NOW, coverage, fixture, listing, stats


def evaluation_games():
    games = []
    for n in range(306):
        game = fixture(2025, n)
        round_number, slot = divmod(n, 9)
        kickoff = datetime(2025, 8, 1, 13, tzinfo=timezone.utc) + timedelta(
            days=7 * round_number + slot // 3, hours=2 * (slot % 3),
        )
        game["utc_date"] = kickoff.isoformat()
        game["home_team"]["id"] = f"team_{2 * slot}"
        game["away_team"]["id"] = f"team_{(2 * slot + 1 + 2 * round_number) % 18}"
        games.append(game)
    return games


def import_reviewed_pilot(db, game):
    request = collector.Request("list", schema.SHARED_SEASON, "season_2025", per_page=1)
    raw = json.dumps(listing([game], total=306)).encode()
    assert collector.record(db, request, raw, NOW, 200, file_mtime=NOW,
                            source_endpoint=request.pilot_endpoint) == "ACCEPTED"


def fill_evaluation(db, games):
    for page in range(1, 5):
        record(db, collector.Request("list", schema.SHARED_SEASON, "season_2025", page=page),
               listing(games[(page - 1) * 100:page * 100], page=page, total=4), live=True)
    for n, game in enumerate(games):
        body = stats(game["id"])
        for field, counts in {
            "fouls": (8 + n % 15, 8), "corner_kicks": (2 + n % 8, 4),
            "yellow_cards": (n % 6, 2), "total_shots": (10 + n % 15, 10),
            "shots_on_target": (1 + n % 7, 4),
        }.items():
            body["data"]["overview"][field] = {"all": dict(zip(schema.SIDES, counts))}
        if n == 4:
            body["data"]["overview"]["shots_on_target"]["all"]["home"] = 99
        if n == 5:
            body["data"]["overview"]["fouls"]["all"]["home"] = None
        record(db, collector.Request("stats", schema.SHARED_SEASON, "season_2025", game["id"]),
               body, live=True)


class ExperimentTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.store = Path(temporary.name) / "private"
        for target in ("socket.socket", "scripts.kb3_soccer_data_collector.transport"):
            guard = patch(target, side_effect=AssertionError("network not allowed"))
            guard.start()
            self.addCleanup(guard.stop)

    def test_plan_reuses_pilot_via_its_legacy_endpoint_and_counts_reservations(self):
        game = evaluation_games()[-1]
        with collector.archive(self.store, write=True) as db:
            record(db, collector.Request("coverage"), coverage(306))
            import_reviewed_pilot(db, game)
            record(db, collector.Request("stats", schema.SHARED_SEASON, "season_2025", game["id"]),
                   stats(game["id"]), live=True)
            with db:
                db.execute("CREATE TABLE auto_probes (id INTEGER PRIMARY KEY, started REAL)")
                db.execute("INSERT INTO auto_probes(started) VALUES (?)", (NOW - 30,))
                db.execute("INSERT INTO auto_probes(started) VALUES (?)", (NOW - 70,))
        with patch.object(experiment.time, "time", return_value=NOW):
            plan = experiment.run(self.store, "plan")
        self.assertEqual(plan["status"], "LIST_PAGES_REQUIRED")
        self.assertEqual(plan["missing_full_size_pages"], 4)
        self.assertEqual(plan["remaining_stats_upper_bound"], 305)
        self.assertEqual(plan["planned_calls_before_retries_upper_bound"], 325)
        self.assertEqual(plan["r11f_authorized_attempts"], 0)
        self.assertEqual(plan["local_quota_snapshot"]["local_day_slots"], 797)
        self.assertEqual(plan["local_quota_snapshot"]["local_rolling_minute_slots"], 28)
        self.assertIsNone(plan["local_quota_snapshot"]["provider_remaining"])
        self.assertNotIn(game["id"], json.dumps(plan))

    def test_plan_requires_verified_pilot_and_benchmark_requires_freeze(self):
        with collector.archive(self.store, write=True) as db:
            record(db, collector.Request("coverage"), coverage(306))
        with self.assertRaisesRegex(schema.Stop, "R11F_REVIEWED_PILOT_REQUIRED"):
            experiment.run(self.store, "plan")
        with self.assertRaisesRegex(schema.Stop, "R11F_FREEZE_REQUIRED"):
            experiment.run(self.store, "benchmark")

    def test_freeze_and_holdout_run_on_verified_synthetic_archives(self):
        make_archive(self.store, full=True)
        games = evaluation_games()
        pilot = games[-1]
        with collector.archive(self.store, write=True) as db:
            import_reviewed_pilot(db, pilot)
        original = source.checkpoint

        def guarded_checkpoint(db, request, **kwargs):
            if request.season == schema.SHARED_SEASON:
                self.assertNotEqual(request.kind, "stats")
            return original(db, request, **kwargs)

        with patch.object(source, "checkpoint", side_effect=guarded_checkpoint):
            frozen = experiment.run(self.store, "freeze")
            with self.assertRaisesRegex(schema.Stop, "R11F_ACQUISITION_INCOMPLETE"):
                experiment.run(self.store, "benchmark")
        frozen_content = frozen.read_bytes()
        with self.assertRaisesRegex(schema.Stop, "R11F_FREEZE_ALREADY_EXISTS"):
            experiment.run(self.store, "freeze")

        with collector.archive(self.store, write=True) as db:
            fill_evaluation(db, games)
        db_path = self.store / "history.sqlite"
        fingerprint = sha256(db_path.read_bytes()).hexdigest()

        altered = json.loads(frozen_content)
        altered["fit_sha256"] = "0" * 64
        frozen.write_text(json.dumps(altered), encoding="utf-8")
        with patch.object(source, "checkpoint", side_effect=guarded_checkpoint):
            with self.assertRaisesRegex(schema.Stop, "R11F_FREEZE_MISMATCH"):
                experiment.run(self.store, "benchmark")
        frozen.write_bytes(frozen_content)

        def exclude_pilot_stats(db, request, **kwargs):
            self.assertFalse(request.kind == "stats" and request.match_id == pilot["id"])
            return original(db, request, **kwargs)

        with patch.object(source, "checkpoint", side_effect=exclude_pilot_stats):
            destination = experiment.run(self.store, "benchmark")
        saved = destination.read_text(encoding="utf-8")
        report = json.loads(saved)
        self.assertNotIn(pilot["id"], saved)
        self.assertNotIn("team_0", saved)
        self.assertEqual(report["fit_sha256"], json.loads(frozen_content)["fit_sha256"])
        self.assertEqual(report["development"]["fouls"]["fit_matches"], 305)
        self.assertEqual(report["development"]["fouls"]["calibration_matches"], 306)
        self.assertEqual(report["eligible_coverage"]["finished_fixtures"], 305)
        self.assertEqual(report["eligible_coverage"]["shots_on_target_above_total_shots"], 1)
        self.assertFalse(report["whole_kb3_independent_holdout"])
        self.assertFalse(report["formal_pit"])
        self.assertEqual(report["provider_api_calls"], 0)
        for field in ("fouls", "total_shots", "shots_on_target"):
            self.assertEqual(report["evaluation"][field]["scored_matches"], 304)
        self.assertEqual(report["evaluation"]["corner_kicks"]["scored_matches"], 305)
        shots = report["evaluation"]["total_shots"]
        metrics = shots["probability_metrics"]
        self.assertAlmostEqual(metrics["constant_50_50"]["brier_sum3"], 0.5)
        self.assertEqual(shots["primary_comparison"], "poisson_calibrated_minus_empirical_fit_frequency")
        self.assertEqual(sum(bucket["count"] for bucket in
                             metrics["poisson_calibrated"]["reliability"]["over"]["reliability"]), 304)
        delta = shots["paired_comparisons"]["poisson_calibrated_minus_poisson_raw"]
        self.assertAlmostEqual(delta["delta_candidate_minus_reference"]["log_loss"],
                               metrics["poisson_calibrated"]["log_loss"] - metrics["poisson_raw"]["log_loss"])
        self.assertEqual(len(delta["week_bootstrap"]["delta_new_minus_base_log_loss_ci95"]), 2)
        self.assertEqual(frozen.read_bytes(), frozen_content)
        self.assertEqual(sha256(db_path.read_bytes()).hexdigest(), fingerprint)
        with self.assertRaisesRegex(schema.Stop, "R11F_REPORT_ALREADY_EXISTS"):
            experiment.run(self.store, "benchmark")

    def test_frequency_uses_only_supplied_fit_rows_and_retains_structural_zero(self):
        fixture_match = source.Match("match_synthetic", schema.BASE_SEASONS[0],
                                    datetime(2023, 10, 1, tzinfo=timezone.utc),
                                    ("team_home", "team_away"), (1, 0),
                                    {"home": {"fouls": 15}, "away": {"fouls": 14}})
        low = replace(fixture_match, stats={"home": {"fouls": 11}, "away": {"fouls": 13}})
        rows = [prior.FeatureRow(game, game.kickoff - prior.MIN_LEAD, (1500, 1500), ({}, {}))
                for game in (fixture_match, fixture_match, low)]
        self.assertEqual(experiment.frequency(rows, "fouls"),
                         {"fit_matches": 3, "fit_over": 2, "p_over": 0.6})
        small = experiment.evaluate(rows, "fouls", (experiment.frequency(rows, "fouls"), None, None, {}))
        self.assertAlmostEqual(small["probability_metrics"]["empirical_fit_frequency"]
                               ["calibration_in_the_large_over"]["mean_predicted_minus_observed"],
                               0.6 - 2 / 3)
        self.assertIsNone(small["probability_metrics"]["empirical_fit_frequency"]
                          ["calibration_in_the_large_over"]["ci95"])
        self.assertEqual(small["paired_comparisons"]
                         ["empirical_fit_frequency_minus_constant_50_50"]["week_bootstrap"]["status"],
                         "TOO_FEW_WEEKS_FOR_CI")
        self.assertEqual(prior.apply_temperature([experiment.binary(0.6)], 2.2)[0]["X"], 0.0)

    def test_paired_calibration_gap_detects_signed_bias(self):
        weeks = [(2025, week) for week in range(1, 9)]
        result = experiment.calibration_gap([experiment.binary(0.75)] * len(weeks),
                                            ["2"] * len(weeks), weeks)
        self.assertEqual(result["ci95"], [0.75, 0.75])
        self.assertTrue(result["zero_outside_ci95"])


if __name__ == "__main__":
    unittest.main()
