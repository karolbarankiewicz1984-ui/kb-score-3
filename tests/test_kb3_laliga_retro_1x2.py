"""Offline regression tests. All fixtures and statistics are synthetic."""
from collections import Counter
from datetime import timedelta
import gzip
import importlib.util
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from scripts import kb3_laliga_retro_1x2 as retro
from src.kb3_historical_feature_quality import FIXTURE_SQL
from src.kb3_step13_baseline import BaselineParameters


def fixture(mid, kickoff, season, teams=("A", "B"), score=(2, 0)):
    return dict(scope="ESP", season=season, match_id=str(mid), kickoff_utc=retro.stamp(kickoff),
                home_team_id=teams[0], away_team_id=teams[1],
                goals_home_90=score[0], goals_away_90=score[1])


def stats(number=1):
    return {"items": [{"key": key, "home": number, "away": number} for key in retro.CORE],
            "xg_status": "EXCLUDED"}


def synthetic_source():
    fixtures = []
    observed = {}
    phase_rounds = (17, 44, 15, 15)
    for (season, start, _), rounds in zip(retro.PHASES.values(), phase_rounds):
        for i in range(rounds):
            kickoff = retro.utc(start) + timedelta(days=3 * i)
            for teams in (("A", "B"), ("C", "D")):
                score = ((2, 1), (0, 0), (1, 2))[i % 3]
                row = fixture(len(fixtures), kickoff, season, teams, score)
                fixtures.append(row)
                observed[("ESP", row["match_id"])] = stats(i % 7)
    return fixtures, observed


class RecordingCatBoost:
    fits = []

    def __init__(self, **params):
        self.params = params
        self.classes_ = ["X", "2", "1"]

    def fit(self, matrix, labels):
        self.fits.append((self.params, matrix, labels))

    def predict_proba(self, matrix):
        return [(0.2, 0.3, 0.5) for _ in matrix]


