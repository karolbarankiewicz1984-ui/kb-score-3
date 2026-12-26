"""Plan ONLY untouched POL detail suffix after audited T15.3B status 0.

No HTTP path. A new review of the original account guard and a separately bound
approval would be necessary even for a single fresh quota probe.
"""
from collections import Counter
from contextlib import closing
from datetime import datetime,timezone
from pathlib import Path
import sqlite3

import kb3_t15_3b_stop_review as s
e,a,p,b,schema,c=s.e,s.a,s.p,s.b,s.schema,s.c
need=schema.require
BLOCK_REMAINING=10
CAP=11

def make_plan(db,original,store,now):
    out,review=s.verify_stop(db,original,store,now)
    rows=e.arows(db)
    last=rows[-1]
    accepted=out["accepted"]
    refs=Counter(r["ref_id"] for r in accepted if r["ref_id"] is not None)
    support=[]
    for f in a.FIELDS:
        per=Counter(r["ref_id"] for r in accepted if r["ref_id"] is not None and r["fields"][f])
        support.append([sum(per.values()),len(per),*(sum(v>=k for v in per.values()) for k in (2,5,10))])
    need(len(accepted)==16 and all(r["shape"]=="ID" for r in accepted) and len(refs)==13
         and support==[[2,2,0,0,0],[15,12,3,0,0],[16,13,3,0,0]],
         "OWNER_ACCEPTED_AGGREGATE_DRIFT")
    need(review["http_status"]==0 and review["history_exact"]
         and review["recorded_utc"]=="2026-12-26T12:16:08.657742+00:00"
         and review["retry_not_before_utc"]=="NONE_RECORDED"
         and last[9]==c.digest(b"") and out["quota"]["day"]["remaining"]==918
         and out["quota"]["minute"]["remaining"]==43,
         "OWNER_TRANSPORT_STOP_DRIFT")
    need(review["unattempted_in_approval"]==BLOCK_REMAINING
         and review["suffix_already_seen_elsewhere"]==0 and review["suffix_no_history"]==BLOCK_REMAINING,
         "UNTOUCHED_SUFFIX_CHANGED")
    # 18 attempted = probe + 16 accepted + 1 rejected target, so suffix index 17.
    targets=original["targets"][len(rows)-1:]
    need(len(targets)==BLOCK_REMAINING and len({t["endpoint"] for t in targets})==BLOCK_REMAINING
         and last[1]==original["targets"][len(rows)-2]["endpoint"],"SUFFIX_IDENTITY_DRIFT")
    for t in targets:
        e.request(db,t,now.timestamp(),True)
    state=e.pre.preflight(db,now)
    latest=db.execute("SELECT MAX(id) FROM attempts").fetchone()[0]
    # No special exception is applied: evaluate normal guard and proposed
    # feasibility independently. Account latest HTTP=0 remains a block.
    prerequisites=(latest==last[0] and state["POL_LOCAL_ACCOUNT_BINDING_PRESENT"]
         and state["POL_LOCAL_PENDING_ATTEMPTS"]==state["POL_LOCAL_PENDING_PROBES"]==0
         and state["POL_LOCAL_LATEST_ATTEMPT_HTTP"]==0 and state["POL_LOCAL_LATEST_PROBE_HTTP"]==200
         and state["POL_LOCAL_UTC_DAY_CAP"]==800 and state["POL_LOCAL_ROLLING_MINUTE_CAP"]==30
         and state["POL_LOCAL_UTC_DAY_RESERVATIONS"]+CAP<=800
         and state["POL_LOCAL_ROLLING_MINUTE_RESERVATIONS"]+CAP<=30)
    plan={"schema":"kb3.t15.3c.pol.untouched-suffix.proposal.v1","scope":"POL",
          "original_plan_sha256":e.sha(original),"original_approval_sha256":e.APPROVAL_SHA,
          "coverage_sha256":original["coverage_sha256"],"list_pins":original["list_pins"],
          "attempted_original":len(rows),
          "accepted_receipts":[[v[0],v[3],v[9]] for v in rows[:-1]],
          "excluded":{"endpoint":last[1],"attempt_id":last[0],"receipt_id":last[3],"sha256":last[9],
                      "status":0,"decision":"HTTP_STOP","recorded_utc":last[12],
                      "disposition":"UNCONFIRMED_TRANSPORT_NO_RETRY_NO_RECONSTRUCTION"},
          "targets":targets,"probe":e.pilot.PROBE,"max_http_attempts":CAP,
          "requires_separate_owner_guard_review_and_approval":True,
          "no_retry":True,"no_stats":True,"no_lineups":True,"pit_certified":False}
    return plan,state,bool(prerequisites)

