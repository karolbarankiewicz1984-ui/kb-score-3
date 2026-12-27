"""Read-only continuation proposal for the exact audited H transport stop."""
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import sqlite3

import kb3_t15_3h_pol_oldest_season_execute as h

a,p,b,schema,c=h.a,h.p,h.b,h.schema,h.c
need=schema.require
DETAILS=284
ATTEMPTS=21
ACCEPTED=19
BATCH=25
CAP=296

def anchor(db,store,now,strict=True):
    """Check H (and F/D/C) receipts; keep the new unresolved row intact."""
    hp=h.marker_plan(store,store/h.DIRNAME)
    bad,fp,fr=h.immutable_anchor(db,hp,store,now,False)
    h.e.old.check_pins(db,hp["source_anchor"])
    out=h.audit_receipts(db,hp)
    rows=h.arows(db)
    accepted=out["accepted"]
    need(out["status"]=="INCOMPLETE_REVIEW_REQUIRED" and len(rows)==out["attempts"]==ATTEMPTS
         and out["probes"]==1 and out["completed_batches"]==0 and len(accepted)==ACCEPTED
         and all(r[4:6]==(200,"ACCEPTED") for r in rows[:-1])
         and all(r["shape"]=="ID" and r["ref_id"] is not None for r in accepted)
         and len({r["ref_id"] for r in accepted})==13
         and h.d.support(accepted)==((0,0,0,0,0),(19,13,5,0,0),(19,13,5,0,0))
         and out["quota"]["day"]["remaining"]==663 and out["quota"]["minute"]["remaining"]==40,
         "H_OWNER_PREFIX_DRIFT")
    last=rows[-1]
    failed=hp["targets"][ACCEPTED]
    ep=failed["endpoint"]
    need(last[1]==ep and last[3] is not None and last[4:6]==(0,"HTTP_STOP")
         and last[6:9]==(None,None,None) and last[9]==c.digest(b"")
         and last[10:12]==("LIVE_GET",ep) and last[12] is not None
         and last[2]<=schema.utc(last[12]).timestamp()<=now.timestamp(),
         "H_TRANSPORT_FAILURE_DRIFT")
    need(db.execute("SELECT id FROM attempts WHERE endpoint=?",(ep,)).fetchall()==[(last[0],)]
         and db.execute("SELECT id FROM receipts WHERE endpoint=?",(ep,)).fetchall()==[(last[3],)]
         and db.execute("SELECT 1 FROM checkpoints WHERE endpoint=?",(ep,)).fetchone() is None
         and db.execute("SELECT retry_not_before FROM receipts WHERE id=? AND request_id=?",
                        (last[3],last[0])).fetchone()==(None,),"H_FAILED_ENDPOINT_HISTORY_DRIFT")
    exclusion=(last[0],last[1],last[4],last[5],last[6],last[3],last[8])
    reviewed=bad+[exclusion]
    need(len(bad)==6 and len(reviewed)==7,"H_REVIEWED_HISTORY_COUNT_DRIFT")
    if strict:
        need(b.auto.unresolved_attempts(db)==reviewed and not b.auto.unresolved_probes(db),
             "OTHER_UNRESOLVED_HISTORY_REVIEW_REQUIRED")
    source={"plan_sha256":h.PLAN_SHA,"approval_sha256":h.APPROVAL_SHA,
            "prior_anchor":hp["source_anchor"],"prior_inventory_sha256":hp["inventory_sha256"],
            "coverage_sha256":hp["source_anchor"]["coverage_sha256"],"list_pins":hp["source_anchor"]["list_pins"],
            "accepted_receipts":[[r[0],r[3],r[9]] for r in rows[:-1]],
            "excluded":{"endpoint":ep,"attempt_id":last[0],"receipt_id":last[3],
                        "sha256":last[9],"status":0,"decision":"HTTP_STOP","recorded_utc":last[12],
                        "disposition":"UNCONFIRMED_TRANSPORT_NO_RETRY_NO_RECONSTRUCTION"},
            "reviewed_exclusions":reviewed}
    return reviewed,source,hp,accepted,fp,fr

