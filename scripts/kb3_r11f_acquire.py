"""Controlled UserLAnd acquisition for the frozen POL 2025/26 benchmark."""
from __future__ import annotations

import argparse
import math
import os
import sqlite3
import time

from scripts import kb3_r11e_soccer_data as source
from scripts import kb3_r11f_experiment as experiment
from scripts import kb3_r11f_soccer_data as offline
from scripts import kb3_soccer_data_autorun as auto
from scripts import kb3_soccer_data_collector as c

SEASON = c.schema.SHARED_SEASON
LIST_CAP = 4
STATS_CAP = 305
FIRST_CAP = 2
CALL_CAP = 350

SQL = """
CREATE TABLE IF NOT EXISTS r11f_approvals (
    phase TEXT PRIMARY KEY CHECK(phase IN ('first-page','resume')),
    season_id TEXT NOT NULL, excluded_id TEXT NOT NULL, freeze_sha TEXT NOT NULL,
    call_cap INTEGER NOT NULL, first_page_sha TEXT, approved_utc TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS r11f_calls (
    probe_id INTEGER UNIQUE REFERENCES auto_probes(id),
    attempt_id INTEGER UNIQUE REFERENCES attempts(id),
    CHECK ((probe_id IS NULL) != (attempt_id IS NULL))
);
"""


def scope(db, store):
    freeze_path = store / experiment.FREEZE_NAME
    c.require(freeze_path.exists(), "R11F_FREEZE_REQUIRED")
    saved = c.schema.decode(c.private_file(freeze_path)[0])
    catalog = source.load_catalog(db)
    season = source.season_item(catalog, SEASON)
    c.require(season["team_stats"] == STATS_CAP + 1, "R11F_COVERAGE_REVIEW_REQUIRED")
    excluded = offline.pilot_id(db, catalog)
    source.checkpoint(db, c.Request("stats", SEASON, season["id"], excluded))
    fitted, _, _ = experiment.fit_models(db, catalog)
    freeze_sha = experiment.prior.digest(saved)
    c.require(freeze_sha == experiment.prior.digest(fitted), "R11F_FREEZE_MISMATCH")
    return catalog, season, excluded, freeze_sha


def state(db, catalog, season, excluded, now):
    report = offline.acquisition_plan(db, catalog, excluded, now)
    c.require(not (c.unavailable_stats_ids(db, SEASON) or c.deferred_stats_ids(db, SEASON)),
              "R11F_STATS_OUTCOME_REVIEW_REQUIRED")
    pages, total, ids = c.season_state(db, SEASON, season)
    c.require(total == LIST_CAP and pages == report["verified_full_size_pages"],
              "R11F_PAGINATION_CONFLICT")
    if pages < total:
        requests = [c.Request("list", SEASON, season["id"], page=page)
                    for page in range(pages + 1, total + 1)]
    else:
        indexed = {mid for (mid,) in db.execute(
            "SELECT match_id FROM fixtures WHERE json_extract(normalized, '$.season')=?", (SEASON,)
        )}
        c.require(ids == indexed, "R11F_FIXTURE_INDEX_MISMATCH")
        candidates = [c.Request("stats", SEASON, season["id"], mid)
                      for mid in sorted(ids - {excluded})]
        requests = [request for request in candidates if db.execute(
            "SELECT 1 FROM checkpoints WHERE endpoint=?", (request.endpoint,)
        ).fetchone() is None]
        c.require(len(requests) == report["remaining_stats_upper_bound"] <= STATS_CAP,
                  "R11F_STATS_SCOPE_CONFLICT")
    # Stopping after the first page and again after the full list can add probes.
    first_page = int(pages == 0)
    list_after_first = total - pages - first_page
    stats = report["remaining_stats_upper_bound"]
    probes = first_page + bool(list_after_first) + math.ceil(stats / auto.BATCH_CAP)
    spent = campaign_calls(db)
    report.pop("campaign_ceiling_from_r11d")
    report.pop("provider_api_calls")
    return {
        **report, "mode": "OFFLINE_PLAN", "r11f_campaign_cap": CALL_CAP, "r11f_calls_reserved": spent,
        "r11f_calls_left_under_ceiling": CALL_CAP - spent, "first_page_call_cap": FIRST_CAP,
        "estimated_quota_probes": probes,
        "planned_calls_before_retries_upper_bound": total - pages + stats + probes,
    }, requests


def campaign_calls(db):
    if not c.has_table(db, "r11f_calls"):
        return 0
    return db.execute("SELECT COUNT(*) FROM r11f_calls").fetchone()[0]


