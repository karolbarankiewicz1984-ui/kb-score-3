"""T15.2A: read-only selection of nine missing POL details; no network or writes."""
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3

import kb3_soccer_data_schema as schema
from kb3_t15_pol_context_audit import (SEASONS, receipt, scoped_fixtures,
                                       subresource_identity)
from kb3_pol_r13_preflight import preflight as account_preflight

PLAN_SCHEMA = "kb3-t15-2a-pol-referee-details-plan-v1"
PER_SEASON = 3
MAX_DETAILS = 9
PROPOSED_HTTP_CAP = 10  # separate approval: 1 quota probe, 9 details, zero retries
FIELDS = ("fouls", "yellow_cards", "red_cards")


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode("utf-8")


def sha(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def exact_periods(item, field):
    """Both sides have nonnegative integer All + both halves with exact sums."""
    overview = item.get("overview")
    if not isinstance(overview, dict):
        return False
    values = overview.get(field)
    if not isinstance(values, dict):
        return False
    try:
        for side in schema.SIDES:
            a, h1, h2 = (values[p][side] for p in ("all", "first_half", "second_half"))
            if not all(type(v) is int and v >= 0 for v in (a, h1, h2)) or a != h1 + h2:
                return False
    except (KeyError, TypeError):
        return False
    return True


def raw_sha(db, endpoint):
    row = db.execute(
        """SELECT r.sha FROM checkpoints c JOIN receipts r ON r.id=c.receipt_id
           WHERE c.endpoint=?""", (endpoint,)).fetchone()
    schema.require(row is not None, "RECEIPT_SHA_REQUIRED")
    return row[0]


def was_seen(db, endpoint):
    # Never re-request a detail with any existing receipt (including rejected)
    # or attempt, including an interrupted attempt. No implicit retries.
    for table in ("attempts", "receipts", "checkpoints"):
        if db.execute("SELECT 1 FROM "+table+" WHERE endpoint=? LIMIT 1", (endpoint,)).fetchone():
            return True
    return False


def choose(matches, candidates):
    """Choose one deterministic midpoint of each third of the actual season."""
    ordered = sorted(matches.values(), key=lambda m: (schema.utc(m["kickoff_utc"]), m["id"]))
    n = len(ordered)
    selected = []
    for i in range(PER_SEASON):
        segment = ordered[i*n//PER_SEASON:(i+1)*n//PER_SEASON]
        allowed = [(j, candidates[m["id"]]) for j,m in enumerate(segment) if m["id"] in candidates]
        if not allowed:
            continue
        middle2 = len(segment)-1
        selected.append(min(allowed, key=lambda x: (abs(2*x[0]-middle2), x[0]))[1])
    return selected


def make_plan(db, now):
    cov = receipt(db, "/v1/coverage/leagues/" + schema.COMPETITION)
    schema.require(cov is not None, "POL_COVERAGE_REQUIRED")
    catalog = schema.coverage(cov[0])
    schema.require(catalog == cov[1] and set(catalog) == set(SEASONS)
                   and cov[2] <= now, "COVERAGE_DRIFT")
    account = account_preflight(db, now)
    plan = {"schema": PLAN_SCHEMA, "competition": schema.COMPETITION,
            "coverage_sha256": raw_sha(db, "/v1/coverage/leagues/"+schema.COMPETITION),
            "detail_cap": MAX_DETAILS, "proposed_http_cap": PROPOSED_HTTP_CAP,
            "targets": []}
    season_counts, all_ids = {}, set()
    for season in SEASONS:
        meta = catalog[season]
        matches, pages, total_pages, refs, shapes = scoped_fixtures(db, season, meta)
        schema.require(meta["finished"]==306 and pages==total_pages==4 and len(matches)==306,
                       "INCOMPLETE_POL_CANONICAL_LIST")
        schema.require(not (all_ids & set(matches)), "CROSS_SEASON_ID_CONFLICT")
        all_ids.update(matches)
        n = Counter()
        n["LIST_VERIFIED"] = len(matches)
        eligible = {}
        for mid, match in sorted(matches.items()):
            ep = "/v1/matches/" + mid
            detail = receipt(db, ep)
            if detail is not None:
                item = schema.obj(detail[0]["data"])
                schema.require(schema.fixture(item, season, meta["id"], detail[2].timestamp()) == match
                               and detail[1] == {"fixture": match}, "DETAIL_IDENTITY_DRIFT")
                n["DETAIL_CACHED"] += 1
                continue
            if refs.get(mid):
                n["REF_ID_IN_LIST_NO_DETAIL_NEEDED"] += 1
                continue
            if was_seen(db, ep):
                n["DETAIL_PRIOR_HISTORY_EXCLUDED"] += 1
                continue
            stats = receipt(db, ep+"/stats")
            if stats is None:
                n["NO_ACCEPTED_STATS"] += 1
                continue
            item = schema.obj(stats[0]["data"])
            subresource_identity(stats[0], item, match, meta["id"])
            schema.require(schema.stats(item)==stats[1] and stats[2] <= now, "STATS_NORMALIZED_OR_CLOCK_DRIFT")
            if not exact_periods(item, "fouls"):
                n["FOULS_PERIODS_NOT_VERIFIED"] += 1
                continue
            # Only availability, never values/outcomes, influences selection.
            fflags = {f: exact_periods(item,f) for f in FIELDS}
            eligible[mid] = {"fixture": match, "season_id": meta["id"],
                             "endpoint": ep, "stats_sha256": raw_sha(db, ep+"/stats"),
                             "period_sum_available": fflags}
            n["ELIGIBLE"] += 1
            for field, yes in fflags.items():
                n["ELIGIBLE_"+field] += int(yes)
        selected = choose(matches, eligible)
        n["SELECTED"] = len(selected)
        for t in selected:
            for field, yes in t["period_sum_available"].items():
                n["SELECTED_"+field] += int(yes)
        plan["targets"].extend(selected)
        season_counts[season] = dict(n)
    count = len(plan["targets"])
    schema.require(count <= MAX_DETAILS, "DETAIL_CAP")
    # Day/minute guard includes other campaigns and prior quota probes.
    local_ok = (
        account["POL_LOCAL_ACCOUNT_BINDING_PRESENT"] is True and
        account["POL_LOCAL_PENDING_ATTEMPTS"] == 0 and
        account["POL_LOCAL_PENDING_PROBES"] == 0 and
        account["POL_LOCAL_UTC_DAY_RESERVATIONS"] + PROPOSED_HTTP_CAP <= account["POL_LOCAL_UTC_DAY_CAP"] and
        account["POL_LOCAL_ROLLING_MINUTE_RESERVATIONS"] + PROPOSED_HTTP_CAP <= account["POL_LOCAL_ROLLING_MINUTE_CAP"] and
        account["POL_LOCAL_LATEST_ATTEMPT_HTTP"] in (200, None) and
        account["POL_LOCAL_LATEST_PROBE_HTTP"] in (200, None)
    )
    return plan, season_counts, account, local_ok


def main():
    path = Path.home()/"KB3/private/soccer-data/history.sqlite"
    try:
        schema.require(path.is_file() and not path.is_symlink(), "PRIVATE_DB_REQUIRED")
        with sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("BEGIN")
            plan, counts, account, local_ok = make_plan(db,datetime.now(timezone.utc))
        keys = ("LIST_VERIFIED", "DETAIL_CACHED", "REF_ID_IN_LIST_NO_DETAIL_NEEDED",
                "DETAIL_PRIOR_HISTORY_EXCLUDED","NO_ACCEPTED_STATS","FOULS_PERIODS_NOT_VERIFIED",
                "ELIGIBLE","SELECTED","SELECTED_fouls","SELECTED_yellow_cards","SELECTED_red_cards")
        print("T15_2A_POL_SEASON",*keys)
        for season, n in counts.items():
            print(season,*(n.get(k,0) for k in keys))
        for key in ("POL_LOCAL_ACCOUNT_BINDING_PRESENT","POL_LOCAL_UTC_DAY_RESERVATIONS",
                    "POL_LOCAL_ROLLING_MINUTE_RESERVATIONS","POL_LOCAL_PENDING_ATTEMPTS",
                    "POL_LOCAL_PENDING_PROBES","POL_LOCAL_LATEST_ATTEMPT_HTTP","POL_LOCAL_LATEST_PROBE_HTTP",
                    "POL_LOCAL_UTC_DAY_CAP","POL_LOCAL_ROLLING_MINUTE_CAP"):
            print(key,account[key])
        print("T15_2A_LOCAL_GUARDS_OK",local_ok)
        print("T15_2A_SELECTED",len(plan["targets"]))
        print("T15_2A_PLAN_SHA256",sha(plan))
        print("T15_2A_PROVIDER_REMAINING UNKNOWN_NO_FRESH_PROBE")
        print("T15_2A_PROPOSED_HTTP_CAP",PROPOSED_HTTP_CAP)
        print("T15_2A_AUTHORIZED_HTTP_ATTEMPTS",0)
        ready=local_ok and len(plan["targets"])==MAX_DETAILS
        print("T15_2A_STATUS", "PLAN_READY_FOR_SEPARATE_HTTP_APPROVAL" if ready else "PLAN_BLOCKED_REVIEW_REQUIRED")
        print("T15_2A_PREFLIGHT_READ_ONLY_PASS NO_PROVIDER_CALLS NO_TRAINING NO_PIT_CERTIFICATION")
    except Exception:
        raise SystemExit("T15_2A_STOP_LOCAL_INPUT_OR_INTEGRITY_CHECK_FAILED") from None


if __name__=="__main__":
    main()
