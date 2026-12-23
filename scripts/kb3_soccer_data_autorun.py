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
CREATE TABLE IF NOT EXISTS auto_probe_reviews (
    probe_id INTEGER PRIMARY KEY REFERENCES auto_probe_results(probe_id),
    reviewed REAL NOT NULL, reason TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS auto_probe_diagnostics (
    probe_id INTEGER PRIMARY KEY REFERENCES auto_probe_results(probe_id),
    safe_headers TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS auto_stats_404_reviews (
    request_id INTEGER PRIMARY KEY REFERENCES attempts(id),
    reviewed REAL NOT NULL
);
"""


def setup_ledger(db):
    db.executescript(SQL)
    for table in ("auto_campaign", "auto_probes", "auto_probe_results",
                  "auto_probe_reviews", "auto_probe_diagnostics", "auto_stats_404_reviews"):
        for action in ("UPDATE", "DELETE"):
            db.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_no_{action}
                            BEFORE {action} ON {table}
                            BEGIN SELECT RAISE(ABORT, 'IMMUTABLE_HISTORY'); END""")


def setup(db, now):
    setup_ledger(db)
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


def attempt_rows(db):
    return db.execute("""
        SELECT a.id,a.endpoint,r.status,r.decision,r.quota,r.id,r.observed_utc
        FROM attempts a LEFT JOIN receipts r ON r.request_id=a.id ORDER BY a.id
    """).fetchall()


def unresolved_attempts(db, pending_review_id=None):
    records = attempt_rows(db)
    absent_receipts = {row[0] for row in db.execute("SELECT receipt_id FROM unavailable_stats")}
    reviews = {row[0] for row in db.execute("SELECT request_id FROM auto_stats_404_reviews")}
    by_id = {row[0]: row for row in records}
    deferred_ids = set()
    for endpoint, first_id, retry_id, reason in db.execute(
            "SELECT endpoint,first_request_id,notfound_request_id,reason FROM deferred_stats"):
        first, retry = by_id.get(first_id), by_id.get(retry_id)
        c.require(first is not None and retry is not None and first_id in reviews
                  and first_id < retry_id and first[1] == retry[1] == endpoint
                  and first[2:4] == (404, "HTTP_404")
                  and retry[2:4] == (404, "HTTP_404_NOT_FOUND")
                  and reason == "OWNER_DEFERRED_NOT_FOUND",
                  "DEFERRED_STATS_EVIDENCE_CONFLICT")
        deferred_ids.update((first_id, retry_id))

    def valid(row):
        return row[4] is not None and (
            (row[2:4] == (200, "ACCEPTED")) or
            (row[2:4] == (404, "STATS_NOT_AVAILABLE") and row[5] in absent_receipts))

    bad = []
    for row in records:
        rid, endpoint, status, decision = row[:4]
        if valid(row) or rid in deferred_ids:
            continue
        if status == 404 and decision == "HTTP_404" and rid in reviews:
            later = [item for item in records if item[0] > rid and item[1] == endpoint]
            if len(later) == 1 and valid(later[0]):
                continue
            if not later and rid == pending_review_id:
                continue
        bad.append(row)
    return bad


def check_attempt_history(db, pending_review_id=None):
    c.require(not unresolved_attempts(db, pending_review_id), "ATTEMPT_REVIEW_REQUIRED")


def review_stats_404(db, now):
    """Review only the last ambiguous 404 for the next known historic stats URL."""
    c.require(not unresolved_probes(db), "QUOTA_PROBE_REVIEW_REQUIRED")
    pending = unresolved_attempts(db)
    if not pending:
        c.require(db.execute("SELECT 1 FROM auto_stats_404_reviews LIMIT 1").fetchone()
                  is not None, "STATS_404_REVIEW_NOT_ALLOWED")
        return None
    c.require(len(pending) == 1 and pending[0][2:4] == (404, "HTTP_404"),
              "STATS_404_REVIEW_NOT_ALLOWED")
    row = pending[0]
    rid, endpoint = row[:2]
    request = c.next_request(db, "stats")
    c.require(rid == db.execute("SELECT MAX(id) FROM attempts").fetchone()[0]
              and request is not None and request.kind == "stats"
              and request.endpoint == endpoint and row[6] is not None,
              "STATS_404_REVIEW_NOT_ALLOWED")
    c.require(now >= c.schema.utc(row[6]).timestamp() + WAIT_SECONDS,
              "STATS_404_REVIEW_WAIT_REQUIRED")
    with db:
        db.execute("INSERT OR IGNORE INTO auto_stats_404_reviews VALUES (?,?)", (rid, now))
    return rid


def defer_latest_not_found(db, now):
    """Owner sets aside one unresolved historic match, not a stats absence."""
    c.require(not unresolved_probes(db), "QUOTA_PROBE_REVIEW_REQUIRED")
    pending = unresolved_attempts(db)
    if not pending:
        c.require(bool(c.deferred_stats_ids(db)), "STATS_DEFER_NOT_ALLOWED")
        return
    c.require(len(pending) == 2 and pending[0][2:4] == (404, "HTTP_404")
              and pending[1][2:4] == (404, "HTTP_404_NOT_FOUND")
              and pending[0][1] == pending[1][1], "STATS_DEFER_NOT_ALLOWED")
    first, retry = pending
    rid, endpoint = retry[:2]
    request = c.next_request(db, "stats")
    c.require(rid == db.execute("SELECT MAX(id) FROM attempts").fetchone()[0]
              and db.execute("SELECT 1 FROM auto_stats_404_reviews WHERE request_id=?",
                             (first[0],)).fetchone() is not None
              and db.execute("SELECT COUNT(*) FROM attempts WHERE endpoint=?",
                             (endpoint,)).fetchone()[0] == 2
              and request is not None and request.kind == "stats"
              and request.endpoint == endpoint and retry[6] is not None,
              "STATS_DEFER_NOT_ALLOWED")
    fixture = c.known_fixture(db, request.match_id)
    c.require(fixture is not None and fixture["season"] == request.season
              and request.season in c.schema.BASE_SEASONS
              and c.cached(db, request) is None
              and request.match_id not in c.unavailable_stats_ids(db),
              "STATS_DEFER_NOT_ALLOWED")
    c.require(now >= c.schema.utc(retry[6]).timestamp() + WAIT_SECONDS,
              "STATS_DEFER_WAIT_REQUIRED")
    with db:
        db.execute("INSERT INTO deferred_stats VALUES (?,?,?,?,?,?,?)",
                   (endpoint, request.match_id, request.season, first[0], rid,
                    now, "OWNER_DEFERRED_NOT_FOUND"))


def unresolved_probes(db):
    return db.execute("""
        SELECT p.id,r.status,r.decision,r.observed
        FROM auto_probes p LEFT JOIN auto_probe_results r ON r.probe_id=p.id
        WHERE (r.probe_id IS NULL OR r.status IS NOT 200 OR
               r.decision IS NOT 'ACCEPTED' OR r.quota IS NULL)
        AND NOT EXISTS (
            SELECT 1 FROM auto_probe_reviews v WHERE v.probe_id=p.id
            AND r.status=200 AND r.decision='UNKNOWN_MINUTE_RESET' AND r.quota IS NULL
            AND v.reason='OWNER_REVIEWED_UNKNOWN_MINUTE_RESET'
            AND v.reviewed >= r.observed + 61
        )
        ORDER BY p.id
    """).fetchall()


def check_history(db, pending_review_id=None):
    check_attempt_history(db, pending_review_id)
    c.require(not unresolved_probes(db), "QUOTA_PROBE_REVIEW_REQUIRED")


def review_probe(db, probe_id, now):
    """Owner explicitly reviews one completed 200 / UNKNOWN_MINUTE_RESET probe.

    Keep the failed receipt and its spent call; it never becomes quota evidence.
    An unresolved transport/HTTP/header error or a match attempt is not cleared.
    """
    check_attempt_history(db)
    if c.has_table(db, "r11f_calls"):
        c.require(db.execute("SELECT 1 FROM r11f_calls WHERE probe_id=?", (probe_id,)).fetchone()
                  is None, "PROBE_REVIEW_NOT_ALLOWED")
    reviewed = db.execute("SELECT 1 FROM auto_probe_reviews WHERE probe_id=?",
                          (probe_id,)).fetchone()
    if reviewed:
        check_history(db)
        return
    pending = unresolved_probes(db)
    c.require(len(pending) == 1 and pending[0][:3] == (probe_id, 200, "UNKNOWN_MINUTE_RESET"),
              "PROBE_REVIEW_NOT_ALLOWED")
    observed = pending[0][3]
    latest = db.execute("SELECT MAX(id) FROM auto_probes").fetchone()[0]
    c.require(probe_id == latest and observed is not None, "PROBE_REVIEW_NOT_ALLOWED")
    c.require(now >= observed + WAIT_SECONDS, "PROBE_REVIEW_WAIT_REQUIRED")
    with db:
        db.execute("INSERT INTO auto_probe_reviews VALUES (?,?,?)",
                   (probe_id, now, "OWNER_REVIEWED_UNKNOWN_MINUTE_RESET"))


def state(db, pending_review_id=None):
    check_history(db, pending_review_id)
    report = c.plan(db)
    c.require(report.get("status") == "READY" and not report["quarantine"]
              and set(report["seasons"]) == set(c.schema.BASE_SEASONS)
              and all(item["remaining_upper_bound"]["list"] == 0
                      for item in report["seasons"].values()), "CAMPAIGN_ARCHIVE_REVIEW_REQUIRED")
    spent_stats, probes = historic_calls(db)
    downloaded = db.execute("""SELECT COUNT(*) FROM receipts r
        WHERE request_id>? AND status=200 AND decision='ACCEPTED'
        """ + historic_filter(db, "attempt_id", "r.request_id"), (START_ATTEMPTS,)).fetchone()[0]
    missing = report["stats_unavailable"]
    deferred = report["stats_deferred"]
    c.require(0 <= downloaded + missing + deferred <= STATS_CAP
              and spent_stats >= downloaded + missing + deferred
              and report["base_upper_bound"] == STATS_CAP - downloaded - missing - deferred
              and spent_stats + probes <= CALL_CAP, "CAMPAIGN_BUDGET_CONFLICT")
    return downloaded, probes, report["base_upper_bound"]


def historic_filter(db, column, identifier):
    if not c.has_table(db, "r11f_calls"):
        return ""
    return f" AND NOT EXISTS (SELECT 1 FROM r11f_calls f WHERE f.{column}={identifier})"


def historic_calls(db):
    attempts = db.execute("SELECT COUNT(*) FROM attempts a WHERE 1=1"
                          + historic_filter(db, "attempt_id", "a.id")).fetchone()[0]
    probes = db.execute("SELECT COUNT(*) FROM auto_probes p WHERE 1=1"
                        + historic_filter(db, "probe_id", "p.id")).fetchone()[0]
    return attempts - START_ATTEMPTS, probes


def campaign_calls(db):
    return sum(historic_calls(db))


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


def safe_quota_headers(headers):
    """Only numeric allowlisted quota headers; never store arbitrary response text."""
    safe = {}
    for window, fields in c.QUOTA_HEADERS.items():
        safe[window] = {}
        for field, name in fields.items():
            values = [value.strip() for header, value in headers
                      if header.lower() == name.lower()]
            if len(values) != 1:
                safe[window][field] = "MISSING" if not values else "DUPLICATE"
            else:
                safe[window][field] = (int(values[0]) if re.fullmatch(r"[0-9]{1,10}", values[0])
                                        else "INVALID")
    return safe


def probe(db, key, *, send, clock, emit, on_reserve=None, max_daily_remaining=None):
    started = clock()
    c.require_local_capacity(db, started)
    with db:
        pid = db.execute("INSERT INTO auto_probes(started) VALUES (?)", (started,)).lastrowid
        if on_reserve is not None:
            on_reserve(pid)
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
            if max_daily_remaining is not None:
                c.require(all(item["remaining"] < item["limit"] for item in quota.values()),
                          "INVALID_ACCOUNT_QUOTA")
                reset, ceiling = max_daily_remaining
                if quota["day"]["reset"] == reset:
                    quota["day"]["remaining"] = min(quota["day"]["remaining"], ceiling)
            decision = "ACCEPTED"
        except c.Stop as exc:
            decision = str(exc)
    diagnostics = safe_quota_headers(headers)
    with db:
        db.execute("INSERT INTO auto_probe_results VALUES (?,?,?,?,?)",
                   (pid, observed, status, decision,
                    c.json_text(quota) if decision == "ACCEPTED" else None))
        db.execute("INSERT INTO auto_probe_diagnostics VALUES (?,?)",
                   (pid, c.json_text(diagnostics)))
    if decision != "ACCEPTED":
        emit({"probe_id": pid, "http": status, "decision": decision,
              "observed_utc": c.schema.stamp(observed), "safe_headers": diagnostics})
    c.require(decision == "ACCEPTED", "QUOTA_PROBE_REVIEW_REQUIRED")
    return pid, observed, quota


def write_approval(path, data):
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600),
                   "w") as stream:
        json.dump(data, stream, sort_keys=True)
        stream.flush()
        os.fsync(stream.fileno())


