import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from research.t16 import p0_r13_live_access as runner


REF = "bf0b2c941db6339c798f204c3e9452a02219cdc5"
SECRET = "SYNTHETIC_PRIVATE_SENTINEL"


class LiveAccessTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def test_detects_real_synthetic_process_and_open_db_without_content(self):
        checkout = self.root / "checkout"
        script = checkout / "scripts" / "kb3_r13_shadow_cycle.py"
        script.parent.mkdir(parents=True)
        script.write_text(
            "import os, socket, sys\n"
            "db = open(sys.argv[1], 'rb')\n"
            "sock = socket.socket(socket.AF_UNIX)\n"
            "print('READY', flush=True)\n"
            "sys.stdin.read()\n"
        )
        subprocess.run(["git", "init", "-q", checkout], check=True)
        subprocess.run(["git", "-C", checkout, "add", "scripts"], check=True)
        subprocess.run(["git", "-C", checkout, "-c", "user.name=Fixture",
                        "-c", "user.email=fixture@example.invalid", "commit", "-qm", "Synthetic"],
                       check=True)
        state = self.root / "KB3/private/r13-shadow-v1"
        state.mkdir(parents=True)
        store = state / f"{SECRET}.sqlite"
        store.write_text(SECRET)
        with subprocess.Popen([sys.executable, "-B", script, store, f"--inputs={SECRET}"],
                              env=os.environ | {"SYNTHETIC_TOKEN": SECRET},
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE) as child:
            try:
                self.assertEqual(child.stdout.readline(), b"READY\n")
                report = subprocess.run(
                    [sys.executable, "-I", "-B", runner.__file__, "--code-ref", REF,
                     "--r13-pid", str(child.pid)],
                    env=os.environ | {"HOME": str(self.root)}, capture_output=True, check=False,
                )
                self.assertIsNone(child.poll())
            finally:
                child.stdin.close()
                child.wait(timeout=5)
        self.assertEqual(report.returncode, 3, report.stderr)
        self.assertEqual(report.stderr, b"")
        self.assertNotIn(SECRET.encode(), report.stdout)
        self.assertNotIn(os.fsencode(self.root), report.stdout)
        data = json.loads(report.stdout)
        pin = data.pop("snapshot_sha256")
        self.assertEqual(pin, runner.digest(data))
        observed = data["live"]["roles"]["R13"]
        self.assertEqual(observed["processes"]["ENTRYPOINT_OR_CONFIG_BOUND"], 1)
        self.assertEqual(observed["descriptors"]["DATABASE.READ"], 1)
        self.assertEqual(observed["broker_boundary"], "DIRECT_DATA_PATH_DESCRIPTOR_OBSERVED")
        self.assertEqual(observed["state_inventory"]["counts"]["DATABASE"], 1)
        self.assertEqual(observed["socket_transports"]["UNIX"], 1)
        self.assertEqual(len(observed["source_pins"]), 1)
        self.assertTrue(all(value == "BLOCKED" for value in data["league_status"].values()))
        self.assertEqual(store.read_text(), SECRET)

    def test_discovers_descendants_and_keeps_unseen_pid(self):
        proc = self.root / "proc"
        proc.mkdir()
        for pid in (1, 2, 3):
            (proc / str(pid)).mkdir()
        table = {1: ((0, 10), ("P0", None, set())), 2: ((1, 20), (None, None, set())),
                 3: ((2, 30), (None, None, set()))}
        with patch.object(runner, "proc_identity", side_effect=lambda p: table[int(p.name)][0]):
            with patch.object(runner, "identify", side_effect=lambda p, _: table[int(p.name)][1]):
                _, seeds, tree, _ = runner.discover(proc, self.root / "config",
                                                    {"P0": set(), "R13": {4}})
        self.assertEqual(seeds, {"P0": {1}, "R13": {4}})
        self.assertEqual(tree, {"P0": {1, 2, 3}, "R13": {4}})

    def test_process_identity_change_is_rejected(self):
        with patch.object(runner, "proc_identity", return_value=(1, 20)):
            with self.assertRaisesRegex(ValueError, "PID_CHANGED"):
                runner.observation(self.root, (1, 10), None, {})

    def test_inventory_does_not_follow_links_or_protected_directories(self):
        (self.root / "ENG_TEST").mkdir()
        (self.root / "ENG_TEST/private.sqlite").touch()
        (self.root / "source-cache").mkdir()
        (self.root / "source-cache/archive.zip").touch()
        (self.root / "copy.sqlite-wal").touch()
        (self.root / "alias").symlink_to(self.root / "ENG_TEST", target_is_directory=True)
        inventory = runner.inventory(self.root)
        self.assertEqual(inventory["status"], "PARTIAL")
        self.assertEqual(inventory["counts"]["DATABASE_SIDECAR"], 1)
        self.assertEqual(inventory["counts"]["PROTECTED_PATH_SKIPPED"], 1)
        self.assertEqual(inventory["counts"]["SYMLINK_UNASSESSED"], 1)
        self.assertNotIn("DATABASE", inventory["counts"])
        self.assertEqual(runner.inventory(self.root, max_entries=1)["status"], "PARTIAL")

    def test_opaque_launches_and_module_entrypoints(self):
        self.assertEqual(runner.script_invocation(["sh", "-c", SECRET]), (None, []))
        self.assertEqual(
            runner.script_invocation(["python3", "-m", "scripts.kb3_p2_native_owner_cycle"]),
            ("scripts/kb3_p2_native_owner_cycle.py", []),
        )

    def test_projection_receipt_only_and_no_rebuild(self):
        kb3 = self.root / "KB3"
        self.assertEqual(runner.projection_report(kb3)["status"], "LOCAL_PROJECTION_UNAVAILABLE")
        self.assertFalse(kb3.exists())
        root = kb3 / "t16-4-r13-kickoff-research"
        root.mkdir(parents=True, mode=0o700)
        path = root / "retained-20261228-id-only-v1.json"
        body = {"schema": "KB3_T16_4_R13_KICKOFF_ID_ONLY_V1",
                "cache_before_utc": "2026-12-28T23:00:00Z", "export_sha256": "a" * 64, "cases": []}
        clock = "2026-12-28T12:00:00+00:00"
        position = 0
        for decision, num_matches in runner.EXPECTED_MATCHES.items():
            total = runner.EXPECTED_OCCURRENCES[decision]
            for i in range(num_matches):
                german = decision == "DOCUMENTED_KICKOFF_CHANGE" and i < 5
                size = 2 if german else 1
                if i == num_matches - 1:
                    size = total
                total -= size
                rows = [{"role": "SETTLED" if position + j < 22 else "HISTORY_FEATURE"}
                        for j in range(size)]
                position += size
                body["cases"].append({
                    "league": "GER" if german else "ESP", "native_id": SECRET + str(position),
                    "occurrences": rows, "clocks": {"R13_EXPORT": [clock]}, "evidence": [],
                    "chronology": {"status": decision, "revised_utc": clock if "DOCUMENTED" in decision else None},
                })
        envelope = {"body": body, "sha256": runner.digest(body)}
        path.write_text(json.dumps(envelope))
        path.chmod(0o600)
        report = runner.projection_report(kb3)
        self.assertEqual(report["status"], "LOCAL_PROJECTION_PIN_AND_RECEIPT_SCOPE_MATCH")
        self.assertEqual(report["esp_unresolved"]["SOURCE_CONFLICT"]["occurrences"], 12)
        self.assertEqual(report["esp_unresolved"]["INSUFFICIENT_EVIDENCE"]["matches"], 11)
        self.assertNotIn(SECRET, json.dumps(report))
        envelope["body"]["cases"][0]["league"] = "ESP"
        path.write_text(json.dumps(envelope))
        self.assertEqual(runner.projection_report(kb3)["status"], "LOCAL_PROJECTION_UNVERIFIED")

    def test_report_rejects_sensitive_arguments_and_blocks_writes_and_sockets(self):
        result = subprocess.run([sys.executable, "-I", "-B", runner.__file__, SECRET],
                                capture_output=True, check=False)
        self.assertEqual(result.returncode, 2)
        self.assertNotIn(SECRET.encode(), result.stdout + result.stderr)
        for event, args in [("socket.connect", (None, None)), ("open", ("a", "w", os.O_WRONLY)),
                            ("subprocess.Popen", ("/bin/sh", [], None, None))]:
            with self.assertRaises(PermissionError):
                runner.offline(event, args)


if __name__ == "__main__":
    unittest.main()
