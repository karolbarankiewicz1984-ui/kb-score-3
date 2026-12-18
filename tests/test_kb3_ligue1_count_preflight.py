import json
from argparse import Namespace
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from scripts import kb3_ligue1_count_preflight as preflight
from scripts.kb3_ligue1_count_preflight import LINES
from src.kb3_rolling_count_comparison import BASELINE, VARIANTS, compare, rolling_mean


UTC = timezone.utc
PAYLOAD = "a" * 64


def fixture(mid, day, home="H", away="A", season="2024/2025"):
    return preflight.Fixture(mid, season, datetime(2024, 9, 1, tzinfo=UTC) + timedelta(days=day),
                             home, away)


class LeakageTests(unittest.TestCase):
    def test_strict_cutoff_same_kickoff_and_future(self):
        target = fixture("target", 10)
        before = preflight.Fixture("before", target.season,
                                   target.kickoff - timedelta(hours=5, seconds=1), "H", "A")
        equal = preflight.Fixture("equal", target.season,
                                  target.kickoff - timedelta(hours=5), "H", "A")
        timeline = [before, equal, target, fixture("future", 11)]
        self.assertEqual(preflight.exact_predecessors(target, {"H": timeline, "A": timeline}),
                         [[before], [before]])

    def test_exact_windows_never_replace_missing_or_uncertain_predecessor(self):
        target = fixture("target", 25)
        home = [fixture(str(i), i, "P", "H") for i in range(16)]
        away = [fixture(f"a{i}", i, "A", "Q") for i in range(16)]
        counts = {row.mid: {"fouls": (2, 0)} for row in home + away}
        windows = preflight.feature_windows(target, [home, away], counts, "fouls")
        self.assertEqual(windows[15], (0, 2, 2, 0))
        del counts[home[-6].mid]
        self.assertEqual(set(preflight.feature_windows(target, [home, away], counts, "fouls")), {5})
        self.assertEqual(preflight.feature_windows(
            target, [home, away], counts, "fouls", {(target.season, "H")}
        ), {})
        counts[home[-6].mid] = {"fouls": (2, 0)}
        self.assertEqual(set(preflight.feature_windows(
            target, [home, away], counts, "fouls", excluded={home[-6].mid}
        )), {5})

    def test_utc_boundary_keeps_simultaneous_matches_together(self):
        time = preflight.as_utc("2026-01-01T01:00:00+01:00")
        a = preflight.Fixture("1", "2025/2026", time, "A", "B")
        b = preflight.Fixture("2", "2025/2026", time, "C", "D")
        c = preflight.Fixture("3", "2025/2026", time - timedelta(seconds=1), "E", "F")
        self.assertEqual([row.phase for row in (a, b, c)], ["HOLDOUT", "HOLDOUT", "VALIDATION"])

    def test_missing_directed_fixture_flags_only_its_two_teams(self):
        fixtures = {}
        teams = [str(i) for i in range(18)]
        for season in preflight.SEASONS:
            for a in teams:
                for b in teams:
                    if a == b or (season, a, b) == (preflight.SEASONS[0], "1", "2"):
                        continue
                    mid = f"{season}-{a}-{b}"
                    fixtures[mid] = fixture(mid, 0, a, b, season)
        affected, missing = preflight.uncertain_history(fixtures)
        self.assertEqual(affected, {(preflight.SEASONS[0], t) for t in ("1", "2")})
        self.assertEqual(list(missing.values()), [
            {"expected": 306, "teams": 18, "missing_directed_fixtures": n} for n in (1, 0, 0)
        ])


class SourceTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.execute("""CREATE TABLE observations (scope,match_id,season,kickoff_utc,
                         home_team_id,away_team_id,source_observed_at_utc,
                         stat_items_json,stats_payload_sha256,research_only)""")
        self.row = fixture("m1", 0)
        self.observed = (self.row.kickoff + timedelta(hours=3)).isoformat()
        fields = {"fouls": (0, 3), "corners": (2, 4), "yellow_cards": (1, 1),
                  "total_shots": (7, 9), "ShotsOnTarget": (5, 6), "red_cards": (0, 0)}
        self.items = [{"key": k, "home": h, "away": a} for k, (h, a) in fields.items()]
        self.proof = {"kickoff_utc": self.row.kickoff.isoformat(), "home_id": "H", "away_id": "A",
                      "observed_at_utc": self.observed, "payload_sha256": PAYLOAD,
                      "values": {k: {"home": h, "away": a} for k, (h, a) in fields.items()}}

    def write(self, *, home="H", observed=None):
        self.db.execute("INSERT INTO observations VALUES(?,?,?,?,?,?,?,?,?,?)",
                        ("FRA", self.row.mid, self.row.season, self.row.kickoff.isoformat(), home, "A",
                         observed or self.observed, json.dumps(self.items), PAYLOAD, 1))
        self.db.execute("INSERT INTO observations VALUES(?,?,?,?,?,?,?,?,?,?)",
                        ("ENG", "excluded", "2026/2027", None, None, None, None, None, None, None))

    def test_exact_a7_provenance_admits_zero_and_excludes_cards(self):
        self.write()
        raw, admitted, reasons = preflight.source_matches({self.row.mid: self.row}, self.db,
                                                          {self.row.mid: self.proof})
        self.assertEqual(raw[self.row.mid]["fouls"]["home"], 0)
        self.assertEqual(admitted[self.row.mid]["fouls"], (0, 3))
        self.assertNotIn("yellow_cards", admitted[self.row.mid])
        self.assertNotIn("red_cards", admitted[self.row.mid])
        self.assertTrue(raw[self.row.mid]["red_cards"]["both_sides_present"])
        self.assertEqual(reasons["TRAIN", "yellow_cards"]["YELLOW_DEFINITION_AND_PERIOD_PENDING"], 1)

    def test_period_missing_or_payload_changed_blocks_even_when_counts_present(self):
        self.write()
        for evidence in ({}, {self.row.mid: {**self.proof, "payload_sha256": "b" * 64}}):
            raw, admitted, _ = preflight.source_matches({self.row.mid: self.row}, self.db, evidence)
            self.assertTrue(raw[self.row.mid]["corners"]["both_sides_present"])
            self.assertFalse(admitted)

    def test_period_proof_requires_both_values_to_match(self):
        self.write()
        self.proof["values"]["fouls"]["away"] = 2
        _, admitted, reasons = preflight.source_matches({self.row.mid: self.row}, self.db,
                                                         {self.row.mid: self.proof})
        self.assertNotIn("fouls", admitted[self.row.mid])
        self.assertIn("corners", admitted[self.row.mid])
        self.assertEqual(reasons["TRAIN", "fouls"]["A7_VALUES_MISSING_OR_MISMATCH"], 1)

    def test_quarantined_target_keeps_raw_values_but_a7_cannot_admit_it(self):
        self.write()
        raw, admitted, reasons = preflight.source_matches(
            {self.row.mid: self.row}, self.db, {self.row.mid: self.proof},
            {self.row.mid: "AWARDED"},
        )
        self.assertTrue(raw[self.row.mid]["corners"]["both_sides_present"])
        self.assertFalse(admitted)
        self.assertEqual(reasons["TRAIN", "corners"], {"FIXTURE_EXCLUDED_NON_REGULATION": 1})

    def test_conflict_and_invalid_count_do_not_remove_unrelated_field(self):
        self.items.extend([{"key": "total_shots", "home": 7, "away": 10}])
        self.items[2]["home"] = None
        self.items[4]["home"] = 11
        self.write()
        raw, admitted, _ = preflight.source_matches({self.row.mid: self.row}, self.db,
                                                     {self.row.mid: self.proof})
        self.assertFalse(raw[self.row.mid]["yellow_cards"]["both_sides_present"])
        self.assertEqual(raw[self.row.mid]["total_shots"]["away_status"], "CONFLICTING_DUPLICATE")
        self.assertNotIn("ShotsOnTarget", admitted[self.row.mid])
        self.assertEqual(admitted[self.row.mid]["corners"], (2, 4))

    def test_prediction_target_rejects_reversed_teams_and_immature_source(self):
        self.write(home="P")
        with self.assertRaisesRegex(ValueError, "OBSERVATION_FIXTURE_IDENTITY"):
            preflight.source_matches({self.row.mid: self.row}, self.db, {})
        self.db.execute("DELETE FROM observations")
        self.write(observed=(self.row.kickoff + timedelta(hours=2)).isoformat())
        with self.assertRaisesRegex(ValueError, "OBSERVATION_CLOCK"):
            preflight.source_matches({self.row.mid: self.row}, self.db, {})


