"""Read-only diagnostic linkage of 16 B3b samples to pinned PitchAPI history.

No automatic reviewed crosswalk, no provider calls, no printed IDs/names/results,
no new data or fit. Match candidates only, not PIT or semantic certification.
"""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
from datetime import timedelta
import json
from pathlib import Path
import re
import sqlite3
import unicodedata

import kb3_t15_2b3b_execute as e
import kb3_t15_1_referee_inventory as pitch

need=e.need
schema=e.schema
FIELDS=e.a.FIELDS
SCOPES=tuple(e.p.EXPECTED)
PLAN_SHA=e.PLAN_SHA
MAX_CLOCK=15*60
COLS=("TARGETS","SD_NAME_OR_SCORE_CONFLICT","PITCH_LIST_MISSING","TIME_NEAR",
      "NO_EXACT_NAME_PAIR","AMBIGUOUS_NAME_PAIR","CANDIDATE_SCORE_CONFLICT",
      "DUPLICATE_CANDIDATE","CANDIDATE_SCORE_AGREES","PITCH_REFEREE_ID_FIELD",
      "PITCH_REFEREE_NAME_ONLY","PITCH_STATS_LOCAL","PITCH_STATS_IDENTITY_CONFLICT",
      "PITCH_STATS_RAW_SHA_MATCH","PITCH_STATS_RAW_SHA_OTHER",
      "FOULS_PAIRED","FOULS_EQUAL","YELLOW_PAIRED","YELLOW_EQUAL",
      "RED_PAIRED","RED_EQUAL")


def name_key(v):
    # No aliases, accent stripping, fuzzy matching or automatic team crosswalk.
    return " ".join(unicodedata.normalize("NFC",v).casefold().split()) if isinstance(v,str) else ""


def names(row):
    return tuple(name_key(schema.obj(row.get(side+"_team")).get("name")) for side in schema.SIDES)


def score(row):
    v=schema.regulation_score(row)
    return tuple(v[k] for k in schema.SIDES)


def verify_completion(out):
    need(out["status"]=="COMPLETE" and out["plan_sha256"]==PLAN_SHA
         and out["attempts"]==17 and len(out["accepted"])==16
         and out["distinct_corrob_referees"]==15,"B3B_OWNER_COMPLETION_MISMATCH")
    need(out["quota"]["day"]["remaining"]==935 and out["quota"]["minute"]["remaining"]==43,
         "B3B_OWNER_QUOTA_MISMATCH")
    for scope,expected in e.p.EXPECTED.items():
        rows=[v for v in out["accepted"] if v["scope"]==scope]
        need(len(rows)==expected[0] and all(v["referee_agrees"] is True
             and v["referee_name_present"] is True and v["phase_fields_present"]
             and v["phase_shared_equal_fields"] and not v["phase_shared_conflict_fields"]
             for v in rows),"B3B_OWNER_AGGREGATE_MISMATCH")


def soccer_cases(store):
    path=store/"history.sqlite"
    directory=store/e.DIRNAME
    e.c.verify_private_dir(store)
    e.c.verify_private_dir(directory)
    e.pilot.secure_db_file(path)
    raw,_=e.c.private_file(directory/"approval.json")
    marker=schema.obj(schema.decode(raw))
    plan=marker["plan"]
    need(marker["approval"]==e.APPROVAL and marker["approval_sha"]==e.APPROVAL_SHA
         and marker["plan_sha256"]==e.sha(plan)==PLAN_SHA,"B3B_APPROVAL_MARKER_MISMATCH")
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        out=e.audit(db,plan,store)
        verify_completion(out)
        cases=[]
        for t in plan["targets"]:
            m=t["sample"]
            listed=schema.obj(schema.rows(e.b0.receipt(db,t["list_endpoint"])[0]["data"])[0])
            detail=schema.obj(e.b0.receipt(db,t["detail_endpoint"])[0]["data"])
            stats=schema.obj(e.b0.receipt(db,t["stats_endpoint"])[0]["data"])
            pair=names(listed)
            regulation=score(listed)
            source_ok=all(pair) and pair[0]!=pair[1] and pair==names(detail) and regulation==score(detail)
            values={}
            for f in FIELDS:
                if t["period_sum_available"][f]:
                    both=stats["overview"][f]["all"]
                    values[f]=tuple(both[k] for k in schema.SIDES)
            cases.append({"scope":m["scope"],"season":m["season"],"id":m["match_id"],
                          "kickoff":schema.utc(m["kickoff_utc"]),"names":pair,
                          "score":regulation,"source_ok":bool(source_ok),"values":values})
        return cases


