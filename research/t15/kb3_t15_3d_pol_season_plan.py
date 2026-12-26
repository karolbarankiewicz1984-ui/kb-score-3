"""Read-only T15.3D inventory and entire eligible 2025/26 POL season plan.

No provider calls, key read, persistent writes, model fit or PIT certification.
The exact ordered plan is reconstructed in a consistent SQLite snapshot. Only
aggregates and canonical digests are emitted; execution requires a later bound
executor, never this planner.
"""
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import sqlite3

import kb3_t15_3c_suffix_execute as e

a,p,b,schema,c=e.a,e.p,e.b,e.schema,e.c
need=schema.require
TARGET_SEASON="2025/2026"
SEASON_SIZE=306
MAX_DETAILS=275
BATCH_DETAILS=25
MAX_HTTP=286
EXPECTED_NEW=((1,1,0,0,0),(10,10,0,0,0),(10,10,0,0,0))
EXPECTED_COMBINED=((3,3,0,0,0),(25,14,9,0,0),(26,15,9,0,0))

def support(rows):
    result=[]
    for f in a.FIELDS:
        per=Counter(r["ref_id"] for r in rows if r["ref_id"] is not None and r["fields"][f])
        result.append((sum(per.values()),len(per),*(sum(v>=k for v in per.values()) for k in (2,5,10))))
    return tuple(result)

def verify_owner_out(out,prior):
    rows=out["accepted"]
    both=prior+rows
    need(out["status"]=="COMPLETE" and out["attempts"]==11 and len(rows)==10
         and out["plan_sha256"]==e.PLAN_SHA and len(prior)==16 and len(both)==26,
         "T15_3C_OWNER_COMPLETION_DRIFT")
    need(all(r["shape"]=="ID" and r["ref_id"] is not None for r in both)
         and len({r["ref_id"] for r in rows})==10
         and len({r["ref_id"] for r in both})==15
         and support(rows)==EXPECTED_NEW and support(both)==EXPECTED_COMBINED,
         "T15_3C_OWNER_SUPPORT_DRIFT")

def verify_previous(db,store,now):
    directory=store/e.DIRNAME
    c.verify_private_dir(directory)
    raw,_=c.private_file(directory/"approval.json")
    marker=schema.obj(schema.decode(raw))
    plan=marker["plan"]
    need(marker["approval"]==e.APPROVAL and marker["approval_sha"]==e.APPROVAL_SHA
         and marker["plan_sha256"]==e.sha(plan)==e.PLAN_SHA,"T15_3C_MARKER_DRIFT")
    e.validate(plan)
    prior,bad=e.source_anchor(db,plan,store,now)
    e.old.check_pins(db,plan)
    out=e.audit_receipts(db,plan)
    verify_owner_out(out,prior["accepted"])
    need(len(bad)==6 and b.auto.unresolved_attempts(db)==bad and not b.auto.unresolved_probes(db),
         "OTHER_UNRESOLVED_HISTORY_REVIEW_REQUIRED")
    original=e.original_marker(store)
    # Private ledger identities bind the plan without exposing names/IDs.
    anchor={"approval_sha256":e.APPROVAL_SHA,"plan_sha256":e.PLAN_SHA,
            "receipt_pins":[[r[0],r[3],r[9]] for r in e.arows(db)],
            "reviewed_exclusions":bad,"original_block_ids":original["block_match_ids"],
            "coverage_sha256":plan["coverage_sha256"],"list_pins":plan["list_pins"],
            "excluded_endpoint":plan["excluded"]["endpoint"]}
    return bad,anchor

