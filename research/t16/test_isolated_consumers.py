"""Synthetic only. Exercise the original consumer bodies inside Linux namespaces."""

from datetime import timedelta
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import sysconfig
from tempfile import TemporaryDirectory
from threading import Thread
import unittest

from research.t16 import forward_cohort_guard as cohort
from research.t16 import isolated_consumers as integration
from research.t16 import test_label_boundary_linux as linux

ROOT = Path(__file__).resolve().parents[2]
R13_BLOBS = {
    "kb3_r13_shadow_cycle": "b121eecb0d10b713a53925da246bc81d33495599",
    "kb3_r13_shadow_start": "c14b76b224158700cd00370819d29003848ddf61",
    "kb3_r13_received_review": "9f9487d1a78964c7f7fbd176c3fc712fbd399895",
    "kb3_r13_protocol_intake": "c9892df6d0ada0e7a1dfb8dbe5e5686d5ca8c106",
    "kb3_r13_multileague_preflight": "2b7ab29b04588079e3a9afc1e697558f74a89486",
}
PROBE = r"""
import importlib, inspect, json, os, socket, sqlite3, sys
sys.path[:0] = ["/code", "/deps"]
from research.t16 import isolated_consumers as gate
job = json.load(sys.stdin)

def invoke(point, ids, records=()):
    mod, symbol = point.split(":")
    f = importlib.import_module(mod)
    for name in symbol.split("."):
        f = getattr(f, name)
    args = [None for p in inspect.signature(f).parameters.values()
            if p.default is p.empty and p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)]
    kwargs = {p.name: None for p in inspect.signature(f).parameters.values()
              if p.default is p.empty and p.kind == p.KEYWORD_ONLY}
    if point in gate.NATIVE_INPUTS:
        argument = gate.NATIVE_INPUTS[point][0]
        if argument in kwargs:
            kwargs[argument] = records
        else:
            args[list(inspect.signature(f).parameters).index(argument)] = records
    hit = []
    def trace(frame, event, arg):
        if event == "line" and frame.f_code is f.__code__:
            hit.append(frame.f_lineno)
            if len(hit) == 3:
                raise RuntimeError("ORIGINAL_BODY_REACHED")
        return trace
    try:
        with gate.work_order({point: ids}):
            sys.settrace(trace)
            f(*args, **kwargs)
    except (gate.IsolationDenied, RuntimeError) as err:
        return str(err)
    finally:
        sys.settrace(None)
    raise AssertionError("MISSING_CHECKPOINT")

def try_open(path):
    try:
        with open(path, "rb"):
            return False
    except (FileNotFoundError, PermissionError):
        return True

def read_labels(point, ids):
    try:
        return gate.broker_request(point, ids, operation="labels")
    except gate.IsolationDenied as err:
        return {"error": str(err)}

def real_read(point, ids):
    from datetime import datetime
    from scripts import kb3_v3r_forward_shadow as v3r
    from src import kb3_step16_m0_720_eight_forward as m0

    with gate.work_order({point: ids}):
        if point.endswith(":source_observations"):
            rows, late = v3r.source_observations(source_db="/tmp/approved.sqlite",
                                                 cutoff=datetime.fromisoformat(job["now"]))
            return {"observations": len(rows), "late": late}
        original = job["freeze_body"]
        record = original | {"forecast_sha256": m0.hashobj(original)}
        return list(m0.freeze_sqlite("/tmp/approved.sqlite", [record], param_sha="p", manifest_sha="m",
                                    now=datetime.fromisoformat(job["now"])))

out = {"hidden": [try_open(path) for path in job["hidden"]],
       "network": socket.if_nameindex(),
       "namespaces": [os.readlink("/proc/self/ns/" + n) for n in ("mnt", "pid", "net", "user")],
       "checks": [invoke(*check) for check in job["checks"]],
       "labels": [read_labels(p, ids) for p, ids in job.get("labels", [])]}
if "real" in job:
    out["real"] = real_read(*job["real"])
print(json.dumps(out))
"""


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args])


def source_blobs():
    """Only importable Python from the pinned tree, never tracked data or Git metadata."""
    for entry in git("ls-tree", "-r", integration.BASE, "src", "scripts").decode().splitlines():
        details, name = entry.split("\t")
        mode, _, oid = details.split()
        if mode in {"100644", "100755"} and name.endswith(".py"):
            path = ROOT / name
            raw = path.read_bytes()
            if hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest() != oid:
                raise ValueError(f"SOURCE_CHECKOUT_DRIFT {name}")
            yield name[:-3].replace("/", "."), raw


