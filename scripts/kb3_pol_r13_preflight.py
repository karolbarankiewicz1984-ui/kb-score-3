"""Read-only local preflight. Does not authorize or send a provider request."""
from datetime import datetime, timezone, timedelta
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3

COMPETITION = "competition_lvmv7dytkozr"
COVERAGE_ENDPOINT = "/v1/coverage/leagues/" + COMPETITION
TARGET = "2026/2027"
CAP_DAY, CAP_MINUTE = 800, 30
PILOT_PROPOSED_MAX = 7  # proposal only, not a reservation or approval


class Stop(ValueError):
    pass


def need(ok, code):
    if not ok:
        raise Stop(code)


def decode(raw):
    def pairs(items):
        result = dict(items)
        need(len(result) == len(items), "DUPLICATE_JSON_KEYS")
        return result
    def invalid(_):
        raise Stop("INVALID_JSON_NUMBER")
    try:
        return json.loads(raw, object_pairs_hook=pairs, parse_constant=invalid)
    except (TypeError, ValueError, UnicodeError) as exc:
        if isinstance(exc, Stop):
            raise
        raise Stop("INVALID_JSON") from None


def obj(v):
    need(isinstance(v, dict), "INVALID_OBJECT")
    return v


def utc(s):
    need(isinstance(s, str) and "T" in s and s.endswith(("Z", "+00:00")), "UTC_REQUIRED")
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        raise Stop("INVALID_UTC") from None


def count_value(x, high):
    need(type(x) is int and 0 <= x <= high, "INVALID_CATALOG_COUNT")
    return x


def catalog_scope(raw):
    data = obj(obj(decode(raw)).get("data"))
    need(data.get("id") == COMPETITION, "WRONG_COMPETITION")
    seasons = data.get("seasons")
    need(isinstance(seasons, list), "INVALID_CATALOG_SEASONS")
    mapping, seen = {}, set()
    for entry in seasons:
        entry = obj(entry)
        year = entry.get("year")
        need(isinstance(year, str), "INVALID_CATALOG_YEAR")
        parts = re.fullmatch(r"(?:20)?(\d{2})/(?:20)?(\d{2})", year)
        if not parts:
            continue
        label = "20"+parts[1]+"/20"+parts[2]
        sid = entry.get("id")
        need(isinstance(sid, str) and re.fullmatch(r"season_[a-zA-Z0-9]{1,48}", sid),
             "INVALID_SEASON_ID")
        need(label not in mapping and sid not in seen, "CONFLICTING_SEASON_MAPPING")
        mapping[label] = entry
        seen.add(sid)
    need(TARGET in mapping, "TARGET_SEASON_NOT_IN_CATALOG")
    item = mapping[TARGET]
    finished = count_value(obj(item.get("events")).get("finished"), 306)
    stats = count_value(obj(obj(item.get("data_types")).get("team_stats")).get("covered_events"), finished)
    return item["id"], finished, stats


def has_table(db, name):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                      (name,)).fetchone() is not None


def reservations(db, table, start, end=None, inclusive=True):
    # Table names are fixed by the caller, never read from a provider.
    need(table in ("attempts", "auto_probes"), "INVALID_LEDGER_TABLE")
    sql = "SELECT COUNT(*) FROM " + table + " WHERE started" + (">=?" if inclusive else ">?")
    bindings = (start,)
    if end is not None:
        sql += " AND started<?"
        bindings += (end,)
    return db.execute(sql, bindings).fetchone()[0]


