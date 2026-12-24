"""One-use T15.2A reduced POL referee pilot (4 details + 1 quota GET).

Uses the established Soccer Data account/collector lock and append-only receipts.
No automatic retries, training, odds, workflows, or changes to P0/R13.
"""
import argparse
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import sys
import time

# Both the read-only plan and legacy collector import the same pinned schema.
import kb3_soccer_data_schema as schema
sys.modules["scripts.kb3_soccer_data_schema"] = schema
from scripts import kb3_soccer_data_collector as c
from scripts import kb3_soccer_data_autorun as auto
import kb3_pol_r13_preflight as pre
import kb3_t15_2_pol_referee_plan as plan
from kb3_t15_pol_context_audit import receipt, referee_shape

PLAN_SHA = "2a8dd3a447a2c9b2806a6762fee75e4ef6e5a1e4ebacaaefb5ab3629ab22ff3b"
PLAN_REF = "39f99c316ae8515ead2401b909b820dd8dadd13d"
PROBE = pre.COVERAGE_ENDPOINT
DETAILS = 4
CAP = 5
DIRNAME = "t15-2a-pol-referee-20261224"
APPROVAL = {"owner_approval": "2026-12-24: Zatwierdzam wszystkie zapytania do API",
            "scope": "T15.2A reduced POL: one quota plus four detail GETs",
            "plan_ref": PLAN_REF, "plan_sha256": PLAN_SHA, "max_http_attempts": CAP}
APPROVAL_SHA = plan.sha(APPROVAL)

need = schema.require


def now_utc(epoch):
    return datetime.fromtimestamp(epoch, timezone.utc)


def secure_db_file(path):
    need(not path.is_symlink() and path.is_file(), "PRIVATE_DB_REQUIRED")
    info = path.stat()
    need(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid()
         and info.st_mode & 0o077 == 0, "PRIVATE_DB_MODE_REQUIRED")


@contextmanager
def account(store):
    c.verify_private_dir(store)
    path = store / "history.sqlite"
    secure_db_file(path)
    with os.fdopen(os.open(store / "collector.lock", os.O_RDWR | os.O_CREAT |
                          os.O_NOFOLLOW, 0o600), "r+b") as lock:
        info = os.fstat(lock.fileno())
        need(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid()
             and info.st_mode & 0o077 == 0, "PRIVATE_LOCK_MODE_REQUIRED")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise schema.Stop("COLLECTOR_ALREADY_RUNNING") from None
        db = sqlite3.connect(path.resolve().as_uri() + "?mode=rw", uri=True,
                             isolation_level=None, timeout=5)
        try:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA synchronous=FULL")
            yield db
        finally:
            db.close()


def bound_key(db, path):
    raw, _ = c.private_file(path)
    key = raw.strip()
    need(re.fullmatch(rb"[A-Za-z0-9_.-]{8,256}", key) is not None, "INVALID_KEY_FORMAT")
    need(db.execute("SELECT value FROM settings WHERE name='key_sha'").fetchone()
         == (c.digest(key),), "DIFFERENT_ACCOUNT_KEY")
    return key.decode("ascii")


def validate_plan(p):
    need(plan.sha(p) == PLAN_SHA and p["schema"] == plan.PLAN_SCHEMA
         and p["competition"] == schema.COMPETITION, "APPROVED_PLAN_SHA_CHANGED")
    targets = p["targets"]
    need(len(targets) == DETAILS, "APPROVED_TARGET_COUNT_CHANGED")
    need(Counter(t["fixture"]["season"] for t in targets)
         == {"2024/2025": 1, "2025/2026": 3}, "APPROVED_SEASON_COUNTS_CHANGED")
    endpoints = set()
    for t in targets:
        mid = schema.native(t["fixture"]["id"], "match")
        schema.native(t["season_id"], "season")
        need(t["endpoint"] == "/v1/matches/" + mid and t["endpoint"] not in endpoints,
             "TARGET_ENDPOINT_INVALID")
        need(all(t["period_sum_available"].get(f) is True for f in plan.FIELDS),
             "PERIOD_EVIDENCE_CHANGED")
        endpoints.add(t["endpoint"])
    return targets


def read_plan(db, epoch):
    db.execute("BEGIN")
    try:
        p, _, _, local_ok = plan.make_plan(db, now_utc(epoch))
        need(local_ok, "ORIGINAL_LOCAL_GUARDS_STOP")
        validate_plan(p)
        db.commit()
        return p
    except BaseException:
        db.rollback()
        raise


def used(db):
    return db.execute("SELECT COUNT(*) FROM attempts WHERE approval_sha=?",
                      (APPROVAL_SHA,)).fetchone()[0]


