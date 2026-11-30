"""Synthetic regression tests for M0 settle revision reconciliation."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from scripts.kb3_settle_snapshot import DB_PATH, MAIN, MODEL, RECEIPT_ROOT, settle_snapshot, sha
from src.kb3_step16_m0_720_calibration import ensure_schema
from src.kb3_step16_m0_720_eight_forward import connect_db

CAPTURE = "2026-11-25T00:00:00Z"
SETTLE = "2026-11-26T06:00:00Z"
APPEND = "2026-11-26T07:00:00Z"
PENDING_KICK = "2026-11-27T18:00:00Z"
SETTLED_KICK = "2026-11-25T18:00:00Z"
PARAMS_SHA = "a" * 64
MANIFEST_SHA = "b" * 64
CHAIN_SHA = "c" * 64


class SettleSnapshotTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db_path = self.root / DB_PATH
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "KB3 Synthetic Fixture")
        self.git("config", "user.email", "synthetic@example.test")
        with connect_db(self.db_path) as db:
            ensure_schema(db)
            db.execute("INSERT INTO model_meta VALUES (?,?,?,?,?)",
                       (MODEL, PARAMS_SHA, MANIFEST_SHA, CAPTURE, "RESEARCH_ONLY_NOT_APPROVED"))
            self.settled = self.forecast(db, "settled", kickoff=SETTLED_KICK)
            self.pending = self.forecast(db, "pending")
            self.insert_proof(db, self.pending)
            result = {
                "forecast_id": self.settled, "league": "POL", "native_match_id": "settled",
                "score_home": 2, "score_away": 0, "outcome": "1", "observed_utc": SETTLE,
                "source_chain_sha256": CHAIN_SHA, "log_loss": 0.6, "brier_sum3": 0.2,
            }
            db.execute("INSERT INTO settlements VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                       (sha(result), self.settled, "POL", "settled", 2, 0, "1", SETTLE, SETTLE,
                        CHAIN_SHA, 0.6, 0.2))
        self.receipt = self.receipt_body("settle", SETTLE) | {
            "total_settlements": 1, "not_yet_settled": 1, "new_settlements": 1,
            "settlement_decisions": [
                {"forecast_id": self.settled, "league": "POL", "native_match_id": "settled", "reason": "SETTLED_NEW"},
                {"forecast_id": self.pending, "league": "POL", "native_match_id": "pending",
                 "reason": "RESULT_MATURITY_3H_NOT_REACHED"},
            ],
            "settlement_reason_counts": {"SETTLED_NEW": 1, "RESULT_MATURITY_3H_NOT_REACHED": 1},
            "publication_proof_audit": {"verified_forecast_rows_total": 1},
            "calibration_readiness": {"git_server_push_verified_forecasts": 1},
        }

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.root), *args], text=True).strip()

    def commit(self):
        self.git("add", ".")
        self.git("commit", "-qm", "Synthetic research fixture")
        revision = self.git("rev-parse", "HEAD")
        self.git("update-ref", MAIN, revision)
        return revision

    def forecast(self, db, native_id, *, captured=CAPTURE, kickoff=PENDING_KICK):
        body = {"model_version": MODEL, "phase": "EARLY", "league_country": "POL",
                "provider_match_id": native_id, "home_team_id": "home", "away_team_id": "away",
                "kickoff_utc": kickoff, "generated_at_utc": captured, "params_sha256": PARAMS_SHA,
                "manifest_sha256": MANIFEST_SHA, "source_chain_sha256": CHAIN_SHA,
                "p_1x2": {"1": 0.5, "X": 0.3, "2": 0.2}}
        fid = sha(body)
        body["forecast_sha256"] = fid
        db.execute("INSERT INTO forecasts VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                   (fid, MODEL, "POL", native_id, "home", "away", kickoff, captured,
                    PARAMS_SHA, CHAIN_SHA, json.dumps(body)))
        return fid

    def insert_proof(self, db, fid, *, event="123"):
        body = {"forecast_id": fid, "model": MODEL, "github_event_id": event,
                "github_commit_sha": "d" * 40, "github_server_event_utc": "2026-11-25T00:01:00Z",
                "original_forecast_sha256": fid,
                "source": "GITHUB_SERVER_PUSH_EVENT_PLUS_HISTORICAL_DB_BYTES", "audit_utc": SETTLE}
        db.execute("INSERT INTO m0720_github_push_proofs VALUES (?,?,?,?,?,?,?,?,?)",
                   (sha(body), *body.values()))

    def receipt_body(self, mode, when):
        return {"mode": mode, "run_utc": when, "attempt_started_utc": when,
                "schema": "kb3-step16-8league-M0-720-TRAIN-forward-v1", "model_version": MODEL,
                "countries": ["POL"], "league_count": 1, "production_approved": False,
                "original_2026_27_Premier_League_TEST_accessed": False,
                "existing_three_league_shadow_database_modified": False, "source_chain_sha256": CHAIN_SHA,
                "params_sha256": PARAMS_SHA, "manifest_sha256": MANIFEST_SHA}

    def write_receipt(self, receipt, *, hash_override=None):
        attempt = datetime.fromisoformat(receipt["attempt_started_utc"])
        mode = receipt["mode"]
        path = self.root / f"{RECEIPT_ROOT}/{attempt:%Y-%m-%d}/{mode}-{attempt:%H%M%S%f}/RECEIPT.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(receipt | {"report_sha256": hash_override or sha(receipt)}), encoding="utf-8")
        return path

    def publish_settle(self):
        self.write_receipt(self.receipt)
        return self.commit()

    def publish_append(self, native_id, *, intended_id=None, when=APPEND, receipt=True):
        with sqlite3.connect(self.db_path) as db:
            fid = self.forecast(db, native_id, captured=when)
            count = db.execute("SELECT COUNT(*) FROM forecasts").fetchone()[0]
        if receipt:
            self.write_receipt(self.receipt_body("forecast", when) | {
                "total_forecasts": count, "new_forecasts": 1, "coverage": {"POL": 1},
                "forecast_selection_diagnostics": {"upcoming_decisions": [
                    {"league": "POL", "native_match_id": intended_id or native_id,
                     "kickoff_utc": PENDING_KICK, "reason": "NEW_FORECAST_SELECTED"}],
                    "too_late_before_sqlite_publish": []},
            })
        return self.commit(), fid

    def read(self, **kwargs):
        with settle_snapshot(self.root, **kwargs) as (_, _, source):
            return source

    def test_correct_read_only_snapshot_preserves_source_hashes(self):
        receipt_path = self.write_receipt(self.receipt)
        revision = self.commit()
        sources = (self.db_path, receipt_path)
        before = [hashlib.sha256(path.read_bytes()).hexdigest() for path in sources]
        with settle_snapshot(self.root) as (db, _, source):
            self.assertEqual(source["settle_revision"], revision)
            self.assertEqual(source["as_of_utc"], SETTLE)
            self.assertEqual(source["sqlite_sha256"], before[0])
            self.assertEqual(source["receipt_file_sha256"], before[1])
            self.assertEqual(source["host_proof_rows_verified"], 1)
            self.assertEqual(source["main_forecast_append_receipts"], [])
            with self.assertRaisesRegex(sqlite3.OperationalError, "readonly"):
                db.execute("DROP TABLE forecasts")
        self.assertEqual([hashlib.sha256(path.read_bytes()).hexdigest() for path in sources], before)
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_later_appends_are_verified_but_excluded_from_settle_snapshot(self):
        settle = self.publish_settle()
        rev_a, first = self.publish_append("append-1")
        rev_b, second = self.publish_append("append-2", when="2026-11-26T09:00:00Z")
        with settle_snapshot(self.root) as (db, _, source):
            self.assertEqual(db.execute("SELECT COUNT(*) FROM forecasts").fetchone()[0], 2)
            self.assertEqual(source["settle_revision"], settle)
            self.assertEqual(source["main_revision"], rev_b)
            self.assertEqual(source["main_forecasts_appended_after_settle"], 2)
            self.assertEqual(source["main_appended_forecast_ids_sha256"], sha(sorted((first, second))))
            self.assertEqual([item["revision"] for item in source["main_forecast_append_receipts"]], [rev_a, rev_b])

    def test_equal_counts_with_missing_and_foreign_pending_id_fail(self):
        self.receipt["settlement_decisions"][1]["forecast_id"] = "foreign"
        self.publish_settle()
        with self.assertRaisesRegex(ValueError, rf"PENDING_IDS_VS_RECEIPT_DRIFT.*foreign.*{self.pending}"):
            self.read()

    def test_duplicate_receipt_decision_is_rejected(self):
        self.receipt["settlement_decisions"].append(self.receipt["settlement_decisions"][0])
        self.publish_settle()
        with self.assertRaisesRegex(ValueError, "DUPLICATE_RECEIPT_FORECAST_ID"):
            self.read()

    def test_tampered_receipt_report_hash_is_rejected(self):
        self.write_receipt(self.receipt, hash_override="e" * 64)
        self.commit()
        with self.assertRaisesRegex(ValueError, "SETTLE_SNAPSHOT_RECEIPT_HASH_MISMATCH"):
            self.read()

    def test_receipt_rewrite_or_deletion_is_rejected(self):
        path = self.write_receipt(self.receipt)
        self.commit()
        path.unlink()
        self.commit()
        with self.assertRaisesRegex(ValueError, "SETTLE_SNAPSHOT_RECEIPT_HISTORY_NOT_IMMUTABLE"):
            self.read()

    def test_later_database_does_not_replace_missing_settle_database(self):
        original = self.db_path.read_bytes()
        self.db_path.unlink()
        self.publish_settle()
        self.db_path.write_bytes(original)
        self.commit()
        with self.assertRaisesRegex(ValueError, "SETTLE_SNAPSHOT_SQLITE_BLOB_MISSING"):
            self.read()

    def test_concurrent_main_append_cannot_move_a_pinned_snapshot(self):
        settle = self.publish_settle()
        with settle_snapshot(self.root) as (db, _, source), ThreadPoolExecutor() as writer:
            new, _ = writer.submit(self.publish_append, "concurrent").result()
            self.assertNotEqual(new, settle)
            self.assertEqual(source["main_revision"], settle)
            self.assertEqual(source["main_forecasts_appended_after_settle"], 0)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM forecasts").fetchone()[0], 2)
        self.assertEqual(self.read()["main_forecasts_appended_after_settle"], 1)

    def test_wrong_forecast_append_identity_fails_even_with_equal_counts(self):
        self.publish_settle()
        self.publish_append("foreign", intended_id="expected")
        with self.assertRaisesRegex(ValueError, r"FORECAST_APPEND_IDS_VS_RECEIPT_DRIFT.*expected.*foreign"):
            self.read()

    def test_unreceipted_ledger_append_fails(self):
        self.publish_settle()
        self.publish_append("unreceipted", receipt=False)
        with self.assertRaisesRegex(ValueError, "MAIN_SQLITE_REVISION_WITHOUT_EXACT_FORECAST_RECEIPT"):
            self.read()

    def test_inconsistent_host_proof_fails_even_with_recomputed_hash(self):
        with sqlite3.connect(self.db_path) as db:
            db.execute("DROP TRIGGER m0720_proof_no_delete")
            db.execute("DELETE FROM m0720_github_push_proofs")
            self.insert_proof(db, self.pending, event="not-a-github-push-event")
        self.publish_settle()
        with self.assertRaisesRegex(ValueError, "SETTLE_SNAPSHOT_HOST_PROOF_HASH_OR_CLOCK_DRIFT"):
            self.read()

    def test_denied_read_only_sqlite_access_fails_closed(self):
        self.publish_settle()
        with patch("scripts.kb3_settle_snapshot.sqlite3.connect", side_effect=sqlite3.OperationalError("permission denied")):
            with self.assertRaisesRegex(ValueError, "SETTLE_SNAPSHOT_READ_ONLY_OPEN_FAILED"):
                self.read()

    def test_merge_side_branch_is_not_a_valid_main_replay(self):
        self.publish_settle()
        self.git("switch", "-qc", "side")
        (self.root / "side.txt").write_text("synthetic side\n", encoding="utf-8")
        self.git("add", "side.txt")
        self.git("commit", "-qm", "Side branch")
        side_revision = self.git("rev-parse", "HEAD")
        self.git("switch", "-q", "main")
        self.git("merge", "-q", "--no-ff", "side", "-m", "Merge side branch")
        self.git("update-ref", MAIN, self.git("rev-parse", "HEAD"))
        with self.assertRaisesRegex(ValueError, "SETTLE_SNAPSHOT_REVISION_NOT_ON_MAIN"):
            self.read(main_revision=side_revision)


if __name__ == "__main__":
    unittest.main()