class ComparisonTests(unittest.TestCase):
    def test_rolling_home_away_orientation_and_longer_windows(self):
        values = {5: (4.0, 8.0, 10.0, 12.0),
                  10: (5.0, 5.0, 5.0, 5.0), 15: (9.0, 9.0, 9.0, 9.0)}
        self.assertAlmostEqual(rolling_mean(values, 5, (6.0, 4.0)), 13.4)
        self.assertAlmostEqual(rolling_mean(values, 10, (6.0, 4.0)), 11.7)

    def test_empirical_reference_and_common_rows_ignore_eval_labels_during_fit(self):
        features = {5: (11., 10., 14., 12.), 10: (11., 12., 11., 12.), 15: (12., 13., 14., 15.)}

        def rows(label, pairs):
            return [preflight.MatchRow(f"{label}{i}", (2025, i + 1), pair, features)
                    for i, pair in enumerate(pairs)]

        cohort = {"TRAIN": rows("train", [(8, 8), (9, 9), (20, 20)]),
                  "VALIDATION": rows("val", [(13, 14), (8, 12)]),
                  "HOLDOUT": rows("hold", [(20, 15), (10, 9)])}
        result = compare("fouls", LINES["fouls"], cohort)
        changed = compare("fouls", LINES["fouls"],
                          {**cohort, "HOLDOUT": rows("hold", [(1, 1), (2, 2)])})
        changed_validation = compare("fouls", LINES["fouls"],
                                     {**cohort, "VALIDATION": rows("val", [(1, 1), (2, 2)])})
        self.assertEqual(result["empirical_over"], 2 / 5)
        self.assertEqual(result["train_parameters"], changed["train_parameters"])
        self.assertEqual(result["train_parameters"], changed_validation["train_parameters"])
        self.assertEqual(result["phases"]["VALIDATION"], changed["phases"]["VALIDATION"])
        self.assertEqual(result["rolling_nomination_from_validation"],
                         changed["rolling_nomination_from_validation"])
        nomination = result["rolling_nomination_from_validation"]
        validation = result["phases"]["VALIDATION"]["variants"]
        self.assertEqual(validation[nomination]["log_loss"],
                         min(validation[name]["log_loss"] for name, _, window in VARIANTS if window))
        self.assertEqual(result["phases"]["HOLDOUT"], changed_validation["phases"]["HOLDOUT"])
        self.assertEqual(set(result["phases"]["HOLDOUT"]["variants"]), {n for n, _, _ in VARIANTS})
        self.assertIsNone(result["phases"]["HOLDOUT"]["variants"][BASELINE]["count_nll"])
        self.assertNotEqual(result["phases"]["HOLDOUT"], changed["phases"]["HOLDOUT"])

    def test_guard_requires_sha_ready_unchanged_manifest_and_one_start(self):
        with tempfile.TemporaryDirectory() as work:
            out = Path(work)
            args = Namespace(command="preflight", db=out / "fake", a7_cohort=None,
                             a7_receipt=None, outdir=out, approve_preflight_sha256=None)
            manifest = {"status": "BLOCKED_A7_PERIOD_EVIDENCE_MISSING", "candidate_fields": []}
            with patch.object(preflight, "prepare", return_value=(manifest, {})), \
                 patch.object(preflight, "compare") as benchmark:
                preflight.run(args)
                benchmark.assert_not_called()
                args.command = "benchmark"
                with self.assertRaisesRegex(ValueError, "PREFLIGHT_APPROVAL_SHA_MISMATCH"):
                    preflight.run(args)
                path = out / "preflight.json"
                args.approve_preflight_sha256 = preflight.sha256_file(path)
                with self.assertRaisesRegex(ValueError, "PREFLIGHT_BLOCKED"):
                    preflight.run(args)
                benchmark.assert_not_called()
                self.assertFalse((out / "benchmark.started").exists())
            ready = {"status": "READY_FOR_REVIEW", "candidate_fields": ["fouls"]}
            path.write_text(json.dumps(ready))
            args.approve_preflight_sha256 = preflight.sha256_file(path)
            cohorts = {"fouls": {}}
            with patch.object(preflight, "prepare", return_value=({**ready, "changed": True}, cohorts)):
                with self.assertRaisesRegex(ValueError, "PREFLIGHT_MANIFEST_CHANGED"):
                    preflight.run(args)
            with patch.object(preflight, "prepare", return_value=(ready, cohorts)), \
                 patch.object(preflight, "compare", return_value={}) as benchmark:
                preflight.run(args)
                benchmark.assert_called_once_with("fouls", LINES["fouls"], {})
                with self.assertRaisesRegex(ValueError, "BENCHMARK_ALREADY_STARTED"):
                    preflight.run(args)


