"""Exercise the T16.4 read boundary with Linux namespaces and synthetic labels."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from datetime import timedelta
import json
import os
from pathlib import Path
import shutil
import socketserver
import subprocess
from tempfile import TemporaryDirectory
from threading import Event, RLock, Thread
import unittest

from cryptography.hazmat.primitives.asymmetric import rsa

from research.t16 import cohort_admission as gate
from research.t16 import forward_cohort_guard as cohort
from research.t16 import owner_attestation as attestation
from research.t16.test_cohort_admission import SHA, START, manifest, match, roster

SOCKET = "/run/kb3/labels.sock"
PROBE = r"""
import json, os, socket, sys
probe = json.load(sys.stdin)
blocked = []
for path in probe["denied_paths"]:
    try:
        with open(path, "rb"):
            pass
    except (FileNotFoundError, PermissionError):
        blocked.append(path)
replies = []
for request in probe["requests"]:
    try:
        with socket.socket(socket.AF_UNIX) as channel:
            channel.settimeout(4)
            channel.connect(request["path"])
            channel.sendall(json.dumps(request["body"]).encode() + b"\n")
            with channel.makefile("rb") as stream:
                replies.append(json.loads(stream.readline()))
    except (FileNotFoundError, PermissionError, ConnectionRefusedError):
        replies.append({"error": "SOCKET_DENIED"})
print(json.dumps({"blocked": blocked, "replies": replies,
                  "links": [name for _, name in socket.if_nameindex()],
                  "namespace_ids": [os.readlink("/proc/self/ns/" + n) for n in ("mnt", "pid", "net", "user")],
                  "cwd": os.getcwd(), "environment_keys": list(os.environ)}))
