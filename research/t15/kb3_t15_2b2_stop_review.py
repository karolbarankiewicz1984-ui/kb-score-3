"""Read-only review of the owner B2 STOP, never clears a guard or sends HTTP.
Plan suffix only, subject to separate explicit owner approval.
"""
import sqlite3
import re
from contextlib import closing
from datetime import datetime,timezone
from pathlib import Path
import kb3_t15_2b2_execute as x

planner,b1,b0,pilot,c,pre,auto,schema=(x.planner,x.b1,x.b0,x.pilot,x.c,x.pre,x.auto,x.schema)
need=schema.require
CAP=19


def verify_stop(db,p,now):
    targets=x.validate_plan(p)
    result=x.audit(db,p)
    rows=x.arows(db)
    need(result["status"]=="INCOMPLETE_REVIEW_REQUIRED" and len(rows)==4
         and result["attempts"]==4 and len(result["samples"])==2,"B2_PREFIX_MISMATCH")
    need([r[1] for r in rows]==[b1.PROBE]+[t["endpoint"] for t in targets[:3]]
         and all(r[4:6]==(200,"ACCEPTED") for r in rows[:3]),"B2_PREFIX_MISMATCH")
    r=rows[3]
    failed=targets[2]
    need(failed["scope"]=="BEL" and failed["season"]=="2025/2026","B2_EXCLUSION_SCOPE_MISMATCH")
    need(r[4:6]==(200,"NON_REGULATION_MATCH") and r[7] is None
         and isinstance(r[9],str) and re.fullmatch(r"[a-f0-9]{64}",r[9]) is not None
         and r[3] is not None and r[6] is not None and r[8] is not None,
         "B2_REJECTED_RECEIPT_MISMATCH")
    receipt=db.execute("""SELECT endpoint,origin,recorded_utc,observed_utc,raw_sha,sha,status,decision
                          FROM receipts WHERE id=? AND request_id=?""",(r[3],r[0])).fetchone()
    need(receipt is not None and receipt[:2]==(r[1],"LIVE_GET") and receipt[3:]==
         (r[8],None,r[9],200,"NON_REGULATION_MATCH"),"B2_REJECTED_RECEIPT_MISMATCH")
    observed=schema.utc(r[8]).timestamp()
    need(r[2]<=observed<=schema.utc(receipt[2]).timestamp()<=now.timestamp(),"B2_RECEIPT_CLOCK_INVALID")
    q=c.quota_snapshot(schema.decode(r[6]),observed)
    need(q["day"]["limit"]==1000 and q["minute"]["limit"]==60,"B2_QUOTA_INVALID")
    prior=result["quota"]
    need(prior is not None,"B2_PREVIOUS_QUOTA_REQUIRED")
    for w in ("day","minute"):
        if q[w]["reset"]==prior[w]["reset"]:
            need(q[w]["remaining"]<prior[w]["remaining"],"B2_QUOTA_SEQUENCE_INVALID")
    need(db.execute("SELECT 1 FROM checkpoints WHERE endpoint=?",(r[1],)).fetchone() is None,
         "B2_REJECTED_CHECKPOINT_CONFLICT")
    bad=auto.unresolved_attempts(db)
    need(len(bad)==1 and bad[0]==(r[0],r[1],200,"NON_REGULATION_MATCH",r[6],r[3],r[8])
         and not auto.unresolved_probes(db),"OTHER_UNRESOLVED_HISTORY_REVIEW_REQUIRED")
    suffix=targets[3:]
    need(len(suffix)==18 and set(t["scope"] for t in suffix)==set(b1.COMPETITIONS)-{"BEL"},
         "B2_SUFFIX_MISMATCH")
    reuse=[]
    for t in suffix:
        ids=x.verify_catalog(db,t)
        if any(planner.known_lists(db,t["competition_id"],t["season_id"],ids)):
            reuse.append((t["scope"],t["season"]))
    need(not reuse,"B2_SUFFIX_CHANGED_REUSE_REVIEW_REQUIRED")
    # Read original account guards without falsely reporting history guard PASS.
    s=pre.preflight(db,now)
    local_ok=(s["POL_LOCAL_ACCOUNT_BINDING_PRESENT"] and
              s["POL_LOCAL_PENDING_ATTEMPTS"]==s["POL_LOCAL_PENDING_PROBES"]==0 and
              s["POL_LOCAL_LATEST_ATTEMPT_HTTP"]==s["POL_LOCAL_LATEST_PROBE_HTTP"]==200 and
              s["POL_LOCAL_UTC_DAY_CAP"]==800 and s["POL_LOCAL_ROLLING_MINUTE_CAP"]==30 and
              s["POL_LOCAL_UTC_DAY_RESERVATIONS"]+CAP<=800 and
              s["POL_LOCAL_ROLLING_MINUTE_RESERVATIONS"]+CAP<=30)
    proposed={"schema":"kb3.t15.2b2.suffix-proposal.v1","original_plan_sha256":x.PLAN_SHA,
        "original_approval_sha256":x.APPROVAL_SHA,
        "original_attempts":4,"accepted_native_provisional":2,
        "excluded":{"scope":failed["scope"],"season":failed["season"],"endpoint":r[1],
                    "attempt_id":r[0],"receipt_id":r[3],"receipt_sha256":r[9],
                    "decision":"NON_REGULATION_MATCH","status":200,"raw_retained":False,
                    "disposition":"EXCLUDED_NO_RETRY_NO_RECONSTRUCTION"},
        "probe":b1.PROBE,"targets":suffix,"proposed_max_http_attempts":CAP,
        "new_attempts_require_separate_owner_approval":True,
        "no_retry":True,"no_other_endpoints":True,
        "new_nonregulation_policy":"verify explicit non-regulation and identity; retain negative evidence separately; never qualify",
        "legacy_guard_change":False}
    return proposed,result,q,bool(local_ok),s