def check_local(db, epoch, required):
    s = pre.preflight(db, now_utc(epoch))
    need(1 <= required <= CAP and s["POL_LOCAL_ACCOUNT_BINDING_PRESENT"]
         and s["POL_LOCAL_PENDING_ATTEMPTS"] == s["POL_LOCAL_PENDING_PROBES"] == 0
         and s["POL_LOCAL_LATEST_ATTEMPT_HTTP"] == s["POL_LOCAL_LATEST_PROBE_HTTP"] == 200,
         "LOCAL_ACCOUNT_REVIEW_REQUIRED")
    need(s["POL_LOCAL_UTC_DAY_RESERVATIONS"] + required <= s["POL_LOCAL_UTC_DAY_CAP"]
         and s["POL_LOCAL_ROLLING_MINUTE_RESERVATIONS"] + required <= s["POL_LOCAL_ROLLING_MINUTE_CAP"],
         "LOCAL_QUOTA_STOP")
    # Old reviewed 404/probe incidents remain in the shared ledger. Reject any
    # unresolved history rather than clearing it or creating separate counters.
    auto.check_history(db)


def quota_valid(q, epoch, required):
    need(q is not None and all(x["reset"] > epoch and x["remaining"] >= required
                              for x in q.values()), "PROVIDER_QUOTA_INSUFFICIENT_OR_EXPIRED")


def target_request(db, t):
    f = t["fixture"]
    r = c.Request("details", f["season"], t["season_id"], f["id"])
    need(r.endpoint == t["endpoint"] and not plan.was_seen(db, r.endpoint),
         "DETAIL_ALREADY_OBSERVED_OR_ENDPOINT_CHANGED")
    need(c.known_fixture(db, f["id"]) == f
         and plan.raw_sha(db, r.endpoint + "/stats") == t["stats_sha256"],
         "TARGET_EVIDENCE_CHANGED")
    return r


def reserve(db, endpoints, index, targets, epoch, prior):
    need(0 <= index < CAP and len(endpoints) == CAP, "ATTEMPT_CAP")
    db.execute("BEGIN IMMEDIATE")
    try:
        check_local(db, epoch, CAP-index)
        need(used(db) == index, "APPROVAL_ALREADY_USED")
        if index:
            previous = db.execute("""
                SELECT a.endpoint,r.status,r.decision,r.quota
                FROM attempts a JOIN receipts r ON r.request_id=a.id
                WHERE a.approval_sha=? ORDER BY a.id
            """, (APPROVAL_SHA,)).fetchall()
            need(len(previous) == index and
                 all(x[0] == endpoints[i] and x[1:3] == (200, "ACCEPTED") and x[3]
                     for i,x in enumerate(previous)), "PREVIOUS_RECEIPT_REQUIRED")
            need(schema.decode(previous[-1][3]) == prior, "QUOTA_RECEIPT_MISMATCH")
            quota_valid(prior, epoch, CAP-index)
            target_request(db, targets[index-1])
        aid = db.execute("INSERT INTO attempts(endpoint,started,approval_sha) VALUES(?,?,?)",
                         (endpoints[index], epoch, APPROVAL_SHA)).lastrowid
        db.commit()
        return aid
    except BaseException:
        db.rollback()
        raise


def write_once(path, data):
    raw = plan.canonical(data) + b"\n"
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL |
                           os.O_NOFOLLOW, 0o600), "wb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    # Durable one-use marker before the first reservation.
    for folder in (path.parent, path.parent.parent):
        fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def record(db, aid, endpoint, status, raw, observed, q, decision, normalized, retry):
    digest = c.digest(raw)
    retain = normalized is not None and decision == "ACCEPTED"
    db.execute("BEGIN IMMEDIATE")
    try:
        need(db.execute("SELECT endpoint,approval_sha FROM attempts WHERE id=?", (aid,)).fetchone()
             == (endpoint, APPROVAL_SHA), "ATTEMPT_IDENTITY_MISMATCH")
        if retain:
            db.execute("INSERT OR IGNORE INTO raw(sha,body) VALUES(?,?)", (digest, raw))
            need(db.execute("SELECT body FROM raw WHERE sha=?", (digest,)).fetchone() == (raw,),
                 "RAW_SHA_COLLISION")
            need(db.execute("SELECT 1 FROM checkpoints WHERE endpoint=?", (endpoint,)).fetchone()
                 is None, "CHECKPOINT_ALREADY_PRESENT")
        stamp = schema.stamp(observed)
        rid = db.execute("""
            INSERT INTO receipts(endpoint,sha,raw_sha,recorded_utc,observed_utc,
            file_mtime_utc,origin,status,decision,request_id,quota,source_file,retry_not_before)
            VALUES(?,?,?,?,?,NULL,?,?,?,?,?,NULL,?)
        """, (endpoint, digest, digest if retain else None, stamp, stamp if status else None,
              "LIVE_GET", status, decision, aid, c.json_text(q) if q is not None else None,
              retry)).lastrowid
        if retain:
            db.execute("INSERT INTO checkpoints VALUES(?,?,?)",
                       (endpoint, rid, c.json_text(normalized)))
        db.commit()
    except BaseException:
        db.rollback()
        raise


