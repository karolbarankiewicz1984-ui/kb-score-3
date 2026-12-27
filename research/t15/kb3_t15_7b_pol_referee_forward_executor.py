"""T15.7B prospective POL writer. Default CLI is read-only.

No live authorization ships with this version. Tests simulate the same writer
against temporary SQLite; no provider call or model code is exercised. Future
slot-specific owner approvals must be pinned in reviewed code. No auto retry.
"""
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from hashlib import sha256
import argparse
import fcntl
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import stat
import time

from scripts import kb3_soccer_data_collector as wire
from scripts import kb3_soccer_data_autorun as auto
import kb3_t15_7a_pol_referee_forward_plan as a

c, old, pre = a.c, a.old, a.pre
need = c.need
PLAN_SHA = "2ce68a4bf18a63813ce16bd05f39f4a7eba8e0b6417f427548ee0dfe8cfa0c03"
PLAN_D_REF = "f12fa636aae27e755874bfdc434ccc654e7e88f2ab5e3ad07a0a623457bf00a6"
D_APPROVAL_SHA = "a301c424403b65439db3917fbda1d6b3ef56b18a1856afcc0da87f1ab5090e8e"
D_DIR = "t15-3d-pol-season-20261226"
ORIGIN = "T15_7_POL_FORWARD"
# Intentionally empty. No CLI flag, environment variable or JSON file can grant approval.
AUTHORIZATIONS = {}
STORE = Path.home() / "KB3/private/soccer-data"
CAPS = {"EARLY": 2, "FINAL": 2, "RESULT": 3}


def epoch_time(epoch):
    need(type(epoch) in (float, int) and math.isfinite(epoch), "INVALID_CLOCK")
    return datetime.fromtimestamp(epoch, timezone.utc)


class StableClock:
    """Reject backwards wall time or discontinuity relative to monotonic clock."""
    def __init__(self):
        self.wall = self.last = time.time()
        self.mono = time.monotonic()

    def __call__(self):
        now = time.time()
        need(now >= self.last and abs((now-self.wall)-(time.monotonic()-self.mono)) <= 2,
             "LOCAL_CLOCK_DISCONTINUITY")
        self.last = now
        return now


def stamp(epoch):
    return epoch_time(epoch).isoformat()


def sha(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                             allow_nan=False).encode()).hexdigest()


def read_private(path):
    raw, _ = wire.private_file(path)
    return c.decode(raw)


def sync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def write_once(path, value):
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode() + b"\n"
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600),
                   "wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    sync_dir(path.parent)


@contextmanager
def account(store):
    """Same lock as the existing collector; never initialize or migrate the archive."""
    a.private_path(store, "dir")
    dbfile = store / "history.sqlite"
    a.private_path(dbfile, "file")
    with os.fdopen(os.open(store / "collector.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW,
                          0o600), "r+b") as lock:
        info = os.fstat(lock.fileno())
        need(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid()
             and not info.st_mode & 0o077, "PRIVATE_LOCK_MODE_REQUIRED")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise c.Rejected("COLLECTOR_ALREADY_RUNNING") from None
        with closing(sqlite3.connect(dbfile.resolve().as_uri() + "?mode=rw", uri=True,
                                    isolation_level=None, timeout=5)) as db:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA synchronous=FULL")
            yield db