def main():
    store=Path.home()/"KB3/private/soccer-data"
    directory=store/x.DIRNAME
    c.verify_private_dir(store)
    c.verify_private_dir(directory)
    pilot.secure_db_file(store/"history.sqlite")
    raw,_=c.private_file(directory/"approval.json")
    marker=schema.obj(schema.decode(raw))
    need(marker["approval"]==x.APPROVAL and marker["approval_sha"]==x.APPROVAL_SHA,
         "B2_APPROVAL_MARKER_MISMATCH")
    with closing(sqlite3.connect((store/"history.sqlite").resolve().as_uri()+"?mode=ro",uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        planner.verify_b1_marker(db,store)
        p,result,q,local_ok,s=verify_stop(db,marker["plan"],datetime.now(timezone.utc))
        print("T15_2B2_PARTIAL_AUDIT_PASS")
        print("T15_2B2_ORIGINAL_ATTEMPTS",result["attempts"])
        print("T15_2B2_ACCEPTED_LISTS",len(result["samples"]))
        for i in result["samples"]:
            print("T15_2B2_ACCEPTED",i["scope"],i["season"],i["classification"])
        print("T15_2B2_REJECTED",p["excluded"]["scope"],p["excluded"]["season"],
              p["excluded"]["decision"])
        print("T15_2B2_REJECTED_RAW_RETAINED False")
        print("T15_2B2_UNRESOLVED_HISTORY_EXACTLY_ONE_REJECTED_RECEIPT True")
        print("T15_2B2_REMAINING_UNATTEMPTED_LISTS",len(p["targets"]))
        print("T15_2B2_PROPOSED_NEW_HTTP_CAP",p["proposed_max_http_attempts"])
        print("T15_2B2_SUFFIX_PLAN_SHA256",pilot.plan.sha(p))
        print("T15_2B2_LOCAL_QUOTA_AND_PENDING_GUARDS_OK",local_ok)
        print("T15_2B2_LEGACY_HISTORY_GUARD BLOCKED_REVIEW_REQUIRED")
        for w in ("day","minute"):
            print("T15_2B2_PROVIDER_"+w.upper()+"_REMAINING_LAST_REJECTED_RECEIPT",q[w]["remaining"])
        print("T15_2B2_PROVIDER_CURRENT_REMAINING UNKNOWN_NO_FRESH_PROBE")
        print("T15_2B2_SUFFIX_STATUS","PROPOSAL_REVIEW_REQUIRED" if local_ok else "LOCAL_GUARDS_BLOCKED")
        print("T15_2B2_NEW_AUTHORIZED_HTTP_ATTEMPTS 0")
        print("T15_2B2_STOP_REVIEW_READ_ONLY_PASS NO_PROVIDER_CALLS NO_GUARD_CHANGES NO_TRAINING")


if __name__=="__main__":
    try:
        main()
    except (schema.Stop,pre.Stop,OSError,sqlite3.Error,KeyError,ValueError,TypeError) as exc:
        print("T15_2B2_STOP_REVIEW_STOP",str(exc) if isinstance(exc,(schema.Stop,pre.Stop)) else type(exc).__name__)
        raise SystemExit(1) from None
