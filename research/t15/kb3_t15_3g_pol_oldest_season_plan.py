"""T15.3G: native POL 2023/24 expansion plan from existing receipts only."""
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import re
import sqlite3

import kb3_t15_3f_pol_older_season_execute as x

a,p,b,schema,c=x.a,x.p,x.b,x.schema,x.c
need=schema.require
TARGET="2023/2024"
MAX_DETAILS=304
BATCH=25
MAX_HTTP=317
EXPECTED={
    "2023/2024":(1,1,(0,1,1)),
    "2024/2025":(306,26,(2,301,306)),
    "2025/2026":(305,23,(225,302,305)),
}

def anchor(db,store,now,strict=True):
    # Revalidate the exact F approval and all C/D/F receipts. The inventory
    # itself is validated separately on the same consistent database snapshot.
    plan=x.marker_plan(store,store/x.DIRNAME)
    bad,prior=x.immutable_anchor(db,plan,store,now,strict)
    x.e.old.check_pins(db,plan["source_anchor"])
    out=x.audit_receipts(db,plan)
    rows=out["accepted"]
    both=prior+rows
    need(out["status"]=="COMPLETE" and out["attempts"]==317 and out["probes"]==13
         and out["completed_batches"]==13 and len(rows)==304 and len(prior)==301
         and all(r["shape"]=="ID" and r["ref_id"] is not None for r in both)
         and len({r["ref_id"] for r in rows})==26
         and len({r["ref_id"] for r in both})==28
         and x.d.support(rows)==((1,1,0,0,0),(299,25,19,17,16),(304,26,19,18,16))
         and x.d.support(both)==((222,22,21,16,13),(597,27,23,19,17),(605,28,23,19,17)),
         "T15_3F_OWNER_COMPLETION_DRIFT")
    receipt_pins=[[r[0],r[3],r[9]] for r in x.arows(db)]
    need(len(receipt_pins)==317 and len(bad)==6,"T15_3F_LEDGER_ANCHOR_DRIFT")
    previous=plan["source_anchor"]
    source={"plan_sha256":x.PLAN_SHA,"approval_sha256":x.APPROVAL_SHA,
            "receipt_pins":receipt_pins,"prior_anchor":previous,"reviewed_exclusions":bad,
            "coverage_sha256":previous["coverage_sha256"],"list_pins":previous["list_pins"],
            "prior_inventory_sha256":plan["inventory_sha256"]}
    return bad,source,plan,rows

def select(by,source):
    need(set(by)==set(EXPECTED) and all(len(rows)==306 for rows in by.values()),
         "INCOMPLETE_POL_INVENTORY")
    ids=[r["target"]["fixture"]["id"] for rows in by.values() for r in rows]
    need(len(ids)==len(set(ids)),"CROSS_SEASON_ID_CONFLICT")
    for season,rows in by.items():
        need(all(r["target"]["fixture"]["season"]==season for r in rows),"SEASON_DRIFT")
        n,distinct,support=a.profile_summary(rows)
        need((n["REF_ID_KNOWN"],distinct,tuple(support[f][0] for f in a.FIELDS))==EXPECTED[season],
             "T15_3F_PROFILE_BASELINE_DRIFT_REVIEW_REQUIRED")
    ordered=sorted(by[TARGET],key=lambda r:(schema.utc(r["target"]["fixture"]["kickoff_utc"]),
                                           r["target"]["fixture"]["id"]))
    targets=[]
    for r in ordered:
        if not r["eligible"]:continue
        t=r["target"]
        m=t["fixture"]
        schema.native(m["id"],"match");schema.native(t["season_id"],"season")
        need(r["stats_accepted"] and r["stats_ok"] and not r["detail_cached"]
             and not r["prior_detail_history"] and not r["ref_conflict"] and r["ref_id"] is None
             and t["endpoint"]=="/v1/matches/"+m["id"]
             and t["endpoint"]!=source["prior_anchor"]["prior_anchor"]["excluded_endpoint"]
             and set(t["period_sum_available"])==set(a.FIELDS)
             and all(type(v) is bool for v in t["period_sum_available"].values())
             and any(t["period_sum_available"].values())
             and isinstance(t["stats_sha256"],str) and re.fullmatch("[0-9a-f]{64}",t["stats_sha256"]),
             "OLDER_TARGET_ELIGIBILITY_DRIFT")
        targets.append(t)
    need(len(targets)<=MAX_DETAILS and len({t["endpoint"] for t in targets})==len(targets),
         "OLDER_TARGET_CAP")
    return targets

def partition(targets):
    sizes=[len(targets[i:i+BATCH]) for i in range(0,len(targets),BATCH)]
    total=len(targets)+len(sizes)
    need(len(targets)<=MAX_DETAILS and len(sizes)<=13 and total<=MAX_HTTP,"OLDER_BATCH_CAP")
    return sizes,total

