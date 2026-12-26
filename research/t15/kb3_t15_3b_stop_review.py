"""Read-only review of the owner-observed T15.3B HTTP_STOP on reservation 18."""
from contextlib import closing
from datetime import datetime,timezone
from pathlib import Path
import math
import re
import sqlite3

import kb3_t15_3b_pol_profile_execute as e
schema,c,a,p,b=e.schema,e.c,e.a,e.p,e.b
need=schema.require
EXPECTED_ATTEMPTS=18

def verify_stop(db,plan,store,now):
    endpoints=e.validate(plan)
    bad=e.verified_history(db,store)
    e.check_pins(db,plan)
    out=e.audit_receipts(db,plan)
    rows=e.arows(db)
    need(out["status"]=="INCOMPLETE_REVIEW_REQUIRED" and len(rows)==out["attempts"]==EXPECTED_ATTEMPTS
         and len(out["accepted"])==EXPECTED_ATTEMPTS-2
         and all(r[4:6]==(200,"ACCEPTED") for r in rows[:-1]),"OWNER_STOP_PREFIX_MISMATCH")
    r=rows[-1]
    status=r[4]
    need(type(status) is int and (status==0 or 100<=status<=599)
         and status!=200 and r[5]=="HTTP_STOP" and r[3] is not None
         and r[6] is None and r[7] is None and r[10:12]==("LIVE_GET",r[1])
         and r[12] is not None and isinstance(r[9],str) and re.fullmatch(r"[a-f0-9]{64}",r[9]),
         "FAILED_HTTP_RECEIPT_MISMATCH")
    recorded=schema.utc(r[12])
    need(r[2]<=recorded.timestamp()<=now.timestamp(),"FAILED_RECEIPT_CLOCK_INVALID")
    need((status==0 and r[8] is None) or (status!=0 and r[8] is not None and
        r[2]<=schema.utc(r[8]).timestamp()<=recorded.timestamp()),"FAILED_OBSERVATION_CLOCK_INVALID")
    need(db.execute("SELECT 1 FROM checkpoints WHERE endpoint=?",(r[1],)).fetchone() is None,
         "FAILED_DETAIL_CHECKPOINT_PRESENT")
    retry=db.execute("SELECT retry_not_before FROM receipts WHERE id=? AND request_id=?",
                     (r[3],r[0])).fetchone()
    need(retry is not None,"FAILED_RECEIPT_MISSING")
    deadline=retry[0]
    need(deadline is None or (type(deadline) in (int,float) and math.isfinite(deadline)),"INVALID_RETRY_DEADLINE")
    # Keep rejection unresolved; verify old reviewed rows and this specific one.
    current=b.auto.unresolved_attempts(db)
    expected=bad+[(r[0],r[1],r[4],r[5],r[6],r[3],r[8])]
    exact=current==expected and len(bad)==5 and not b.auto.unresolved_probes(db)
    suffix=endpoints[len(rows):]
    seen=sum(p.was_seen(db,ep) for ep in suffix)
    return out,{"http_status":status,"failed_index":len(rows),"recorded_utc":recorded.isoformat(),
                "retry_not_before_utc":schema.stamp(deadline) if deadline is not None else "NONE_RECORDED",
                "prior_reviewed":len(bad),"unresolved_attempts":len(current),
                "history_exact":exact,"unattempted_in_approval":len(suffix),
                "suffix_already_seen_elsewhere":seen,"suffix_no_history":len(suffix)-seen}

def report(out,review):
    e.report(out)
    print("T15_3B_STOP_REVIEW_HTTP_STATUS",review["http_status"])
    print("T15_3B_STOP_REVIEW_FAILED_ATTEMPT_INDEX",review["failed_index"])
    print("T15_3B_STOP_REVIEW_FAILED_RECORDED_UTC",review["recorded_utc"])
    print("T15_3B_STOP_REVIEW_RETRY_NOT_BEFORE_UTC",review["retry_not_before_utc"])
    print("T15_3B_STOP_REVIEW_FAILED_RAW_RETAINED False")
    print("T15_3B_STOP_REVIEW_PRIOR_REVIEWED",review["prior_reviewed"])
    print("T15_3B_STOP_REVIEW_UNRESOLVED_ATTEMPTS",review["unresolved_attempts"])
    print("T15_3B_STOP_REVIEW_HISTORY_EXACT_PRIOR_PLUS_FAILURE",review["history_exact"])
    print("T15_3B_STOP_REVIEW_UNATTEMPTED_IN_APPROVAL",review["unattempted_in_approval"])
    print("T15_3B_STOP_REVIEW_SUFFIX_SEEN_ELSEWHERE",review["suffix_already_seen_elsewhere"])
    print("T15_3B_STOP_REVIEW_SUFFIX_NO_HISTORY",review["suffix_no_history"])
    print("T15_3B_STOP_REVIEW_PROVIDER_REMAINING_CURRENT UNKNOWN_NO_FRESH_PROBE")
    print("T15_3B_STOP_REVIEW_NEW_AUTHORIZED_HTTP_ATTEMPTS 0")
    print("T15_3B_STOP_REVIEW_STATUS BLOCKED_REVIEW_REQUIRED")
    print("T15_3B_STOP_REVIEW_READ_ONLY_PASS NO_PROVIDER_CALLS NO_RETRY NO_GUARD_CHANGES NO_TRAINING")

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
            out,review=verify_stop(db,marker["plan"],store,datetime.now(timezone.utc))
        report(out,review)
    except (schema.Stop,e.pre.Stop,OSError,sqlite3.Error,ValueError,TypeError,KeyError) as exc:
        print("T15_3B_STOP_REVIEW_STOP",str(exc) if isinstance(exc,(schema.Stop,e.pre.Stop)) else type(exc).__name__)
        raise SystemExit(1) from None

if __name__=="__main__":
    main()
