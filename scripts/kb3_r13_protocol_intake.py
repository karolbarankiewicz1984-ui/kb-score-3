"""Owner-local R13 protocol inputs: recover existing TRAIN only; index structure audit.

No predictions, provider requests, benchmark reruns, holdout scoring, or activation.
"""
from argparse import ArgumentParser
from bisect import bisect_left
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from math import isfinite, isclose
from pathlib import Path
import json
import re
import sqlite3
from statistics import fmean

from scripts import kb3_r13_backfill_once as r
from scripts.kb3_p2_native_retro_train import checked_cohort
from scripts.kb3_r13_multileague_preflight import CANDIDATES, MemoryProofs, LEAD, INDEX_MAX_AGE
from scripts.kb3_r13_received_review import PLAN_SHA, REPORT_SHA
from src.kb3_pit_ledger import canonical, hexdigest, as_utc

DB_SHA = "57e56e854adc16414ad1e01643619fa9357f11f78ab24b9e37f916b4a2ad5c1d"
PINS = {
    "ESP": ("laliga-r05-r11-v1", "0b4a06596a8d3db901aec940eca7793a5759d7dab2812365c6dbb6e0d3a38e69", 312),
    "GER": ("bundesliga-r05-r11-v1", "55d45759a0694b300a77b3007ececd6fd1ba3b18e37f9f11517aa2a867d6d6fd", 216),
    "FRA": ("ligue1-r05-r11-v1", "c180322f627df37eddc176f106b7bce7fe0b79803b680ba32296b760dfcbf07d", 247),
    "ITA": ("serie-a-r05-r11-v1", "2d2d2e88591a7f2b38b430a12f6ac67e10120f195e82225531646b7b4c2c5124", 293),
}
LINES = {"fouls":"24.5", "corners":"9.5", "total_shots":"24.5", "ShotsOnTarget":"8.5"}
TEAM_COUNTS = {"ESP":20,"GER":18,"FRA":18,"ITA":20}
TRAIN_SEASONS = ("2023/2024","2024/2025")
NEED = r.need


def file_sha(path):
    import hashlib
    h=hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):
            h.update(chunk)
    return h.hexdigest()


