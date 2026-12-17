"""Explicit, resumable R11d stats campaign for the accepted UserLAnd archive.

The existing collector remains the only writer of match receipts/checkpoints.
Each provider probe is reserved and receipted separately. No automatic retries.
"""
import argparse
import json
import math
import os
import re
import sqlite3
import time

from scripts import kb3_soccer_data_collector as c

START_ATTEMPTS = 21
STATS_CAP = 597
CALL_CAP = 650  # includes the quota probes
BATCH_CAP = 20
WAIT_SECONDS = 61
PROBE_ENDPOINT = "/v1/competitions?per_page=1"

SQL = """
CREATE TABLE IF NOT EXISTS auto_campaign (
    id INTEGER PRIMARY KEY CHECK(id=1), stats_cap INTEGER NOT NULL,
    call_cap INTEGER NOT NULL, start_attempts INTEGER NOT NULL,
    approved_utc TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS auto_probes (
    id INTEGER PRIMARY KEY, started REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS auto_probe_results (
    probe_id INTEGER PRIMARY KEY REFERENCES auto_probes(id),
    observed REAL NOT NULL, status INTEGER NOT NULL,
    decision TEXT NOT NULL, quota TEXT
);
"""


def setup(db, now):
    db.executescript(SQL)
    for table in ("auto_campaign", "auto_probes", "auto_probe_results"):
        for action in ("UPDATE", "DELETE"):
            db.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_no_{action}
                            BEFORE {action} ON {table}
                            BEGIN SELECT RAISE(ABORT, 'IMMUTABLE_HISTORY'); END""")
    existing = db.execute(
        "SELECT stats_cap,call_cap,start_attempts FROM auto_campaign WHERE id=1"
    ).fetchone()
    if existing is None:
        report = c.plan(db)
        c.require(report.get("base_upper_bound") == STATS_CAP
                  and report["lifetime_attempts"] == START_ATTEMPTS
                  and not report["quarantine"], "CAMPAIGN_BASELINE_MISMATCH")
        check_history(db)
        c.require(all(item["remaining_upper_bound"]["list"] == 0
                      for item in report["seasons"].values()), "LISTS_NOT_COMPLETE")
        with db:
            db.execute("INSERT INTO auto_campaign VALUES (1,?,?,?,?)",
                       (STATS_CAP, CALL_CAP, START_ATTEMPTS, c.schema.stamp(now)))
    else:
        c.require(existing == (STATS_CAP, CALL_CAP, START_ATTEMPTS),
                  "CAMPAIGN_APPROVAL_MISMATCH")


def check_history(db):
    bad_attempt = db.execute("""
        SELECT 1 FROM attempts a LEFT JOIN receipts r ON r.request_id=a.id
        WHERE r.id IS NULL OR r.status IS NOT 200 OR
              r.decision IS NOT 'ACCEPTED' OR r.quota IS NULL LIMIT 1
    """).fetchone()
    c.require(bad_attempt is None, "ATTEMPT_REVIEW_REQUIRED")
    bad_probe = db.execute("""
        SELECT 1 FROM auto_probes p LEFT JOIN auto_probe_results r ON r.probe_id=p.id
        WHERE r.probe_id IS NULL OR r.status IS NOT 200 OR
              r.decision IS NOT 'ACCEPTED' OR r.quota IS NULL LIMIT 1
    """).fetchone()
    c.require(bad_probe is None, "QUOTA_PROBE_REVIEW_REQUIRED")


def state(db):
    check_history(db)
    report = c.plan(db)
    c.require(report.get("status") == "READY" and not report["quarantine"]
              and set(report["seasons"]) == set(c.schema.BASE_SEASONS)
              and all(item["remaining_upper_bound"]["list"] == 0
                      for item in report["seasons"].values()), "CAMPAIGN_ARCHIVE_REVIEW_REQUIRED")
    spent_stats = report["lifetime_attempts"] - START_ATTEMPTS
    probes = db.execute("SELECT COUNT(*) FROM auto_probes").fetchone()[0]
    c.require(0 <= spent_stats <= STATS_CAP
              and report["base_upper_bound"] == STATS_CAP - spent_stats
              and spent_stats + probes <= CALL_CAP, "CAMPAIGN_BUDGET_CONFLICT")
    return spent_stats, probes, report["base_upper_bound"]


def latest_evidence(db):
    receipt = db.execute("""
        SELECT observed_utc,quota FROM receipts
        WHERE request_id IS NOT NULL AND quota IS NOT NULL ORDER BY request_id DESC LIMIT 1
    """).fetchone()
    probe = db.execute("""
        SELECT observed,quota FROM auto_probe_results
        WHERE quota IS NOT NULL ORDER BY probe_id DESC LIMIT 1
    """).fetchone()
    items = []
    if receipt:
        items.append((c.schema.utc(receipt[0]).timestamp(), json.loads(receipt[1])))
    if probe:
        items.append((probe[0], json.loads(probe[1])))
    c.require(bool(items), "QUOTA_EVIDENCE_REQUIRED")
    observed, quota = max(items, key=lambda item: item[0])
    c.require(quota["day"]["limit"] == 1000 and quota["minute"]["limit"] == 60,
              "PLAN_CHANGED")
    return observed, quota


def probe(db, key, *, send, clock):
    started = clock()
    with db:
        pid = db.execute("INSERT INTO auto_probes(started) VALUES (?)", (started,)).lastrowid
    status, headers, _ = send(PROBE_ENDPOINT, key)
    observed = clock()
    quota = None
    if status != 200:
        decision = "HTTP_" + str(status)
    else:
        try:
            quota = c.response_quota(headers, observed)
            c.require(quota["day"]["limit"] == 1000 and quota["minute"]["limit"] == 60,
                      "PLAN_CHANGED")
            decision = "ACCEPTED"
        except c.Stop as exc:
            decision = str(exc)
    with db:
        db.execute("INSERT INTO auto_probe_results VALUES (?,?,?,?,?)",
                   (pid, observed, status, decision,
                    c.json_text(quota) if decision == "ACCEPTED" else None))
    c.require(decision == "ACCEPTED", "QUOTA_PROBE_REVIEW_REQUIRED")
    return pid, observed, quota


def write_approval(path, data):
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600),
                   "w") as stream:
        json.dump(data, stream, sort_keys=True)
        stream.flush()
        os.fsync(stream.fileno())


def run(db, *, store, previous_approval, send=c.transport, clock=time.time,
        sleep=time.sleep, emit=print):
    """Requires an explicit fixed campaign approval at the CLI boundary."""
    _, prior_config = c.approval_file(previous_approval, clock())
    c.require(prior_config.get("first_pilot_reviewed") is True
              and prior_config["phase"] == "stats"
              and prior_config["max_attempts"] == BATCH_CAP, "SECOND_PILOT_REVIEW_REQUIRED")
    raw_key, _ = c.private_file(c.KEY)
    raw_key = raw_key.strip()
    c.require(re.fullmatch(rb"[A-Za-z0-9_.-]{8,256}", raw_key) is not None, "INVALID_KEY_FORMAT")
    bound = db.execute("SELECT value FROM settings WHERE name='key_sha'").fetchone()
    c.require(bound == (c.digest(raw_key),), "DIFFERENT_ACCOUNT_KEY")
    setup(db, clock())
    key = raw_key.decode("ascii")
    while True:
        stats, probes, remaining = state(db)
        emit({"stats_downloaded": stats, "remaining_stats": remaining,
              "campaign_calls": stats + probes, "campaign_calls_cap": CALL_CAP})
        if not remaining:
            return "PHASE_COMPLETE"
        if CALL_CAP - stats - probes <= 1:
            return "CAMPAIGN_CALL_LIMIT_REACHED"
        observed, quota = latest_evidence(db)
        now = clock()
        c.require(now >= observed, "CLOCK_MOVED_BACKWARDS")
        if quota["day"]["reset"] > now and 1000 - quota["day"]["remaining"] >= c.CAP_DAY - 1:
            return "LOCAL_DAILY_LIMIT"
        wait = max(0, math.ceil(observed + WAIT_SECONDS - now))
        if wait:
            emit({"wait_seconds": wait})
            sleep(wait)
        c.require(clock() >= observed + WAIT_SECONDS, "CLOCK_OR_SLEEP_REVIEW_REQUIRED")
        # No fixed-window inference: each new batch obtains a real quota response.
        pid, observed, quota = probe(db, key, send=send, clock=clock)
        budget = min(BATCH_CAP, remaining, CALL_CAP - stats - probes - 1,
                     c.CAP_DAY - (1000 - quota["day"]["remaining"]),
                     quota["minute"]["remaining"])
        if budget <= 0:
            return "LOCAL_OR_PROVIDER_LIMIT"
        approval = dict.fromkeys(("terms_reviewed", "pro_account_verified",
                                  "exclusive_account_use", "wire_contract_reviewed",
                                  "userland_offline_reviewed", "first_pilot_reviewed"), True)
        approval.update(phase="stats", max_attempts=budget,
                        initial_quota={"observed_utc": c.schema.stamp(observed), **quota})
        path = store / f"auto-approval-{pid:04d}.json"
        write_approval(path, approval)
        try:
            result = c.collect(db, path, send=send, clock=clock)
            status = result["status"]
        except c.Stop as exc:
            status = str(exc)
        emit({"batch_status": status, "batch_cap": budget})
        # A fresh probe may be used at a clean minute boundary, never to replay
        # a failed/unanswered request or bypass an unknown header/quarantine.
        new_stats, _, new_remaining = state(db)
        if status in ("APPROVAL_LIMIT_REACHED", "PHASE_COMPLETE"):
            c.require(new_stats > stats or not new_remaining, "NO_COLLECTION_PROGRESS")
            continue
        if status == "PROVIDER_QUOTA_STOP" and new_stats > stats:
            last_observed, last = latest_evidence(db)
            now = clock()
            if (last["day"]["reset"] > now and last["day"]["remaining"] > 0
                    and (last["minute"]["reset"] <= now or last["minute"]["remaining"] == 0)):
                continue
        return status


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--approve-stats", type=int)
    parser.add_argument("--approve-calls", type=int)
    args = parser.parse_args()
    try:
        if not args.execute:
            with c.archive(c.DEFAULT_STORE) as db:
                print(c.json_text(c.plan(db)))
            return 0
        c.require(args.approve_stats == STATS_CAP and args.approve_calls == CALL_CAP,
                  "EXPLICIT_CAMPAIGN_APPROVAL_REQUIRED")
        with c.archive(c.DEFAULT_STORE, write=True) as db:
            status = run(db, store=c.DEFAULT_STORE,
                         previous_approval=c.PRIVATE / "r11d-second-approval.json",
                         emit=lambda item: print(c.json_text(item), flush=True))
            print(c.json_text({"status": status, "plan": c.plan(db)}), flush=True)
            return int(status != "PHASE_COMPLETE")
    except c.Stop as exc:
        print(c.json_text({"status": str(exc)}), flush=True)
        return 1
    except (OSError, ValueError, TypeError, KeyError, sqlite3.Error):
        print(c.json_text({"status": "LOCAL_INPUT_OR_ARCHIVE_ERROR"}), flush=True)
        return 1
    except KeyboardInterrupt:
        print(c.json_text({"status": "INTERRUPTED"}), flush=True)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
