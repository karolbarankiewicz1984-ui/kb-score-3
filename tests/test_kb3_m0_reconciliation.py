"""Offline checks with the already committed three-league postmatch evidence."""
from contextlib import closing
from pathlib import Path
import shutil
import sqlite3
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts.kb3_m0_storage import stage
from scripts.kb3_reconcile_m0_capture import BASE, FORECASTS, POSTMATCH, SETTLEMENTS, merge_settlements, postmatch_rows
from scripts.kb3_recover_m0_capture import RUN_HEAD, verify_extension
from src.kb3_storage import file_hash
from test_kb3_private_archive_store import FakeStore

POSTMATCH_COMMIT = "8aeb00f8efe99d10d412d255c9375ddb53beb8fc"


class ReconciliationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)
        cls.original = cls.root / "before.sqlite"
        cls.main = cls.root / "main.sqlite"
        for revision, db in [(RUN_HEAD, cls.original), (POSTMATCH_COMMIT, cls.main)]:
            with db.open("xb") as file:
                subprocess.run(["git", "show", f"{revision}:{BASE}"], stdout=file, check=True)
        cls.rows, cls.receipt_sha = postmatch_rows(cls.main, POSTMATCH)

    def test_exact_delta_from_authentic_main_and_private_seed_round_trip(self):
        result = self.root / "merged.sqlite"
        before = file_hash(self.original), file_hash(self.main)
        self.assertEqual(len(self.rows), 3)
        self.assertEqual(merge_settlements(self.original, self.main, result, self.rows), (447, 169, 169))
        self.assertEqual(verify_extension(self.main, result)[SETTLEMENTS], 169)
        self.assertEqual(before, (file_hash(self.original), file_hash(self.main)))
        with closing(sqlite3.connect(result)) as db:
            with self.assertRaisesRegex(sqlite3.IntegrityError, "IMMUTABLE"):
                db.execute(f"UPDATE {SETTLEMENTS} SET log_loss=log_loss WHERE settlement_id=?",
                           (self.rows[0][0],))
        store = FakeStore()
        pointer = self.root / "pointer.json"
        restored = self.root / "restored.sqlite"
        with patch("scripts.kb3_m0_storage.BASE", self.main):
            provenance = {"postmatch_receipt_sha256": self.receipt_sha}
            stage(store, result, pointer, "seed", FORECASTS, reconciliation=provenance)
            stage(store, restored, pointer, "prepare", FORECASTS)
            self.assertEqual(file_hash(result), file_hash(restored))
            stage(store, restored, pointer, "save", FORECASTS)
            import json
            self.assertEqual(json.loads(pointer.read_bytes())["reconciliation"], provenance)

    def test_incomplete_delta_rejected_without_overwriting_inputs(self):
        output = self.root / "incomplete.sqlite"
        with self.assertRaisesRegex(ValueError, "MAIN_ROWS_MISSING"):
            merge_settlements(self.original, self.main, output, self.rows[:2])
        self.assertFalse(output.exists())

    def test_conflicting_settlement_rejected(self):
        output = self.root / "conflict.sqlite"
        with self.assertRaises(sqlite3.IntegrityError):
            merge_settlements(self.main, self.main, output, self.rows)
        self.assertFalse(output.exists())

    def test_tampered_encrypted_evidence_rejected(self):
        tampered = self.root / "bad-evidence"
        shutil.copytree(POSTMATCH, tampered)
        with (tampered / "ORIGINAL_PITCHAPI_RESULTS.enc").open("ab") as stream:
            stream.write(b"changed")
        with self.assertRaisesRegex(ValueError, "POSTMATCH_SOURCE_DRIFT"):
            postmatch_rows(self.main, tampered)
