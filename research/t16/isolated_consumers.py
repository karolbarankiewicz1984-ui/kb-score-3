"""Install fail-closed checkpoints in copies of the pinned KB3 research consumers.

The caller supplies a closed, metadata-only work order covering the target and
all of its inputs, including predecessors. Only a trusted launcher may choose
the socket, work order, pinned sources, and the scoped input mounts. Unscoped
provider clients, databases, exports and caches cannot be mounted. This module
is used by the synthetic acceptance harness, never imported by a deployed path.
"""

import ast
from contextlib import contextmanager
from contextvars import ContextVar
from hashlib import sha256
import json
from pathlib import Path
import socket
import socketserver
from types import MappingProxyType

BASE = "81de2d2a422345a6467f688914f7c40901127131"
R13_BASE = "5a53ee364d81d228243b444db399519e1db5656c"
SOCKET = "/run/kb3/consumer.sock"
# The key is the qualified symbol in the real source. The authorization is
# inserted before its existing body without altering the existing guards.
ROUTES = {
    "scripts.step16_m0_720_eight_run": {"main": "M0_CALIBRATION"},
    "src.kb3_step16_m0_720_eight_forward": dict.fromkeys(
        ("run", "collect_receipts", "make_forecasts", "freeze_sqlite", "settle_sqlite"), "M0_CALIBRATION"),
    "src.kb3_step16_m0_720_calibration": {
        "eligible_settlements": "M0_CALIBRATION OPERATIONAL_REGISTRY_TRAIN OPERATIONAL_REGISTRY_EVALUATION",
        "calibrate_if_eligible": "M0_CALIBRATION",
    },
    "scripts.step14_m0_postmatch_real": {"run": "M0_LEGACY"},
    "scripts.step14_three_league_pitchapi_daily_asof": {"capture": "M0_LEGACY"},
    "src.kb3_m0_shadow_settlement": {"settle": "M0_LEGACY"},
    "src.kb3_m0_shadow_1x2_live_freeze": {"freeze": "M0_LEGACY"},
    "scripts.kb3_m0_storage": {"stage": "M0_LEGACY"},
    "scripts.kb3_review_postfit_readonly": dict.fromkeys(
        ("source_rows", "post_holdout_followup", "replay_step17_comparison", "review"), "HOLDOUT50_POSTFIT"),
    "src.kb3_step17_forward_challengers": {"Challengers.records": "STEP17_FORWARD_COMPARISON",
                                         "freeze_new_challengers": "STEP17_FORWARD_COMPARISON"},
    "scripts.step17_offline_three_engine_audit": {"assess": "STEP17_FORWARD_COMPARISON"},
    "scripts.step17_native_xg_eight_run": {"main": "STEP17_NATIVE_XG"},
    "src.kb3_step17_xg_capture": dict.fromkeys(
        ("run", "rank_sources", "store_samples", "future_xg_coverage", "missing_last5_predecessor_ids",
         "settlement_picks"), "STEP17_NATIVE_XG"),
    "scripts.step17_xg5_research_ablation": {"load_examples": "STEP17_NATIVE_XG", "run": "STEP17_NATIVE_XG"},
    "scripts.step17_xg_model_gate_report": {"main": "STEP17_NATIVE_XG"},
    "src.kb3_p1_shadow_live_gate": {"load_opted_shadow": "P1_SHADOW"},
    "src.kb3_p1_prospective_shadow_six_v1": dict.fromkeys(("ShadowSix.records", "freeze_only_new_m0"), "P1_SHADOW"),
    "scripts.kb3_p1_prospective_six_train": {"run": "P1_SHADOW"},
    "scripts.kb3_p1_retro_catboost_1007_376": dict.fromkeys(
        ("load_sets", "build_features_without_target_label"), "P1_SHADOW V3R_SHADOW"),
    "scripts.kb3_p1_historical_eligibility_split": {
        "assess": "P1_SHADOW V3R_SHADOW", "write_report": "P1_SHADOW"},
    "scripts.kb3_v3r_forward_shadow": dict.fromkeys(
        ("run_live", "verified_m0_candidates", "source_observations", "current_listings",
         "record_for", "train_or_load"), "V3R_SHADOW"),
    "scripts.kb3_v3r_walkforward": {"run": "V3R_SHADOW"},
    "scripts.kb3_operational_cycle": {"main": "OPERATIONAL_REGISTRY_TRAIN OPERATIONAL_REGISTRY_EVALUATION"},
    "scripts.kb3_operational_inputs": {"snapshot": "OPERATIONAL_REGISTRY_TRAIN OPERATIONAL_REGISTRY_EVALUATION"},
    "src.kb3_operational_registry": {
        "train": "OPERATIONAL_REGISTRY_TRAIN",
        **dict.fromkeys(("freeze", "settle", "evaluate"), "OPERATIONAL_REGISTRY_EVALUATION"),
    },
    "scripts.kb3_operational_publication": {"report": "OPERATIONAL_REGISTRY_EVALUATION"},
    "scripts.kb3_operational_markets": {"packet": "OPERATIONAL_REGISTRY_EVALUATION"},
    "scripts.kb3_p2_native_owner_cycle": dict.fromkeys(
        ("cycle", "frozen_rows", "validated_pairs", "inspect_state"), "P0"),
    "scripts.kb3_r13_shadow_cycle": dict.fromkeys(
        ("load_observations", "publish_next", "reconcile", "copy_verified_cache"), "R13"),
    "scripts.kb3_r13_backfill_once": {"prepare_plan": "R13", "collect": "R13"},
    "src.kb3_test_market_ledger_v1": dict.fromkeys(
        ("make_market_freeze", "settle_market_freeze"), "OTHER_RESEARCH_TRAIN_OR_EVAL"),
}
ROLES_AT = {f"{module}:{symbol}": frozenset(roles.split())
            for module, methods in ROUTES.items() for symbol, roles in methods.items()}