def r13_source():
    supplied = os.environ.get("KB3_R13_PINNED_SOURCE")
    if not supplied:
        try:
            return {module: git("show", f"{integration.R13_BASE}:scripts/{module}.py")
                    for module in R13_BLOBS}
        except subprocess.CalledProcessError:
            return {}
    return {module: (Path(supplied) / "scripts" / (module + ".py")).read_bytes() for module in R13_BLOBS}


class RealConsumerTests(unittest.TestCase):
    fetch = linux.LinuxBoundaryTests.fetch
    label_socket = linux.LinuxBoundaryTests.endpoint

    @classmethod
    def setUpClass(cls):
        linux.LinuxBoundaryTests.setUpClass()
        cls.code = Path(cls.enterClassContext(TemporaryDirectory(prefix="t164-code-")))
        cls.source_pins = {}
        for module, raw in source_blobs():
            cls.source_pins[module] = integration.stage_source(
                cls.code, module, raw, hashlib.sha256(raw).hexdigest())
        cls.r13_copy = r13_source()
        for module, raw in cls.r13_copy.items():
            oid = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
            if oid != R13_BLOBS[module]:
                raise ValueError(f"R13_SOURCE_BLOB_DRIFT {module}")
            full = "scripts." + module
            cls.source_pins[full] = integration.stage_source(
                cls.code, full, raw, hashlib.sha256(raw).hexdigest())
        for module in set(integration.ROUTES) - set(cls.source_pins):
            if module != "scripts.kb3_r13_shadow_cycle":
                raise ValueError(f"CONSUMER_SOURCE_MISSING {module}")
        raw = Path(integration.__file__).read_bytes()
        integration.stage_source(cls.code, "research.t16.isolated_consumers", raw, hashlib.sha256(raw).hexdigest())
        cls.entrypoint_pins = {role: cohort.sha([role, cls.source_pins, hashlib.sha256(raw).hexdigest(),
                                               linux.sandbox(), "source-only+socket+synthetic-only"])
                               for roles in integration.ROLES_AT.values() for role in roles}

    def setUp(self):
        self.outside_view = linux.match("m_synthetic_outside_allowed_view")
        self.extra_rows = (self.outside_view,)
        linux.LinuxBoundaryTests.setUp(self)
        self.hidden = [self.raw, self.head, self.export, self.holdout_store, self.eng_store]
        for name in ("database.sqlite", "database.sqlite-wal", "database.sqlite-shm",
                     "backup.sqlite", "features-history.json", "settlement-export.ndjson"):
            path = self.store / name
            path.write_text("synthetic private data")
            self.hidden.append(path)
        self.hidden.extend((ROOT / ".git", ROOT / "data", self.routes / "TRAIN80", self.routes / "EVAL100"))

    def endpoint(self, role, points, *, scoped_id=None, candidates=None):
        path = self.routes / (role + "-consumer")
        scopes = {p: (scoped_id or self.ordinary["forecast_id"],) for p in points}
        self.label_socket("TRAIN80")
        self.label_socket("EVAL100")
        self.cross_provider_alias = cohort.sha("synthetic-external-id-with-confirmed-crosswalk")
        catalog = self.catalog | {self.cross_provider_alias: self.train_row}
        server = self.stack.enter_context(integration.ConsumerEndpoint(
            path, role=role, pin=self.entrypoint_pins[role], scopes=scopes, catalog=catalog,
            admission=self.admission, clock=lambda: self.now, lock=self.lock, fetch=self.fetch,
            label_points=(p for p in points if p.endswith(":eligible_settlements")
                          or p in (integration.TRAIN_LABELS, integration.EVAL_LABELS)),
            eval_candidates=candidates))
        worker = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})
        worker.start()
        self.stack.callback(worker.join)
        self.stack.callback(server.shutdown)
        return path

    def worker(self, route, checks, *, extra=None, db=None):
        hidden = [str(p) for p in self.hidden] + ["/proc/1/root" + str(p) for p in self.hidden]
        hidden += ["/code/.git/config", "/code/data/forward_m0_720_eight/kb3_forward_eight.sqlite"]
        interpreter = str(Path(sys.executable).resolve())
        base = str(Path(sys.base_prefix).resolve())
        deps = sysconfig.get_path("purelib")
        command = [*linux.sandbox(), "--ro-bind", base, base,
                   "--ro-bind", deps, "/deps", "--ro-bind", str(self.code), "/code",
                   "--tmpfs", "/tmp"]
        if route:
            command += ["--ro-bind", str(route), integration.SOCKET]
        if db:
            bind = "--bind" if db.stat().st_size == 0 else "--ro-bind"
            command += [bind, str(db), "/tmp/approved.sqlite"]
        result = subprocess.run([*command, interpreter, "-I", "-B", "-c", PROBE],
                                input=json.dumps({"hidden": hidden, "checks": checks,
                                                  "now": self.now.isoformat(), **(extra or {})}),
                                capture_output=True, text=True, timeout=50)
        self.assertEqual(result.returncode, 0, result.stderr)
        body = json.loads(result.stdout)
        self.assertEqual(body["hidden"], [True] * len(hidden))
        self.assertEqual([name for _, name in body["network"]], ["lo"])
        for namespace, identifier in zip(("mnt", "pid", "net", "user"), body["namespaces"], strict=True):
            self.assertNotEqual(identifier, os.readlink(f"/proc/self/ns/{namespace}"))
        return body

    def check_role(self, role, *, prefix=None):
        ordinary = self.ordinary["forecast_id"]
        points = [p for p, roles in integration.ROLES_AT.items() if role in roles
                  and (p.startswith(prefix) if prefix else not p.startswith("scripts.kb3_r13_shadow_cycle:"))]
        self.assertTrue(points)
        endpoint = self.endpoint(role, points)
        requests = (([ordinary], "ORIGINAL_BODY_REACHED"),
                    ([self.train_row["forecast_id"]], "RESERVED_FIXTURE_CONFLICT"),
                    ([self.train_alias["forecast_id"]], "RESERVED_FIXTURE_CONFLICT"),
                    ([self.cross_provider_alias], "RESERVED_FIXTURE_CONFLICT"),
                    ([self.eval_row["forecast_id"]], "RESERVED_FIXTURE_CONFLICT"),
                    ([self.protected["forecast_id"]], "PROTECTED_OR_PREVIOUSLY_USED_MATCH"),
                    ([self.eng], "UNKNOWN_FIXTURE"),
                    ([self.outside_view["forecast_id"]], "CONSUMER_VIEW_SCOPE"),
                    ([ordinary, self.train_alias["forecast_id"]], "RESERVED_FIXTURE_CONFLICT"))
        checks = [(p, ids) for p in points for ids, _ in requests]
        got = self.worker(endpoint, checks)
        self.assertEqual(got["checks"], [expected for _ in points for _, expected in requests])
        self.assertEqual(self.loaded, [])

    def test_m0(self):
        self.check_role("M0_CALIBRATION")

    def test_legacy_m0(self):
        self.check_role("M0_LEGACY")

    def test_holdout_postfit(self):
        self.check_role("HOLDOUT50_POSTFIT")

    def test_step17_challengers(self):
        self.check_role("STEP17_FORWARD_COMPARISON")

    def test_step17_xg(self):
        self.check_role("STEP17_NATIVE_XG")

    def test_p1(self):
        self.check_role("P1_SHADOW")

    def test_v3r(self):
        self.check_role("V3R_SHADOW")

    def test_201_train(self):
        self.check_role("OPERATIONAL_REGISTRY_TRAIN")

    def test_201_evaluate(self):
        self.check_role("OPERATIONAL_REGISTRY_EVALUATION")

    def test_p0(self):
        self.check_role("P0")

    def test_r13_backfill(self):
        self.check_role("R13")

    def test_r13_cycle(self):
        if not self.r13_copy:
            self.skipTest("R13 revision not available locally")
        self.check_role("R13", prefix="scripts.kb3_r13_shadow_cycle:")

    def test_other_market_research_and_eng_denial(self):
        self.check_role("OTHER_RESEARCH_TRAIN_OR_EVAL")

    def test_default_deny_missing_scope_and_socket(self):
        point = "src.kb3_step16_m0_720_eight_forward:collect_receipts"
        got = self.worker(None, [(point, []), (point, [self.ordinary["forecast_id"]])])
        self.assertEqual(got["checks"], ["MISSING_WORK_SCOPE", "BROKER_UNAVAILABLE"])

    def test_broker_loader_only_after_authorization_and_rejects_stale_head(self):
        point = "src.kb3_step16_m0_720_calibration:eligible_settlements"
        freeze = "src.kb3_step16_m0_720_eight_forward:freeze_sqlite"
        endpoint = self.endpoint("M0_CALIBRATION", [point, freeze])
        ordinary, reserved = self.ordinary["forecast_id"], self.train_alias["forecast_id"]
        got = self.worker(endpoint, [], extra={"labels": [(point, [ordinary, reserved]), (point, [ordinary]),
                                                         (freeze, [ordinary])]})
        self.assertEqual(got["labels"], [{"error": "RESERVED_FIXTURE_CONFLICT"}, {"labels": {ordinary: "2"}},
                                         {"error": "CONSUMER_LABELS_NOT_ALLOWED"}])
        with self.lock:
            self.head.write_text("0" * 64)
        got = self.worker(endpoint, [(freeze, [ordinary])], extra={"labels": [(point, [ordinary])]})
        self.assertEqual(got["checks"], ["ISOLATION_HEAD_CHANGED"])
        self.assertEqual(got["labels"], [{"error": "ISOLATION_HEAD_CHANGED"}])
        self.assertEqual(self.loaded, [(ordinary,)])

    def test_train_and_eval_use_exact_scope_and_bound_candidate(self):
        train, evaluation = self.train_row["forecast_id"], self.eval_row["forecast_id"]
        tr, ev = integration.TRAIN_LABELS, integration.EVAL_LABELS
        route = self.endpoint("TRAIN80", [tr], scoped_id=train)
        got = self.worker(route, [], extra={"labels": [(tr, [train]), (tr, [evaluation]), (ev, [evaluation])]})
        self.assertEqual(got["labels"], [{"labels": {train: "1"}}, {"error": "NOT_IN_REQUESTED_PHASE"},
                                         {"error": "UNREGISTERED_CONSUMER_POINT"}])
        route = self.endpoint("EVAL100", [ev], scoped_id=evaluation)
        got = self.worker(route, [], extra={"labels": [(ev, [evaluation])]})
        self.assertEqual(got["labels"], [{"error": "EVAL_CONSUMER_CANDIDATE_PIN"}])
        route.rename(route.with_name("wrong-candidate.sock"))
        route = self.endpoint("EVAL100", [ev], scoped_id=evaluation, candidates={"FRA": linux.SHA})
        got = self.worker(route, [], extra={"labels": [(ev, [evaluation]), (ev, [train])]})
        self.assertEqual(got["labels"], [{"labels": {evaluation: "X"}}, {"error": "NOT_IN_REQUESTED_PHASE"}])
        self.assertEqual(self.loaded, [(train,), (evaluation,)])

    def test_real_v3r_reads_only_synthetic_scoped_db(self):
        import sqlite3

        point = "scripts.kb3_v3r_forward_shadow:source_observations"
        db = self.root / "approved.sqlite"
        row = self.ordinary
        with sqlite3.connect(db) as cn:
            cn.execute("""CREATE TABLE observations (scope,match_id,kickoff_utc,home_team_id,away_team_id,
                source_observed_at_utc,stat_items_json,xg_status,xg_home,xg_away)""")
            cn.execute("INSERT INTO observations VALUES(?,?,?,?,?,?,?,?,?,?)",
                       (row["league"], row["native_match_id"], row["kickoff_utc"], "t_synthetic_home",
                        "t_synthetic_away", (self.now - timedelta(days=1)).isoformat().replace("+00:00", "Z"),
                        "{}", "synthetic", 0.7, 0.3))
        got = self.worker(self.endpoint("V3R_SHADOW", [point]), [], db=db,
                          extra={"real": (point, [row["forecast_id"]])})
        self.assertEqual(got["real"], {"observations": 1, "late": 0})

    def test_real_m0_freeze_opens_only_synthetic_database(self):
        import sqlite3

        point = "src.kb3_step16_m0_720_eight_forward:freeze_sqlite"
        db = self.root / "approved.sqlite"
        db.touch()
        endpoint = self.endpoint("M0_CALIBRATION", [point])
        ordinary = self.ordinary
        reserved_payload = {"league_country": self.train_row["league"],
                            "provider_match_id": self.train_row["native_match_id"]}
        got = self.worker(endpoint, [(point, [ordinary["forecast_id"]], [reserved_payload])], db=db)
        self.assertEqual(got["checks"], ["CONSUMER_INPUT_IDENTITY_OUTSIDE_VIEW"])
        self.assertEqual(db.stat().st_size, 0)
        freeze = {"model_version": "M0_ELO_POISSON_RESEARCH_720TRAIN_V1",
                  "league_country": ordinary["league"], "provider_match_id": ordinary["native_match_id"],
                  "home_team_id": "t_synthetic_home", "away_team_id": "t_synthetic_away",
                  "kickoff_utc": (self.now + timedelta(days=1)).isoformat(),
                  "generated_at_utc": self.now.isoformat(), "params_sha256": "p",
                  "manifest_sha256": "m", "source_chain_sha256": linux.SHA}
        got = self.worker(endpoint, [], db=db,
                          extra={"real": (point, [ordinary["forecast_id"]]), "freeze_body": freeze})
        self.assertEqual(got["real"], [1, 1])
        with sqlite3.connect(db) as cn:
            self.assertEqual(cn.execute("SELECT league,native_match_id FROM forecasts").fetchall(),
                             [(ordinary["league"], ordinary["native_match_id"])])

    def test_copy_rejects_modified_source_without_output(self):
        with TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError, "CONSUMER_SOURCE_DRIFT"):
                integration.stage_source(tmp, "src.kb3_p1_shadow_live_gate", b"pass", "0" * 64)
            self.assertEqual(list(Path(tmp).iterdir()), [])


if __name__ == "__main__":
    unittest.main()