def candidate_from_db(db, store, now):
    folder = store / old.DIRNAME
    a.private_path(folder, "dir")
    for name in ("approval.json", "probe.json", "list.json"):
        a.private_path(folder / name, "file")
    out = old.audit(db, folder)
    need(out["POL_A_RESERVATIONS"] == 2 and out["POL_A_RECEIPTS_MATCH"]
         and out["POL_A_LIST_SHA256"] == a.EXPECTED_LIST_SHA
         and out["POL_A_LIST_TOTAL"] == out["POL_A_ELIGIBLE_COUNT"] == 2
         and out["POL_A_CANDIDATE_MATCH_ID"] == a.EXPECTED_MATCH
         and out["POL_A_KICKOFF_UTC"] == a.EXPECTED_KICK, "OWNER_PHASE_A_EVIDENCE_DRIFT")
    raw = db.execute("SELECT body FROM raw WHERE sha=?", (a.EXPECTED_LIST_SHA,)).fetchone()
    need(raw is not None and sha256(raw[0]).hexdigest() == a.EXPECTED_LIST_SHA, "LIST_SHA_DRIFT")
    rows = [r for r in c.decode(raw[0])["data"] if r.get("id") == a.EXPECTED_MATCH]
    need(len(rows) == 1, "CANDIDATE_ID_DRIFT")
    row = rows[0]
    f = c.fixture(row, a.SEASON)
    c.scheduled(row)
    listed = c.utc(read_private(folder / "list.json")["observed_utc"])
    need(listed <= now and listed <= f.cutoff, "LIST_TIME_DRIFT")
    candidate = c.Candidate(f, listed, a.EXPECTED_LIST_SHA)
    need(a.digest(a.build_plan(candidate)) == PLAN_SHA, "OWNER_T15_7A_PLAN_DRIFT")
    return candidate


def reviewed_history(db, store):
    """Bind the exact reviewed six exclusions from completed T15.3D, never waive new failures."""
    folder = store / D_DIR
    a.private_path(folder, "dir")
    marker = read_private(folder / "approval.json")
    plan = marker["plan"]
    need(marker["plan_sha256"] == sha(plan) == PLAN_D_REF
         and marker["approval_sha"] == sha(marker["approval"]) == D_APPROVAL_SHA,
         "T15_3D_MARKER_DRIFT")
    rows = db.execute("""SELECT a.id,a.endpoint,r.status,r.decision,r.quota
        FROM attempts a LEFT JOIN receipts r ON r.request_id=a.id
        WHERE a.approval_sha=? ORDER BY a.id""", (D_APPROVAL_SHA,)).fetchall()
    expected = []
    targets = plan["targets"]
    need(len(targets) == 275, "T15_3D_TARGET_COUNT_DRIFT")
    for i in range(0, len(targets), 25):
        expected.append(plan["probe"])
        expected.extend(t["endpoint"] for t in targets[i:i+25])
    need(len(rows) == 286 and [r[1] for r in rows] == expected
         and all(r[2:4] == (200, "ACCEPTED") and r[4] for r in rows),
         "T15_3D_RECEIPT_PREFIX_DRIFT")
    reviewed = plan["prior_anchor"]["reviewed_exclusions"]
    need(len(reviewed) == 6 and [list(row) for row in auto.unresolved_attempts(db)] == reviewed
         and not auto.unresolved_probes(db), "OTHER_UNRESOLVED_HISTORY_REVIEW_REQUIRED")
    return reviewed


def local_guard(db, store, now, remaining):
    state = pre.preflight(db, now)
    need(state["POL_SEASON_ID_HISTORICAL_CATALOG"] == a.SEASON
         and state["POL_LOCAL_ACCOUNT_BINDING_PRESENT"]
         and state["POL_LOCAL_PENDING_ATTEMPTS"] == state["POL_LOCAL_PENDING_PROBES"] == 0
         and state["POL_LOCAL_LATEST_ATTEMPT_HTTP"] == state["POL_LOCAL_LATEST_PROBE_HTTP"] == 200,
         "LOCAL_ACCOUNT_REVIEW_REQUIRED")
    need(0 <= remaining <= 3 and state["POL_LOCAL_UTC_DAY_CAP"] == 800
         and state["POL_LOCAL_ROLLING_MINUTE_CAP"] == 30
         and state["POL_LOCAL_UTC_DAY_RESERVATIONS"] + remaining <= 800
         and state["POL_LOCAL_ROLLING_MINUTE_RESERVATIONS"] + remaining <= 30, "LOCAL_QUOTA_STOP")
    reviewed_history(db, store)
    return state