def make_plan(db,store,now):
    bad,source,prior_plan,prior_rows=anchor(db,store,now)
    by,_,old,_=a.make_plan(db,now,bad)
    need(old["coverage_sha256"]==source["coverage_sha256"] and old["list_pins"]==source["list_pins"],
         "SOURCE_PIN_DRIFT")
    x.verify_inventory(by,prior_plan,prior_rows)
    targets=select(by,source)
    for t in targets:x.e.request(db,t,now.timestamp(),True)
    sizes,total=partition(targets)
    inventory={s:sorted(rows,key=lambda r:r["target"]["fixture"]["id"]) for s,rows in by.items()}
    plan={"schema":"kb3.t15.3g.pol.oldest-season-plan.v1","scope":"POL","season":TARGET,
          "selection":"WHOLE_SEASON_NATIVE_ELIGIBLE_CHRONOLOGICAL",
          "source_anchor":source,"inventory_sha256":p.sha(inventory),"targets":targets,
          "batch_detail_sizes":sizes,"max_http_attempts":total,"hard_cap_http":MAX_HTTP,
          "batch_detail_cap":BATCH,"probe":x.pilot.PROBE if sizes else None,
          "no_retry":True,"no_stats":True,"no_lineups":True,"pit_certified":False}
    state=b.pre.preflight(db,now)
    need(state["POL_LOCAL_UTC_DAY_CAP"]==800 and state["POL_LOCAL_ROLLING_MINUTE_CAP"]==30,
         "SHARED_GUARD_DRIFT")
    day_ok=state["POL_LOCAL_UTC_DAY_RESERVATIONS"]+total<=800
    first_ok=True
    if sizes:
        try:a.check_local(db,now,sizes[0]+1,bad)
        except (schema.Stop,b.pre.Stop):first_ok=False
    return by,plan,state,day_ok,first_ok

def report(by,plan,state,day_ok,first_ok):
    print("T15_3G_SCOPE POL SOURCE_NATIVE_ONLY SEASON_2023_2024")
    print("T15_3G_PRIOR_T15_3F_COMPLETE_AND_INVENTORY_VERIFIED True")
    print("T15_3G_SEASON",*a.COLS,"REF_DISTINCT")
    groups=[*by.items(),("TOTAL",[r for group in by.values() for r in group])]
    for season,rows in groups:
        n,distinct,_=a.profile_summary(rows)
        print(season,*(n[k] for k in a.COLS),distinct)
    print("T15_3G_SUPPORT SEASON FIELD PAIRS DISTINCT AT_LEAST2 AT_LEAST5 AT_LEAST10")
    for season,rows in groups:
        for f,v in a.profile_summary(rows)[2].items():print(season,f,*v)
    print("T15_3G_TARGET_DETAILS",len(plan["targets"]))
    for f in a.FIELDS:
        upper=sum(t["period_sum_available"][f] for t in plan["targets"])
        existing=a.profile_summary(by[TARGET])[2][f][0]
        print("T15_3G_TARGET_FIELD",f,"POTENTIAL_NEW_PAIRS",upper,
              "SEASON_UPPER_IF_ALL_IDS_VALID",existing+upper)
    print("T15_3G_BATCH_DETAIL_SIZES",*plan["batch_detail_sizes"])
    print("T15_3G_PLANNED_QUOTA_PROBES",len(plan["batch_detail_sizes"]))
    print("T15_3G_PROPOSED_HTTP_CAP",plan["max_http_attempts"])
    print("T15_3G_HARD_HTTP_CAP",MAX_HTTP)
    print("T15_3G_PLAN_SHA256",p.sha(plan))
    for k in ("POL_LOCAL_ACCOUNT_BINDING_PRESENT","POL_LOCAL_PENDING_ATTEMPTS","POL_LOCAL_PENDING_PROBES",
              "POL_LOCAL_UTC_DAY_CAP","POL_LOCAL_ROLLING_MINUTE_CAP","POL_LOCAL_UTC_DAY_RESERVATIONS",
              "POL_LOCAL_ROLLING_MINUTE_RESERVATIONS","POL_LOCAL_LATEST_ATTEMPT_HTTP","POL_LOCAL_LATEST_PROBE_HTTP"):
        print(k,state[k])
    print("T15_3G_FULL_PLAN_LOCAL_DAY_HEADROOM",day_ok)
    print("T15_3G_FIRST_BATCH_ORDINARY_GUARD_OK",first_ok)
    print("T15_3G_PROVIDER_REMAINING UNKNOWN_NO_FRESH_PROBE")
    print("T15_3G_PRIOR_HISTORY_EXACT True")
    print("T15_3G_AUTHORIZED_HTTP 0")
    print("T15_3G_PREMATCH_ASSIGNMENT_CERTIFIED 0")
    print("T15_3G_STATUS","NO_NEW_HTTP_NEEDED" if not plan["targets"] else
          "PLAN_READY_FOR_SEPARATE_HTTP_APPROVAL" if day_ok and first_ok else "PLAN_WAIT_LOCAL_QUOTA_OR_REVIEW")
    print("T15_3G_READ_ONLY_PASS NO_PROVIDER_CALLS NO_PRIVATE_WRITES NO_RETRY NO_GUARD_CHANGES NO_TRAINING NO_PIT_CERTIFICATION")

def read_plan(store,now):
    c.verify_private_dir(store)
    path=store/"history.sqlite"
    x.pilot.secure_db_file(path)
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)) as db:
        db.execute("PRAGMA query_only=ON");db.execute("BEGIN")
        return make_plan(db,store,now)

def main():
    try:
        report(*read_plan(Path.home()/"KB3/private/soccer-data",datetime.now(timezone.utc)))
    except (schema.Stop,b.pre.Stop,OSError,sqlite3.Error,ValueError,TypeError,KeyError) as exc:
        print("T15_3G_STOP",str(exc) if isinstance(exc,(schema.Stop,b.pre.Stop)) else type(exc).__name__)
        raise SystemExit(1) from None

if __name__=="__main__":
    main()