def verify_stopped_inventory(by,hp,accepted,fp,fr):
    # The only non-accepted change from the original H plan is the recorded
    # failed detail attempt. Restore its flags in memory, never in the ledger.
    failed=hp["targets"][ACCEPTED]
    original={};found=0
    for season,rows in by.items():
        restored=[]
        for r in rows:
            if r["target"]["fixture"]["id"]==failed["fixture"]["id"]:
                need(season==h.planner.TARGET and r["target"]==failed
                     and r["stats_accepted"] and r["stats_ok"] and not r["detail_cached"]
                     and r["prior_detail_history"] and not r["ref_conflict"] and r["ref_id"] is None
                     and not r["eligible"],"H_FAILED_INVENTORY_DRIFT")
                r=dict(r,prior_detail_history=False,eligible=True);found+=1
            restored.append(r)
        original[season]=restored
    need(found==1,"H_FAILED_INVENTORY_MISSING")
    h.verify_inventory(original,hp,accepted,fp,fr)

def select(by,hp,source):
    targets=hp["targets"][ACCEPTED+1:]
    need(len(targets)==DETAILS and len({t["endpoint"] for t in targets})==DETAILS
         and hp["targets"][ACCEPTED]["endpoint"]==source["excluded"]["endpoint"]
         and source["excluded"]["endpoint"] not in {t["endpoint"] for t in targets},
         "H_SUFFIX_SCOPE_DRIFT")
    current=sorted([r["target"] for r in by[h.planner.TARGET] if r["eligible"]],
                   key=lambda t:(schema.utc(t["fixture"]["kickoff_utc"]),t["fixture"]["id"]))
    need(current==targets,"UNTOUCHED_SUFFIX_CHANGED")
    return targets

def partition(targets):
    sizes=[len(targets[i:i+BATCH]) for i in range(0,len(targets),BATCH)]
    total=len(targets)+len(sizes)
    need(len(targets)==DETAILS and sizes==[25]*11+[9] and total==CAP and ATTEMPTS+total==h.CAP,
         "H_SUFFIX_BATCH_CAP_DRIFT")
    return sizes,total

def make_plan(db,store,now):
    bad,source,hp,accepted,fp,fr=anchor(db,store,now)
    by,_,old,_=a.make_plan(db,now,bad)
    need(old["coverage_sha256"]==source["coverage_sha256"] and old["list_pins"]==source["list_pins"],
         "SOURCE_PIN_DRIFT")
    verify_stopped_inventory(by,hp,accepted,fp,fr)
    targets=select(by,hp,source)
    for t in targets:h.e.request(db,t,now.timestamp(),True)
    sizes,total=partition(targets)
    inventory={s:sorted(rows,key=lambda r:r["target"]["fixture"]["id"]) for s,rows in by.items()}
    plan={"schema":"kb3.t15.3i.pol.untouched-oldest-suffix.proposal.v1","scope":"POL",
          "season":h.planner.TARGET,"selection":"EXACT_UNTOUCHED_H_SUFFIX_CHRONOLOGICAL",
          "source_anchor":source,"inventory_sha256":p.sha(inventory),
          "attempted_original":ATTEMPTS,"accepted_original_details":ACCEPTED,"targets":targets,
          "batch_detail_sizes":sizes,"max_http_attempts":total,"hard_cap_http":CAP,
          "batch_detail_cap":BATCH,"probe":h.pilot.PROBE,"original_total_cap":h.CAP,
          "requires_separate_owner_guard_review_and_approval":True,
          "no_retry":True,"no_stats":True,"no_lineups":True,"pit_certified":False}
    state=b.pre.preflight(db,now)
    need(state["POL_LOCAL_UTC_DAY_CAP"]==800 and state["POL_LOCAL_ROLLING_MINUTE_CAP"]==30,
         "SHARED_GUARD_DRIFT")
    latest=db.execute("SELECT MAX(id) FROM attempts").fetchone()[0]
    day_ok=state["POL_LOCAL_UTC_DAY_RESERVATIONS"]+total<=800
    first_ok=state["POL_LOCAL_ROLLING_MINUTE_RESERVATIONS"]+sizes[0]+1<=30
    prereq=(latest==source["excluded"]["attempt_id"] and state["POL_LOCAL_ACCOUNT_BINDING_PRESENT"]
            and state["POL_LOCAL_PENDING_ATTEMPTS"]==state["POL_LOCAL_PENDING_PROBES"]==0
            and state["POL_LOCAL_LATEST_ATTEMPT_HTTP"]==0 and state["POL_LOCAL_LATEST_PROBE_HTTP"]==200
            and day_ok and first_ok)
    return by,plan,state,day_ok,first_ok,bool(prereq)

