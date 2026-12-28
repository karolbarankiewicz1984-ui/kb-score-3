"""Synthetic, offline regression tests for the T16.4 staging ledger."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, redirect_stderr, redirect_stdout
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from research.t16 import shifted_kickoff_append as append


SNAPSHOT = "2026-12-28T02:23:07Z"
OBSERVED = "2026-12-28T09:47:15Z"
NOW = datetime(2026, 12, 28, 10, tzinfo=timezone.utc)


class ShiftedSettlementTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.packet_path = self.root / "review.json"
        self.journal = self.root / "test.t16-4-research.sqlite"
        content = b"Synthetic official lookup: Home and Away played, 3:2."
        content_pin = hashlib.sha256(content).hexdigest()
        (self.root / (content_pin + ".capture")).write_bytes(content)
        self.db = self.root / "source.sqlite"
        self.db.write_bytes(b"synthetic immutable snapshot")
        self.db_pin = append.cohort.hashfile(self.db)
        self.official, self.cases, self.mapping, self.crosscheck = {}, {}, [], {}
        self.packet = {
            "schema": append.SCHEMA, "reviewer": "Synthetic reviewer",
            "source_plan_sha256": append.owner.PIN,
            "snapshot_sha256": self.db_pin, "snapshot_as_of_utc": SNAPSHOT,
            "reviewed_at_utc": OBSERVED, "eng_test_scope": "ENG_ONLY_IDENTITY_CHECKED",
            "destination": "RESEARCH_JOURNAL_ONLY_EXCLUDED_FROM_TRAIN_EVAL",
            "results": [],
        }
        for i, native in enumerate(sorted(append.CASES), 1):
            league = "POL" if i == 3 else "FRA"
            fid, teams = str(i)*64, {"home": "Home", "away": "Away"}
            kickoff = "2026-11-07T18:00:00Z"
            self.cases[native] = {
                "forecast_id": fid, "league": league, "native_match_id": native,
                "provider_revised_kickoff_utc": kickoff, "maturity_utc": "2026-11-07T21:00:00Z",
            }
            self.official[native] = {"owner_reported_home_name": "Home", "owner_reported_away_name": "Away"}
            self.mapping.append({"native_match_id": native, "provider_teams_by_side": teams,
                                 "original_and_revised_identity_verified": True,
                                 "league": league, "revised_kickoff_utc": kickoff})
            self.crosscheck[native] = {"home": 3, "away": 2}
            self.packet["results"].append({
                "native_match_id": native, "forecast_id": fid, "provider_teams_by_side": teams,
                "competition": append.COMPETITION[league], "kickoff_utc": kickoff,
                "content_sha256": content_pin, "source_url": append.RESULT_SOURCE[league],
                "period": "REGULATION_90_PLUS_STOPPAGE", "result_status": "PLAYED_FINAL",
                "administrative_override_check": "NO_SUPERSEDING_DECISION_FOUND",
                "consumer_overlap_review": "Existing result review only; excluded from new research cohorts.",
                "capture_started_at_utc": "2026-12-28T09:47:14Z", "observed_at_utc": OBSERVED,
                "score_home": 3, "score_away": 2,
            })

    def packet_pin(self, packet):
        raw = json.dumps(packet).encode()
        self.packet_path.write_bytes(raw)
        return hashlib.sha256(raw).hexdigest()

    def events(self, packet=None, *, pin=None):
        actual = self.packet_pin(self.packet if packet is None else packet)
        return append.verified_events(
            self.packet_path, pin if pin is not None else actual, self.db_pin, SNAPSHOT,
            self.official, self.cases, self.mapping, self.crosscheck, NOW,
        )

    def test_bad_packet_hash_and_capture_bytes_block(self):
        with self.assertRaisesRegex(ValueError, "REVIEW_PACKET_SHA256"):
            self.events(pin="0"*64)
        capture = next(self.root.glob("*.capture"))
        capture.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "RESULT_CONTENT_PIN"):
            self.events()

    def test_packet_rejects_duplicate_fields(self):
        body = json.dumps(self.packet).replace('{"schema":', '{"schema":"ambiguous","schema":', 1).encode()
        self.packet_path.write_bytes(body)
        with self.assertRaisesRegex(ValueError, "REVIEW_PACKET_DUPLICATE_FIELD"):
            append.verified_events(
                self.packet_path, hashlib.sha256(body).hexdigest(), self.db_pin, SNAPSHOT,
                self.official, self.cases, self.mapping, self.crosscheck, NOW,
            )

    def test_failed_checks_block_whole_packet(self):
        for field, value, error in (
            ("score_home", 4, "HISTORICAL_RESULT_CONFLICT"),
            ("score_home", True, "RESULT_SCORE"),
            ("period", "EXTRA_TIME", "RESULT_SOURCE_OR_STATUS"),
            ("administrative_override_check", "OVERRIDE_FOUND", "RESULT_SOURCE_OR_STATUS"),
            ("provider_teams_by_side", {"home": "Away", "away": "Home"}, "RESULT_IDENTITY"),
            ("source_url", "https://invalid.example", "RESULT_SOURCE_OR_STATUS"),
            ("capture_started_at_utc", "2026-11-07T20:59:59Z", "RESULT_OBSERVATION_CLOCK"),
            ("observed_at_utc", "2026-12-28T09:47:16Z", "RESULT_OBSERVATION_CLOCK"),
            ("source_published_at_utc", "2026-11-07T17:59:59Z", "RESULT_PUBLICATION_CLOCK"),
        ):
            packet = deepcopy(self.packet)
            packet["results"][2][field] = value
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, error):
                self.events(packet)
        self.assertFalse(self.journal.exists())

    def test_rejects_protected_or_extra_fixture(self):
        packet = deepcopy(self.packet)
        packet["eng_test_scope"] = "UNKNOWN"
        with self.assertRaisesRegex(ValueError, "REVIEW_PACKET_PROTECTED_SCOPE"):
            self.events(packet)
        packet = deepcopy(self.packet)
        packet["results"][0]["native_match_id"] = "m_26fCsN"
        with self.assertRaisesRegex(ValueError, "REVIEW_RESULT_CASES"):
            self.events(packet)

    def test_exact_replay_leaves_journal_bytes_and_original_clock_unchanged(self):
        events = self.events()
        self.assertEqual(append.append_research(self.journal, events, NOW), 3)
        pin = append.cohort.hashfile(self.journal)
        later = NOW.replace(hour=11)
        self.assertEqual(append.append_research(self.journal, list(reversed(events)), later), 0)
        self.assertEqual(append.cohort.hashfile(self.journal), pin)
        self.assertEqual(append.cohort.hashfile(self.db), self.db_pin)
        with closing(sqlite3.connect(self.journal)) as db:
            row, staged = db.execute("SELECT event_json,staged_at_utc FROM research_settlement").fetchone()
        self.assertEqual(staged, NOW.isoformat())
        self.assertEqual(json.loads(row)["result_receipt"]["observed_at_utc"], OBSERVED)

    def test_same_fixture_or_forecast_with_changed_evidence_rolls_back_batch(self):
        events = self.events()
        append.append_research(self.journal, events[:1], NOW)
        pin = append.cohort.hashfile(self.journal)
        for conflicting in ({**events[0], "forecast_id": "f"*64},
                            {**events[0], "native_match_id": "m_other"},
                            {**events[0], "review_packet_sha256": "f"*64}):
            with self.assertRaisesRegex(ValueError, "RESEARCH_SETTLEMENT_CONFLICT"):
                append.append_research(self.journal, [events[1], conflicting], NOW)
            self.assertEqual(append.cohort.hashfile(self.journal), pin)

    def test_concurrent_replays_append_only_once(self):
        events = self.events()
        with ThreadPoolExecutor(max_workers=2) as pool:
            counts = list(pool.map(lambda _: append.append_research(self.journal, events, NOW), range(2)))
        self.assertCountEqual(counts, [3, 0])

    def test_db_triggers_reject_update_delete_and_insert_or_replace(self):
        append.append_research(self.journal, self.events(), NOW)
        with closing(sqlite3.connect(self.journal)) as db:
            for sql in ("UPDATE research_settlement SET event_json='invalid'",
                        "DELETE FROM research_settlement",
                        "INSERT OR REPLACE INTO research_settlement SELECT * FROM research_settlement"):
                with self.subTest(sql=sql), self.assertRaises(sqlite3.IntegrityError):
                    db.execute(sql)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM research_settlement").fetchone()[0], 3)

    def test_reject_other_database_or_hardlink(self):
        with closing(sqlite3.connect(self.journal)) as db:
            db.execute("CREATE TABLE forecasts (id TEXT)")
        before = append.cohort.hashfile(self.journal)
        with self.assertRaisesRegex(ValueError, "RESEARCH_JOURNAL_SCHEMA"):
            append.append_research(self.journal, self.events(), NOW)
        self.assertEqual(append.cohort.hashfile(self.journal), before)
        alias = self.root / "alias.t16-4-research.sqlite"
        alias.hardlink_to(self.journal)
        with self.assertRaisesRegex(ValueError, "RESEARCH_JOURNAL_ALIAS"):
            append.append_research(alias, self.events(), NOW)

    def test_cli_preflight_default_and_explicit_research_stage(self):
        args = ["--db", str(self.db), "--db-sha256", self.db_pin, "--snapshot-as-of", SNAPSHOT]
        evidence = ({"plan": "test"}, {"bundle": {"recipient_fingerprint_sha256": "test"}},
                    self.official, self.cases)
        earlier = {"entries": [{"native_match_id": native, "external_candidate_final_score_90min": score}
                               for native, score in self.crosscheck.items()]}
        with (patch.object(append, "preflight", return_value=evidence),
              patch.object(append.owner, "key_fingerprint", return_value="test"),
              patch.object(append.owner, "review", return_value=self.mapping),
              patch.object(append, "read_pinned_json", return_value=earlier),
              patch.object(append, "verify_current_main") as current):
            with redirect_stdout(io.StringIO()) as out:
                self.assertEqual(append.main(args), 0)
            self.assertEqual(json.loads(out.getvalue())["status"], "PREFLIGHT_ONLY")
            current_sha = "c"*40
            stage = ["--stage-research-journal", str(self.journal), "--current-main-revision", current_sha]
            with redirect_stderr(io.StringIO()) as out:
                self.assertEqual(append.main(args + stage), 2)
            self.assertIn("OWNER_KEY_AND_AUTHENTICATED_PACKET_REQUIRED", out.getvalue())
            self.assertFalse(self.journal.exists())
            options = ["--owner-key", str(self.root / "synthetic.key"), "--review-packet",
                       str(self.packet_path), "--review-packet-sha256", self.packet_pin(self.packet)]
            for extra, expected in (([], 0), (stage, 3), (stage, 0)):
                with redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(append.main(args + options + extra), 0)
                self.assertEqual(json.loads(out.getvalue())["research_appends"], expected)
            self.assertEqual(current.call_count, 2)
            current.assert_called_with(append.ROOT, current_sha, self.db_pin)

    def test_current_main_requires_matching_revision_and_snapshot_bytes(self):
        revision = "c"*40
        with (patch.object(append, "git", return_value=revision.encode()),
              patch.object(append, "blob", return_value=(self.db.read_bytes(), "git-blob"))):
            with self.assertRaisesRegex(ValueError, "CURRENT_MAIN_REVISION_REQUIRED"):
                append.verify_current_main(self.root, None, self.db_pin)
            with self.assertRaisesRegex(ValueError, "CURRENT_MAIN_REVISION_DRIFT"):
                append.verify_current_main(self.root, "d"*40, self.db_pin)
            with self.assertRaisesRegex(ValueError, "CURRENT_MAIN_LEDGER_DRIFT"):
                append.verify_current_main(self.root, revision, "0"*64)
            append.verify_current_main(self.root, revision, self.db_pin)


if __name__ == "__main__":
    unittest.main()