class LaLigaRetroTest(unittest.TestCase):
    def setUp(self):
        network = patch("socket.socket.connect", side_effect=AssertionError("TEST_MUST_BE_OFFLINE"))
        network.start()
        self.addCleanup(network.stop)

    def test_strict_cutoff_and_no_older_fixture_substitution(self):
        target_time = retro.utc("2025-01-03T20:00:00Z")
        season = "2024/2025"
        games = [fixture(i, target_time - timedelta(days=17 - i), season) for i in range(16)]
        games += [fixture("at_cutoff", target_time - timedelta(hours=5), season),
                  fixture("immature", target_time - timedelta(hours=4), season, score=(45, 0)),
                  fixture("target", target_time, season, score=(49, 0))]
        observed = {("ESP", game["match_id"]): stats(1) for game in games}
        observed[("ESP", "at_cutoff")] = stats(0)  # real zero is valid
        observed[("ESP", "immature")] = stats(500)

        row = retro.prepare(games, observed)["TRAIN"][-1]
        self.assertEqual(row["features"]["last5_home_total_shots"], 0.8)
        self.assertEqual(row["features"]["last5_home_goals_for"], 2)
        self.assertTrue(retro.eligible(row, retro.WINDOWS))
        del observed[("ESP", "at_cutoff")]
        row = retro.prepare(games, observed)["TRAIN"][-1]
        self.assertIsNone(row["features"]["last5_home_total_shots"])
        self.assertEqual(row["features"]["last5_home_goals_for"], 2)
        self.assertTrue(row["history_complete"][15])
        self.assertFalse(retro.eligible(row, retro.WINDOWS))

    def test_boundaries_and_warmup(self):
        fixtures, observed = synthetic_source()
        rows = retro.prepare(fixtures, observed)
        shared, report = retro.inventory(rows)
        self.assertEqual(report["status"], "READY_FOR_REVIEW")
        self.assertEqual([len(shared[p]) for p in retro.MIN_ROWS], [88, 30, 30])
        self.assertEqual(rows["VALIDATION"][0]["kickoff"], "2025-08-01T00:00:00Z")
        self.assertEqual(rows["HOLDOUT"][0]["kickoff"], "2026-01-01T00:00:00Z")
        self.assertTrue(all(not r["features"] for r in rows["WARMUP"]))
        self.assertTrue(rows["TRAIN"][0]["history_complete"][15])
        self.assertEqual(len({r["id"] for part in shared.values() for r in part}), 148)
        self.assertTrue(all(not any("xg" in k for k in r["features"])
                            for part in shared.values() for r in part))
        rows["HOLDOUT"].pop()
        _, shorter = retro.inventory(rows)
        self.assertNotEqual(report["common_split_sha256"], shorter["common_split_sha256"])

    def test_invalid_league_and_kickoff_collision(self):
        fixtures, observed = synthetic_source()
        fixtures[0]["scope"] = "ENG"
        with self.assertRaisesRegex(retro.BenchmarkError, "INVALID_SCOPE"):
            retro.prepare(fixtures, observed)
        fixtures[0]["scope"] = "ESP"
        fixtures[1]["home_team_id"] = fixtures[0]["home_team_id"]
        with self.assertRaisesRegex(retro.BenchmarkError, "KICKOFF_COLLISION"):
            retro.prepare(fixtures, observed)

    def test_elo_only_learns_from_mature_prior_matches(self):
        start = retro.utc("2025-12-30T12:00:00Z")
        season = "2025/2026"
        fixtures = [fixture("prior", start, season),
                    fixture("first", start + timedelta(hours=4), season, score=(0, 5)),
                    fixture("second", start + timedelta(hours=8), season)]
        targets = retro.prepare(fixtures, {})["VALIDATION"][1:]
        actual = retro.replay_elo(fixtures, list(zip(fixtures[1:], targets)), BaselineParameters())
        initial = retro.elo_only_probabilities(1500, 1500, BaselineParameters())
        self.assertEqual(actual["first"], initial)
        self.assertGreater(actual["second"]["1"], initial["1"])
        fixtures[1]["goals_away_90"] = 0
        self.assertEqual(retro.replay_elo(fixtures, list(zip(fixtures[1:], targets)),
                                        BaselineParameters()), actual)

    def test_score_conventions_and_paired_week_intervals(self):
        rows = [{"id": "1", "kickoff": "2025-08-01T20:00:00Z"},
                {"id": "2", "kickoff": "2025-08-08T20:00:00Z"}]
        correct = {"1": 0.5, "X": 0.3, "2": 0.2}
        wrong = {"1": 0.2, "X": 0.3, "2": 0.5}
        prediction = {n: [correct, correct] for n in retro.REFERENCES + tuple(retro.VARIANTS)}
        prediction["last5+last10"] = [wrong, wrong]
        score = retro.score_partition(rows, prediction, {"1": "1", "2": "1"})
        sample = score["metrics"]["last5"]
        self.assertAlmostEqual(sample["log_loss"], 0.6931471805599453)
        self.assertAlmostEqual(sample["brier_sum3"], 0.38)
        self.assertAlmostEqual(sample["top1_ece_10bins"], 0.5)
        self.assertEqual(sample["top1_accuracy"], 1)
        self.assertEqual(len(sample["reliability_top1"]), 1)
        self.assertEqual(len(score["comparisons"]), 9)
        self.assertEqual(score["paired_iso_week_blocks"], 2)
        paired = score["comparisons"]["last5+last10_vs_last5"]
        self.assertEqual(paired["top1_accuracy"]["ci95"], [-1, -1])
        self.assertAlmostEqual(paired["brier_sum3"]["ci95"][0], 0.6)

    def test_manifest_fit_and_one_shot(self):
        fixtures, observed = synthetic_source()
        with tempfile.TemporaryDirectory() as tmp, patch.object(
            retro, "frozen_source", return_value=(fixtures, observed, "synthetic-archive")
        ), patch.dict(sys.modules, {"catboost": SimpleNamespace(
            CatBoostClassifier=RecordingCatBoost, __version__=retro.CATBOOST_VERSION
        )}):
            output = Path(tmp) / "run"
            RecordingCatBoost.fits.clear()
            with self.assertRaisesRegex(retro.BenchmarkError, "PREFLIGHT_REQUIRED"):
                retro.run("benchmark", output)
            self.assertEqual(retro.run("preflight", output), "READY_FOR_REVIEW")
            self.assertFalse((output / "benchmark.started").exists())
            self.assertEqual(RecordingCatBoost.fits, [])
            with patch.object(retro, "BOOTSTRAP_SEED", 42):
                with self.assertRaisesRegex(retro.BenchmarkError, "PREFLIGHT_OR_IMPLEMENTATION_CHANGED"):
                    retro.run("benchmark", output)
            self.assertEqual(retro.run("benchmark", output), "COMPLETE_RESEARCH_ONLY")
            report = json.loads((output / "benchmark.json").read_text())
            self.assertEqual([len(x[1][0]) for x in RecordingCatBoost.fits], [14, 28, 42])
            self.assertEqual([len(x[1]) for x in RecordingCatBoost.fits], [88, 88, 88])
            self.assertTrue(all(p == retro.PARAMS for p, _, _ in RecordingCatBoost.fits))
            np = Counter(RecordingCatBoost.fits[0][2])
            self.assertTrue(all(Counter(labels) == np for _, _, labels in RecordingCatBoost.fits))
            for phase in ("VALIDATION", "HOLDOUT"):
                self.assertEqual({m["n"] for m in report["results"][phase]["metrics"].values()}, {30})
            with self.assertRaisesRegex(retro.BenchmarkError, "BENCHMARK_ALREADY_STARTED"):
                retro.run("benchmark", output)

    def test_failed_fit_and_small_sample_cannot_open_holdout(self):
        fixtures, observed = synthetic_source()
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "run"
            with patch.object(retro, "frozen_source", return_value=(fixtures, observed, "archive")):
                retro.run("preflight", output)
                with patch.object(retro, "load_classifier", return_value=RecordingCatBoost), \
                        patch.object(retro, "benchmark", side_effect=ValueError("test model failure")):
                    with self.assertRaisesRegex(ValueError, "test model failure"):
                        retro.run("benchmark", output)
                self.assertFalse((output / "benchmark.json").exists())
                with self.assertRaisesRegex(retro.BenchmarkError, "BENCHMARK_ALREADY_STARTED"):
                    retro.run("benchmark", output)

            small = Path(tmp) / "small"
            with patch.object(retro, "frozen_source", return_value=(fixtures[:-29], observed, "archive")):
                self.assertEqual(retro.run("preflight", small), "NO_GO")
                with self.assertRaisesRegex(retro.BenchmarkError, "NO_GO"):
                    retro.run("benchmark", small)
                self.assertFalse((small / "benchmark.started").exists())

    def test_readonly_archive_and_scope_with_card_recheck(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db_path, recheck, archive = (root / n for n in ("source.sqlite", "recheck.sqlite", "source.gz"))
            timestamp = "2024-08-15T20:00:00Z"
            with sqlite3.connect(db_path) as db:
                db.executescript(FIXTURE_SQL)
                fixture_row = ("2024/2025", "played", timestamp, "A", "B", 2, 0, timestamp, "sha")
                for league in ("ESP", "ENG"):
                    db.execute("INSERT INTO finished_fixture_index VALUES (?,?,?,?,?,?,?,?,?,?,NULL)",
                               (league,) + fixture_row)
                db.execute("""CREATE TABLE observations (scope,season,match_id,kickoff_utc,
                           home_team_id,away_team_id,stat_items_json,provider_first_published_at_utc,
                           research_only)""")
                items = [{"key": "yellow_cards", "home": "-", "away": 2}]
                db.execute("INSERT INTO observations VALUES (?,?,?,?,?,?,?,NULL,1)",
                           ("ESP",) + fixture_row[:5] + (json.dumps(items),))
            with sqlite3.connect(recheck) as db:
                db.execute("""CREATE TABLE issue_rechecks (scope,match_id,issue_type,status,
                           native_home_team_id,native_away_team_id,yellow_events_home,yellow_events_away)""")
                db.execute("INSERT INTO issue_rechecks VALUES (?,?,?,?,?,?,?,?)",
                           ("ESP", "played", "YELLOW_CARDS", "EVENT_YELLOW_CONFIRMED", "A", "B", 0, 7))
            archive.write_bytes(gzip.compress(db_path.read_bytes()))
            source_sha, recheck_sha = map(retro.sha_file, (db_path, recheck))
            manifest = archive.with_name(archive.name + ".manifest.json")
            manifest.write_text(json.dumps({
                "raw_sha256": source_sha, "raw_bytes": db_path.stat().st_size,
                "compressed_sha256": retro.sha_file(archive), "schema": "kb3-history-compressed-sqlite-v1",
            }))
            with patch.object(retro, "SOURCE_SHA", source_sha), patch.object(retro, "RECHECK_SHA", recheck_sha):
                fixtures, observed, _ = retro.frozen_source(archive, recheck, root)
                self.assertEqual([f["scope"] for f in fixtures], ["ESP"])
                recovered = observed[("ESP", "played")]["research_overrides"]
                self.assertEqual(recovered, {"yellow_cards": {"home": 0.0}})
                self.assertEqual(retro.sha_file(recheck), recheck_sha)
                archive.write_bytes(b"tampered")
                with self.assertRaisesRegex(retro.BenchmarkError, "SOURCE_SNAPSHOT_CHANGED"):
                    retro.frozen_source(archive, recheck, root)

    @unittest.skipUnless(importlib.util.find_spec("catboost"), "optional local CatBoost smoke test")
    def test_real_catboost_on_synthetic_records(self):
        fixtures, observed = synthetic_source()
        shared, _ = retro.inventory(retro.prepare(fixtures, observed))
        reports = retro.benchmark(shared, fixtures, BaselineParameters(), retro.load_classifier())
        for part in reports.values():
            self.assertEqual({m["n"] for m in part["metrics"].values()}, {30})
            self.assertEqual(len(part["comparisons"]), 9)


if __name__ == "__main__":
    unittest.main()