def approval(candidate, slot):
    need(slot in CAPS and slot in AUTHORIZATIONS, "SLOT_NOT_OWNER_AUTHORIZED")
    grant = AUTHORIZATIONS[slot]
    need(set(grant) == {"slot", "plan_sha256", "max_attempts", "owner_approval",
                        "approval_ref", "from_utc", "through_utc"}
         and grant["slot"] == slot and grant["plan_sha256"] == PLAN_SHA
         and a.digest(a.build_plan(candidate)) == PLAN_SHA
         and type(grant["max_attempts"]) is int and grant["max_attempts"] == CAPS[slot]
         and isinstance(grant["owner_approval"], str) and bool(grant["owner_approval"].strip())
         and re.fullmatch(r"[a-f0-9]{40}", grant["approval_ref"]) is not None, "GRANT_DRIFT")
    lo, hi = a.slot_window(candidate.fixture, slot)
    start, end = c.utc(grant["from_utc"]), c.utc(grant["through_utc"])
    need(lo <= start < end and (hi is None or end <= hi), "GRANT_WINDOW_INVALID")
    return grant


def in_window(grant, at):
    need(c.utc(grant["from_utc"]) <= at <= c.utc(grant["through_utc"]), "SLOT_WINDOW_CLOSED")


def endpoints(candidate, slot):
    detail = "/v1/matches/" + candidate.fixture.match_id
    return [old.PROBE, detail] + ([detail + "/stats"] if slot == "RESULT" else [])


def bound_key(db, path):
    raw, _ = wire.private_file(path)
    key = raw.strip()
    need(re.fullmatch(rb"[A-Za-z0-9_.-]{8,256}", key) is not None, "INVALID_KEY_FORMAT")
    need(db.execute("SELECT value FROM settings WHERE name='key_sha'").fetchone()
         == (wire.digest(key),), "DIFFERENT_ACCOUNT_KEY")
    return key.decode("ascii")


def check_target_history(db, candidate, allowed):
    """One exact target; unexpected R13/collector evidence must be reviewed, not re-fetched."""
    eps = endpoints(candidate, "RESULT")[1:]
    attempts = db.execute("SELECT id FROM attempts WHERE endpoint IN (?,?) ORDER BY id", eps).fetchall()
    receipts = db.execute("SELECT request_id FROM receipts WHERE endpoint IN (?,?) ORDER BY request_id",
                          eps).fetchall()
    checks = db.execute("SELECT COUNT(*) FROM checkpoints WHERE endpoint IN (?,?)", eps).fetchone()[0]
    need(attempts == receipts == [(i,) for i in sorted(allowed)] and checks == 0,
         "EXISTING_TARGET_EVIDENCE_REVIEW_REQUIRED")


def latest_quota(db):
    # Both families count toward the same cap. Use only latest verified, full numeric quota.
    row = db.execute("""SELECT r.observed_utc,r.quota FROM attempts a JOIN receipts r ON a.id=r.request_id
        WHERE r.status=200 AND r.decision='ACCEPTED' ORDER BY a.id DESC LIMIT 1""").fetchone()
    probe = db.execute("""SELECT r.observed,r.quota FROM auto_probes p JOIN auto_probe_results r
        ON p.id=r.probe_id WHERE r.status=200 AND r.decision='ACCEPTED' ORDER BY p.id DESC LIMIT 1""").fetchone()
    values = []
    if row:
        values.append((c.utc(row[0]).timestamp(), row[1]))
    if probe:
        values.append((probe[0], probe[1]))
    need(bool(values), "NO_PREVIOUS_QUOTA_EVIDENCE")
    at, text = max(values, key=lambda x: x[0])
    q = wire.quota_snapshot(c.decode(text), at)
    return q


def quota_guard(q, epoch, remaining):
    need(q is not None and all(x["reset"] > epoch and x["remaining"] >= remaining
                               for x in q.values()), "PROVIDER_QUOTA_INSUFFICIENT_OR_EXPIRED")


def freshness(headers):
    values = [v.strip() for k,v in headers if k.lower() == "x-cache"]
    return "MISS" if values == ["MISS"] else "UNVERIFIED"