# These sinks already carry fixture identity. Check it against the same
# approved view, in addition to the job's declared target and predecessor scope.
NATIVE_INPUTS = {
    "src.kb3_step16_m0_720_eight_forward:freeze_sqlite": ("items", "league_country", "provider_match_id"),
    "src.kb3_step17_xg_capture:store_samples": ("samples", "country", "provider_match_id"),
    "scripts.kb3_v3r_forward_shadow:current_listings": ("targets", "league", "mid"),
}
TRAIN_LABELS = "research.t16:TRAIN80"
EVAL_LABELS = "research.t16:EVAL100"
ROLES_AT.update({TRAIN_LABELS: frozenset({"TRAIN80"}), EVAL_LABELS: frozenset({"EVAL100"})})
_WORK = ContextVar("t16_scoped_consumer_work")


class IsolationDenied(ValueError):
    """The entire scoped operation must stop."""


@contextmanager
def work_order(scopes):
    token = _WORK.set({point: tuple(ids) for point, ids in scopes.items()})
    try:
        yield
    finally:
        _WORK.reset(token)


def broker_request(point, ids, *, operation="check", native_keys=None):
    """Read an authorization or an exact label view from the mounted endpoint."""
    try:
        with socket.socket(socket.AF_UNIX) as channel:
            channel.settimeout(4)
            channel.connect(SOCKET)
            payload = {"point": point, "ids": list(ids), "operation": operation}
            if native_keys is not None:
                payload["native_keys"] = native_keys
            channel.sendall(json.dumps(payload).encode() + b"\n")
            with channel.makefile("rb") as stream:
                response = json.loads(stream.readline(65537))
    except (OSError, ValueError):
        raise IsolationDenied("BROKER_UNAVAILABLE") from None
    if isinstance(response, dict) and set(response) == {"error"}:
        raise IsolationDenied(response["error"])
    return response


