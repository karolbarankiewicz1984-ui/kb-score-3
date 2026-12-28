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

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from research.t16 import shifted_kickoff_append as append


SNAPSHOT = "2026-12-28T02:23:07Z"
OBSERVED = "2026-12-28T09:47:15Z"
NOW = datetime(2026, 12, 28, 10, tzinfo=timezone.utc)


class ShiftedSettlementTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.key = rsa.generate_private_key(public_exponent=65537, key_size=3072)
        cls.public = cls.key.public_key()

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.packet_path = self.root / "owner-review.json"
        self.journal = self.root / "test.t16-4-research.sqlite"
        self.db = self.root / "source.sqlite"
        self.db.write_bytes(b"synthetic immutable snapshot")
        self.db_pin = append.cohort.hashfile(self.db)
        self.official, self.cases, self.mapping, self.crosscheck = {}, {}, [], {}
        self.index = {}
        self.packet = {
            "schema": append.SCHEMA, "reviewer": "KB3_PINNED_OWNER_KEY",
            "source_plan_sha256": append.owner.PIN,
            "snapshot_sha256": self.db_pin, "snapshot_as_of_utc": SNAPSHOT,
            "reviewed_at_utc": OBSERVED, "eng_test_scope": "ENG_ONLY_IDENTITY_CHECKED",
            "destination": "RESEARCH_JOURNAL_ONLY_EXCLUDED_FROM_TRAIN_EVAL",
            "results": [], "native_mapping": self.mapping,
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
            capture = {
                "native_match_id": native, "provider_teams_by_side": teams,
                "competition": append.COMPETITION[league], "kickoff_utc": kickoff,
                "source_url": append.RESULT_SOURCE[league],
                "period": "REGULATION_90_PLUS_STOPPAGE", "result_status": "PLAYED_FINAL",
                "capture_started_at_utc": "2026-12-28T09:47:14Z", "observed_at_utc": OBSERVED,
                "score_home": 3, "score_away": 2, "source_published_at_utc": None,
            }
            raw = append.owner.canon({**capture, "method": append.CAPTURE_METHOD})
            content_pin = hashlib.sha256(raw).hexdigest()
            (self.root / (content_pin + ".capture")).write_bytes(raw)
            self.index[native] = {
                "normalized_public_capture_sha256": content_pin, "official_result_source": capture["source_url"],
                "capture_started_at_utc": capture["capture_started_at_utc"], "observed_at_utc": OBSERVED,
            }
            self.packet["results"].append({
                **capture, "forecast_id": fid, "content_sha256": content_pin,
                "administrative_override_check": "NO_SUPERSEDING_DECISION_FOUND",
                "consumer_overlap_review": "Existing result review only; excluded from new research cohorts.",
            })

    def signed(self, packet=None, domain=append.SIGNATURE_DOMAIN, key=None):
        key = key or self.key
        return append.attestation.sign(packet or self.packet, domain, key, key.public_key())

    def events(self, packet=None, *, envelope=None):
        return append.verified_events(
            envelope if envelope is not None else self.signed(packet), self.public,
            self.root, self.index, self.db_pin, SNAPSHOT, self.official, self.cases, self.crosscheck, NOW,
        )

    def test_modified_capture_bytes_block(self):
        capture = next(self.root.glob("*.capture"))
        capture.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "RESULT_CONTENT_PIN"):
            self.events()

    def test_self_hash_other_key_and_wrong_domain_cannot_authorize(self):
        fake_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        for envelope in ({"sha256": append.owner.sha(self.packet), "payload": self.packet},
                         self.signed(key=fake_key)):
            with self.assertRaisesRegex(ValueError, "OWNER_APPROVAL_REQUIRED"):
                self.events(envelope=envelope)
        with self.assertRaisesRegex(ValueError, "OWNER_SIGNATURE_INVALID"):
            self.events(envelope=self.signed(domain="OTHER"))
        fake = self.signed(key=fake_key)
        fake["signer_sha256"] = append.attestation.fingerprint(self.public)
        with self.assertRaisesRegex(ValueError, "OWNER_SIGNATURE_INVALID"):
            self.events(envelope=fake)

    def test_substituting_a_packet_field_invalidates_owner_signature(self):
        envelope = deepcopy(self.signed())
        envelope["payload"]["results"][0]["score_away"] += 1
        with self.assertRaisesRegex(ValueError, "OWNER_SIGNATURE_INVALID"):
            self.events(envelope=envelope)

    def test_missing_and_crossed_captures_fail_closed(self):
        swapped = deepcopy(self.packet)
        swapped["results"][0]["content_sha256"] = swapped["results"][1]["content_sha256"]
        with self.assertRaisesRegex(ValueError, "RESULT_CONTENT_PACKET_MISMATCH"):
            self.events(swapped)
        next(self.root.glob("*.capture")).unlink()
        with self.assertRaisesRegex(ValueError, "RESULT_CONTENT_MISSING"):
            self.events()

    def test_capture_schema_requires_all_fields_even_when_hash_matches_index(self):
        native = self.packet["results"][0]["native_match_id"]
        old = self.index[native]["normalized_public_capture_sha256"]
        capture = json.loads((self.root / f"{old}.capture").read_bytes())
        del capture["source_published_at_utc"]
        raw = append.owner.canon(capture)
        new = hashlib.sha256(raw).hexdigest()
        (self.root / f"{new}.capture").write_bytes(raw)
        self.index[native]["normalized_public_capture_sha256"] = new
        with self.assertRaisesRegex(ValueError, "RESULT_CONTENT_SCHEMA"):
            self.events()

    def test_repository_trust_anchor_rejects_substituted_public_key(self):
        path = self.root / append.attestation.OWNER_PUBLIC
        path.parent.mkdir()
        path.write_bytes(self.public.public_bytes(serialization.Encoding.PEM,
                                                  serialization.PublicFormat.SubjectPublicKeyInfo))
        with self.assertRaisesRegex(ValueError, "OWNER_TRUST_ANCHOR_MISMATCH"):
            append.attestation.trusted_key(self.root)

    def test_packet_rejects_duplicate_fields(self):
        body = json.dumps(self.packet).replace('{"schema":', '{"schema":"ambiguous","schema":', 1).encode()
        with self.assertRaisesRegex(ValueError, "JSON_DUPLICATE_FIELD"):
            append.attestation.read_json(body)

    def test_failed_checks_block_whole_packet(self):
        for field, value, error in (
            ("score_home", 4, "RESULT_CONTENT_PACKET_MISMATCH"),
            ("score_home", True, "RESULT_CONTENT_PACKET_MISMATCH"),
            ("period", "EXTRA_TIME", "RESULT_CONTENT_PACKET_MISMATCH"),
            ("administrative_override_check", "OVERRIDE_FOUND", "RESULT_SOURCE_OR_STATUS"),
            ("provider_teams_by_side", {"home": "Away", "away": "Home"}, "RESULT_CONTENT_PACKET_MISMATCH"),
            ("source_url", "https://invalid.example", "RESULT_CONTENT_PACKET_MISMATCH"),
            ("capture_started_at_utc", "2026-11-07T20:59:59Z", "RESULT_CONTENT_PACKET_MISMATCH"),
            ("observed_at_utc", "2026-12-28T09:47:16Z", "RESULT_CONTENT_PACKET_MISMATCH"),
            ("source_published_at_utc", "2026-11-07T17:59:59Z", "RESULT_CONTENT_PACKET_MISMATCH"),
        ):
            packet = deepcopy(self.packet)
            packet["results"][2][field] = value
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, error):
                self.events(packet)
        self.assertFalse(self.journal.exists())

    def test_observation_after_review_or_before_maturity_is_rejected(self):
        packet = deepcopy(self.packet)
        packet["reviewed_at_utc"] = "2026-12-28T09:47:14Z"
        with self.assertRaisesRegex(ValueError, "RESULT_OBSERVATION_CLOCK"):
            self.events(packet)
        for case in self.cases.values():
            case["maturity_utc"] = "2026-12-28T09:47:15Z"
        with self.assertRaisesRegex(ValueError, "RESULT_OBSERVATION_CLOCK"):
            self.events()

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
        self.assertEqual(self.events(), events)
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
        fingerprint = append.attestation.fingerprint(self.public)
        evidence = ({"plan": "test"}, {"bundle": {"recipient_fingerprint_sha256": fingerprint}},
                    self.official, self.cases)
        earlier = {"entries": [{"native_match_id": native, "external_candidate_final_score_90min": score}
                               for native, score in self.crosscheck.items()]}
        with (patch.object(append, "preflight", return_value=evidence),
              patch.object(append.attestation, "trusted_key", return_value=self.public),
              patch.object(append, "capture_index", return_value=self.index),
              patch.object(append, "read_pinned_json", return_value=earlier),
              patch.object(append, "verify_current_main") as current):
            with redirect_stdout(io.StringIO()) as out:
                self.assertEqual(append.main(args), 0)
            self.assertEqual(json.loads(out.getvalue())["status"], "PREFLIGHT_ONLY")
            current_sha = "c"*40
            stage = ["--stage-research-journal", str(self.journal), "--current-main-revision", current_sha]
            with redirect_stderr(io.StringIO()) as out:
                self.assertEqual(append.main(args + stage), 2)
            self.assertIn("SIGNED_OWNER_PACKET_REQUIRED", out.getvalue())
            self.assertFalse(self.journal.exists())
            self.packet_path.write_bytes(append.owner.canon(self.signed()))
            options = ["--review-packet", str(self.packet_path)]
            for extra, expected in (([], 0), (stage, 3), (stage, 0)):
                with redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(append.main(args + options + extra), 0)
                self.assertEqual(json.loads(out.getvalue())["research_appends"], expected)
            self.assertEqual(current.call_count, 2)
            current.assert_called_with(append.ROOT, current_sha, self.db_pin)

    def test_local_owner_command_signs_only_after_confirmation_and_replays_read_only(self):
        args = ["--db", str(self.db), "--db-sha256", self.db_pin, "--snapshot-as-of", SNAPSHOT,
                "--approve-review-dir", str(self.root)]
        key = self.root / "synthetic.key"
        key.write_bytes(self.key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                               serialization.NoEncryption()))
        fingerprint = append.attestation.fingerprint(self.public)
        preflight = ({}, {"bundle": {"recipient_fingerprint_sha256": fingerprint}}, self.official, self.cases)
        earlier = {"entries": [{"native_match_id": native, "external_candidate_final_score_90min": score}
                               for native, score in self.crosscheck.items()]}
        with (patch.object(append, "preflight", return_value=preflight),
              patch.object(append.attestation, "trusted_key", return_value=self.public),
              patch.object(append, "capture_index", return_value=self.index),
              patch.object(append, "read_pinned_json", return_value=earlier),
              patch.object(append.owner, "review", return_value=self.mapping),
              patch.object(append, "confirm_review") as confirm):
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                confirm.side_effect = ValueError("OWNER_NOT_CONFIRMED")
                self.assertEqual(append.main(args + ["--owner-key", str(key)]), 2)
                self.assertFalse(self.packet_path.exists())
                confirm.side_effect = None
                self.assertEqual(append.main(args + ["--owner-key", str(key)]), 0)
                first = self.packet_path.read_bytes()
                self.assertEqual(append.main(args), 0)
                self.assertEqual(self.packet_path.read_bytes(), first)
        self.assertEqual(confirm.call_count, 2)
        self.assertEqual(self.packet_path.stat().st_mode & 0o777, 0o600)
        self.assertFalse(self.journal.exists())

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