def classify(candidate, slot, index, grant, status, headers, raw, key, observed, started, prior):
    q = None
    cache = freshness(headers)
    try:
        need(type(status) is int and status == 200, "HTTP_STOP")
        need(isinstance(raw, bytes) and 0 < len(raw) <= wire.MAX_BODY
             and key.encode() not in raw, "RESPONSE_BODY_WITHHELD")
        need(observed >= started, "CLOCK_MOVED_BACKWARDS")
        in_window(grant, epoch_time(observed))
        q = wire.response_quota(headers, observed)
        need(q["day"]["limit"] == 1000 and q["minute"]["limit"] == 60, "PROVIDER_PLAN_CHANGED")
        for window in ("day", "minute"):
            if q[window]["reset"] == prior[window]["reset"]:
                need(q[window]["remaining"] < prior[window]["remaining"], "QUOTA_DID_NOT_DECREASE")
        payload = c.decode(raw)
        need(key not in json.dumps(payload, ensure_ascii=False), "RESPONSE_BODY_WITHHELD")
        if index:
            need(cache == "MISS", "FRESH_RESPONSE_REQUIRED")
            wire.schema.check_private_payload(payload)
            row = c.obj(payload.get("data"))
            f = candidate.fixture
            if index == 1:
                need(c.fixture(row, f.season_id) == f, "FIXTURE_CHANGED_REPLAN_REQUIRED")
                if slot == "RESULT":
                    need(row.get("status") == "finished", "MATCH_NOT_FINISHED")
                    c.regulation(row)
                else:
                    c.scheduled(row)
                shape, _ = a.referee(row)
                need(shape != "OTHER_SHAPE", "UNRECOGNIZED_REFEREE_SHAPE")
            else:
                need(slot == "RESULT" and index == 2, "ENDPOINT_SEQUENCE_INVALID")
                c.stats_identity(payload, row, f)
        else:
            need(isinstance(payload.get("data"), list), "PROBE_SHAPE_INVALID")
        return q, cache, "ACCEPTED"
    except (c.Rejected, wire.Stop, ValueError, TypeError, KeyError, RecursionError):
        # Do not print or persist arbitrary provider error text.
        return q, cache, "T15_7_RESPONSE_REJECTED"


def slot_rows(db, grant):
    return db.execute("""SELECT a.id,a.endpoint,a.started,r.id,r.status,r.decision,r.sha,r.raw_sha,
                 r.observed_utc,r.recorded_utc,r.quota,r.origin,r.endpoint,r.source_file
          FROM attempts a LEFT JOIN receipts r ON r.request_id=a.id
          WHERE a.approval_sha=? ORDER BY a.id""", (sha(grant),)).fetchall()


def reserve(db, store, candidate, grant, allowed, i, prior, started):
    ep = endpoints(candidate, grant["slot"])
    need(0 <= i < len(ep), "SLOT_CAP")
    in_window(grant, epoch_time(started))
    db.execute("BEGIN IMMEDIATE")
    try:
        local_guard(db, store, epoch_time(started), len(ep)-i)
        prev = slot_rows(db, grant)
        need(len(prev) == i and [r[1] for r in prev] == ep[:i]
             and all(r[4:6] == (200, "ACCEPTED") and r[10] for r in prev), "SLOT_PREFIX_DRIFT")
        check_target_history(db, candidate, allowed + [r[0] for r in prev if r[1] != old.PROBE])
        if i:
            need(c.decode(prev[-1][10]) == prior, "QUOTA_RECEIPT_DRIFT")
            quota_guard(prior, started, len(ep)-i)
        aid = db.execute("INSERT INTO attempts(endpoint,started,approval_sha) VALUES(?,?,?)",
                         (ep[i], started, sha(grant))).lastrowid
        db.commit()
        return aid
    except BaseException:
        db.rollback()
        raise