def esp_train_only(db_path, a7_rows):
    """Exact #233 TRAIN selector, no 2025/26 result reads, no scoring."""
    from scripts.kb3_p2_non_goal_offline_coverage import FIELDS, inspect_items
    NEED(file_sha(db_path)==DB_SHA,"R13_TRAIN_SQLITE_SHA")
    fixtures, history, admitted = {}, defaultdict(list), defaultdict(dict)
    known={x["match_id"]:x for x in a7_rows if x["scope"]=="ESP"}
    with sqlite3.connect(db_path.resolve().as_uri()+"?mode=ro&immutable=1",uri=True) as db:
        db.execute("PRAGMA query_only=ON")
        base="scope='ESP' AND season IN (?,?)"
        for mid,season,kickoff,home,away in db.execute(
            "SELECT match_id,season,kickoff_utc,home_team_id,away_team_id FROM finished_fixture_index WHERE "+base,
            TRAIN_SEASONS):
            at=as_utc(kickoff)
            NEED(mid not in fixtures and home!=away and
                 datetime(int(season[:4]),8,1,tzinfo=timezone.utc)<=at<
                 datetime(int(season[-4:]),7,1,tzinfo=timezone.utc),"R13_ESP_TRAIN_FIXTURE")
            fixtures[mid]=(mid,season,at,home,away)
        uncertain=set()
        for season in TRAIN_SEASONS:
            pairs=[(x[3],x[4]) for x in fixtures.values() if x[1]==season]
            teams={t for p in pairs for t in p}
            NEED(len(teams)==20 and len(set(pairs))==len(pairs),"R13_ESP_TRAIN_INDEX")
            absent={(a,b) for a in teams for b in teams if a!=b}-set(pairs)
            uncertain.update((season,t) for p in absent for t in p)
        ordered=sorted(fixtures.values(),key=lambda x:(x[2],x[0]))
        for row in ordered:
            for team in row[3:]:
                NEED(not history[team] or history[team][-1][2]<row[2],"R13_ESP_TRAIN_SIMULTANEOUS")
                history[team].append(row)
        seen=set()
        for mid,season,kickoff,home,away,observed,items,payload,research in db.execute(
            "SELECT match_id,season,kickoff_utc,home_team_id,away_team_id,source_observed_at_utc,"
            "stat_items_json,stats_payload_sha256,research_only FROM observations WHERE "+base,
            TRAIN_SEASONS):
            at=as_utc(kickoff)
            NEED(mid not in seen and fixtures.get(mid)==(mid,season,at,home,away) and research==1
                 and as_utc(observed)>=at+timedelta(hours=3) and r.SHA.fullmatch(payload),
                 "R13_ESP_TRAIN_SOURCE")
            seen.add(mid)
            prior=known.get(mid)
            if prior is None or (as_utc(prior["kickoff_utc"]),prior["home_id"],prior["away_id"],
                    as_utc(prior["observed_at_utc"]),prior["payload_sha256"])!=(
                    at,home,away,as_utc(observed),payload):
                continue
            try:
                raw=json.loads(items)
            except (TypeError,ValueError):
                raw=None
            checks=inspect_items(raw)
            for family,field in FIELDS.items():
                if field not in ("fouls","total_shots","ShotsOnTarget"):
                    continue
                x=checks[family]; proof=prior["values"][field]
                pair=(x["home"],x["away"])
                if x["both_sides_present"] and pair==(proof["home"],proof["away"]):
                    admitted[mid][field]=pair
    samples=defaultdict(list)
    for mid,season,at,home,away in ordered:
        if season!=TRAIN_SEASONS[1]:
            continue
        windows=[]
        for team in (home,away):
            rows=history[team]
            end=bisect_left(rows,at-timedelta(hours=5),key=lambda p:p[2])
            window=rows[max(0,end-15):end]
            if len(window)!=15 or any((x[1],team) in uncertain for x in window):
                break
            windows.extend(window)
        if len(windows)!=30:
            continue
        for field,pair in admitted[mid].items():
            if all(field in admitted[x[0]] for x in windows):
                samples[field].append((mid,pair))
    NEED(file_sha(db_path)==DB_SHA,"R13_TRAIN_SQLITE_CHANGED")
    return dict(samples)


def extract_scope(root, scope, a7_raw_sha, a7_receipt_sha, esp_samples=None):
    sub,pin,n=PINS[scope]
    path=root/sub
    pre_raw=(path/"preflight.json").read_bytes()
    marker=r.read((path/"benchmark.started").read_bytes())
    raw=(path/"benchmark.json").read_bytes()
    pre, report=r.read(pre_raw),r.read(raw)
    NEED(hexdigest(pre_raw)==pin and pre["scope"]==scope and pre["status"]=="READY_FOR_REVIEW"
         and pre["source_sha256"]==DB_SHA and marker=={"approved_preflight_sha256":pin}
         and report["preflight_sha256"]==pin and report["status"]=="COMPLETE_RESEARCH_ONLY"
         and report["research_only"] is True and report["provider_api_calls"]==0
         and report["historical_pit_proven"] is False and report["independent_holdout"] is False
         and (scope=="ESP" or report["scope"]==scope),"R13_OLD_BENCHMARK_BINDING")
    NEED(pre["a7"]=={"private_cohort_sha256":a7_raw_sha,"receipt_sha256":a7_receipt_sha},
         "R13_OLD_A7_RECEIPT_DRIFT")
    out={}
    for field,model,size in CANDIDATES[scope]:
        info=pre["phases"]["TRAIN"]["fields"][field]
        item=report["fields"][field]
        NEED(field in pre["candidate_fields"] and item["line"]==LINES[field]
             and info["common_n"]==item["train_n"]==n and r.SHA.fullmatch(info["common_ids_sha256"]),
             "R13_OLD_TRAIN_SCOPE_OR_LINE")
        params=item["train_parameters"]
        mean=params["mean"]; shape=params["negative_binomial_shape"]
        NEED(type(mean) in (int,float) and isfinite(mean) and mean>=0
             and (shape is None or (type(shape) in (int,float) and isfinite(shape) and shape>0 and mean>0))
             and params["negative_binomial_poisson_limit"] is (shape is None),
             "R13_OLD_TRAIN_DISTRIBUTION")
        empirical=item["empirical_over"]
        NEED(type(empirical) in (float,int) and isfinite(empirical),"R13_OLD_TRAIN_EMPIRICAL")
        over=round(empirical*(n+2)-1)
        NEED(0<=over<=n and isclose(empirical,(over+1)/(n+2),abs_tol=1e-14,rel_tol=0),
             "R13_OLD_TRAIN_EMPIRICAL")
        if scope=="ESP":
            rows=esp_samples[field]
            NEED(len(rows)==n and hexdigest(canonical([mid for mid,_ in rows]))==info["common_ids_sha256"],
                 "R13_ESP_TRAIN_SELECTOR_MISMATCH")
            role=[fmean(pair[i] for _,pair in rows) for i in (0,1)]
            NEED(isclose(fmean(sum(pair) for _,pair in rows),mean,rel_tol=0,abs_tol=1e-12)
                 and sum(sum(pair)>float(LINES[field]) for _,pair in rows)==over,
                 "R13_ESP_TRAIN_STORED_PARAMETER_MISMATCH")
        else:
            role=[params["mean_home"],params["mean_away"]]
        NEED(all(type(x) in (int,float) and isfinite(x) and x>=0 for x in role)
             and isclose(sum(role),mean,rel_tol=0,abs_tol=1e-12),"R13_OLD_TRAIN_ROLE_MEANS")
        family="negative_binomial" if model.startswith("negative_binomial") else "poisson"
        controls=["empirical","static_"+family]
        if size==15:
            controls.append(family+"_last10")
        if family=="negative_binomial":
            controls.append("poisson_last"+str(size))
        out[field]={"candidate":model,"window":size,"line":LINES[field],"controls":controls,
                    "n":n,"over":over,"empirical_over":empirical,"role_means":role,
                    "parameters":{"mean":mean,"negative_binomial_shape":shape,
                                  "negative_binomial_poisson_limit":shape is None},
                    "train_ids_sha256":info["common_ids_sha256"],
                    "preflight_sha256":pin,"benchmark_sha256":hexdigest(raw)}
    return out