def classify(db, endpoint, request, status, headers, raw, key, observed, prior, started):
    """No response body, names, credentials or arbitrary header content is logged."""
    q = normalized = None
    shape = None
    decision = "ACCEPTED"
    try:
        need(type(status) is int and status == 200, "HTTP_STOP")
        need(isinstance(raw, bytes) and 0 < len(raw) <= c.MAX_BODY
             and key.encode() not in raw, "RESPONSE_BODY_WITHHELD")
        need(observed >= started, "CLOCK_MOVED_BACKWARDS")
        q = c.response_quota(headers, observed)
        need(q["day"]["limit"] == 1000 and q["minute"]["limit"] == 60, "PROVIDER_PLAN_CHANGED")
        if prior is not None:
            for w in ("day", "minute"):
                if q[w]["reset"] == prior[w]["reset"]:
                    need(q[w]["remaining"] < prior[w]["remaining"], "QUOTA_DID_NOT_DECREASE")
        payload = schema.obj(schema.decode(raw))
        schema.check_private_payload(payload)
        need(key.encode() not in plan.canonical(payload), "RESPONSE_BODY_WITHHELD")
        if request is None:
            need(endpoint == PROBE and schema.obj(payload.get("data")).get("id")
                 == schema.COMPETITION, "PROBE_SCOPE_MISMATCH")
        else:
            normalized = c.verified_body(db, request, raw, observed)
            shape, _ = referee_shape(schema.obj(payload["data"]))
            need(shape in ("ID", "MISSING", "NAME_OR_TEXT_ONLY"), "UNRECOGNIZED_REFEREE_SHAPE")
    except (schema.Stop, ValueError, TypeError, KeyError, RecursionError) as exc:
        decision = str(exc) if isinstance(exc, schema.Stop) else "INVALID_RESPONSE"
        normalized = None
    return q, decision, normalized, shape


def verify_audit(db, p):
    targets = validate_plan(p)
    endpoints = [PROBE] + [t["endpoint"] for t in targets]
    rows = db.execute("""
        SELECT a.id,a.endpoint,r.status,r.decision,r.raw_sha,r.quota,r.id,r.observed_utc
        FROM attempts a LEFT JOIN receipts r ON r.request_id=a.id
        WHERE a.approval_sha=? ORDER BY a.id
    """, (APPROVAL_SHA,)).fetchall()
    need(len(rows) <= CAP and [x[1] for x in rows] == endpoints[:len(rows)], "AUDIT_ENDPOINT_MISMATCH")
    shapes = Counter()
    distinct = set()
    accepted = 0
    quotas = None
    for i, row in enumerate(rows):
        if row[2:4] != (200, "ACCEPTED"):
            continue
        need(row[5] is not None and row[7] is not None, "AUDIT_QUOTA_MISSING")
        quotas = c.quota_snapshot(schema.decode(row[5]), schema.utc(row[7]).timestamp())
        need(quotas["day"]["limit"] == 1000 and quotas["minute"]["limit"] == 60, "AUDIT_QUOTA_INVALID")
        if i == 0:
            need(row[4] is None, "PROBE_BODY_MUST_NOT_BE_RETAINED")
            continue
        t = targets[i-1]
        saved = receipt(db, row[1])
        need(saved is not None and db.execute("SELECT receipt_id FROM checkpoints WHERE endpoint=?",
             (row[1],)).fetchone() == (row[6],), "DETAIL_RECEIPT_NOT_VERIFIED")
        payload, normalized, recorded, _ = saved
        need(normalized == {"fixture": t["fixture"]} and
             schema.fixture(schema.obj(payload["data"]), t["fixture"]["season"], t["season_id"],
                            recorded.timestamp()) == t["fixture"], "DETAIL_IDENTITY_DRIFT")
        need(plan.raw_sha(db, row[1]+"/stats") == t["stats_sha256"], "TARGET_STATS_DRIFT")
        shape, ref = referee_shape(schema.obj(payload["data"]))
        shapes[shape] += 1
        if ref is not None:
            distinct.add(ref)
        accepted += 1
    complete = len(rows) == CAP and accepted == DETAILS and all(x[2:4] == (200,"ACCEPTED") for x in rows)
    return {"T15_2A_PILOT_STATUS": "COMPLETE" if complete else "INCOMPLETE_REVIEW_REQUIRED",
            "T15_2A_PLAN_SHA256": PLAN_SHA, "T15_2A_ATTEMPTS": len(rows),
            "T15_2A_ACCEPTED_DETAILS": accepted, "T15_2A_REFEREE_ID": shapes["ID"],
            "T15_2A_DISTINCT_REFEREES": len(distinct),
            "T15_2A_REFEREE_NAME_ONLY": shapes["NAME_OR_TEXT_ONLY"],
            "T15_2A_REFEREE_MISSING": shapes["MISSING"],
            "T15_2A_PROVIDER_DAY_REMAINING_LAST_RECEIPT": quotas["day"]["remaining"] if quotas else None,
            "T15_2A_PROVIDER_MINUTE_REMAINING_LAST_RECEIPT": quotas["minute"]["remaining"] if quotas else None,
            "T15_2A_NO_TRAINING_NO_PIT_CERTIFICATION": True}