def archive_receipts(directory,key):
    for name,digest in pitch.ARCHIVE_SHAS.items():
        need(pitch.git_blob(directory/name)==digest,"PITCH_ARCHIVE_PIN")
    report=json.loads((directory/"HISTORICAL_BACKFILL_REPORT.json").read_bytes())
    manifest=json.loads((directory/"HISTORICAL_SOURCE.manifest.json").read_bytes())
    need(report["protected_premier_league_test_accessed"] is False
         and report["source_ciphertext_sha256"]==manifest["ciphertext_sha256"]
         and report["source_chain_sha256"]==manifest["proof"]["final_chain_sha256"],"PITCH_REPORT_LINEAGE")
    return pitch.restore(directory/"HISTORICAL_SOURCE.enc",directory/"HISTORICAL_SOURCE.manifest.json",
                         key,include_receipts=True)["receipts"]


def pitch_index(receipts,keys):
    groups={}
    ids=set()
    for rec in receipts:
        resource=rec["resource"]
        if not resource.startswith(pitch.PREFIX):
            continue
        scope,_,season=resource[len(pitch.PREFIX):].partition(":")
        if (scope,season) not in keys:
            continue # never inspect payloads for ENG, UCL, POL or unselected seasons
        need((scope,season) not in groups,"PITCH_DUPLICATE_LIST")
        obs=pitch.as_utc(rec["completed_at_utc"])
        rows=rec["payload"]["matches"]
        need(isinstance(rows,list) and 0<len(rows)<=1500,"PITCH_LIST_SHAPE")
        records=[]
        aliases=defaultdict(set)
        for m in rows:
            mid=m["id"]
            need(isinstance(mid,str) and re.fullmatch(r"m_[A-Za-z0-9]{6}",mid)
                 and mid not in ids,"PITCH_MATCH_ID_CONFLICT")
            ids.add(mid)
            pair=names(m)
            tids=tuple(m[k+"_team"]["id"] for k in schema.SIDES)
            need(all(isinstance(t,str) and re.fullmatch(r"t_[A-Za-z0-9]{6}",t) for t in tids)
                 and tids[0]!=tids[1],"PITCH_TEAM_ID_CONFLICT")
            for n,t in zip(pair,tids):
                if n:aliases[n].add(t)
            ko=pitch.as_utc(m["time_utc"])
            year=int(season[:4])
            need(ko.year in (year,year+1),"PITCH_SEASON_CLOCK")
            if m["status"]!="finished" or ko+timedelta(hours=3)>obs:
                continue
            goals=(m["score_home"],m["score_away"])
            need(all(type(v) is int and 0<=v<=30 for v in goals),"PITCH_SCORE_INVALID")
            records.append({"id":mid,"names":pair,"tids":tids,"kickoff":ko,
                            "score":goals,"referee_shape":pitch.shape(m)})
        expected=pitch.EXPECTED[scope][pitch.SEASONS.index(season)]
        need(len(records)==expected,"PITCH_PINNED_LIST_COUNT_MISMATCH")
        groups[scope,season]=(records,aliases)
    return groups


def candidates(cases,groups):
    rows=[]
    for case in cases:
        result=Counter(TARGETS=1)
        matched=None
        key=(case["scope"],case["season"])
        if not case["source_ok"]:
            result["SD_NAME_OR_SCORE_CONFLICT"]=1
        elif key not in groups:
            result["PITCH_LIST_MISSING"]=1
        else:
            group,aliases=groups[key]
            near=[m for m in group if abs((m["kickoff"]-case["kickoff"]).total_seconds())<=MAX_CLOCK]
            result["TIME_NEAR"]=int(bool(near))
            possible=[m for m in near if m["names"]==case["names"]]
            if not possible:
                result["NO_EXACT_NAME_PAIR"]=1
            elif len(possible)!=1 or any(len(aliases.get(n,set()))!=1 for n in case["names"]):
                result["AMBIGUOUS_NAME_PAIR"]=1
            elif possible[0]["score"]!=case["score"]:
                result["CANDIDATE_SCORE_CONFLICT"]=1
            else:
                matched=possible[0] # score is a post-selection check, not used to break ties
        rows.append((case,result,matched))
    counts=Counter(m["id"] for _,_,m in rows if m is not None)
    clean=[]
    for case,cnt,m in rows:
        if m is not None and counts[m["id"]]!=1:
            cnt["DUPLICATE_CANDIDATE"]=1
            m=None
        if m is not None:
            cnt["CANDIDATE_SCORE_AGREES"]=1
            cnt["PITCH_REFEREE_ID_FIELD"]=int(m["referee_shape"]=="ID_FIELD")
            cnt["PITCH_REFEREE_NAME_ONLY"]=int(m["referee_shape"]=="NAME_ONLY")
        clean.append((case,cnt,m))
    return clean