def structural_index(fixtures,scope):
    groups=defaultdict(list)
    for f in fixtures:
        if f.scope!=scope: continue
        date=as_utc(f.kickoff_utc)
        start=date.year if date.month>=7 else date.year-1
        groups[start].append(f)
    result={}
    size=TEAM_COUNTS[scope]
    for year in (2025,2026):
        rows=groups[year]
        pairs=[(f.home_id,f.away_id) for f in rows]
        clubs={x for p in pairs for x in p}
        expected={(a,b) for a in clubs for b in clubs if a!=b}
        good=(len(clubs)==size and len(rows)==len(set(pairs))==size*(size-1)
              and len({f.match_id for f in rows})==len(rows) and set(pairs)==expected)
        result[str(year)+"/"+str(year+1)]={"fixtures":len(rows),"clubs":len(clubs),
            "unique_pairs":len(set(pairs)), "expected":size*(size-1),
            "round_robin_complete":good}
    result["structurally_complete"]=all(result[k]["round_robin_complete"] for k in ("2025/2026","2026/2027")) and set(groups)=={2025,2026}
    return result


def current_index(config, at):
    from scripts.kb3_p2_native_host_bridge import latest_cached_source,source_records
    from src.kb3_p2_source_contract import SCOPES
    NEED("ENG" not in SCOPES,"R13_INDEX_SCOPE")
    raw,meta=latest_cached_source(None,Path(config["state"])/"source-cache")
    host=as_utc(meta["host_created_at_utc"])
    NEED(host<at and at-host<=INDEX_MAX_AGE,"R13_INDEX_STALE_OR_FUTURE")
    coverage={}
    schedules,_=source_records(raw,meta,Path(config["owner_key"]),MemoryProofs(),
                               from_day="2025-01-01",coverage=coverage)
    fixtures=list(coverage["fixtures"].values())
    NEED(all(f.scope in SCOPES for f in fixtures),"R13_INDEX_SCOPE")
    out={}
    for scope in TEAM_COUNTS:
        info=structural_index(fixtures,scope)
        rows=[f for f in fixtures if f.scope==scope]
        from dataclasses import asdict
        info["visible_index_sha256"]=hexdigest(canonical([asdict(f) for f in
             sorted(rows,key=lambda x:(as_utc(x.kickoff_utc),x.match_id))]))
        info["visible_targets_before_cutoff"]=sum(s==scope and at<as_utc(f.kickoff_utc)-LEAD
                for (s,_),(f,_) in schedules.items())
        out[scope]=info
    return {"host_created_at_utc":meta["host_created_at_utc"],"artifact_id":meta["artifact_id"],
            "artifact_sha256":meta["artifact_sha256"],"as_of_utc":at.isoformat(),"leagues":out}