def report(plan,state,prerequisites):
    print("T15_3C_ORIGINAL_APPROVAL_ATTEMPTS",plan["attempted_original"])
    print("T15_3C_EXCLUDED_TRANSPORT_DETAIL 1 NO_RETRY")
    print("T15_3C_UNTOUCHED_DETAIL_GETS",len(plan["targets"]))
    for f in a.FIELDS:
        print("T15_3C_PROPOSED_"+f.upper(),sum(t["period_sum_available"][f] for t in plan["targets"]))
    for k in ("POL_LOCAL_ACCOUNT_BINDING_PRESENT","POL_LOCAL_PENDING_ATTEMPTS","POL_LOCAL_PENDING_PROBES",
              "POL_LOCAL_UTC_DAY_CAP","POL_LOCAL_ROLLING_MINUTE_CAP",
              "POL_LOCAL_UTC_DAY_RESERVATIONS","POL_LOCAL_ROLLING_MINUTE_RESERVATIONS",
              "POL_LOCAL_LATEST_ATTEMPT_HTTP","POL_LOCAL_LATEST_PROBE_HTTP"):
        print(k,state[k])
    print("T15_3C_SOURCE_ELIGIBILITY_VERIFIED True")
    print("T15_3C_ORDINARY_HISTORY_GUARD_OK False")
    print("T15_3C_RECOVERY_PREREQUISITES_OK",prerequisites)
    print("T15_3C_PROVIDER_REMAINING UNKNOWN_NO_FRESH_PROBE")
    print("T15_3C_PROPOSED_HTTP_CAP",plan["max_http_attempts"])
    print("T15_3C_PLAN_SHA256",e.sha(plan))
    print("T15_3C_AUTHORIZED_HTTP_ATTEMPTS 0")
    print("T15_3C_STATUS","BLOCKED_SEPARATE_GUARD_REVIEW_REQUIRED" if prerequisites else "BLOCKED_OTHER_REVIEW_REQUIRED")
    print("T15_3C_READ_ONLY_PASS NO_PROVIDER_CALLS NO_RETRY NO_GUARD_CHANGES NO_TRAINING")

def main():
    store=Path.home()/"KB3/private/soccer-data"
    directory=store/e.DIRNAME
    try:
        c.verify_private_dir(store);c.verify_private_dir(directory)
        e.pilot.secure_db_file(store/"history.sqlite")
        raw,_=c.private_file(directory/"approval.json")
        marker=schema.obj(schema.decode(raw))
        need(marker["approval"]==e.APPROVAL and marker["approval_sha"]==e.APPROVAL_SHA
             and marker["plan_sha256"]==e.sha(marker["plan"])==e.PLAN_SHA,"APPROVAL_MARKER_MISMATCH")
        with closing(sqlite3.connect((store/"history.sqlite").resolve().as_uri()+"?mode=ro",uri=True)) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("BEGIN")
            plan,state,ok=make_plan(db,marker["plan"],store,datetime.now(timezone.utc))
        report(plan,state,ok)
    except (schema.Stop,e.pre.Stop,OSError,sqlite3.Error,ValueError,TypeError,KeyError) as exc:
        print("T15_3C_STOP",str(exc) if isinstance(exc,(schema.Stop,e.pre.Stop)) else type(exc).__name__)
        raise SystemExit(1) from None

if __name__=="__main__":
    main()