def record(db, directory, grant, index, aid, ep, status, headers, raw, q, cache,
           decision, observed, clock):
    # No production checkpoint or fixture writes; repeated prospective observations
    # are distinct immutable receipts for the same endpoint.
    retain = index > 0 and decision == "ACCEPTED"
    rawsha = wire.digest(raw)
    name = "receipt-" + str(index) + ".json"
    db.execute("BEGIN IMMEDIATE")
    try:
        need(db.execute("SELECT endpoint,approval_sha FROM attempts WHERE id=?", (aid,)).fetchone()
             == (ep, sha(grant)), "ATTEMPT_IDENTITY_DRIFT")
        if retain:
            db.execute("INSERT OR IGNORE INTO raw(sha,body) VALUES(?,?)", (rawsha, raw))
            need(db.execute("SELECT body FROM raw WHERE sha=?", (rawsha,)).fetchone() == (raw,),
                 "RAW_SHA_COLLISION")
        recorded = clock()
        need(recorded >= observed, "CLOCK_MOVED_BACKWARDS")
        rid = db.execute("""INSERT INTO receipts(endpoint,sha,raw_sha,recorded_utc,observed_utc,
               file_mtime_utc,origin,status,decision,request_id,quota,source_file,retry_not_before)
               VALUES(?,?,?,?,?,NULL,?,?,?,?,?,?,?)""",
               (ep, rawsha, rawsha if retain else None, stamp(recorded), stamp(observed), ORIGIN,
                status, decision, aid, wire.json_text(q) if q else None,
                a.DIRNAME+"/"+grant["slot"]+"/"+name, wire.retry_deadline(headers, observed))).lastrowid
        db.commit()
    except BaseException:
        db.rollback()
        raise
    committed = clock()
    need(committed >= recorded, "CLOCK_MOVED_BACKWARDS")
    proof = {"attempt_id": aid, "receipt_id": rid, "endpoint": ep, "sha": rawsha,
             "observed_utc": stamp(observed), "recorded_utc": stamp(recorded),
             "committed_after_utc": stamp(committed), "http": status, "decision": decision,
             "x_cache": cache, "quota": q}
    write_once(directory/name, proof)
    return proof


def load_receipts(db, directory, candidate, grant):
    rows = slot_rows(db, grant)
    ep = endpoints(candidate, grant["slot"])
    need(len(rows) == len(ep) and [r[1] for r in rows] == ep, "INCOMPLETE_SLOT_NO_RETRY")
    proofs, envelopes = [], []
    last = None
    for i, row in enumerate(rows):
        aid, path, start, rid, status, decision, digest, rawsha, obs, rec, q, origin, rpath, source = row
        proof = read_private(directory/("receipt-"+str(i)+".json"))
        expected = {"attempt_id": aid, "receipt_id": rid, "endpoint": path, "sha": digest,
                    "observed_utc": obs, "recorded_utc": rec, "http": status, "decision": decision,
                    "quota": c.decode(q)}
        need(set(proof) == set(expected)|{"committed_after_utc","x_cache"}
             and all(proof[k] == v for k,v in expected.items()) and status == 200
             and decision == "ACCEPTED" and origin == ORIGIN and path == rpath
             and source == a.DIRNAME+"/"+grant["slot"]+"/receipt-"+str(i)+".json",
             "RECEIPT_PROOF_DRIFT")
        started, observed, recorded = epoch_time(start), c.utc(obs), c.utc(rec)
        committed = c.utc(proof["committed_after_utc"])
        in_window(grant, started)
        in_window(grant, committed)
        need(started <= observed <= recorded <= committed and (last is None or last <= started),
             "RECEIPT_COMMIT_ORDER")
        last = committed
        quota = wire.quota_snapshot(expected["quota"], observed.timestamp())
        need(quota["day"]["limit"] == 1000 and quota["minute"]["limit"] == 60, "PROVIDER_PLAN_CHANGED")
        if proofs:
            for w in ("day", "minute"):
                p = proofs[-1]["quota"][w]
                need(quota[w]["reset"] != p["reset"] or quota[w]["remaining"] < p["remaining"],
                     "QUOTA_DID_NOT_DECREASE")
        if i:
            raw = db.execute("SELECT body FROM raw WHERE sha=?", (rawsha,)).fetchone()
            need(raw is not None and rawsha == digest and proof["x_cache"] == "MISS"
                 and sha256(raw[0]).hexdigest() == digest, "RAW_OR_FRESHNESS_DRIFT")
            envelopes.append(a.Envelope(raw[0], digest, path, aid, started.isoformat(), obs, rec,
                                        status, proof["x_cache"]))
        else:
            need(rawsha is None, "PROBE_BODY_RETAINED")
        proofs.append(proof)
    return proofs, envelopes, last