def check_history(db):
    # Old reviewed 404s/probes keep their R11d dispositions. R11f has no retry
    # or deferral path, including if an R11d review later acknowledges a probe.
    auto.check_history(db)
    c.require(not c.plan(db)["quarantine"], "R11F_QUARANTINE_REVIEW_REQUIRED")
    unresolved = db.execute("""
        SELECT 1 FROM r11f_calls f
        LEFT JOIN receipts r ON r.request_id=f.attempt_id
        LEFT JOIN auto_probe_results p ON p.probe_id=f.probe_id
        WHERE (f.attempt_id IS NOT NULL AND
                (r.status IS NOT 200 OR r.decision IS NOT 'ACCEPTED' OR r.quota IS NULL))
           OR (f.probe_id IS NOT NULL AND
                (p.status IS NOT 200 OR p.decision IS NOT 'ACCEPTED' OR p.quota IS NULL))
    """).fetchone()
    c.require(unresolved is None, "R11F_ATTEMPT_REVIEW_REQUIRED")


def authorize(db, phase, season, excluded, freeze_sha, now):
    first = c.Request("list", SEASON, season["id"])
    if phase == "resume":
        c.require(db.execute("SELECT 1 FROM r11f_approvals WHERE phase='first-page'").fetchone()
                  is not None, "R11F_FIRST_PAGE_APPROVAL_REQUIRED")
        page = db.execute("""
            SELECT r.sha FROM checkpoints cp JOIN receipts r ON r.id=cp.receipt_id
            WHERE cp.endpoint=?
        """, (first.endpoint,)).fetchone()
        c.require(page is not None, "R11F_FIRST_PAGE_REVIEW_REQUIRED")
        page_sha = page[0]
    else:
        page_sha = None
    existing = {row[0]: row[1:] for row in db.execute(
        "SELECT phase,season_id,excluded_id,freeze_sha,call_cap,first_page_sha FROM r11f_approvals"
    )}
    binding = (season["id"], excluded, freeze_sha)
    c.require(all(item[:3] == binding for item in existing.values()),
              "R11F_CAMPAIGN_BINDING_MISMATCH")
    cap = FIRST_CAP if phase == "first-page" else CALL_CAP
    values = (*binding, cap, page_sha)
    if phase in existing:
        c.require(existing[phase] == values, "R11F_CAMPAIGN_APPROVAL_MISMATCH")
    else:
        with db:
            db.execute("INSERT INTO r11f_approvals VALUES (?,?,?,?,?,?,?)",
                       (phase, *values, c.schema.stamp(now)))
    return cap


def prior_quota(db, clock, sleep, emit):
    observed, quota = auto.latest_evidence(db)
    latest_start = db.execute("""
        SELECT MAX(started) FROM (
            SELECT started FROM attempts UNION ALL SELECT started FROM auto_probes
        )
    """).fetchone()[0]
    boundary = max(observed, latest_start or observed)
    now = clock()
    c.require(now >= boundary, "CLOCK_MOVED_BACKWARDS")
    if not campaign_calls(db):
        c.require(c.day_window(now)[0] >= c.day_window(boundary)[1],
                  "R11F_START_AFTER_UTC_RESET")
    wait = math.ceil(boundary + auto.WAIT_SECONDS - now)
    if wait > 0:
        emit({"wait_seconds": wait})
        sleep(wait)
    now = clock()
    c.require(now >= boundary + auto.WAIT_SECONDS, "CLOCK_OR_SLEEP_REVIEW_REQUIRED")
    day = quota["day"]
    remaining = day["remaining"] - c.reservation_count(db, observed)
    if day["reset"] > now:
        c.require(remaining > c.WINDOWS["day"] - c.CAP_DAY, "LOCAL_DAILY_LIMIT")
    return day["reset"], remaining - 1


