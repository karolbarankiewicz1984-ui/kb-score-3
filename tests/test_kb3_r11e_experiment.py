"""Offline R11e tests using a synthetic archive written by the R11d collector."""
from contextlib import redirect_stdout
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import io
import json
from pathlib import Path
import random
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from scripts import kb3_r11e_experiment as experiment
from scripts import kb3_r11e_soccer_data as source
from scripts import kb3_soccer_data_collector as collector
from scripts import kb3_soccer_data_schema as schema
from test_kb3_soccer_data_collector import NOW, coverage, fixture, listing, stats


def record(db, request, body, *, live=False):
    attempt = None
    if live:
        with db:
            attempt = db.execute(
                "INSERT INTO attempts(endpoint,started,approval_sha) VALUES(?,?,?)",
                (request.endpoint, NOW - 1, "synthetic")).lastrowid
    assert collector.record(db, request, json.dumps(body).encode(), NOW, 200,
                            attempt=attempt, file_mtime=None if live else NOW) == "ACCEPTED"


def make_archive(store, *, full=False):
    rng = random.Random(20261217)
    with collector.archive(store, write=True) as db:
        record(db, collector.Request("coverage"), coverage(306 if full else 1))
        for season in schema.BASE_SEASONS:
            year = int(season[:4])
            season_id = f"season_{year}"
            n_games = 306 if full else 1
            matches = []
            for n in range(n_games):
                game = fixture(year, n)
                round_number, slot = divmod(n, 9)
                kickoff = datetime(year, 8, 1, 13, tzinfo=timezone.utc) + timedelta(
                    days=7 * round_number + slot // 3, hours=2 * (slot % 3))
                game["utc_date"] = kickoff.isoformat()
                home, away = 2 * slot, (2 * slot + 1 + 2 * round_number) % 18
                if round_number % 2:
                    home, away = away, home
                game["home_team"]["id"], game["away_team"]["id"] = f"team_{home}", f"team_{away}"
                game["score"]["regulation"] = {"home": rng.randrange(5), "away": rng.randrange(5)}
                matches.append(game)
            pages = (n_games + 99) // 100
            for page in range(1, pages + 1):
                record(db, collector.Request("list", season, season_id, page=page),
                       listing(matches[(page - 1) * 100:page * 100], page=page, total=pages), live=True)
            for n, game in enumerate(matches):
                if full and year == 2023 and n == 43:
                    continue
                body = stats(game["id"])
                if full:
                    home, away = (int(game[f"{side}_team"]["id"][5:]) for side in schema.SIDES)
                    for field, counts in {
                        "fouls": (8 + home % 6 + rng.randrange(8), 7 + away % 5 + rng.randrange(9)),
                        "corner_kicks": (rng.randrange(2, 10), rng.randrange(2, 10)),
                        "yellow_cards": (rng.randrange(0, 6), rng.randrange(0, 5)),
                        "red_cards": (0, 0), "total_shots": (rng.randrange(8, 24), rng.randrange(7, 22)),
                        "shots_on_target": (rng.randrange(2, 8), rng.randrange(1, 7)),
                    }.items():
                        body["data"]["overview"][field] = {"all": dict(zip(schema.SIDES, counts))}
                else:
                    # The historic pilot can lack an identity echo; its saved detail binds it.
                    body.pop("match_id")
                    record(db, collector.Request("details", season, season_id, game["id"]), {"data": game})
                record(db, collector.Request("stats", season, season_id, game["id"]), body,
                       live=full)


class ExperimentTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Path(tmp.name) / "private"
        network = patch("socket.socket", side_effect=AssertionError("network not allowed"))
        network.start()
        self.addCleanup(network.stop)

    def test_adapter_checks_raw_receipts_and_preserves_null_and_zero(self):
        make_archive(self.store)
        with patch.object(source, "EXPECTED_FIXTURES", 1), collector.archive(self.store) as db:
            catalog = source.load_catalog(db)
            first, = source.load_season(db, catalog, schema.BASE_SEASONS[0])
            self.assertEqual(first.count_pair("fouls"), (0, None))
            self.assertEqual(first.count_pair("corner_kicks"), (None, None))
            self.assertEqual(first.goals[0], collector.known_fixture(db, first.id)["regulation"]["home"])
        with sqlite3.connect(self.store / "history.sqlite") as db:
            db.execute("DROP TRIGGER raw_no_update")
            db.execute("UPDATE raw SET body=? WHERE sha=(SELECT sha FROM receipts WHERE endpoint LIKE '%/stats' LIMIT 1)",
                       (b"{}",))
        with patch.object(source, "EXPECTED_FIXTURES", 1), collector.archive(self.store) as db:
            with self.assertRaisesRegex(schema.Stop, "RECEIPT_INTEGRITY"):
                source.load_season(db, source.load_catalog(db), schema.BASE_SEASONS[0])

    def test_chronological_windows_keep_missing_fixture_and_exclude_boundary(self):
        start = datetime(2023, 8, 1, tzinfo=timezone.utc)
        counts = {side: {field: 2 for field in schema.FIELDS} for side in schema.SIDES}
        matches = [source.Match(f"m{i}", schema.BASE_SEASONS[0], start + timedelta(days=i),
                                ("h", "a"), (1, 0), None if i == 2 else counts)
                   for i in range(7)]
        # Fixture 6 matures exactly at the next target's cutoff and must be excluded.
        boundary = replace(matches[-1], id="m7", kickoff=matches[-1].kickoff +
                           experiment.MATURITY + experiment.MIN_LEAD)
        row = list(experiment.features(matches + [boundary]))[-1]
        window = row.windows[0]["all"][5]
        self.assertEqual(window["actual_predecessors"], 5)
        self.assertEqual(window["metrics"]["fouls"]["valid_n"], 4)
        self.assertIsNone(window["metrics"]["fouls"]["mean"])
        self.assertEqual(row.windows[0]["home"][5], window)
        self.assertEqual(row.windows[0]["away"][5]["actual_predecessors"], 0)
        self.assertEqual(row.windows[0]["all"][10]["actual_predecessors"], 6)
        self.assertEqual(row.windows[0]["all"][15]["actual_predecessors"], 6)

    def test_target_and_future_results_cannot_change_prematch_features(self):
        start = datetime(2024, 8, 1, tzinfo=timezone.utc)
        zero = {side: {field: 0 for field in schema.FIELDS} for side in schema.SIDES}
        matches = [source.Match(f"m{i}", schema.BASE_SEASONS[1], start + timedelta(days=i),
                                ("h", "a"), (1, 0), zero) for i in range(8)]
        original = list(experiment.features(matches))
        changed = matches[:5] + [replace(match, goals=(0, 9), stats=None) for match in matches[5:]]
        mutated = list(experiment.features(changed))
        self.assertEqual(original[5].windows, mutated[5].windows)
        self.assertEqual(original[5].elo, mutated[5].elo)
        self.assertNotEqual(original[6].elo, mutated[6].elo)
        self.assertEqual(original[5].windows[0]["all"][5]["metrics"]["fouls"]["mean"], 0)

    def test_shots_conflict_is_audit_only_in_raw_and_excluded_from_comparison(self):
        values = {side: {field: 4 for field in schema.FIELDS} for side in schema.SIDES}
        values["away"]["shots_on_target"] = 5
        match = source.Match("m0", schema.BASE_SEASONS[0], datetime(2023, 8, 1, tzinfo=timezone.utc),
                             ("h", "a"), (1, 1), values)
        row, = experiment.features([match])
        report = experiment.coverage([row])
        self.assertEqual(report["shots_on_target_above_total_shots"], 1)
        self.assertEqual(report["fields"]["shots_on_target"]["both_non_null"], 1)
        self.assertEqual(report["fields"]["shots_on_target"]["eligible_target_matches"], 0)
        self.assertEqual(match.stats["away"]["shots_on_target"], 5)
        self.assertEqual(match.count_pair("fouls"), (4, 4))

    def test_full_offline_run_uses_season_split_and_never_reopens_completed_holdout(self):
        make_archive(self.store, full=True)
        database = self.store / "history.sqlite"
        before = sha256(database.read_bytes()).digest()
        actual_load = source.load_season
        actual_develop = experiment.develop
        sequence = []

        def load(db, catalog, season):
            sequence.append(season)
            return actual_load(db, catalog, season)

        def develop(rows):
            sequence.append("freeze")
            return actual_develop(rows)

        with patch.object(source, "load_season", side_effect=load),              patch.object(experiment, "develop", side_effect=develop),              redirect_stdout(io.StringIO()):
            self.assertEqual(experiment.main(["--store", str(self.store)]), 0)
            self.assertEqual(experiment.main(["--store", str(self.store)]), 2)
        self.assertEqual(sequence, [schema.BASE_SEASONS[0], "freeze", schema.BASE_SEASONS[1]])
        path = self.store / experiment.REPORT_NAME
        report = json.loads(path.read_text())
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(before, sha256(database.read_bytes()).digest())
        self.assertEqual(report["coverage"][schema.BASE_SEASONS[0]]["stats_checkpoints"], 305)
        self.assertEqual(report["coverage"][schema.BASE_SEASONS[1]]["stats_checkpoints"], 306)
        self.assertEqual(report["provider_api_calls"], 0)
        self.assertFalse(report["formal_pit"])
        self.assertNotIn("team_0", path.read_text())
        self.assertNotIn("match_2024m0", path.read_text())
        for field in experiment.LINES:
            dev = report["development"][field]
            self.assertEqual(dev["adjusted_status"], "FITTED")
            self.assertGreaterEqual(dev["calibration_matches"], 100)
            self.assertGreaterEqual(dev["validation_matches"], 50)
            holdout = report["holdout"][field]
            self.assertEqual(holdout["scored_matches"], 306)
            self.assertEqual(set(holdout["models"]), set(experiment.VARIANTS))
            for variant in holdout["models"].values():
                self.assertGreaterEqual(variant["brier"], 0)
                self.assertGreaterEqual(variant["log_loss"], 0)
                self.assertGreaterEqual(variant["count_nll"], 0)
                self.assertIn("temperature_candidate", variant)

    def test_temperature_preserves_structural_zero(self):
        scaled, = experiment.apply_temperature([{"1": 0.9, "X": 0, "2": 0.1}], 1.4)
        self.assertEqual(scaled["X"], 0)
        self.assertAlmostEqual(sum(scaled.values()), 1)
        self.assertLess(scaled["1"], 0.9)


if __name__ == "__main__":
    unittest.main()