def project(candidate, slot, envs, previous, sealed):
    if slot in ("EARLY", "FINAL"):
        cap = a.capture(candidate, envs[0], slot, sealed.isoformat())
        value = {"shape": cap.shape, "ref_id": cap.ref_id, "source_published_utc": None}
        if slot == "FINAL":
            value.update(a.frozen_assignment(previous[0], cap))
        return value, cap
    value = a.result_observation(previous[0], previous[1], envs[0], envs[1], sealed.isoformat())
    # Canonical round-trip preserves tuple-valued exact field pairs as JSON arrays.
    return json.loads(json.dumps(value)), None


def audit_slot(db, directory, candidate, slot, previous, now):
    a.private_path(directory, "dir")
    grant = approval(candidate, slot)
    marker = read_private(directory/"approval.json")
    need(marker == {"grant": grant, "grant_sha": sha(grant), "plan_sha256": PLAN_SHA,
                    "started_utc": marker.get("started_utc")}, "SLOT_MARKER_DRIFT")
    marker_started = c.utc(marker["started_utc"])
    in_window(grant, marker_started)
    proofs, envs, last = load_receipts(db, directory, candidate, grant)
    snap = read_private(directory/"snapshot.json")
    seal = read_private(directory/"seal.json")
    sealed = c.utc(seal["snapshot_durable_after_utc"])
    in_window(grant, sealed)
    need(marker_started <= epoch_time(slot_rows(db, grant)[0][2]) <= last <= sealed <= now,
         "SNAPSHOT_DURABILITY_ORDER")
    need(seal == {"snapshot_sha": sha(snap), "snapshot_durable_after_utc": sealed.isoformat()},
         "SNAPSHOT_SEAL_DRIFT")
    value, cap = project(candidate, slot, envs, previous, sealed)
    need(snap == {"slot": slot, "plan_sha256": PLAN_SHA, "grant_sha": sha(grant),
                  "receipt_proofs": [sha(p) for p in proofs], "projection": value},
         "SNAPSHOT_CONTENT_DRIFT")
    return value, cap, [e.attempt_id for e in envs]


def prior_slots(db, store, candidate, slot, now):
    caps, allowed = [], []
    root = store/a.DIRNAME
    if root.exists() or root.is_symlink():
        a.private_path(root, "dir")
    for prev_slot in a.SLOTS[:a.SLOTS.index(slot)]:
        _, cap, ids = audit_slot(db, root/prev_slot, candidate, prev_slot, caps, now)
        allowed.extend(ids)
        caps.append(cap)
    # A later slot or one's own marker indicates interrupted/used plan.
    for future in a.SLOTS[a.SLOTS.index(slot):]:
        p = root/future
        need(not p.exists() and not p.is_symlink(), "SLOT_ALREADY_USED_OR_REVIEW_REQUIRED")
    check_target_history(db, candidate, allowed)
    return caps, allowed