def run(db, store, phase, *, send=c.transport, clock=time.time, sleep=time.sleep, emit=print):
    """Run after the CLI has recorded the owner's explicit scope and budget inputs."""
    catalog, season, excluded, freeze_sha = scope(db, store)
    report, requests = state(db, catalog, season, excluded, clock())
    if phase == "plan":
        return report

    auto.setup_ledger(db)
    db.executescript(SQL)
    for table in ("r11f_approvals", "r11f_calls"):
        for action in ("UPDATE", "DELETE"):
            db.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_no_{action}
                            BEFORE {action} ON {table}
                            BEGIN SELECT RAISE(ABORT, 'IMMUTABLE_HISTORY'); END""")
    check_history(db)
    cap = authorize(db, phase, season, excluded, freeze_sha, clock())
    while True:
        emit({**report, "r11f_authorized_attempts": cap})
        if phase == "first-page" and report["verified_full_size_pages"]:
            return "R11F_FIRST_PAGE_REVIEW_REQUIRED"
        if not requests:
            return "R11F_ACQUISITION_COMPLETE"
        spent = campaign_calls(db)
        c.require(cap - spent >= 2, "R11F_CAMPAIGN_CALL_LIMIT")
        key = c.account_key(db)
        quota_ceiling = prior_quota(db, clock, sleep, emit)
        pid, observed, quota = auto.probe(
            db, key.decode("ascii"), send=send, clock=clock, emit=emit,
            max_daily_remaining=quota_ceiling,
            on_reserve=lambda rid: db.execute("INSERT INTO r11f_calls(probe_id) VALUES (?)", (rid,)),
        )
        emit({"quota_probe": pid, "observed_utc": c.schema.stamp(observed),
              "provider_quota": quota})
        capacity = offline.local_capacity(db, clock())
        day_budget = c.CAP_DAY - (c.WINDOWS["day"] - quota["day"]["remaining"])
        budget = min(auto.BATCH_CAP, cap - spent - 1, day_budget, quota["minute"]["remaining"],
                     capacity["local_day_slots"], capacity["local_rolling_minute_slots"])
        if budget <= 0:
            return "LOCAL_OR_PROVIDER_LIMIT"
        config = {"phase": "stats", "seed": (observed, quota),
                  "first_pilot_reviewed": True, "max_attempts": budget}
        approval_sha = c.digest(f"r11f:{phase}:{freeze_sha}:{pid}".encode())
        batch = iter(requests[:budget])
        try:
            result = c.collect_batch(
                db, approval_sha, config, lambda: next(batch, None),
                send=send, clock=clock, key=key, strict_quota=True,
                on_reserve=lambda rid: db.execute(
                    "INSERT INTO r11f_calls(attempt_id) VALUES (?)", (rid,)
                ),
            )
        except c.Stop as exc:
            if str(exc) != "PROVIDER_QUOTA_STOP":
                raise
            result = {"status": str(exc)}
        emit({"batch_status": result["status"], "batch_cap": budget})
        if result["status"] == "PROVIDER_QUOTA_STOP":
            _, evidence = auto.latest_evidence(db)
            if (evidence["day"]["remaining"] <= c.WINDOWS["day"] - c.CAP_DAY
                    or evidence["day"]["reset"] <= clock()):
                return "PROVIDER_QUOTA_STOP"
        elif result["status"] not in ("PHASE_COMPLETE", "PHASE_COMPLETE_WITH_DEFERRED_STATS"):
            return result["status"]
        report, requests = state(db, catalog, season, excluded, clock())


def main(argv=None):
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", nargs="?", choices=("plan", "first-page", "resume"), default="plan")
    parser.add_argument("--approve-calls", type=int)
    parser.add_argument("--approve-stats", type=int)
    parser.add_argument("--confirm-account-reviewed", action="store_true")
    parser.add_argument("--review-first-page", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.phase == "plan":
            c.require(args.approve_calls is None and args.approve_stats is None
                      and not args.confirm_account_reviewed and not args.review_first_page,
                      "R11F_PLAN_IS_READ_ONLY")
        elif args.phase == "first-page":
            c.require(args.approve_calls == FIRST_CAP and args.approve_stats is None
                      and args.confirm_account_reviewed and not args.review_first_page,
                      "R11F_FIRST_PAGE_APPROVAL_REQUIRED")
        else:
            c.require(args.approve_calls == CALL_CAP and args.approve_stats == STATS_CAP
                      and args.confirm_account_reviewed and args.review_first_page,
                      "R11F_SEPARATE_CAMPAIGN_APPROVAL_REQUIRED")
        c.verify_private_dir(c.DEFAULT_STORE)
        with c.archive(c.DEFAULT_STORE, write=args.phase != "plan") as db:
            c.require(db is not None, "R11F_ARCHIVE_NOT_FOUND")
            result = run(db, c.DEFAULT_STORE, args.phase,
                         emit=lambda item: print(c.json_text(item), flush=True))
        print(c.json_text(result if isinstance(result, dict) else {"status": result}), flush=True)
        return int(isinstance(result, str) and result not in (
            "R11F_FIRST_PAGE_REVIEW_REQUIRED", "R11F_ACQUISITION_COMPLETE",
        ))
    except c.Stop as exc:
        print(c.json_text({"status": str(exc)}), flush=True)
        return 1
    except (OSError, sqlite3.Error, ValueError, TypeError, KeyError):
        print(c.json_text({"status": "R11F_LOCAL_INPUT_OR_ARCHIVE_ERROR"}), flush=True)
        return 1
    except KeyboardInterrupt:
        print(c.json_text({"status": "INTERRUPTED"}), flush=True)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