def main():
    parser=ArgumentParser(description=__doc__)
    for name in ("config","private","db","a7-cohort","a7-receipt","verified","output"):
        parser.add_argument("--"+name,required=True,type=Path)
    args=parser.parse_args()
    try:
        verified_raw=args.verified.read_bytes()
        v=r.read(verified_raw)["summary"]
        NEED(v["schema"]=="kb3-r13-received-review-v1" and v["plan_sha256"]==PLAN_SHA
             and v["owner_received_sha256"]==REPORT_SHA and v["original_missing_coverage"]==230
             and v["backfill_verified"]==173 and v["a7_reuse_verified"]==57
             and v["production_changes"] is False and v["fit_or_freeze_executed"] is False
             and v["new_provider_api_calls"]==0,"R13_VERIFIED_RECEIPT_REQUIRED")
        a7_raw,receipt_raw=args.a7_cohort.read_bytes(),args.a7_receipt.read_bytes()
        cohort=r.read(a7_raw)
        NEED(hexdigest(canonical(cohort))==r.A7_SHA,"R13_TRAIN_A7_CANONICAL_PIN")
        rows=[x for group in checked_cohort(cohort,r.read(receipt_raw)).values() for x in group]
        esp=esp_train_only(args.db,rows)
        train={s:extract_scope(args.private,s,hexdigest(a7_raw),hexdigest(receipt_raw),esp)
               for s in PINS}
        at=datetime.now(timezone.utc)
        try:
            index=current_index(r.read(args.config.read_bytes()),at)
        except ValueError as exc:
            if str(exc)!="R13_INDEX_STALE_OR_FUTURE":
                raise
            index={"status":"R13_INDEX_STALE_OR_FUTURE","leagues":{}}
        preview={"schema":"kb3-r13-protocol-inputs-v1","status":"R13_PROTOCOL_INPUTS_REVIEW_REQUIRED",
                 "verified_receipt_sha256":hexdigest(verified_raw),"train":train,"index":index,
                 "research_only":True,"production_changes":False,"training_executed":False,
                 "holdout_scored":False,"fit_or_freeze_executed":False,"protected_eng_test_accessed":False,
                 "new_provider_api_calls":0,"start_utc":None,"protocol_published":False,
                 "cohort_weeks":16,"settlement_grace_days":7,"minimum_settled_matches_per_market":50,
                 "minimum_utc_weeks_per_market":8,"cutoff_hours":2,"maturity_hours":3,
                 "prior_matches":5,"bootstrap_week_replicates":600,"bootstrap_seed":20261218}
        with args.output.open("x",encoding="utf-8") as handle:
            json.dump(preview,handle,sort_keys=True,indent=2,allow_nan=False);handle.write("\n")
        for scope,fields in train.items():
            idx=index["leagues"].get(scope,{})
            print(scope,"TRAIN",len(fields),"MARKETS", "N",PINS[scope][2],
                  "INDEX_STRUCTURE",idx.get("structurally_complete",False),
                  "VISIBLE_TARGETS",idx.get("visible_targets_before_cutoff"))
            for field,p in fields.items():
                print(" ",field,p["candidate"],"line",p["line"],"N",p["n"])
        print("INDEX_HOST",index.get("host_created_at_utc"),"AS_OF",at.isoformat())
        print("PROTOCOL_INPUTS_SHA256",file_sha(args.output))
        print("R13_PROTOCOL_INPUTS_READY")
    except Exception as exc:
        code=str(exc)
        if not isinstance(exc,ValueError) or not re.fullmatch(r"[A-Z0-9_]{1,100}",code):
            code="R13_PROTOCOL_INPUTS_FAILED"
        raise SystemExit(code) from None

if __name__=="__main__":
    main()
