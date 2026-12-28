import contextlib
from copy import deepcopy
import io
from pathlib import Path
import json
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from research.t16 import userland_inventory as inv


FIXTURE = {"scope": "FRA", "match_id": "m_native", "home_id": "t_home", "away_id": "t_away",
           "kickoff_utc": "2027-01-02T18:00:00Z"}


class UserlandInventoryTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.private = self.root / "KB3" / "private"
        self.private.mkdir(parents=True)
        self.p0 = self.private / "p0"
        self.r13 = self.private / "r13-shadow-v1"
        self.r13.joinpath("frozen").mkdir(parents=True)
        self.r13.joinpath("settled").mkdir()
        self.model = "a"*64
        self.p0_db = self.p0 / "models" / self.model / "native.sqlite"
        self.p0_db.parent.mkdir(parents=True)
        (self.private / "A89_P0_CONFIG.json").write_text(json.dumps({"state": str(self.p0)}))

    def p0_fixture(self, *, fixture=FIXTURE):
        row = {"schema": "kb3-p2-count-freeze-v1", "origin": inv.ORIGIN, "research_only": True,
               "market": {"market_version": self.model}, "fixture": fixture, "training_input_sha256": "b"*64}
        pin = inv.count_digest(row)
        row["freeze_sha256"] = pin
        with contextlib.closing(sqlite3.connect(self.p0_db)) as db, db:
            db.execute(f"PRAGMA application_id={inv.APPLICATION_ID}")
            db.execute("CREATE TABLE ledger_metadata(origin TEXT NOT NULL)")
            db.execute("INSERT INTO ledger_metadata VALUES (?)", (inv.ORIGIN,))
            db.execute("CREATE TABLE freezes(sha256 TEXT,body TEXT)")
            db.execute("CREATE TABLE settlements(freeze_sha256 TEXT,body TEXT)")
            db.execute("INSERT INTO freezes VALUES (?,?)", (pin, json.dumps(row)))
            db.execute("INSERT INTO settlements VALUES (?,?)", (pin, "must-never-be-read-as-JSON-or-exported"))

    def r13_fixture(self):
        history = FIXTURE | {"match_id": "m_history", "kickoff_utc": "2026-12-01T10:00:00Z"}
        body = {"schema": "kb3-r13-shadow-freeze-v1", "research_only": True, "fixture": FIXTURE,
                "captured_at_utc": "2027-01-02T10:00:00Z", "market": {"target": "fouls"},
                "train_ids_sha256": "c"*64, "history": [[{"fixture": history, "for_against": [8, 7]}], []]}
        pin = inv.count_digest(body)
        slot = inv.count_digest(["FRA", "m_native", "fouls"])
        row = {"snapshot": body, "snapshot_sha256": pin,
               "host": {"payload_sha256": pin, "created_at_utc": "2027-01-02T12:00:00Z"}}
        path = self.r13 / "frozen" / (slot + ".json")
        path.write_text(json.dumps(row))
        (self.r13 / "settled" / (slot + ".json")).write_text("content not selected")
        return path

    def test_p0_reads_only_settlement_ids_from_unchanged_ledger(self):
        self.p0_fixture()
        before = inv.cohort.hashfile(self.p0_db)
        rows = inv.p0_projection(self.private)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["role"], "SETTLED")
        self.assertNotIn("body", rows[0])
        self.assertEqual(inv.cohort.hashfile(self.p0_db), before)

    def relocate_p0(self, state):
        self.p0.rename(state)
        self.p0 = state
        self.p0_db = state / "models" / self.model / "native.sqlite"
        (self.private / "A89_P0_CONFIG.json").write_text(json.dumps({"state": str(state)}))

    def test_exact_configured_p0_state_outside_private_needs_explicit_opt_in(self):
        self.p0_fixture()
        self.relocate_p0(self.private.parent / "p0-operational-state")
        before = inv.cohort.hashfile(self.p0_db)
        with self.assertRaisesRegex(ValueError, "PRIVATE_INVENTORY_PATH"):
            inv.p0_projection(self.private)
        rows = inv.p0_projection(self.private, allow_configured_p0_state=True)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["role"], "SETTLED")
        self.assertEqual(inv.cohort.hashfile(self.p0_db), before)

    def test_opt_in_rejects_state_outside_kb3(self):
        self.p0_fixture()
        self.relocate_p0(self.root / "outside")
        with self.assertRaisesRegex(ValueError, "PRIVATE_INVENTORY_PATH"):
            inv.p0_projection(self.private, allow_configured_p0_state=True)

    def test_opt_in_rejects_state_symlink_and_relative_path(self):
        self.p0_fixture()
        self.relocate_p0(self.private.parent / "p0-operational-state")
        alias = self.private.parent / "alias"
        alias.symlink_to(self.p0, target_is_directory=True)
        config = self.private / "A89_P0_CONFIG.json"
        config.write_text(json.dumps({"state": str(alias)}))
        with self.assertRaisesRegex(ValueError, "PRIVATE_INVENTORY_PATH"):
            inv.p0_projection(self.private, allow_configured_p0_state=True)
        config.write_text(json.dumps({"state": "p0-operational-state"}))
        with self.assertRaisesRegex(ValueError, "P0_STATE_ABSOLUTE_REQUIRED"):
            inv.p0_projection(self.private, allow_configured_p0_state=True)

    def test_opt_in_rejects_broad_root_and_model_symlink(self):
        self.p0_fixture()
        self.relocate_p0(self.private.parent / "p0-operational-state")
        config = self.private / "A89_P0_CONFIG.json"
        config.write_text(json.dumps({"state": str(self.private.parent)}))
        with self.assertRaisesRegex(ValueError, "P0_STATE_SCOPE"):
            inv.p0_projection(self.private, allow_configured_p0_state=True)
        config.write_text(json.dumps({"state": str(self.p0)}))
        model_path = self.p0_db.parent
        external = self.private.parent / "other-model"
        model_path.rename(external)
        model_path.symlink_to(external, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "PRIVATE_INVENTORY_PATH"):
            inv.p0_projection(self.private, allow_configured_p0_state=True)

    def test_opt_in_rejects_db_symlink(self):
        self.p0_fixture()
        self.relocate_p0(self.private.parent / "p0-operational-state")
        real = self.private.parent / "other.sqlite"
        self.p0_db.rename(real)
        self.p0_db.symlink_to(real)
        with self.assertRaisesRegex(ValueError, "PRIVATE_INVENTORY_PATH"):
            inv.p0_projection(self.private, allow_configured_p0_state=True)

    def test_cli_passes_explicit_opt_in(self):
        data = {"consumers": {"P0": {"status": "OBSERVED_ID_ONLY"}, "R13": {"status": "OBSERVED_ID_ONLY"}}}
        output = self.private / "t16-4-inventory-opt-in.json"
        args = ["--private-root", str(self.private), "--output", str(output),
                "--allow-configured-p0-state"]
        with (patch.object(inv, "report", return_value=data) as report,
              contextlib.redirect_stdout(io.StringIO())):
            self.assertEqual(inv.main(args), 0)
            report.assert_called_once_with(self.private, inv.ROOT / inv.DB_PATH, allow_configured_p0_state=True)

    def test_r13_reads_settlement_filenames_and_exports_history_fixture_ids(self):
        path = self.r13_fixture()
        before = inv.cohort.hashfile(path)
        rows = inv.r13_projection(self.private)
        self.assertEqual({(r["native_match_id"], r["role"]) for r in rows},
                         {("m_native", "SETTLED"), ("m_history", "HISTORY_FEATURE")})
        self.assertNotIn("for_against", json.dumps(rows))
        self.assertFalse((self.r13 / "lock").exists())
        self.assertEqual(inv.cohort.hashfile(path), before)

    def test_r13_concurrent_drift_retries_without_locking(self):
        path = self.r13_fixture()
        snapshot = inv.r13_files(self.r13)
        changed = deepcopy(snapshot)
        changed.pop(path)
        with patch.object(inv, "r13_files", side_effect=[snapshot, changed]):
            with self.assertRaisesRegex(ValueError, "R13_INVENTORY_CHANGED_RETRY"):
                inv.r13_projection(self.private)
        self.assertFalse((self.r13 / "lock").exists())

    def test_eng_scope_is_rejected(self):
        self.p0_fixture(fixture=FIXTURE | {"scope": "ENG"})
        with self.assertRaisesRegex(ValueError, "INVENTORY_FIXTURE_SCOPE"):
            inv.p0_projection(self.private)

    def test_native_identity_catches_reschedules_without_ignoring_side_drift(self):
        self.p0_fixture()
        records = inv.p0_projection(self.private)
        canonical = {"league": "FRA", "source": "PitchAPI", "season": "2026/2027", "forecast_id": "c"*64,
                     "native_match_id": "m_native", "home_team_id": "t_home", "away_team_id": "t_away",
                     "kickoff_utc": "2027-01-02T17:00:00Z"}
        self.assertEqual(inv.match_m0(records, [canonical])[0]["crosswalk"], "EXACT_ID_SIDES_KICKOFF_DRIFT")
        row = inv.match_m0(records, [canonical | {"away_team_id": "t_other"}])[0]
        self.assertIsNone(row["canonical_m0"])
        self.assertEqual(row["crosswalk"], "UNRESOLVED")

    def test_private_export_has_no_pass_on_incomplete_inventory_or_overwrite(self):
        data = {"consumers": {"P0": {"status": "UNAVAILABLE"}, "R13": {"status": "OBSERVED_ID_ONLY"}}}
        output = self.private / "t16-4-inventory-test.json"
        args = ["--private-root", str(self.private), "--output", str(output)]
        with (patch.object(inv, "report", return_value=data),
              contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO())):
            self.assertEqual(inv.main(args), 2)
            self.assertEqual(output.stat().st_mode & 0o777, 0o600)
            self.assertEqual(inv.main(args), 2)
            self.assertEqual(json.loads(output.read_text()), data)


if __name__ == "__main__":
    unittest.main()
