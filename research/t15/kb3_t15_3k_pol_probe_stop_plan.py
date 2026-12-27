"""Read-only, exact recovery plan after J's first quota probe transport stop."""
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import sqlite3

import kb3_t15_3j_pol_oldest_suffix_execute as j

h,i,a,p,b,schema,c=j.h,j.planner,j.a,j.p,j.b,j.schema,j.c
pilot=j.pilot
need=schema.require
DETAILS=284
SIZES=[25]*11+[9]
CAP=296
PREVIOUS_ATTEMPTS=22
ORIGINAL_CAP=317
CUMULATIVE_CAP=PREVIOUS_ATTEMPTS+CAP

def anchor(db,store,now,strict=True):
    jp=j.marker_plan(store,store/j.DIRNAME)
    bad,hp,ha,fp,fr=j.immutable_anchor(db,jp,store,now,False)
    j.e.old.check_pins(db,jp["source_anchor"])
    out=j.audit_receipts(db,jp)
    rows=j.arows(db)
    need(out["status"]=="INCOMPLETE_REVIEW_REQUIRED" and len(rows)==out["attempts"]==1
         and out["probes"]==out["completed_batches"]==len(out["accepted"])==0
         and out["quota"] is None and out["last_http"]==0 and not out["last_accepted"],
         "J_OWNER_PROBE_STOP_DRIFT")
    r=rows[0]
    # The failed request was a new quota check, not a match detail. Other
    # historic quota checks share its endpoint: bind to the exact attempt ID,
    # receipt ID and approval, never erase or retry a ledger row.
    need(r[1]==pilot.PROBE and r[3] is not None and r[4:6]==(0,"HTTP_STOP")
         and r[6:9]==(None,None,None) and r[9]==c.digest(b"")
         and r[10:12]==("LIVE_GET",pilot.PROBE) and r[12] is not None
         and r[2]<=schema.utc(r[12]).timestamp()<=now.timestamp(),
         "J_PROBE_TRANSPORT_RECEIPT_DRIFT")
    need(db.execute("SELECT id FROM receipts WHERE request_id=?",(r[0],)).fetchall()==[(r[3],)]
         and db.execute("SELECT retry_not_before FROM receipts WHERE id=? AND request_id=?",
                        (r[3],r[0])).fetchone()==(None,)
         and db.execute("SELECT 1 FROM checkpoints WHERE receipt_id=?",(r[3],)).fetchone() is None,
         "J_FAILED_PROBE_CHECKPOINT_OR_RECEIPT_DRIFT")
    exclusion=(r[0],r[1],r[4],r[5],r[6],r[3],r[8])
    reviewed=bad+[exclusion]
    need(len(bad)==7 and len(reviewed)==8 and r[0]>jp["source_anchor"]["excluded"]["attempt_id"],
         "J_REVIEWED_HISTORY_COUNT_DRIFT")
    if strict:
        need(b.auto.unresolved_attempts(db)==reviewed and not b.auto.unresolved_probes(db),
             "OTHER_UNRESOLVED_HISTORY_REVIEW_REQUIRED")
    source={"plan_sha256":j.PLAN_SHA,"approval_sha256":j.APPROVAL_SHA,
            "prior_anchor":jp["source_anchor"],"prior_inventory_sha256":jp["inventory_sha256"],
            "coverage_sha256":jp["source_anchor"]["coverage_sha256"],
            "list_pins":jp["source_anchor"]["list_pins"],
            "failed_probe":{"endpoint":pilot.PROBE,"attempt_id":r[0],"receipt_id":r[3],
                            "sha256":r[9],"status":0,"decision":"HTTP_STOP",
                            "recorded_utc":r[12],"disposition":"UNCONFIRMED_PROBE_NO_RETRY_NO_RECONSTRUCTION"},
            "reviewed_exclusions":reviewed}
    return reviewed,source,jp,hp,ha,fp,fr