"""


def sandbox():
    return ["bwrap", "--unshare-user", "--unshare-all", "--disable-userns",
            "--die-with-parent", "--new-session", "--clearenv", "--chdir", "/", "--ro-bind", "/usr", "/usr",
            "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64",
            "--proc", "/proc", "--dev", "/dev"]


class LabelRequest(socketserver.StreamRequestHandler):
    def handle(self):
        self.request.settimeout(4)
        try:
            request = attestation.read_json(self.rfile.readline(4097))
            if (not isinstance(request, dict) or set(request) != {"ids"}
                    or not isinstance(request["ids"], list) or not 1 <= len(request["ids"]) <= 16
                    or any(not cohort.digest(fid) for fid in request["ids"])):
                raise ValueError("REQUEST_SCOPE")
            server = self.server
            with server.lock:
                rows = [server.catalog[fid] for fid in request["ids"]]
                now = server.now
                labels = server.admission.read(server.role, rows, entrypoint_sha256=cohort.sha(server.role),
                                               now=now, fetch_exact=server.fetch)
                self.wfile.write(json.dumps({"labels": labels}).encode() + b"\n")
                return
        except KeyError:
            error = "UNKNOWN_FIXTURE"
        except ValueError as exc:
            error = str(exc)
        self.wfile.write(json.dumps({"error": error}).encode() + b"\n")


class LinuxBoundaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        executable = shutil.which("bwrap")
        error = "bubblewrap or /usr/bin/python3 unavailable"
        if executable and Path("/usr/bin/python3").is_file():
            result = subprocess.run(
                [*sandbox(), "/usr/bin/python3", "-c", "pass"], capture_output=True, text=True, timeout=10,
            )
            if result.returncode == 0:
                return
            error = result.stderr.strip()
        if os.environ.get("KB3_REQUIRE_LINUX_ISOLATION") == "1":
            raise RuntimeError(error)
        raise unittest.SkipTest(error)

    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.stack = stack
        self.root = Path(stack.enter_context(TemporaryDirectory(prefix="t164-")))
        self.routes = self.root / "routes"
        self.routes.mkdir(mode=0o700)
        self.store = self.root / "store"
        self.store.mkdir(mode=0o700)
        self.lock = RLock()
        self.loaded = []
        self.before_load = lambda: None
        self.endpoints = {}

        train_rows = [match(f"m_synthetic_train_{index}") for index in range(80)]
        self.train_row = train_rows[0]
        self.train_alias = self.train_row | {"forecast_id": "c" * 64}
        parent = manifest(roster(train_rows, "TRAIN80"))
        freeze = START + timedelta(days=7)
        as_of = freeze + timedelta(days=1)
        self.now = as_of + timedelta(days=8)
        self.eval_row = match("m_synthetic_eval", kickoff=as_of + timedelta(days=4),
                              capture=as_of - timedelta(hours=5))
        self.ordinary = match("m_ordinary_non_reserved")
        self.protected = parent["protected_exclusions"]["HOLDOUT50"]["members"][0]
        self.eng = "f" * 64
        candidate = {"league": "FRA", "train_ids": [r["forecast_id"] for r in train_rows],
                     "train_classes": {"1": 40, "X": 20, "2": 20},
                     "last_train_result_observed_at_utc": (freeze - timedelta(days=1)).isoformat(),
                     "train_result_receipts_sha256": SHA, "candidate_sha256": SHA,
                     "candidate_host_frozen_at_utc": freeze.isoformat(), "candidate_host_receipt_sha256": SHA}
        active = manifest(roster([self.eval_row], "EVAL100"), as_of=as_of, parent=cohort.sha(parent),
                          candidates={"FRA": candidate})
        for document in (parent, active):
            for role, pin in getattr(self, "entrypoint_pins", {}).items():
                document["label_gates"][role]["entrypoint_sha256"] = pin
        active["previous_approval_sha256"] = cohort.sha(parent)
        self.head = self.store / "head"
        self.head.write_text(cohort.sha(active))
        labels = {self.train_row["forecast_id"]: "1", self.eval_row["forecast_id"]: "X",
                  self.ordinary["forecast_id"]: "2"}
        self.labels = self.store / "labels"
        self.labels.mkdir(mode=0o700)
        for fid, label in labels.items():
            (self.labels / fid).write_text(label)
        self.raw = self.labels / self.train_row["forecast_id"]
        self.holdout_store = self.store / "holdout50.json"
        self.holdout_store.write_text('{"synthetic": "excluded"}')
        self.export = self.store / "labels-cache.json"
        self.export.write_text(json.dumps(labels))
        self.eng_store = self.store / "eng-test.json"
        self.eng_store.write_text('{"synthetic": "excluded"}')
        snapshot = ([row | {"settled": True} for row in train_rows] + [self.eval_row, self.ordinary]
                    + list(getattr(self, "extra_rows", ())))
        key = rsa.generate_private_key(public_exponent=65537, key_size=3072)
        public = key.public_key()
        admission = gate.open_admission(
            attestation.sign(active, gate.DOMAIN, key, public), snapshot, snapshot_sha256=SHA,
            snapshot_as_of=as_of, now=self.now, current_head=self.head.read_text,
            previous_approvals=[attestation.sign(parent, gate.DOMAIN, key, public)], public=public,
        )
        self.admission = admission
        self.catalog = {r["forecast_id"]: r for r in [*snapshot, self.train_alias, self.protected]}

    def fetch(self, ids):
        self.loaded.append(ids)
        self.before_load()
        return {fid: (self.labels / fid).read_text() for fid in ids}

    def endpoint(self, role, *, now=None):
        if role not in self.endpoints:
            path = self.routes / role
            server = self.stack.enter_context(socketserver.UnixStreamServer(str(path), LabelRequest))
            server.role = role
            server.now = now or self.now
            server.lock = self.lock
            server.catalog = self.catalog
            server.admission = self.admission
            server.fetch = self.fetch
            worker = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})
            worker.start()
            self.stack.callback(worker.join)
            self.stack.callback(server.shutdown)
            self.endpoints[role] = path
        return self.endpoints[role]

    def probe(self, role, requests, *, now=None):
        hidden = [str(path) for path in (self.raw, self.head, self.export, self.holdout_store, self.eng_store)]
        hidden += ["/proc/1/root" + path for path in hidden]
        command = sandbox()
        if role:
            command += ["--ro-bind", str(self.endpoint(role, now=now)), SOCKET]
        run = subprocess.run([*command, "/usr/bin/python3", "-I", "-c", PROBE],
                             input=json.dumps({"denied_paths": hidden, "requests": requests}),
                             capture_output=True, text=True, timeout=12, check=True)
        report = json.loads(run.stdout)
        self.assertEqual(report["blocked"], hidden)
        self.assertEqual(report["links"], ["lo"])
        for namespace, identifier in zip(("mnt", "pid", "net", "user"), report["namespace_ids"], strict=True):
            self.assertNotEqual(identifier, os.readlink(f"/proc/self/ns/{namespace}"))
        self.assertEqual(report["cwd"], "/")
        self.assertEqual(set(report["environment_keys"]) - {"LC_CTYPE", "PWD"}, set())
        return report["replies"]

    @staticmethod
    def request(*ids, path=SOCKET, **body):
        return {"path": str(path), "body": {"ids": list(ids), **body}}

    def test_every_registered_competitor_uses_own_socket_and_cannot_read_reserved_or_protected(self):
        train_socket = self.endpoint("TRAIN80")
        for role in sorted(gate.CONSUMERS):
            with self.subTest(role=role):
                req = self.request
                ordinary = self.ordinary["forecast_id"]
                reserved = self.train_row["forecast_id"]
                alias = self.train_alias["forecast_id"]
                evaluation = self.eval_row["forecast_id"]
                protected = self.protected["forecast_id"]
                offset = len(self.loaded)
                replies = self.probe(role, [
                    req(ordinary), req(alias), req(ordinary, reserved), req(evaluation),
                    req(protected), req(self.eng), req(reserved, role="TRAIN80"),
                    req(reserved, path=train_socket),
                ])
                self.assertEqual(replies, [
                    {"labels": {ordinary: "2"}}, {"error": "RESERVED_FIXTURE_CONFLICT"},
                    {"error": "RESERVED_FIXTURE_CONFLICT"}, {"error": "RESERVED_FIXTURE_CONFLICT"},
                    {"error": "PROTECTED_OR_PREVIOUSLY_USED_MATCH"}, {"error": "UNKNOWN_FIXTURE"},
                    {"error": "REQUEST_SCOPE"}, {"error": "SOCKET_DENIED"},
                ])
                self.assertEqual(self.loaded[offset:], [(ordinary,)])

    def test_train_and_eval_have_separate_mounts_and_cannot_read_the_other_phase(self):
        train = self.train_row["forecast_id"]
        evaluation = self.eval_row["forecast_id"]
        routes = {role: self.endpoint(role) for role in gate.PHASES}
        for role, requested, other, other_role, label in [
            ("TRAIN80", train, evaluation, "EVAL100", "1"),
            ("EVAL100", evaluation, train, "TRAIN80", "X"),
        ]:
            with self.subTest(role=role):
                self.assertEqual(self.probe(role, [
                    self.request(requested), self.request(other), self.request(other, path=routes[other_role]),
                    self.request(self.protected["forecast_id"]), self.request(self.eng),
                ]), [
                    {"labels": {requested: label}}, {"error": "NOT_IN_REQUESTED_PHASE"},
                    {"error": "SOCKET_DENIED"}, {"error": "PROTECTED_OR_PREVIOUSLY_USED_MATCH"},
                    {"error": "UNKNOWN_FIXTURE"},
                ])
        self.assertEqual(self.loaded, [(train,), (evaluation,)])

    def test_unregistered_process_has_no_route_and_stale_or_immature_requests_are_denied(self):
        evaluation = self.eval_row["forecast_id"]
        route = self.endpoint("EVAL100", now=self.now - timedelta(days=5))
        self.assertEqual(self.probe(None, [self.request(evaluation), self.request(evaluation, path=route)]),
                         [{"error": "SOCKET_DENIED"}] * 2)
        self.assertEqual(self.probe("EVAL100", [self.request(evaluation)]),
                         [{"error": "COHORT_RESULT_NOT_MATURE"}])
        with self.lock:
            self.head.write_text("0" * 64)
        self.assertEqual(self.probe("EVAL100", [self.request(evaluation)]), [{"error": "ISOLATION_HEAD_CHANGED"}])
        self.assertEqual(self.loaded, [])


    def test_head_publication_waits_for_an_in_flight_response(self):
        entered, release, update_waiting, updated = (Event() for _ in range(4))

        def pause_at_read():
            entered.set()
            if not release.wait(5):
                raise ValueError("SYNTHETIC_READ_TIMED_OUT")

        def publish_head():
            update_waiting.set()
            with self.lock:
                self.head.write_text("0" * 64)
                updated.set()

        self.before_load = pause_at_read
        train = self.train_row["forecast_id"]
        self.endpoint("TRAIN80")
        with ThreadPoolExecutor(max_workers=2) as pool:
            in_flight = pool.submit(self.probe, "TRAIN80", [self.request(train)])
            try:
                self.assertTrue(entered.wait(5))
                update = pool.submit(publish_head)
                self.assertTrue(update_waiting.wait(5))
                self.assertFalse(updated.is_set())
            finally:
                release.set()
            self.assertEqual(in_flight.result(timeout=5), [{"labels": {train: "1"}}])
            update.result(timeout=5)
        self.assertTrue(updated.is_set())
        self.assertEqual(self.probe("TRAIN80", [self.request(train)]), [{"error": "ISOLATION_HEAD_CHANGED"}])
        self.assertEqual(self.loaded, [(train,)])


if __name__ == "__main__":
    unittest.main()