def run(db, directory, key, *, send, clock):
    p = read_plan(db, clock())
    targets = validate_plan(p)
    endpoints = [PROBE] + [t["endpoint"] for t in targets]
    need(used(db) == 0, "APPROVAL_ALREADY_USED")
    for t in targets:
        target_request(db, t)
    check_local(db, clock(), CAP)
    directory.mkdir(mode=0o700, exist_ok=False)
    write_once(directory/"approval.json", {"approval": APPROVAL, "approval_sha": APPROVAL_SHA,
               "plan": p, "started_utc": schema.stamp(clock())})
    prior = None
    for i, endpoint in enumerate(endpoints):
        request = target_request(db, targets[i-1]) if i else None
        started = clock()
        aid = reserve(db, endpoints, i, targets, started, prior)
        before = clock()
        need(before >= started, "CLOCK_MOVED_BACKWARDS")
        need(before-started <= 5 and c.day_window(before) == c.day_window(started),
             "RESERVATION_EXPIRED_BEFORE_SEND")
        if i:
            quota_valid(prior, before, CAP-i)
        status, headers, raw = send(endpoint, key)
        observed = clock()
        q, decision, normalized, _ = classify(db, endpoint, request, status, headers, raw,
                                               key, observed, prior, started)
        record(db, aid, endpoint, status, raw, observed, q, decision, normalized,
               c.retry_deadline(headers, observed))
        need(decision == "ACCEPTED", decision)
        prior = q
        if i+1 < CAP:
            quota_valid(prior, clock(), CAP-i-1)
    return verify_audit(db, p)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--approved-plan", required=True, choices=[PLAN_SHA])
    parser.add_argument("--audit", action="store_true")
    args = parser.parse_args()
    store = Path.home() / "KB3/private/soccer-data"
    directory = store / DIRNAME
    try:
        if args.audit:
            c.verify_private_dir(store)
            c.verify_private_dir(directory)
            secure_db_file(store/"history.sqlite")
            raw, _ = c.private_file(directory/"approval.json")
            m = schema.decode(raw)
            need(m["approval"] == APPROVAL and m["approval_sha"] == APPROVAL_SHA,
                 "APPROVAL_MARKER_MISMATCH")
            with sqlite3.connect((store/"history.sqlite").resolve().as_uri()+"?mode=ro", uri=True) as db:
                db.execute("PRAGMA query_only=ON")
                db.execute("BEGIN")
                out = verify_audit(db, m["plan"])
            print("T15_2A_AUDIT_READ_ONLY_NO_PROVIDER_CALLS")
        else:
            with account(store) as db:
                try:
                    out = run(db, directory, bound_key(db, store.parent/"soccer-data.key"),
                              send=c.transport, clock=time.time)
                except (schema.Stop, pre.Stop, OSError, sqlite3.Error) as exc:
                    print("T15_2A_ATTEMPTS", used(db))
                    raise
        for name,value in out.items():
            print(name,value)
        if out["T15_2A_PILOT_STATUS"] != "COMPLETE":
            raise SystemExit(1)
    except (schema.Stop, pre.Stop, OSError, sqlite3.Error, ValueError, KeyError, TypeError) as exc:
        code = str(exc) if isinstance(exc, (schema.Stop, pre.Stop)) else type(exc).__name__
        print("T15_2A_STOP", code)
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
