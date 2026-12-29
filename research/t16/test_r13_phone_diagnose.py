"""Offline tests for the owner-local R13 diagnostic receipt."""

import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from research.t16 import r13_phone_diagnose as runner


class PhoneDiagnoseTests(unittest.TestCase):
    def setUp(self):
        area = TemporaryDirectory()
        self.addCleanup(area.cleanup)
        self.home = Path(area.name)
        self.kb3 = self.home / "KB3"
        self.state = self.kb3 / "private/r13-shadow-v1"
        self.state.mkdir(parents=True)
        self.proc = self.home / "proc"
        self.proc.mkdir()

    def test_existing_lock_is_observed_by_inode_without_taking_it(self):
        path = self.state / "lock"
        self.assertEqual(runner.existing_lock(path, self.kb3, self.proc), "LOCK_FILE_MISSING")
        self.assertFalse(path.exists())
        path.write_bytes(b"existing lock file")
        info = path.stat()
        before = runner.access.file_stamp(info)
        device = f"{os.major(info.st_dev):02x}:{os.minor(info.st_dev):02x}"
        table = self.proc / "locks"
        self.assertEqual(runner.existing_lock(path, self.kb3, self.proc), "LOCK_TABLE_UNAVAILABLE")
        table.write_text(f"1: FLOCK ADVISORY WRITE 42 {device}:{info.st_ino} 0 EOF\n")
        self.assertEqual(runner.report(self.kb3, self.proc)["finding"], "LOCK_BUSY_HOLDER_UNATTRIBUTED")
        table.write_text(f"1: FLOCK ADVISORY WRITE 42 {device}:{info.st_ino + 1} 0 EOF\n")
        self.assertEqual(runner.existing_lock(path, self.kb3, self.proc), "NO_MATCHING_FLOCK_VISIBLE")
        self.assertEqual(runner.access.file_stamp(path.stat()), before)
        self.assertEqual(path.read_bytes(), b"existing lock file")

    def test_log_keeps_explicit_error_and_logged_time_without_raw_lines(self):
        path = self.state / "cycle.log"
        path.write_text(
            "R13_CYCLE_READY NO_PROVIDER_CALLS NO_METRICS NO_PRODUCTION_CHANGES\n"
            "2026-12-29T08:13:00+01:00 R13_NEXT_CYCLE_IN_3600_SECONDS (Ctrl+C to stop)\n"
            "2026-12-29T08:18:00+01:00 R13_CYCLE_INPUT_NOT_UNIQUE\n"
            "private=synthetic-secret\n"
            "R13_CYCLE_READY incomplete"
        )
        receipt = runner.report(self.kb3, self.proc)
        self.assertEqual(receipt["finding"], "LAST_LOG_MARKER_EXPLICIT_PREFLIGHT_FAILURE")
        self.assertEqual(receipt["cycle_log"]["last_marker"], {
            "code": "R13_CYCLE_INPUT_NOT_UNIQUE", "logged_utc": "2026-12-29T07:18:00+00:00",
        })
        self.assertNotIn("synthetic-secret", json.dumps(receipt))
        self.assertNotIn(str(path), json.dumps(receipt))

    def test_ready_after_older_error_does_not_assign_a_cause(self):
        path = self.kb3 / "manual.out"
        path.write_text("R13_CYCLE_STOPPED\nR13_CYCLE_READY NO_PROVIDER_CALLS\n")
        receipt = runner.report(self.kb3, self.proc, path)
        self.assertEqual(receipt["finding"], "LAST_LOG_MARKER_READY_OR_SLEEP_LATER_EXIT_CAUSE_UNKNOWN")
        self.assertEqual(receipt["cycle_log"]["last_error"]["code"], "R13_CYCLE_STOPPED")
        self.assertIsNone(receipt["cycle_log"]["last_marker"]["logged_utc"])

    def test_does_not_follow_links_or_choose_between_multiple_default_logs(self):
        path = self.state / "cycle.log"
        outside = self.home / "other.log"
        outside.write_text("R13_CYCLE_INPUT_NOT_UNIQUE\n")
        path.symlink_to(outside)
        self.assertEqual(runner.cycle_log(self.kb3, self.state, path)["status"], "LOG_UNVERIFIED")
        (self.state / "r13-cycle.log").touch()
        self.assertEqual(runner.cycle_log(self.kb3, self.state, None)["status"], "LOG_AMBIGUOUS")
        self.assertEqual(runner.cycle_log(self.kb3, self.state, outside)["status"], "LOG_UNVERIFIED")

    def test_mismatching_code_is_never_executed_and_main_retains_gate(self):
        path = self.state / "cycle-code/scripts" / runner.LAUNCHER
        path.parent.mkdir(parents=True)
        path.write_text("#!/bin/sh\ntouch wrong-side-effect\n")
        result = subprocess.run(
            [sys.executable, "-B", "-m", "research.t16.r13_phone_diagnose", "--code-ref", "1" * 40],
            env=os.environ | {"HOME": str(self.home)}, capture_output=True, check=False,
        )
        self.assertEqual(result.returncode, 3, result.stderr)
        receipt = json.loads(result.stdout)
        self.assertEqual(receipt["launcher_reference"], "REFERENCE_DIFFERS")
        self.assertEqual(receipt["worker_reference"], "NOT_FOUND")
        self.assertFalse(receipt["reservation_activation"])
        self.assertFalse(receipt["admission_proof"])
        self.assertEqual(receipt.pop("snapshot_sha256"), runner.access.digest(receipt))
        self.assertFalse(Path("wrong-side-effect").exists())