def pair(items,field):
    # Native All items stored by historical collector, not certified 90-min.
    rows=[r for r in items if isinstance(r,dict) and r.get("key")==field]
    if len(rows)!=1:return None
    v=tuple(rows[0].get(k) for k in schema.SIDES)
    if not all(isinstance(x,str) and re.fullmatch(r"[0-9]{1,6}",x) for x in v):return None
    return tuple(map(int,v))


def compare_local(path,rows,receipts):
    need(path.is_file() and pitch.file_sha(path)==pitch.DB_SHA,"PITCH_PINNED_DB_REQUIRED")
    # Only gather receipt metadata for the candidate IDs. Avoid all other raw stats.
    wanted={"pitchapi:history:stats:"+m["id"] for _,_,m in rows if m is not None}
    raw_shas=defaultdict(set)
    for rec in receipts:
        if rec["resource"] in wanted:
            raw_shas[rec["resource"]].add(rec["payload_sha256"])
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro&immutable=1",uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        for case,cnt,m in rows:
            if m is None:continue
            got=db.execute("""SELECT season,kickoff_utc,home_team_id,away_team_id,
                goals_home_90,goals_away_90,source_observed_at_utc,provider_first_published_at_utc,
                stat_items_json,stats_payload_sha256,research_only
                FROM observations WHERE scope=? AND match_id=?""",(case["scope"],m["id"])).fetchone()
            if got is None:continue
            cnt["PITCH_STATS_LOCAL"]=1
            if (got[0]!=case["season"] or pitch.as_utc(got[1])!=m["kickoff"]
                or got[2:4]!=m["tids"] or got[4:6]!=m["score"]
                or pitch.as_utc(got[6])<m["kickoff"]+timedelta(hours=3)
                or got[7] is not None or got[10]!=1
                or not isinstance(got[9],str) or not re.fullmatch(r"[0-9a-f]{64}",got[9])):
                cnt["PITCH_STATS_IDENTITY_CONFLICT"]=1
                continue
            hashes=raw_shas["pitchapi:history:stats:"+m["id"]]
            cnt["PITCH_STATS_RAW_SHA_MATCH"]=int(got[9] in hashes)
            cnt["PITCH_STATS_RAW_SHA_OTHER"]=int(bool(hashes) and got[9] not in hashes)
            items=json.loads(got[8])
            need(isinstance(items,list),"PITCH_STATS_ITEMS_INVALID")
            for f,label in zip(FIELDS,("FOULS","YELLOW","RED")):
                v=pair(items,f)
                if f in case["values"] and v is not None:
                    cnt[label+"_PAIRED"]=1
                    cnt[label+"_EQUAL"]=int(v==case["values"][f])
    need(pitch.file_sha(path)==pitch.DB_SHA,"PITCH_DB_CHANGED")


def report(rows):
    counts=defaultdict(Counter)
    for case,cnt,_ in rows:counts[case["scope"]].update(cnt)
    print("T15_2B3B_INDEPENDENT_READ_ONLY_AUDIT_PASS")
    for section,cols in (("T15_2B4_MATCH_CANDIDATES",COLS[:11]),
                         ("T15_2B4_LOCAL_STAT_COMPARISON",COLS[11:])):
        print(section,"SCOPE",*cols)
        for scope in SCOPES:
            print(scope,*(counts[scope][k] for k in cols))
        print("TOTAL",*(sum(counts[s][k] for s in SCOPES) for k in cols))
    print("T15_2B4_REVIEWED_CROSS_PROVIDER_MATCHES 0")
    print("T15_2B4_REFEREE_CROSS_PROVIDER_IDENTITY_CERTIFIED 0")
    print("T15_2B4_PHASE_AND_STAT_SEMANTICS_CERTIFIED 0")
    print("T15_2B4_ENG PROTECTED_NOT_READ")
    print("T15_2B4_READ_ONLY_PASS NO_PROVIDER_CALLS NO_TRAINING NO_PIT_CERTIFICATION")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive-dir",required=True,type=Path)
    args=parser.parse_args()
    private=Path.home()/"KB3/private"
    try:
        cases=soccer_cases(private/"soccer-data")
        cfg=json.loads((private/"A89_P0_CONFIG.json").read_bytes())
        key=Path(cfg["owner_key"]).expanduser()
        receipts=archive_receipts(args.archive_dir,key)
        groups=pitch_index(receipts,{(c["scope"],c["season"]) for c in cases})
        rows=candidates(cases,groups)
        compare_local(private/"laliga-counts-source-v1.sqlite",rows,receipts)
        report(rows)
    except (schema.Stop,ValueError,OSError,sqlite3.Error,KeyError,TypeError,AttributeError) as exc:
        # No raw exceptions with paths, provider data, private IDs or credentials.
        code=str(exc) if isinstance(exc,schema.Stop) else type(exc).__name__
        print("T15_2B4_STOP",code)
        raise SystemExit(1) from None

if __name__=="__main__":
    main()