def make_plan(db,store,now):
    bad,source,jp,hp,ha,fp,fr=anchor(db,store,now)
    by,_,old,_=a.make_plan(db,now,bad)
    need(old["coverage_sha256"]==source["coverage_sha256"] and old["list_pins"]==source["list_pins"],
         "SOURCE_PIN_DRIFT")
    j.verify_inventory(by,jp,[],hp,ha,fp,fr)
    targets=i.select(by,hp,jp["source_anchor"])
    need(targets==jp["targets"] and len(targets)==DETAILS,
         "J_UNTOUCHED_SUFFIX_DRIFT")
    for t in targets:j.e.request(db,t,now.timestamp(),True)
    sizes,total=i.partition(targets)
    need(sizes==SIZES and total==CAP and CUMULATIVE_CAP==318==ORIGINAL_CAP+1,
         "PROPOSED_CUMULATIVE_CAP_DRIFT")
    inventory={s:sorted(rows,key=lambda r:r["target"]["fixture"]["id"]) for s,rows in by.items()}
    plan={"schema":"kb3.t15.3k.pol.untouched-oldest-suffix.proposal.v1","scope":"POL",
          "season":h.planner.TARGET,"selection":"EXACT_UNTOUCHED_H_J_SUFFIX_CHRONOLOGICAL",
          "source_anchor":source,"inventory_sha256":p.sha(inventory),
          "targets":targets,"batch_detail_sizes":sizes,"max_http_attempts":total,"hard_cap_http":CAP,
          "batch_detail_cap":25,"probe":pilot.PROBE,"previous_attempts":PREVIOUS_ATTEMPTS,
          "original_total_cap":ORIGINAL_CAP,"proposed_cumulative_cap":CUMULATIVE_CAP,
          "additional_over_original_cap":1,
          "requires_separate_owner_guard_review_and_approval":True,
          "requires_scoped_diagnostic_transport_before_details":True,
          "no_retry":True,"no_stats":True,"no_lineups":True,"pit_certified":False}
    state=b.pre.preflight(db,now)
    need(state["POL_LOCAL_UTC_DAY_CAP"]==800 and state["POL_LOCAL_ROLLING_MINUTE_CAP"]==30,
         "SHARED_GUARD_DRIFT")
    latest=db.execute("SELECT MAX(id) FROM attempts").fetchone()[0]
    day_ok=state["POL_LOCAL_UTC_DAY_RESERVATIONS"]+total<=800
    first_ok=state["POL_LOCAL_ROLLING_MINUTE_RESERVATIONS"]+sizes[0]+1<=30
    prereq=(latest==source["failed_probe"]["attempt_id"] and state["POL_LOCAL_ACCOUNT_BINDING_PRESENT"]
            and state["POL_LOCAL_PENDING_ATTEMPTS"]==state["POL_LOCAL_PENDING_PROBES"]==0
            and state["POL_LOCAL_LATEST_ATTEMPT_HTTP"]==0 and state["POL_LOCAL_LATEST_PROBE_HTTP"]==200
            and day_ok and first_ok)
    return by,plan,state,day_ok,first_ok,bool(prereq)