def select_targets(by_season,original_block_ids,excluded_endpoint):
    need(set(by_season)==set(a.SEASONS) and all(len(v)==SEASON_SIZE for v in by_season.values()),
         "INCOMPLETE_POL_INVENTORY")
    all_ids=[r["target"]["fixture"]["id"] for rows in by_season.values() for r in rows]
    need(len(set(all_ids))==len(all_ids),"CROSS_SEASON_ID_CONFLICT")
    ordered=sorted(by_season[TARGET_SEASON],key=lambda r:(
        schema.utc(r["target"]["fixture"]["kickoff_utc"]),r["target"]["fixture"]["id"]))
    need(all(r["target"]["fixture"]["season"]==TARGET_SEASON for r in ordered),
         "SCOPE_DRIFT")
    block=ordered[:a.BLOCK_SIZE]
    need([r["target"]["fixture"]["id"] for r in block]==original_block_ids
         and all(not r["eligible"] for r in block),"ORIGINAL_BLOCK_NOT_CLOSED")
    # Select the entire eligible fixed season, not a result-dependent sample.
    # Structural presence/exact-period flags are the sole statistical gate.
    targets=[r["target"] for r in ordered if r["eligible"]]
    need(len(targets)<=MAX_DETAILS and len(set(t["endpoint"] for t in targets))==len(targets),
         "TARGET_CAP_OR_DUPLICATE")
    for t in targets:
        need(t["endpoint"]=="/v1/matches/"+t["fixture"]["id"]
             and t["endpoint"]!=excluded_endpoint
             and t["fixture"]["id"] not in original_block_ids
             and set(t["period_sum_available"])==set(a.FIELDS)
             and all(type(v) is bool for v in t["period_sum_available"].values())
             and any(t["period_sum_available"].values())
             and isinstance(t["stats_sha256"],str) and len(t["stats_sha256"])==64,
             "TARGET_ELIGIBILITY_DRIFT")
    return targets

def partition(targets):
    # 25 new details plus one fresh quota probe per batch (at most 26).
    # Batches are ordered and disjoint; no retry or replacement.
    sizes=[len(targets[i:i+BATCH_DETAILS]) for i in range(0,len(targets),BATCH_DETAILS)]
    total=len(targets)+len(sizes)
    need(len(targets)<=MAX_DETAILS and len(sizes)<=11 and total<=MAX_HTTP
         and all(1<=n<=BATCH_DETAILS for n in sizes),"BATCH_CAP")
    return sizes,total

def make_plan(db,store,now):
    bad,anchor=verify_previous(db,store,now)
    by,block,old_plan,_=a.make_plan(db,now,bad)
    need(old_plan["coverage_sha256"]==anchor["coverage_sha256"]
         and old_plan["list_pins"]==anchor["list_pins"],"T15_3C_SOURCE_PIN_DRIFT")
    targets=select_targets(by,anchor["original_block_ids"],anchor["excluded_endpoint"])
    for t in targets:e.request(db,t,now.timestamp(),True)
    sizes,total=partition(targets)
    # Digest all inspected rows, not just eligible targets; any change to source
    # inventory, prior attempts/ref shape or normalized fixture blocks execution.
    inventory={season:sorted(rows,key=lambda r:r["target"]["fixture"]["id"])
               for season,rows in by.items()}
    plan={"schema":"kb3.t15.3d.pol.full-eligible-season.v1","scope":"POL",
          "season":TARGET_SEASON,"season_size":SEASON_SIZE,"selection":"WHOLE_SEASON_NATIVE_ELIGIBLE_CHRONOLOGICAL",
          "coverage_sha256":old_plan["coverage_sha256"],"list_pins":old_plan["list_pins"],
          "prior_anchor":anchor,"inventory_sha256":p.sha(inventory),"targets":targets,
          "batch_detail_sizes":sizes,"max_http_attempts":total,"probe":e.pilot.PROBE if sizes else None,
          "hard_cap_http":MAX_HTTP,"batch_detail_cap":BATCH_DETAILS,"no_retry":True,
          "no_stats":True,"no_lineups":True,"pit_certified":False}
    state=b.pre.preflight(db,now)
    day_ok=state["POL_LOCAL_UTC_DAY_RESERVATIONS"]+total<=800
    first_ok=True
    if sizes:
        try:a.check_local(db,now,sizes[0]+1,bad)
        except (schema.Stop,b.pre.Stop):first_ok=False
    return by,plan,state,day_ok,first_ok

