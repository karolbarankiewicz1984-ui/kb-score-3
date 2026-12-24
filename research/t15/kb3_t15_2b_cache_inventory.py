"""T15.2A independent read-only audit + T15.2B cache metadata inventory.

No transport, key reads, protected ENG fixtures, model changes, or private writes.
Competition IDs are public Soccer Data catalog IDs checked 2026-12-24.
"""
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import re
import sqlite3
from urllib.parse import parse_qs

import kb3_t15_2_pol_referee_execute as pilot
from kb3_t15_pol_context_audit import receipt

schema = pilot.schema
COMPETITIONS = {
    "BEL": "competition_e9jx9l3sjb54",
    "ESP": "competition_ozwhqjc3z9ic",
    "FRA": "competition_7x8p84ket95z",
    "GER": "competition_897d0j7x1ypu",
    "ITA": "competition_oerg2ei7clgj",
    "NED": "competition_0ysw495fluac",
    "TUR": "competition_2jvfa40madhe",
}
SEASONS = {"2023/2024", "2024/2025", "2025/2026"}


def season_map(payload, cid):
    data = schema.obj(payload.get("data"))
    schema.require(data.get("id") == cid, "CATALOG_COMPETITION_CONFLICT")
    ids = {}
    seen = set()
    for entry in schema.rows(data.get("seasons")):
        row = schema.obj(entry)
        year = row.get("year")
        schema.require(isinstance(year, str), "CATALOG_YEAR_INVALID")
        m = re.fullmatch(r"(?:20)?(\d{2})/(?:20)?(\d{2})", year)
        if not m:
            continue
        label = "20"+m[1]+"/20"+m[2]
        if label not in SEASONS:
            continue
        sid = schema.native(row.get("id"), "season")
        schema.require(label not in ids and sid not in seen, "CATALOG_SEASON_CONFLICT")
        ids[label] = sid
        seen.add(sid)
    return ids


def scoped_list_count(db, table, cid, seasons):
    schema.require(table in ("checkpoints", "attempts", "receipts"), "TABLE_SCOPE")
    # Read endpoint metadata only for the seven known competition IDs or their
    # verified historical season IDs. Never read unscoped match bodies or ENG.
    needles = ["competition_id="+cid] + ["season_id="+sid for sid in seasons]
    where = " OR ".join("instr(endpoint,?)>0" for _ in needles)
    rows = db.execute("SELECT endpoint FROM "+table+
                      " WHERE substr(endpoint,1,12)='/v1/matches?' AND ("+where+")", needles)
    n = 0
    for (endpoint,) in rows:
        params = parse_qs(endpoint.split("?",1)[1])
        competitions = params.get("competition_id")
        season = params.get("season_id")
        if competitions == [cid]:
            if season and season[0] in seasons:
                n += 1
            elif not seasons:
                # Not enough season mapping to verify the list; still flag cache.
                n += 1
        elif competitions is None and season and len(season)==1 and season[0] in seasons:
            n += 1
    return n


def inventory(db):
    result = {}
    for scope,cid in COMPETITIONS.items():
        endpoint = "/v1/coverage/leagues/"+cid
        catalog = receipt(db, endpoint)
        ids = season_map(catalog[0],cid) if catalog else {}
        result[scope] = (
            int(catalog is not None), len(ids),
            db.execute("SELECT COUNT(*) FROM attempts WHERE endpoint=?",(endpoint,)).fetchone()[0],
            db.execute("SELECT COUNT(*) FROM receipts WHERE endpoint=?",(endpoint,)).fetchone()[0],
            scoped_list_count(db,"checkpoints",cid,set(ids.values())),
            scoped_list_count(db,"attempts",cid,set(ids.values())),
            scoped_list_count(db,"receipts",cid,set(ids.values())),
        )
    return result


def main():
    store = Path.home()/"KB3/private/soccer-data"
    directory = store/pilot.DIRNAME
    pilot.c.verify_private_dir(store)
    pilot.c.verify_private_dir(directory)
    pilot.secure_db_file(store/"history.sqlite")
    raw,_ = pilot.c.private_file(directory/"approval.json")
    marker = schema.obj(schema.decode(raw))
    schema.require(marker["approval"] == pilot.APPROVAL and
                   marker["approval_sha"] == pilot.APPROVAL_SHA, "APPROVAL_MARKER_MISMATCH")
    uri = (store/"history.sqlite").resolve().as_uri()+"?mode=ro"
    with closing(sqlite3.connect(uri,uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        out = pilot.verify_audit(db, marker["plan"])
        for k,v in out.items():
            print(k,v)
        schema.require(out["T15_2A_PILOT_STATUS"] == "COMPLETE"
                       and out["T15_2A_ATTEMPTS"] == 5
                       and out["T15_2A_ACCEPTED_DETAILS"] == 4
                       and out["T15_2A_REFEREE_ID"] == 4
                       and out["T15_2A_DISTINCT_REFEREES"] == 3, "OWNER_RECEIPT_MISMATCH")
        print("T15_2A_INDEPENDENT_READ_ONLY_AUDIT_PASS")
        rows = inventory(db)
        print("T15_2B_SCOPE COVERAGE_VERIFIED SEASONS_MAPPED COVERAGE_ATTEMPTS COVERAGE_RECEIPTS LIST_CHECKPOINTS LIST_ATTEMPTS LIST_RECEIPTS")
        for scope,counts in rows.items():
            print(scope,*counts)
        s = pilot.pre.preflight(db, datetime.now(timezone.utc))
        pilot.auto.check_history(db)
        for k in ("POL_LOCAL_ACCOUNT_BINDING_PRESENT","POL_LOCAL_UTC_DAY_RESERVATIONS",
                  "POL_LOCAL_ROLLING_MINUTE_RESERVATIONS","POL_LOCAL_PENDING_ATTEMPTS",
                  "POL_LOCAL_PENDING_PROBES","POL_LOCAL_LATEST_ATTEMPT_HTTP",
                  "POL_LOCAL_LATEST_PROBE_HTTP"):
            print(k,s[k])
        print("T15_2B_PROVIDER_REMAINING UNKNOWN_NO_FRESH_PROBE")
        print("T15_2B_CACHE_INVENTORY_PASS NO_PROVIDER_CALLS NO_TRAINING NO_PIT_CERTIFICATION")


if __name__=="__main__":
    try:
        main()
    except (schema.Stop,pilot.pre.Stop,sqlite3.Error,OSError,KeyError,ValueError,TypeError) as exc:
        code = str(exc) if isinstance(exc,(schema.Stop,pilot.pre.Stop)) else type(exc).__name__
        raise SystemExit("T15_2_B0_STOP "+code) from None