def preflight(db, now):
    need(now.tzinfo is not None and now.utcoffset() == timedelta(0), "UTC_REQUIRED")
    d = db.execute("""
        SELECT r.sha,r.raw_sha,b.body,r.recorded_utc,r.decision,r.endpoint
        FROM checkpoints c JOIN receipts r ON r.id=c.receipt_id
        JOIN raw b ON b.sha=r.raw_sha WHERE c.endpoint=?
    """, (COVERAGE_ENDPOINT,)).fetchone()
    need(d is not None and d[4] == "ACCEPTED" and d[5] == COVERAGE_ENDPOINT,
         "COVERAGE_RECEIPT_NOT_ACCEPTED")
    need(isinstance(d[2], bytes) and sha256(d[2]).hexdigest() == d[0] == d[1],
         "COVERAGE_RECEIPT_SHA_MISMATCH")
    recorded = utc(d[3])
    need(recorded <= now, "COVERAGE_RECORDED_IN_FUTURE")
    season_id, declared_finished, declared_stats = catalog_scope(d[2])
    fixture_count, checkpoint_count = db.execute("""
        SELECT COUNT(*),COUNT(c.endpoint)
        FROM fixtures f LEFT JOIN checkpoints c ON c.endpoint='/v1/matches/'||f.match_id||'/stats'
        WHERE json_extract(f.normalized,'$.season')=?
    """,(TARGET,)).fetchone()
    today = now.replace(hour=0,minute=0,second=0,microsecond=0).timestamp()
    epoch = now.timestamp()
    end = today + 86400
    tables = ["attempts"]
    probes_present = has_table(db,"auto_probes")
    if probes_present:
        need(has_table(db,"auto_probe_results"), "PROBE_LEDGER_INCOMPLETE")
        tables.append("auto_probes")
    future = sum(reservations(db,t,epoch,inclusive=False) for t in tables)
    need(future == 0, "LOCAL_CLOCK_BEHIND_RESERVATIONS")
    day = sum(reservations(db,t,today,end) for t in tables)
    minute = sum(reservations(db,t,epoch-60,inclusive=False) for t in tables)
    pending_attempts = db.execute("""
        SELECT COUNT(*) FROM attempts a LEFT JOIN receipts r ON r.request_id=a.id
        WHERE r.id IS NULL
    """).fetchone()[0]
    pending_probes = (db.execute("""
        SELECT COUNT(*) FROM auto_probes p LEFT JOIN auto_probe_results r ON r.probe_id=p.id
        WHERE r.probe_id IS NULL
    """).fetchone()[0] if probes_present else 0)
    last = db.execute("""
        SELECT r.status FROM attempts a LEFT JOIN receipts r ON r.request_id=a.id
        ORDER BY a.id DESC LIMIT 1
    """).fetchone()
    last_probe = (db.execute("""
        SELECT r.status FROM auto_probes p LEFT JOIN auto_probe_results r ON r.probe_id=p.id
        ORDER BY p.id DESC LIMIT 1
    """).fetchone() if probes_present else None)
    # This is only presence of a local account binding, not account validity.
    bound = db.execute("SELECT EXISTS(SELECT 1 FROM settings WHERE name='key_sha')").fetchone()[0] == 1
    return {
        "POL_PREFLIGHT_AS_OF_UTC": now.isoformat(),
        "POL_COVERAGE_RECEIPT_VERIFIED": True,
        "POL_SEASON_ID_HISTORICAL_CATALOG": season_id,
        "POL_CATALOG_RECORDED_UTC": recorded.isoformat(),
        "POL_CATALOG_AGE_HOURS": round((now-recorded).total_seconds()/3600,2),
        "POL_CATALOG_DECLARED_FINISHED": declared_finished,
        "POL_CATALOG_DECLARED_STATS": declared_stats,
        "POL_LOCAL_2627_FIXTURES": fixture_count,
        "POL_LOCAL_2627_STATS_CHECKPOINTS": checkpoint_count,
        "POL_LOCAL_ACCOUNT_BINDING_PRESENT": bound,
        "POL_LOCAL_UTC_DAY_RESERVATIONS": day,
        "POL_LOCAL_ROLLING_MINUTE_RESERVATIONS": minute,
        "POL_LOCAL_UTC_DAY_CAP": CAP_DAY,
        "POL_LOCAL_ROLLING_MINUTE_CAP": CAP_MINUTE,
        "POL_LOCAL_PENDING_ATTEMPTS": pending_attempts,
        "POL_LOCAL_PENDING_PROBES": pending_probes,
        "POL_LOCAL_LATEST_ATTEMPT_HTTP": last[0] if last else None,
        "POL_LOCAL_LATEST_PROBE_HTTP": last_probe[0] if last_probe else None,
        "POL_PROVIDER_REMAINING": "UNKNOWN_NO_FRESH_PROBE",
        "POL_PROPOSED_PILOT_MAX_ATTEMPTS": PILOT_PROPOSED_MAX,
        "POL_AUTHORIZED_ADDITIONAL_ATTEMPTS": 0,
        "POL_REAL_PILOT_READY": False,
        "POL_PILOT_STATUS": ("BLOCKED_NO_CURRENT_CACHE" if not fixture_count
                            else "LOCAL_CACHE_PRESENT_REQUIRES_REVIEW"),
    }


def main():
    dbfile = Path.home() / "KB3/private/soccer-data/history.sqlite"
    need(dbfile.is_file() and not dbfile.is_symlink(), "HISTORY_DB_MISSING_OR_SYMLINK")
    with sqlite3.connect(dbfile.resolve().as_uri()+"?mode=ro", uri=True) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        result = preflight(db, datetime.now(timezone.utc))
    for k,v in result.items():
        print(k, v)
    print("POL_PREFLIGHT_READ_ONLY_NO_PROVIDER_CALLS")


if __name__ == "__main__":
    try:
        main()
    except (Stop, sqlite3.Error) as exc:
        raise SystemExit("POL_PREFLIGHT_STOP " + (str(exc) if isinstance(exc, Stop)
                                                else "SQLITE_READ_ERROR")) from None