def report(by,plan,state,day_ok,first_ok):
    print("T15_3D_SCOPE POL SOURCE_NATIVE_ONLY SEASON_2025_2026")
    print("T15_3D_PRIOR_T15_3C_COMPLETE_VERIFIED True")
    print("T15_3D_SEASON",*a.COLS,"REF_DISTINCT")
    groups=[*by.items(),("TOTAL",[r for group in by.values() for r in group])]
    for season,rows in groups:
        n,distinct,_=a.profile_summary(rows)
        print(season,*(n[k] for k in a.COLS),distinct)
    print("T15_3D_PROFILE_SUPPORT SEASON FIELD HISTORICAL_PAIRS DISTINCT_REFEREES AT_LEAST2 AT_LEAST5 AT_LEAST10")
    for season,rows in groups:
        _,_,per=a.profile_summary(rows)
        for f in a.FIELDS:print(season,f,*per[f])
    print("T15_3D_TARGET_DETAILS",len(plan["targets"]))
    for f in a.FIELDS:
        upper=sum(t["period_sum_available"][f] for t in plan["targets"])
        existing=a.profile_summary(by[TARGET_SEASON])[2][f][0]
        print("T15_3D_TARGET_FIELD",f,"POTENTIAL_NEW_PAIRS",upper,
              "SEASON_UPPER_IF_ALL_IDS_VALID",existing+upper)
    print("T15_3D_BATCH_DETAIL_SIZES",*plan["batch_detail_sizes"])
    print("T15_3D_PLANNED_QUOTA_PROBES",len(plan["batch_detail_sizes"]))
    print("T15_3D_PROPOSED_HTTP_CAP",plan["max_http_attempts"])
    print("T15_3D_HARD_HTTP_CAP",MAX_HTTP)
    print("T15_3D_PLAN_SHA256",p.sha(plan))
    for k in ("POL_LOCAL_ACCOUNT_BINDING_PRESENT","POL_LOCAL_PENDING_ATTEMPTS","POL_LOCAL_PENDING_PROBES",
              "POL_LOCAL_UTC_DAY_CAP","POL_LOCAL_ROLLING_MINUTE_CAP","POL_LOCAL_UTC_DAY_RESERVATIONS",
              "POL_LOCAL_ROLLING_MINUTE_RESERVATIONS","POL_LOCAL_LATEST_ATTEMPT_HTTP","POL_LOCAL_LATEST_PROBE_HTTP"):
        print(k,state[k])
    print("T15_3D_FULL_PLAN_LOCAL_DAY_HEADROOM",day_ok)
    print("T15_3D_FIRST_BATCH_ORDINARY_GUARD_OK",first_ok)
    print("T15_3D_PROVIDER_REMAINING UNKNOWN_NO_FRESH_PROBE")
    print("T15_3D_EXECUTOR_NOT_BOUND NO_PROVIDER_CALLS_AUTHORIZED_BY_PLANNER")
    print("T15_3D_PREMATCH_ASSIGNMENT_CERTIFIED 0")
    status=("NO_NEW_HTTP_NEEDED" if not plan["targets"] else
            "PLAN_READY_FOR_BOUND_EXECUTOR" if day_ok and first_ok else
            "PLAN_WAIT_LOCAL_QUOTA_OR_REVIEW")
    print("T15_3D_STATUS",status)
    print("T15_3D_READ_ONLY_PASS NO_PROVIDER_CALLS NO_RETRY NO_GUARD_CHANGES NO_TRAINING NO_PIT_CERTIFICATION")

def read_plan(store,now):
    c.verify_private_dir(store)
    path=store/"history.sqlite"
    e.pilot.secure_db_file(path)
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        return make_plan(db,store,now)

def main():
    store=Path.home()/"KB3/private/soccer-data"
    try:
        by,plan,state,day_ok,first_ok=read_plan(store,datetime.now(timezone.utc))
        report(by,plan,state,day_ok,first_ok)
    except (schema.Stop,b.pre.Stop,OSError,sqlite3.Error,ValueError,TypeError,KeyError) as exc:
        print("T15_3D_STOP",str(exc) if isinstance(exc,(schema.Stop,b.pre.Stop)) else type(exc).__name__)
        raise SystemExit(1) from None

if __name__=="__main__":
    main()