def checkpoint(point, records=None):
    scopes = _WORK.get({})
    if not scopes.get(point):
        raise IsolationDenied("MISSING_WORK_SCOPE")
    native_keys = None
    if point in NATIVE_INPUTS:
        _, league, native = NATIVE_INPUTS[point]
        if not isinstance(records, (list, tuple)):
            raise IsolationDenied("CONSUMER_NATIVE_BATCH_REQUIRED")
        try:
            native_keys = sorted({(row[league], row[native]) for row in records})
        except (KeyError, TypeError):
            raise IsolationDenied("CONSUMER_NATIVE_BATCH_REQUIRED") from None
    if broker_request(point, scopes[point], native_keys=native_keys) != {"allowed": True}:
        raise IsolationDenied("BROKER_PROTOCOL")


def isolated_source(module, source):
    """Return original source plus checkpoints, preserving normal imports and code paths."""
    methods = ROUTES.get(module)
    if not methods:
        return source
    tree = ast.parse(source)
    offsets = []
    remaining = set(methods)
    definitions = [(node.name, node) for node in tree.body if isinstance(node, ast.FunctionDef)]
    definitions += [(f"{cls.name}.{node.name}", node)
                    for cls in tree.body if isinstance(cls, ast.ClassDef)
                    for node in cls.body if isinstance(node, ast.FunctionDef)]
    for symbol, node in definitions:
        if symbol not in remaining:
            continue
        remaining.remove(symbol)
        first = node.body[0]
        if (isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant)
                and isinstance(first.value.value, str)):
            first = node.body[1]
        if first.lineno == node.lineno:
            raise ValueError(f"CONSUMER_UNSUPPORTED_INLINE_BODY {module}:{symbol}")
        point = f"{module}:{symbol}"
        argument = ", " + NATIVE_INPUTS[point][0] if point in NATIVE_INPUTS else ""
        guard = (" " * first.col_offset
                 + "from research.t16.isolated_consumers import checkpoint as _t16_checkpoint\n"
                 + " " * first.col_offset + f"_t16_checkpoint({point!r}{argument})\n")
        offsets.append((first.lineno - 1, guard))
    if remaining:
        raise ValueError(f"CONSUMER_SYMBOL_DRIFT {module}:{','.join(sorted(remaining))}")
    lines = source.splitlines(keepends=True)
    for offset, guard in sorted(offsets, reverse=True):
        lines.insert(offset, guard)
    result = "".join(lines)
    compile(result, module, "exec")
    return result


def stage_source(destination, module, source, expected_sha256):
    """Install a fresh copy from verified source bytes and return its resulting pin."""
    if sha256(source).hexdigest() != expected_sha256:
        raise ValueError(f"CONSUMER_SOURCE_DRIFT {module}")
    raw = isolated_source(module, source.decode()).encode()
    file_path = Path(destination).joinpath(*module.split(".")).with_suffix(".py")
    file_path.parent.mkdir(parents=True, exist_ok=True)
    with file_path.open("xb") as out:
        out.write(raw)
    return sha256(raw).hexdigest()


class ConsumerEndpoint(socketserver.UnixStreamServer):
    """Serve one launcher-owned role and a fixed input scope for each checkpoint."""

    def __init__(self, path, *, role, pin, scopes, catalog, admission, clock, lock,
                 fetch, label_points=(), eval_candidates=None):
        scopes = {point: frozenset(ids) for point, ids in scopes.items()}
        label_points = frozenset(label_points)
        if (not scopes or not label_points <= scopes.keys()
                or any(not ids or role not in ROLES_AT.get(point, ())
                       for point, ids in scopes.items())):
            raise IsolationDenied("CONSUMER_ENDPOINT_SCOPE")
        self.role, self.pin = role, pin
        self.scopes = MappingProxyType(scopes)
        # Alternate IDs may point to a canonical row, based on a trusted
        # crosswalk. The client never supplies the row, internal ID or role.
        self.catalog = MappingProxyType({fid: MappingProxyType(dict(row)) for fid, row in catalog.items()})
        self.admission, self.clock, self.lock = admission, clock, lock
        self.fetch, self.label_points = fetch, label_points
        self.eval_candidates = MappingProxyType(dict(eval_candidates or {}))
        super().__init__(str(path), ConsumerRequest)