def run_slot(store, slot, *, send=wire.transport, clock=None):
    # Current shipped code rejects before any file, key, reservation or transport.
    need(slot in AUTHORIZATIONS and slot in CAPS, "SLOT_NOT_OWNER_AUTHORIZED")
    clock = StableClock() if clock is None else clock
    with account(store) as db:
        candidate = candidate_from_db(db, store, epoch_time(clock()))
        grant = approval(candidate, slot)
        in_window(grant, epoch_time(clock()))
        previous, allowed = prior_slots(db, store, candidate, slot, epoch_time(clock()))
        local_guard(db, store, epoch_time(clock()), CAPS[slot])
        prior = latest_quota(db)
        key = bound_key(db, store.parent/"soccer-data.key")
        root = store/a.DIRNAME
        if not root.exists():
            root.mkdir(mode=0o700, exist_ok=False)
            sync_dir(store)
        directory = root/slot
        directory.mkdir(mode=0o700, exist_ok=False)
        sync_dir(root)
        started = clock()
        in_window(grant, epoch_time(started))
        write_once(directory/"approval.json", {"grant": grant, "grant_sha": sha(grant),
                   "plan_sha256": PLAN_SHA, "started_utc": stamp(started)})
        for i, ep in enumerate(endpoints(candidate, slot)):
            started = clock()
            aid = reserve(db, store, candidate, grant, allowed, i, prior, started)
            before = clock()
            in_window(grant, epoch_time(before))
            need(started <= before <= started+5 and wire.day_window(started)==wire.day_window(before),
                 "RESERVATION_EXPIRED_BEFORE_SEND")
            if i:
                quota_guard(prior, before, CAPS[slot]-i)
            status, headers, raw = send(ep, key)
            observed = clock()
            q, cache, decision = classify(candidate, slot, i, grant, status, headers, raw, key,
                                          observed, started, prior)
            record(db, directory, grant, i, aid, ep, status, headers, raw, q, cache, decision,
                   observed, clock)
            need(decision == "ACCEPTED", decision)
            prior = q
        proofs, envs, last = load_receipts(db, directory, candidate, grant)
        before_snapshot = epoch_time(clock())
        in_window(grant, before_snapshot)
        need(last <= before_snapshot, "CLOCK_MOVED_BACKWARDS")
        value, _ = project(candidate, slot, envs, previous, before_snapshot)
        snap = {"slot": slot, "plan_sha256": PLAN_SHA, "grant_sha": sha(grant),
                "receipt_proofs": [sha(p) for p in proofs], "projection": value}
        write_once(directory/"snapshot.json", snap)
        # Sample only AFTER file+directory fsync. Late or interrupted commits
        # never receive a valid seal. No backfill or recovery writer.
        durable = epoch_time(clock())
        need(before_snapshot <= durable, "CLOCK_MOVED_BACKWARDS")
        in_window(grant, durable)
        write_once(directory/"seal.json", {"snapshot_sha": sha(snap),
                   "snapshot_durable_after_utc": durable.isoformat()})
        return audit_slot(db, directory, candidate, slot, previous, epoch_time(clock()))[0]