def run(db, *, store, previous_approval, send=c.transport, clock=time.time,
        sleep=time.sleep, emit=print, review_probe_id=None, review_latest_stats_404=False,
        defer_latest_stats_not_found=False):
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
    if review_probe_id is not None:
        review_probe(db, review_probe_id, clock())
    c.require(not (review_latest_stats_404 and defer_latest_stats_not_found),
              "REVIEW_OR_DEFER_NOT_BOTH")
    if defer_latest_stats_not_found:
        defer_latest_not_found(db, clock())
    pending_review = review_stats_404(db, clock()) if review_latest_stats_404 else None
    key = raw_key.decode("ascii")
    while True:
        stats, probes, remaining = state(db, pending_review)
        calls = campaign_calls(db)
        report = c.plan(db)
        emit({"stats_downloaded": stats, "stats_unavailable": report["stats_unavailable"],
              "stats_deferred": report["stats_deferred"], "remaining_stats": remaining,
              "remaining_including_deferred": remaining + report["stats_deferred"],
              "campaign_calls": calls, "campaign_calls_cap": CALL_CAP})
        if not remaining:
            return c.phase_done_status(db, "stats")
        if CALL_CAP - calls <= 1:
            return "CAMPAIGN_CALL_LIMIT_REACHED"
        observed, quota = latest_evidence(db)
        now = clock()
        c.require(now >= observed, "CLOCK_MOVED_BACKWARDS")
        # Reviewed failed probes after the most recent valid quota snapshot
        # may already have consumed provider quota. Count them conservatively.
        unaccounted = db.execute("""
            SELECT COUNT(*) FROM auto_probes p LEFT JOIN auto_probe_results r ON p.id=r.probe_id
            WHERE COALESCE(r.observed,p.started) > ?
        """, (observed,)).fetchone()[0]
        unaccounted += db.execute("SELECT COUNT(*) FROM attempts WHERE started>?",
                                  (observed,)).fetchone()[0]
        if (quota["day"]["reset"] > now
                and 1000 - quota["day"]["remaining"] + unaccounted >= c.CAP_DAY - 1):
            return "LOCAL_DAILY_LIMIT"
        wait = max(0, math.ceil(observed + WAIT_SECONDS - now))
        if wait:
            emit({"wait_seconds": wait})
            sleep(wait)
        c.require(clock() >= observed + WAIT_SECONDS, "CLOCK_OR_SLEEP_REVIEW_REQUIRED")
        # No fixed-window inference: each new batch obtains a real quota response.
        pid, observed, quota = probe(db, key, send=send, clock=clock, emit=emit)
        budget = min(1 if pending_review is not None else BATCH_CAP, remaining,
                     CALL_CAP - calls - 1, c.CAP_DAY - (1000 - quota["day"]["remaining"]),
                     quota["minute"]["remaining"])
        if budget <= 0:
            return "LOCAL_OR_PROVIDER_LIMIT"
        approval = dict.fromkeys(("terms_reviewed", "pro_account_verified",
                                  "exclusive_account_use", "wire_contract_reviewed",
                                  "userland_offline_reviewed", "first_pilot_reviewed"), True)
        approval.update(phase="stats", max_attempts=budget,
                        initial_quota={"observed_utc": c.schema.stamp(observed), **quota})
        if pending_review is not None:
            approval["reviewed_stats_404_request_id"] = pending_review
        path = store / f"auto-approval-{pid:04d}.json"
        write_approval(path, approval)
        try:
            result = c.collect(db, path, send=send, clock=clock)
            status = result["status"]
        except c.Stop as exc:
            status = str(exc)
        emit({"batch_status": status, "batch_cap": budget})
        # A reviewed request must have actually received a valid response before
        # the previous ambiguous 404 can stop blocking the campaign.
        if pending_review is not None:
            if campaign_calls(db) == calls + 1:
                return status  # only the fresh quota probe ran; no GET of stats
            pending_review = None
        new_stats, _, new_remaining = state(db)
        if status in ("APPROVAL_LIMIT_REACHED", "PHASE_COMPLETE", "PHASE_COMPLETE_WITH_DEFERRED_STATS"):
            c.require(new_remaining < remaining or not new_remaining, "NO_COLLECTION_PROGRESS")
            continue
        if status == "PROVIDER_QUOTA_STOP" and new_remaining < remaining:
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
    parser.add_argument("--review-probe", type=int, help="Explicitly review a completed UNKNOWN_MINUTE_RESET probe")
    parser.add_argument("--review-latest-stats-404", action="store_true",
                        help="One explicit recheck of the last ambiguous historic stats 404")
    parser.add_argument("--defer-latest-stats-not-found", action="store_true",
                        help="Set aside the one explicitly rechecked NOT_FOUND fixture for later review")
    args = parser.parse_args()
    try:
        if not args.execute:
            c.require(args.review_probe is None and not args.review_latest_stats_404
                      and not args.defer_latest_stats_not_found,
                      "EXPLICIT_CAMPAIGN_APPROVAL_REQUIRED")
            with c.archive(c.DEFAULT_STORE) as db:
                print(c.json_text(c.plan(db)))
            return 0
        c.require(args.approve_stats == STATS_CAP and args.approve_calls == CALL_CAP,
                  "EXPLICIT_CAMPAIGN_APPROVAL_REQUIRED")
        with c.archive(c.DEFAULT_STORE, write=True) as db:
            status = run(db, store=c.DEFAULT_STORE,
                         previous_approval=c.PRIVATE / "r11d-second-approval.json",
                         emit=lambda item: print(c.json_text(item), flush=True),
                         review_probe_id=args.review_probe,
                         review_latest_stats_404=args.review_latest_stats_404,
                         defer_latest_stats_not_found=args.defer_latest_stats_not_found)
            print(c.json_text({"status": status, "plan": c.plan(db)}), flush=True)
            return int(status not in ("PHASE_COMPLETE", "PHASE_COMPLETE_WITH_DEFERRED_STATS"))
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