class ConsumerRequest(socketserver.StreamRequestHandler):
    """The server, never the request, specifies the role, view and entrypoint pin."""

    def handle(self):
        from research.t16 import forward_cohort_guard as cohort
        from research.t16.owner_attestation import read_json

        self.request.settimeout(4)
        endpoint = self.server
        try:
            request = read_json(self.rfile.readline(32769))
            if (not isinstance(request, dict) or not {"point", "ids", "operation"} <= request.keys()
                    or request.keys() - {"point", "ids", "operation", "native_keys"}):
                raise IsolationDenied("BROKER_REQUEST_SCOPE")
            point, ids, operation = request["point"], request["ids"], request["operation"]
            if (not isinstance(point, str) or not isinstance(ids, list)
                    or not 1 <= len(ids) <= 256 or any(not cohort.digest(fid) for fid in ids)
                    or len(ids) != len(set(ids)) or operation not in ("check", "labels")):
                raise IsolationDenied("BROKER_REQUEST_SCOPE")
            with endpoint.lock:
                if endpoint.role not in ROLES_AT.get(point, ()) or point not in endpoint.scopes:
                    raise IsolationDenied("UNREGISTERED_CONSUMER_POINT")
                if any(fid not in endpoint.catalog for fid in ids):
                    raise IsolationDenied("UNKNOWN_FIXTURE")
                rows = [endpoint.catalog[fid] for fid in ids]
                now = endpoint.clock()
                approved = endpoint.admission.authorize(endpoint.role, rows, entrypoint_sha256=endpoint.pin, now=now)
                if frozenset(approved) != endpoint.scopes[point]:
                    raise IsolationDenied("CONSUMER_VIEW_SCOPE")
                if operation == "check" and point in NATIVE_INPUTS:
                    native_keys = request.get("native_keys")
                    verified = {(row["league"], row["native_match_id"]) for row in rows}
                    if (not isinstance(native_keys, list)
                            or any(not isinstance(key, list) or len(key) != 2 or
                                   not all(isinstance(part, str) for part in key) or tuple(key) not in verified
                                   for key in native_keys)):
                        raise IsolationDenied("CONSUMER_INPUT_IDENTITY_OUTSIDE_VIEW")
                response = {"allowed": True}
                if operation == "labels":
                    if point not in endpoint.label_points:
                        raise IsolationDenied("CONSUMER_LABELS_NOT_ALLOWED")
                    if endpoint.role == "EVAL100" and any(
                            not endpoint.eval_candidates.get(row["league"])
                            or endpoint.eval_candidates[row["league"]]
                            != endpoint.admission._candidates.get(row["league"]) for row in rows):
                        raise IsolationDenied("EVAL_CONSUMER_CANDIDATE_PIN")
                    response = {"labels": endpoint.admission.read(
                        endpoint.role, rows, entrypoint_sha256=endpoint.pin, now=now, fetch_exact=endpoint.fetch)}
                self.reply(response)
                return
        except ValueError as exc:
            code = str(exc)
            self.reply({"error": code if code.isascii() and code.replace("_", "").isupper()
                        and code.replace("_", "").isalpha() else "BROKER_REQUEST_REJECTED"})
        except (OSError, TypeError, KeyError):
            self.reply({"error": "BROKER_REQUEST_REJECTED"})

    def reply(self, body):
        try:
            self.wfile.write(json.dumps(body).encode() + b"\n")
        except OSError:
            # There is no alternate route when the caller disconnects.
            return