class PreflightIntegrationTests(unittest.TestCase):
    def test_xg_audit_keeps_disagreement_and_clock_separate_from_verified_pairs(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("""CREATE TABLE observations (scope,season,match_id,xg_status,
                   xg_home,xg_away,provider_first_published_at_utc)""")
        db.executemany("INSERT INTO observations VALUES(?,?,?,?,?,?,?)", [
            ("FRA", "2024/2025", "valid", "VERIFIED", 0, 1.5, None),
            ("FRA", "2024/2025", "invalid", "VERIFIED", -1, 1.5, None),
            ("FRA", "2024/2025", "conflict", "XG_SHOTS_STATS_DISAGREE", None, None, None),
            ("FRA", "2026/2027", "outside", "VERIFIED", 1, 1, "2026-09-01T10:00:00Z"),
        ])
        fixtures = {mid: fixture(mid, i) for i, mid in enumerate(("valid", "invalid", "conflict"))}
        report = preflight.xg_diagnostics(db, fixtures)["TRAIN"]
        self.assertEqual(report, {"VERIFIED": 2, "XG_SHOTS_STATS_DISAGREE": 1,
                                  "valid_verified_pair": 1, "first_publication_clock_present": 0})

    def test_readonly_cohort_pipeline_admits_four_fields_with_complete_evidence(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("""CREATE TABLE finished_fixture_index (scope,match_id,season,kickoff_utc,
                   home_team_id,away_team_id)""")
        db.execute("""CREATE TABLE observations (scope,match_id,season,kickoff_utc,
                   home_team_id,away_team_id,source_observed_at_utc,
                   stat_items_json,stats_payload_sha256,research_only)""")
        evidence = {}
        values = {field: {"home": 4, "away": 3} for field in LINES}
        items = json.dumps([{"key": field, **pair} for field, pair in values.items()])
        for season in preflight.SEASONS:
            teams = [str(i) for i in range(18)]
            start = datetime(int(season[:4]), 8, 8, tzinfo=UTC)
            for week in range(17):
                for home, away in zip(teams[:9], reversed(teams[9:]), strict=True):
                    for leg, pair in enumerate(((home, away), (away, home))):
                        kickoff = start + timedelta(weeks=week + 17 * leg)
                        mid = f"{season}-{pair[0]}-{pair[1]}"
                        base = ("FRA", mid, season, kickoff.isoformat(), *pair)
                        observed = (kickoff + timedelta(hours=5)).isoformat()
                        db.execute("INSERT INTO finished_fixture_index VALUES(?,?,?,?,?,?)", base)
                        db.execute("INSERT INTO observations VALUES(?,?,?,?,?,?,?,?,?,1)",
                                   (*base, observed, items, PAYLOAD))
                        evidence[mid] = {"kickoff_utc": kickoff.isoformat(), "home_id": pair[0],
                                         "away_id": pair[1], "observed_at_utc": observed,
                                         "payload_sha256": PAYLOAD, "values": values}
                teams = [teams[0], teams[-1], *teams[1:-1]]
        db.execute("PRAGMA query_only=ON")
        with self.assertRaisesRegex(ValueError, "QUARANTINED_FIXTURE_IDENTITY_CHANGED"):
            preflight.build_preflight(db, evidence, {})
        row = preflight.Fixture("2024/2025-0-17", "2024/2025",
                                datetime(2024, 8, 8, tzinfo=UTC), "0", "17")
        report, cohorts, _ = preflight.build_preflight(
            db, evidence, dict.fromkeys(evidence, "RETRO_TRAIN"), fixture_exclusions={row: "AWARDED"},
        )
        self.assertEqual(set(report["candidate_fields"]), set(LINES))
        self.assertEqual([report["phases"][p]["index"] for p in preflight.PHASES], [306, 306, 189, 117])
        self.assertEqual(report["phases"]["TRAIN"]["excluded_targets"], {"AWARDED": 1})
        self.assertEqual(report["phases"]["TRAIN"]["fields"]["fouls"]["count_pairs"], 306)
        self.assertEqual(report["phases"]["TRAIN"]["fields"]["fouls"]["schedule_checked_count_pairs"], 305)
        for phase in preflight.PHASES[1:]:
            self.assertEqual([row.mid for row in cohorts["fouls"][phase]],
                             [row.mid for row in cohorts["corners"][phase]])
            self.assertEqual(cohorts["yellow_cards"][phase], [])
            self.assertEqual(cohorts["red_cards"][phase], [])


if __name__ == "__main__":
    unittest.main()