def readiness(store, now):
    a.private_path(store, "dir")
    dbfile = store/"history.sqlite"
    a.private_path(dbfile, "file")
    with closing(sqlite3.connect(dbfile.resolve().as_uri()+"?mode=ro", uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        candidate = candidate_from_db(db, store, now)
        state = local_guard(db, store, now, 2)
        # No partial/live ledger is created in B. If another process already
        # collected anything, a distinct review is required before future spend.
        root = store/a.DIRNAME
        need(not root.exists() and not root.is_symlink(), "EXISTING_FORWARD_LEDGER_REVIEW_REQUIRED")
        check_target_history(db, candidate, [])
        latest_quota(db)  # structure of last receipt only, not current quota
        return state


def _audited_prefix(store, slot, now):
    """Read-only exact sealed prefix; incomplete evidence is never repaired."""
    a.private_path(store, "dir")
    dbfile = store/"history.sqlite"
    a.private_path(dbfile, "file")
    with closing(sqlite3.connect(dbfile.resolve().as_uri()+"?mode=ro", uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        candidate = candidate_from_db(db, store, now)
        root = store/a.DIRNAME
        a.private_path(root, "dir")
        previous, allowed, values = [], [], []
        for prior in a.SLOTS[:a.SLOTS.index(slot)+1]:
            value, cap, ids = audit_slot(db, root/prior, candidate, prior, previous, now)
            allowed.extend(ids)
            previous.append(cap)
            values.append(value)
        # Later slots must be absent for this exact-prefix audit. For a full
        # campaign use --audit-slot RESULT; never ignore unfamiliar evidence.
        for later in a.SLOTS[a.SLOTS.index(slot)+1:]:
            p = root/later
            need(not p.exists() and not p.is_symlink(), "LATER_SLOT_EVIDENCE_REVIEW_REQUIRED")
        check_target_history(db, candidate, allowed)
        grant = approval(candidate, slot)
        _, envs, _ = load_receipts(db, root/slot, candidate, grant)
        return values[-1], candidate, envs


def audit_existing(store, slot, now):
    return _audited_prefix(store, slot, now)[0]


def r13_receipts(store, slot, now):
    """Provide strictly audited source receipts for a FUTURE R13 adapter.

    FINAL only while the real cutoff is still open; RESULT only after the
    sealed result slot. No R13 prediction, calibrated freeze or settlement
    is produced; the R13 adapter must independently verify its own contract
    and genuine frozen prediction. Raw receipts stay within the private process.
    """
    need(slot in ("FINAL", "RESULT"), "R13_REUSE_SLOT_INVALID")
    _, candidate, envs = _audited_prefix(store, slot, now)
    if slot == "FINAL":
        need(now <= candidate.fixture.cutoff, "R13_FREEZE_CUTOFF_PASSED")
    receipts = tuple(c.Receipt(e.raw, e.sha, e.observed_utc,
                     "stats" if e.endpoint.endswith("/stats") else "details", e.http_status,
                     e.x_cache == "MISS", candidate.fixture.match_id) for e in envs)
    if slot == "FINAL":
        c.verify_pre_match(candidate, receipts[0], now.isoformat())
    return candidate, receipts


def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--execute", choices=a.SLOTS)
    mode.add_argument("--audit-slot", choices=a.SLOTS)
    args = parser.parse_args()
    try:
        if args.execute:
            run_slot(STORE, args.execute)
            print("T15_7B_SLOT_DURABLY_RECORDED", args.execute)
            return
        if args.audit_slot:
            v = audit_existing(STORE, args.audit_slot, epoch_time(time.time()))
            print("T15_7B_SLOT_READ_ONLY_AUDIT_PASS", args.audit_slot)
            print("T15_7B_OBSERVED_ID_AVAILABLE", v.get("ref_id", v.get("frozen_ref_id")) is not None)
            print("T15_7B_NO_PROVIDER_CALLS_NO_PRIVATE_WRITES True")
            return
        state = readiness(STORE, epoch_time(time.time()))
        print("T15_7B_OWNER_PLAN_SHA256", PLAN_SHA)
        print("T15_7B_REVIEWED_HISTORY_EXACT True")
        print("T15_7B_SHARED_LOCAL_LIMITS", state["POL_LOCAL_UTC_DAY_CAP"], state["POL_LOCAL_ROLLING_MINUTE_CAP"])
        print("T15_7B_LOCAL_PENDING_ATTEMPTS_PROBES", state["POL_LOCAL_PENDING_ATTEMPTS"], state["POL_LOCAL_PENDING_PROBES"])
        print("T15_7B_SHARED_TARGET_PRIOR_EVIDENCE 0")
        print("T15_7B_AUTHORIZED_SLOTS", len(AUTHORIZATIONS))
        print("T15_7B_AUTHORIZED_HTTP", sum(x["max_attempts"] for x in AUTHORIZATIONS.values()))
        print("T15_7B_PROVIDER_REMAINING UNKNOWN_NO_FRESH_PROBE")
        print("T15_7B_STATUS EXECUTOR_OFFLINE_READY_WAIT_SEPARATE_APPROVAL")
        print("T15_7B_PREMATCH_ASSIGNMENT_CERTIFIED 0 ACTUAL_FREEZE 0")
        print("T15_7B_NO_PROVIDER_CALLS_NO_PRIVATE_WRITES_NO_TRAINING_NO_PRODUCTION_CHANGES True")
    except (c.Rejected, old.Stop, pre.Stop, wire.Stop, OSError, sqlite3.Error,
            ValueError, TypeError, KeyError, RecursionError) as exc:
        fixed = isinstance(exc, (c.Rejected, old.Stop, pre.Stop, wire.Stop))
        print("T15_7B_STOP", str(exc) if fixed else type(exc).__name__)
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
