from argparse import Namespace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import json
import sqlite3

from scripts import kb3_serie_a_count_preflight as ita

UTC = timezone.utc
FIELD = "fouls"
PAYLOAD = "a" * 64


def league(db):
    """Three synthetic double round robins, with both evaluation phases."""
    db.executescript("""
        CREATE TABLE finished_fixture_index(
            scope,season,match_id,kickoff_utc,home_team_id,away_team_id
        );
        CREATE TABLE observations(
            scope,season,match_id,kickoff_utc,home_team_id,away_team_id,
            source_observed_at_utc,stat_items_json,stats_payload_sha256,research_only,
            xg_status,provider_first_published_at_utc
        );
    """)
    schedule = [("a", "b"), ("c", "d"), ("a", "c"), ("b", "d"), ("a", "d"), ("b", "c")]
    rows, evidence = [], {}
    for year, season in zip(range(2023, 2026), ita.SEASONS, strict=True):
        games = schedule + [(away, home) for home, away in schedule]
        for number, (home, away) in enumerate(games):
            kickoff = datetime(year, 8, 10, 15, tzinfo=UTC) + timedelta(days=14 * number)
            if year == 2025 and number >= 6:
                kickoff = datetime(2026, 1, 1, 15, tzinfo=UTC) + timedelta(days=14 * (number - 6))
            mid = f"{year}-{number}"
            row = ita.Fixture(mid, season, kickoff, home, away)
            rows.append(row)
            fixture = ("ITA", season, mid, kickoff.isoformat(), home, away)
            observed = (kickoff + timedelta(days=730)).isoformat()
            items = [{"key": key, "home": 0, "away": 2} for key in ita.LINES]
            db.execute("INSERT INTO finished_fixture_index VALUES (?,?,?,?,?,?)", fixture)
            db.execute("INSERT INTO observations VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                       (*fixture, observed, json.dumps(items), PAYLOAD, 1, "VERIFIED", None))
            evidence[mid] = {
                "scope": "ITA", "match_id": mid, "kickoff_utc": kickoff.isoformat(),
                "home_id": home, "away_id": away, "observed_at_utc": observed, "payload_sha256": PAYLOAD,
                "values": {key: {"home": 0, "away": 2} for key in ita.LINES},
            }
    return rows, evidence


class CoverageTests(TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.rows, self.evidence = league(self.db)
        self.db.commit()
        self.roles = dict.fromkeys(self.evidence, "RETRO_EVALUATION")

    def build(self, exclusions=None):
        with patch.object(ita, "WINDOWS", (1, 2, 3)),                 patch.object(ita, "MIN_COHORT", dict.fromkeys(ita.PHASES[1:], 1)),                 patch.object(ita, "MIN_EVALUATION_WEEKS", 1):
            return ita.build_preflight(
                self.db, self.evidence, self.roles, exclusions=exclusions or {}, team_count=4,
            )

    def test_exact_missing_predecessor_and_explicit_zero(self):
        first = self.rows[0]
        self.db.execute("DELETE FROM observations WHERE match_id=?", (first.mid,))
        report, cohorts, _ = self.build()
        warmup = report["phases"]["WARMUP"]
        self.assertEqual(warmup["observed"], 11)
        self.assertEqual([row["id"] for row in warmup["missing_observations"]], [first.mid])
        self.assertEqual(warmup["fields"][FIELD]["count_pairs"], 11)
        self.assertGreater(warmup["fields"][FIELD]["windows_with_missing_observation"]["last1"], 0)
        self.assertEqual(report["phases"]["TRAIN"]["fields"][FIELD]["windows_with_missing_observation"]["last3"], 0)
        self.assertEqual(report["candidate_fields"], list(ita.LINES))
        self.assertEqual(set(report["blocked_fields"]), set(ita.CARDS))
        for phase in ita.PHASES[1:]:
            self.assertEqual(cohorts[FIELD][phase][0].counts, (0, 2))
            self.assertEqual(list(cohorts[FIELD][phase][0].features), [1, 2, 3])

    def test_a7_mismatch_and_quarantine_affect_targets_and_history(self):
        base, _, _ = self.build()
        mismatch = self.rows[15]
        quarantined = self.rows[16]
        self.evidence[mismatch.mid]["payload_sha256"] = "b" * 64
        report, cohorts, _ = self.build({quarantined: "SUSPENDED_RESUMED"})
        train = report["phases"]["TRAIN"]["fields"][FIELD]
        self.assertEqual(train["period_evidence_statuses"]["A7_IDENTITY_OR_PAYLOAD_MISMATCH"], 1)
        self.assertEqual(train["period_evidence_statuses"]["FIXTURE_QUARANTINED"], 1)
        self.assertLess(train["common_n"], base["phases"]["TRAIN"]["fields"][FIELD]["common_n"] - 2)
        self.assertNotIn(mismatch.mid, {row.mid for row in cohorts[FIELD]["TRAIN"]})
        self.assertNotIn(quarantined.mid, {row.mid for row in cohorts[FIELD]["TRAIN"]})

    def test_period_proof_requires_both_values_and_all_identity_fields(self):
        row = self.rows[0]
        proof = self.evidence[row.mid]
        baseline = (row.kickoff, row.home, row.away, ita.as_utc(proof["observed_at_utc"]), PAYLOAD)
        self.assertEqual(ita.proof_status(proof, baseline, FIELD, (0, 2)),
                         "MATCHED_A7_NATIVE_PERIOD_AND_VALUES")
        self.assertEqual(ita.proof_status(proof, baseline, FIELD, (0, 1)),
                         "A7_VALUES_MISSING_OR_MISMATCH")
        for index, wrong in enumerate((row.kickoff + timedelta(hours=1), row.away, row.home,
                                       baseline[3] + timedelta(days=1), "b" * 64)):
            with self.subTest(index=index):
                identity = list(baseline)
                identity[index] = wrong
                self.assertEqual(ita.proof_status(proof, tuple(identity), FIELD, (0, 2)),
                                 "A7_IDENTITY_OR_PAYLOAD_MISMATCH")

    def test_strict_clock_and_no_substitution_for_unusable_latest_fixture(self):
        target = self.rows[15]
        old = ita.Fixture("old", target.season, target.kickoff-timedelta(days=1), target.home, "x")
        away = ita.Fixture("away", target.season, target.kickoff-timedelta(days=1), "y", target.away)
        equality = ita.Fixture("edge", target.season, target.kickoff-ita.PREMATCH-ita.MATURITY,
                               target.home, "z")
        missing = ita.Fixture("missing", target.season, old.kickoff + timedelta(hours=1),
                              "z", target.home)
        counts = {"old": {FIELD: (0, 2)}, "away": {FIELD: (1, 3)}, "edge": {FIELD: (1, 2)}}
        with patch.object(ita, "WINDOWS", (1,)):
            self.assertEqual(ita.windows(target, ([old], [away]), counts, FIELD), {1: (0, 2, 3, 1)})
            self.assertEqual(ita.windows(target, ([old, missing], [away]), counts, FIELD), {})
            self.assertEqual(ita.windows(target, ([old, equality], [away]), counts, FIELD), {})

    def test_incomplete_index_and_observation_mismatch_fail_closed(self):
        with self.db:
            self.db.execute("DELETE FROM finished_fixture_index WHERE match_id=?", (self.rows[0].mid,))
            with self.assertRaisesRegex(ValueError, "INCOMPLETE_ROUND_ROBIN_INDEX"):
                self.build()
            self.db.rollback()
        self.db.execute("UPDATE observations SET home_team_id='other' WHERE match_id=?", (self.rows[0].mid,))
        with self.assertRaisesRegex(ValueError, "OBSERVATION_FIXTURE_IDENTITY_OR_DUPLICATE"):
            self.build()

    def test_other_scopes_and_outside_seasons_are_ignored(self):
        self.db.execute("INSERT INTO finished_fixture_index VALUES ('ENG','2024/2025','protected',NULL,NULL,NULL)")
        self.db.execute("INSERT INTO finished_fixture_index VALUES ('ITA','2026/2027','future',NULL,NULL,NULL)")
        report, _, fixtures = self.build()
        self.assertEqual(len(fixtures), 36)
        self.assertNotIn("protected", fixtures)
        self.assertNotIn("future", fixtures)
        self.assertEqual(report["phases"]["HOLDOUT"]["first_kickoff"], "2026-01-01T15:00:00+00:00")

    def test_without_a7_no_match_admitted(self):
        self.evidence.clear()
        self.roles.clear()
        report, cohorts, _ = self.build()
        self.assertFalse(report["candidate_fields"])
        self.assertTrue(all(not rows for phases in cohorts.values() for rows in phases.values()))

    def test_a7_source_filter_and_receipt_contract(self):
        with TemporaryDirectory() as folder:
            cohort, receipt = (Path(folder) / name for name in ("cohort.json", "receipt.json"))
            for path in (cohort, receipt):
                path.write_text("{}")
            with self.assertRaisesRegex(ValueError, "PRIVATE_COHORT_RECEIPT_MISMATCH"):
                ita.load_evidence(cohort, receipt)
            with patch("scripts.kb3_p2_native_retro_train.checked_cohort", return_value={
                "RETRO_TRAIN": [{"scope": "FRA", "match_id": "foreign"}, self.evidence[self.rows[0].mid]],
            }):
                evidence, roles, hashes = ita.load_evidence(cohort, receipt)
            self.assertEqual(set(evidence), {self.rows[0].mid})
            self.assertEqual(list(roles.values()), ["RETRO_TRAIN"])
            self.assertEqual(hashes["private_cohort_sha256"], ita.sha256_file(cohort))


class ExecutionTests(TestCase):
    def test_synthetic_shared_module_keeps_train_and_nomination_separate_from_holdout(self):
        def row(index, phase, value):
            return ita.MatchRow(f"{phase}-{index}", (2025, index + 1), value, {
                size: (4.0, 5.0, 6.0, 7.0) for size in ita.WINDOWS
            })

        train = [row(i, "train", (4 + 8 * (i % 3), 9 + (i % 2))) for i in range(10)]
        validation = [row(i, "val", (10 + 3 * i, 8)) for i in range(8)]
        holdout = [row(i, "hold", (12, 4 + 2 * i)) for i in range(8)]
        changed = [row(i, "hold", (1, 1)) for i in range(8)]
        cohort = {"TRAIN": train, "VALIDATION": validation, "HOLDOUT": holdout}
        original = ita.compare(FIELD, ita.LINES[FIELD], cohort)
        alternate = ita.compare(FIELD, ita.LINES[FIELD], {**cohort, "HOLDOUT": changed})
        self.assertEqual(original["train_parameters"], alternate["train_parameters"])
        self.assertEqual(original["train_n"], len(train))
        self.assertEqual(original["rolling_nomination_from_validation"],
                         alternate["rolling_nomination_from_validation"])
        self.assertEqual(original["phases"]["VALIDATION"], alternate["phases"]["VALIDATION"])
        self.assertNotEqual(original["phases"]["HOLDOUT"], alternate["phases"]["HOLDOUT"])
        for phase, rows in (("VALIDATION", validation), ("HOLDOUT", holdout)):
            summary = original["phases"][phase]
            self.assertEqual(summary["n"], len(rows))
            self.assertEqual(len(summary["variants"]), 9)
            self.assertIn("negative_binomial_last15 minus poisson_last15", summary["paired_week_ci95"])

    def test_approval_and_single_start(self):
        with TemporaryDirectory() as folder:
            args = Namespace(command="preflight", db=Path(folder) / "input.sqlite",
                             outdir=Path(folder) / "run", a7_cohort=None, a7_receipt=None)
            manifest = {
                "schema": ita.SCHEMA, "status": "READY_FOR_REVIEW", "candidate_fields": [FIELD],
                "phases": {"TRAIN": {"windows": {"last5": 100, "last10": 97, "last15": 93}}},
                "protocol": {"windows": (5, 10, 15)},
            }
            with patch.object(ita, "prepare", return_value=(manifest, {FIELD: {}})),                     patch.object(ita, "compare", return_value={"synthetic": True}) as compare:
                ita.run(args)
                compare.assert_not_called()
                with self.assertRaisesRegex(ValueError, "PREFLIGHT_ALREADY_EXISTS"):
                    ita.run(args)
                args.command = "benchmark"
                args.approve_preflight_sha256 = "0" * 64
                with self.assertRaisesRegex(ValueError, "PREFLIGHT_APPROVAL_SHA_MISMATCH"):
                    ita.run(args)
                args.approve_preflight_sha256 = ita.sha256_file(args.outdir / "preflight.json")
                manifest["protocol"]["windows"] = (5,)
                with self.assertRaisesRegex(ValueError, "PREFLIGHT_MANIFEST_CHANGED"):
                    ita.run(args)
                self.assertFalse((args.outdir / "benchmark.started").exists())
                manifest["protocol"]["windows"] = (5, 10, 15)
                ita.run(args)
                compare.assert_called_once_with(FIELD, ita.LINES[FIELD], {})
                with self.assertRaisesRegex(ValueError, "BENCHMARK_ALREADY_STARTED"):
                    ita.run(args)

    def test_blocked_preflight_cannot_be_approved_by_hash(self):
        with TemporaryDirectory() as folder:
            out = Path(folder)
            manifest = out / "preflight.json"
            ita.write_once(manifest, {"schema": ita.SCHEMA, "status": "BLOCKED_A7_PERIOD_EVIDENCE_MISSING"})
            args = Namespace(command="benchmark", a7_cohort=None, a7_receipt=None, outdir=out,
                             approve_preflight_sha256=ita.sha256_file(manifest))
            with patch.object(ita, "compare") as compare:
                with self.assertRaisesRegex(ValueError, "PREFLIGHT_BLOCKED"):
                    ita.run(args)
                compare.assert_not_called()
            self.assertFalse((out / "benchmark.started").exists())