def report(by,plan,state,day_ok,first_ok,prereq):
    print("T15_3I_SCOPE POL SOURCE_NATIVE_ONLY SEASON_2023_2024")
    print("T15_3I_H_STOP_PREFIX_AND_PRIOR_INVENTORY_VERIFIED True")
    print("T15_3I_ORIGINAL_ATTEMPTS",plan["attempted_original"])
    print("T15_3I_ORIGINAL_ACCEPTED_DETAILS",plan["accepted_original_details"])
    print("T15_3I_EXCLUDED_TRANSPORT_DETAIL 1 NO_RETRY")
    print("T15_3I_REVIEWED_HISTORY_EXACT_PRIOR_PLUS_FAILURE True")
    print("T15_3I_SEASON",*a.COLS,"REF_DISTINCT")
    groups=[*by.items(),("TOTAL",[r for group in by.values() for r in group])]
    for season,rows in groups:
        n,distinct,_=a.profile_summary(rows)
        print(season,*(n[k] for k in a.COLS),distinct)
    print("T15_3I_SUPPORT SEASON FIELD PAIRS DISTINCT AT_LEAST2 AT_LEAST5 AT_LEAST10")
    for season,rows in groups:
        for f,v in a.profile_summary(rows)[2].items():print(season,f,*v)
    print("T15_3I_TARGET_DETAILS",len(plan["targets"]))
    for f in a.FIELDS:
        upper=sum(t["period_sum_available"][f] for t in plan["targets"])
        existing=a.profile_summary(by[h.planner.TARGET])[2][f][0]
        print("T15_3I_TARGET_FIELD",f,"POTENTIAL_NEW_PAIRS",upper,
              "SEASON_UPPER_IF_ALL_IDS_VALID",existing+upper)
    print("T15_3I_BATCH_DETAIL_SIZES",*plan["batch_detail_sizes"])
    print("T15_3I_PLANNED_QUOTA_PROBES",len(plan["batch_detail_sizes"]))
    print("T15_3I_PROPOSED_HTTP_CAP",plan["max_http_attempts"])
    print("T15_3I_ORIGINAL_PLUS_PROPOSED_CAP",plan["attempted_original"]+plan["max_http_attempts"])
    print("T15_3I_PLAN_SHA256",p.sha(plan))
    for k in ("POL_LOCAL_ACCOUNT_BINDING_PRESENT","POL_LOCAL_PENDING_ATTEMPTS","POL_LOCAL_PENDING_PROBES",
              "POL_LOCAL_UTC_DAY_CAP","POL_LOCAL_ROLLING_MINUTE_CAP","POL_LOCAL_UTC_DAY_RESERVATIONS",
              "POL_LOCAL_ROLLING_MINUTE_RESERVATIONS","POL_LOCAL_LATEST_ATTEMPT_HTTP","POL_LOCAL_LATEST_PROBE_HTTP"):
        print(k,state[k])
    print("T15_3I_FULL_PLAN_LOCAL_DAY_HEADROOM",day_ok)
    print("T15_3I_FIRST_BATCH_NUMERIC_MINUTE_HEADROOM",first_ok)
    print("T15_3I_ORDINARY_HISTORY_GUARD_OK False")
    print("T15_3I_SCOPED_RECOVERY_PREREQUISITES_OK",prereq)
    print("T15_3I_PROVIDER_REMAINING UNKNOWN_NO_FRESH_PROBE")
    print("T15_3I_AUTHORIZED_HTTP 0")
    print("T15_3I_PREMATCH_ASSIGNMENT_CERTIFIED 0")
    print("T15_3I_STATUS","BLOCKED_SEPARATE_SCOPED_GUARD_APPROVAL_REQUIRED" if prereq else
          "BLOCKED_OTHER_REVIEW_REQUIRED")
    print("T15_3I_READ_ONLY_PASS NO_PROVIDER_CALLS NO_PRIVATE_WRITES NO_RETRY NO_GUARD_CHANGES NO_TRAINING NO_PIT_CERTIFICATION")

def read_plan(store,now):
    c.verify_private_dir(store)
    path=store/"history.sqlite"
    h.pilot.secure_db_file(path)
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)) as db:
        db.execute("PRAGMA query_only=ON");db.execute("BEGIN")
        return make_plan(db,store,now)

def main():
    try:
        report(*read_plan(Path.home()/"KB3/private/soccer-data",datetime.now(timezone.utc)))
    except (schema.Stop,b.pre.Stop,OSError,sqlite3.Error,ValueError,TypeError,KeyError) as exc:
        print("T15_3I_STOP",str(exc) if isinstance(exc,(schema.Stop,b.pre.Stop)) else type(exc).__name__)
        raise SystemExit(1) from None

if __name__=="__main__":
    main()
