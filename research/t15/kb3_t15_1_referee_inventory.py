"""One pinned existing historical archive; local in-memory read-only referee audit."""
import argparse
from collections import Counter
from datetime import timedelta
import hashlib
import json
from pathlib import Path
import re
import sqlite3

from src.kb3_pit_ledger import as_utc
from src.kb3_pitch_uefa_evidence import restore

SCOPES = ("BEL","ESP","FRA","GER","ITA","NED","POL","TUR")
SEASONS = ("2023/2024","2024/2025","2025/2026","2026/2027")
EXPECTED = {
    "BEL": (311,312,313,135), "ESP": (379,380,380,172),
    "FRA": (306,306,306,126), "GER": (306,305,306,126),
    "ITA": (380,380,380,160), "NED": (309,309,309,151),
    "POL": (None,None,306,162), "TUR": (379,341,306,144),
}
ARCHIVE_SHAS = {
    "HISTORICAL_BACKFILL_REPORT.json": "f977002428b182a9fe8a64b787acd370a74d9fd2",
    "HISTORICAL_SOURCE.enc": "109890fa181dbedfb2b809095d4531f62ce79f4d",
    "HISTORICAL_SOURCE.manifest.json": "a9f0165f7c99a756244faee989b9479ed0cef177",
}
DB_SHA = "57e56e854adc16414ad1e01643619fa9357f11f78ab24b9e37f916b4a2ad5c1d"
PREFIX = "pitchapi:history:fixtures:"
FIELDS = ("fouls","yellow_cards","red_cards")


def need(ok, code):
    if not ok:
        raise ValueError(code)


def git_blob(path):
    b = path.read_bytes()
    return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()


def shape(row):
    """Provider-scoped possible identifier only; never equate text names to IDs."""
    ref, explicit = row.get("referee"), row.get("referee_id")
    embedded = ref.get("id") if isinstance(ref, dict) else None
    ids = [v for v in (explicit, embedded) if v is not None]
    if ids:
        if not all(isinstance(v,str) and re.fullmatch(r"[A-Za-z0-9_-]{1,128}",v) for v in ids):
            return "OTHER"
        return "ID_FIELD" if len(set(ids)) == 1 else "CONFLICT"
    name = ref.get("name") if isinstance(ref,dict) else ref
    if isinstance(name,str) and name.strip():
        return "NAME_ONLY"
    return "MISSING" if ref is None or ref == "" else "OTHER"


def summarize(receipts, expected=EXPECTED):
    counts, matches = {}, {}
    total_ids = set()
    for rec in receipts:
        resource = rec["resource"]
        if not resource.startswith(PREFIX):
            continue
        scope, _, season = resource[len(PREFIX):].partition(":")
        if scope not in expected:
            continue  # never inspect payloads for ENG, UCL or other scopes
        need(season in SEASONS, "SEASON")
        need(expected[scope][SEASONS.index(season)] is not None, "UNEXPECTED_SCOPE_SEASON")
        key = (scope,season)
        need(key not in counts,"DUPLICATE_LIST")
        obs = as_utc(rec["completed_at_utc"])
        cnt = Counter()
        items = rec["payload"]["matches"]
        need(isinstance(items,list),"LIST_SHAPE")
        for m in items:
            mid = m["id"]
            need(isinstance(mid,str) and mid.startswith("m_"),"MATCH_ID")
            need(mid not in total_ids,"DUPLICATE_MATCH")
            total_ids.add(mid)
            home,away = m["home_team"]["id"],m["away_team"]["id"]
            need(isinstance(home,str) and home.startswith("t_") and
                 isinstance(away,str) and away.startswith("t_") and home!=away,"TEAMS")
            ko = as_utc(m["time_utc"])
            year = int(season[:4])
            need(ko.year in (year,year+1),"SEASON_CLOCK")
            typ = shape(m)
            if m["status"]=="finished" and ko+timedelta(hours=3)<=obs:
                cnt["FINISHED"]+=1
                cnt[typ]+=1
                matches[(scope,mid)] = (season,ko,home,away,typ)
            elif m["status"]=="not_started" and ko>=obs+timedelta(minutes=90):
                need(m.get("score_home") is None and m.get("score_away") is None,"FUTURE_SCORE")
                cnt["FUTURE_BEFORE_90"]+=1
                cnt["FUTURE_"+typ]+=1
        need(cnt["FINISHED"]==expected[scope][SEASONS.index(season)],"REPORT_COUNT_MISMATCH")
        counts[key] = cnt
    need(set(counts)=={(s,y) for s,v in expected.items() for y,n in zip(SEASONS,v) if n is not None},"MISSING_LIST")
    return counts,matches