def report(by,plan,state,day_ok,first_ok,prereq):
    print("T15_3K_SCOPE POL SOURCE_NATIVE_ONLY SEASON_2023_2024")
    print("T15_3K_H_J_STOP_AND_PRIOR_INVENTORY_VERIFIED True")
    print("T15_3K_J_ATTEMPTS 1 ACCEPTED_PROBES 0 ACCEPTED_DETAILS 0")
    print("T15_3K_REVIEWED_HISTORY_EXACT_PRIOR_PLUS_FAILURES True")
    print("T15_3K_REVIEWED_EXCLUSIONS",len(plan["source_anchor"]["reviewed_exclusions"]))
    print("T15_3K_TRANSPORT_OWNER_DNS_TCP_TLS_OK_HTTP_NOT_VERIFIED")
    print("T15_3K_SEASON",*a.COLS,"REF_DISTINCT")
    groups=[*by.items(),("TOTAL",[r for group in by.values() for r in group])]
    for season,rows in groups:
        n,distinct,_=a.profile_summary(rows)
        print(season,*(n[k] for k in a.COLS),distinct)
    print("T15_3K_SUPPORT SEASON FIELD PAIRS DISTINCT AT_LEAST2 AT_LEAST5 AT_LEAST10")
    for season,rows in groups:
        for f,v in a.profile_summary(rows)[2].items():print(season,f,*v)
    print("T15_3K_TARGET_DETAILS",len(plan["targets"]))
    for f in a.FIELDS:
        upper=sum(t["period_sum_available"][f] for t in plan["targets"])
        existing=a.profile_summary(by[h.planner.TARGET])[2][f][0]
        print("T15_3K_TARGET_FIELD",f,"POTENTIAL_NEW_PAIRS",upper,
              "SEASON_UPPER_IF_ALL_IDS_VALID",existing+upper)
    print("T15_3K_BATCH_DETAIL_SIZES",*plan["batch_detail_sizes"])
    print("T15_3K_PLANNED_QUOTA_PROBES",len(plan["batch_detail_sizes"]))
    print("T15_3K_PREVIOUS_ATTEMPTS",plan["previous_attempts"])
    print("T15_3K_ORIGINAL_TOTAL_CAP",plan["original_total_cap"])
    print("T15_3K_PROPOSED_HTTP_CAP",plan["max_http_attempts"])
    print("T15_3K_PROPOSED_CUMULATIVE_CAP",plan["proposed_cumulative_cap"])
    print("T15_3K_ADDITIONAL_OVER_ORIGINAL_CAP",plan["additional_over_original_cap"])
    print("T15_3K_PLAN_SHA256",p.sha(plan))
    for k in ("POL_LOCAL_ACCOUNT_BINDING_PRESENT","POL_LOCAL_PENDING_ATTEMPTS","POL_LOCAL_PENDING_PROBES",
              "POL_LOCAL_UTC_DAY_CAP","POL_LOCAL_ROLLING_MINUTE_CAP","POL_LOCAL_UTC_DAY_RESERVATIONS",
              "POL_LOCAL_ROLLING_MINUTE_RESERVATIONS","POL_LOCAL_LATEST_ATTEMPT_HTTP","POL_LOCAL_LATEST_PROBE_HTTP"):
        print(k,state[k])
    print("T15_3K_FULL_PLAN_LOCAL_DAY_HEADROOM",day_ok)
    print("T15_3K_FIRST_BATCH_NUMERIC_MINUTE_HEADROOM",first_ok)
    print("T15_3K_ORDINARY_HISTORY_GUARD_OK False")
    print("T15_3K_SCOPED_RECOVERY_PREREQUISITES_OK",prereq)
    print("T15_3K_PROVIDER_REMAINING UNKNOWN_NO_FRESH_PROBE")
    print("T15_3K_AUTHORIZED_HTTP 0")
    print("T15_3K_PREMATCH_ASSIGNMENT_CERTIFIED 0")
    print("T15_3K_STATUS","BLOCKED_SEPARATE_SCOPED_GUARD_AND_BUDGET_APPROVAL_REQUIRED" if prereq else
          "BLOCKED_OTHER_REVIEW_REQUIRED")
    print("T15_3K_READ_ONLY_PASS NO_PROVIDER_CALLS NO_PRIVATE_WRITES NO_RETRY NO_GUARD_CHANGES NO_TRAINING NO_PIT_CERTIFICATION")

def read_plan(store,now):
    c.verify_private_dir(store)
    path=store/"history.sqlite"
    pilot.secure_db_file(path)
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)) as db:
        db.execute("PRAGMA query_only=ON");db.execute("BEGIN")
        return make_plan(db,store,now)

def main():
    try:
        report(*read_plan(Path.home()/"KB3/private/soccer-data",datetime.now(timezone.utc)))
    except (schema.Stop,b.pre.Stop,OSError,sqlite3.Error,ValueError,TypeError,KeyError) as exc:
        print("T15_3K_STOP",str(exc) if isinstance(exc,(schema.Stop,b.pre.Stop)) else type(exc).__name__)
        raise SystemExit(1) from None

if __name__=="__main__":
    main()