def pair(items, field):
    rows = [r for r in items if isinstance(r,dict) and r.get("key")==field]
    if len(rows)!=1: return False
    return all(isinstance(rows[0].get(side),str) and
               re.fullmatch(r"[0-9]+",rows[0][side]) for side in ("home","away"))


def file_sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def local_overlap(path,matches):
    if not path.is_file(): return None,"PINNED_DB_MISSING"
    if file_sha(path)!=DB_SHA: return None,"PINNED_DB_SHA_MISMATCH"
    cnt = Counter()
    marks = ",".join("?" for _ in SCOPES)
    with sqlite3.connect(path.resolve().as_uri()+"?mode=ro&immutable=1",uri=True) as db:
        db.execute("PRAGMA query_only=ON")
        for s,season,mid,ko,h,a,items in db.execute(
            "SELECT scope,season,match_id,kickoff_utc,home_team_id,away_team_id,stat_items_json "
            "FROM observations WHERE scope IN ("+marks+")",SCOPES):
            key=(s,mid)
            if key not in matches: continue
            y,k,home,away,typ=matches[key]
            if (season,as_utc(ko),h,a)!=(y,k,home,away):
                cnt[s,season,"IDENTITY_CONFLICT"]+=1
                continue
            cnt[s,season,"MATCHED"]+=1
            if typ not in ("ID_FIELD","NAME_ONLY"): continue
            data=json.loads(items)
            for field in FIELDS:
                if pair(data,field): cnt[s,season,typ+"_"+field]+=1
    need(file_sha(path)==DB_SHA,"DB_CHANGED")
    return cnt,"PINNED_DB_OK"


def run(directory,key,db):
    for name,digest in ARCHIVE_SHAS.items():
        need(git_blob(directory/name)==digest,"ARCHIVE_PIN")
    report=json.loads((directory/"HISTORICAL_BACKFILL_REPORT.json").read_bytes())
    manifest=json.loads((directory/"HISTORICAL_SOURCE.manifest.json").read_bytes())
    need(report["protected_premier_league_test_accessed"] is False and
         report["source_ciphertext_sha256"]==manifest["ciphertext_sha256"] and
         report["source_chain_sha256"]==manifest["proof"]["final_chain_sha256"],"REPORT_LINEAGE")
    # Verified existing collector envelope, no provider connection, no plaintext on disk.
    rec=restore(directory/"HISTORICAL_SOURCE.enc",directory/"HISTORICAL_SOURCE.manifest.json",
                key,include_receipts=True)["receipts"]
    counts,matches=summarize(rec)
    overlap,status=local_overlap(db,matches)
    cols=("FINISHED","ID_FIELD","NAME_ONLY","MISSING","OTHER","CONFLICT",
          "FUTURE_BEFORE_90","FUTURE_ID_FIELD","FUTURE_NAME_ONLY")
    print("T15_1_PITCH_SCOPE SEASON",*cols)
    for (s,y),n in sorted(counts.items()):
        print(s,y,*(n[c] for c in cols))
    print("T15_1_PITCH_LOCAL_STATS",status)
    if overlap is not None:
        cols=("MATCHED","IDENTITY_CONFLICT")+tuple(t+"_"+f for t in ("ID_FIELD","NAME_ONLY") for f in FIELDS)
        print("SCOPE SEASON",*cols)
        for s,y in sorted(counts):
            print(s,y,*(overlap[s,y,c] for c in cols))
    print("T15_1_ENG PROTECTED_NOT_READ")
    print("T15_1_PITCH_READ_ONLY_PASS NO_PROVIDER_CALLS NO_TRAINING NO_PIT_CERTIFICATION")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive-dir",required=True,type=Path)
    args=parser.parse_args()
    p=Path.home()/"KB3/private"
    try:
        cfg=json.loads((p/"A89_P0_CONFIG.json").read_bytes())
        key=Path(cfg["owner_key"]).expanduser()
        run(args.archive_dir,key,p/"laliga-counts-source-v1.sqlite")
    except Exception:
        raise SystemExit("T15_1_STOP_LOCAL_INPUT_OR_INTEGRITY_CHECK_FAILED") from None


if __name__=="__main__":
    main()
