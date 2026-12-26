"""One-use, exact B2 suffix. Never retry original lists or change legacy guards.
A verified domain exclusion is a stored negative receipt, not a qualifying sample.
All other HTTP/scope/schema/clock/quota errors stop; shared history stays intact.
"""
import argparse
from contextlib import closing
from pathlib import Path
import sqlite3
import time

import kb3_t15_2b2_stop_review as review
x,planner,b1,b0,pilot,c,pre,auto,schema=(review.x,review.planner,review.b1,review.b0,
    review.pilot,review.c,review.pre,review.auto,review.schema)
need=schema.require
PLAN_SHA="fb54251eea6546d7d04a097aacd57aadd53b310372b03df6cee947527017288f"
CAP=19
DIRNAME="t15-2b2-suffix-20261226"
EXCLUDED="EXCLUDED_NON_REGULATION_SCOPE"
APPROVAL={"owner_approval":"2026-12-26: explicit owner approval of 19 new attempts",
          "plan_sha256":PLAN_SHA,"max_http_attempts":CAP,
          "scope":"fresh quota plus 18 unattempted B2 lists only; original rejected list excluded; no retries"}
APPROVAL_SHA=pilot.plan.sha(APPROVAL)


def original_marker(store):
    directory=store/x.DIRNAME
    c.verify_private_dir(directory)
    raw,_=c.private_file(directory/"approval.json")
    marker=schema.obj(schema.decode(raw))
    need(marker["approval"]==x.APPROVAL and marker["approval_sha"]==x.APPROVAL_SHA,
         "ORIGINAL_APPROVAL_MARKER_MISMATCH")
    return marker["plan"]


def validate(p,original):
    targets=x.validate_plan(original)
    need(pilot.plan.sha(p)==PLAN_SHA and p["schema"]=="kb3.t15.2b2.suffix-proposal.v1"
         and p["original_plan_sha256"]==x.PLAN_SHA and p["original_approval_sha256"]==x.APPROVAL_SHA
         and p["original_attempts"]==4 and p["accepted_native_provisional"]==2
         and p["probe"]==b1.PROBE and p["targets"]==targets[3:] and len(p["targets"])==18
         and p["proposed_max_http_attempts"]==CAP and p["no_retry"] is True
         and p["legacy_guard_change"] is False,"APPROVED_SUFFIX_PLAN_CHANGED")
    return p["targets"]


def anchor(db,p,original):
    validate(p,original)
    result=x.audit(db,original)
    rows=x.arows(db)
    need(result["status"]=="INCOMPLETE_REVIEW_REQUIRED" and len(rows)==4
         and len(result["samples"])==2 and all(r[4:6]==(200,"ACCEPTED") for r in rows[:3]),
         "ORIGINAL_PREFIX_DRIFT")
    r=rows[3]
    exc=p["excluded"]
    need(r[1]==exc["endpoint"] and r[0]==exc["attempt_id"] and r[3]==exc["receipt_id"]
         and r[9]==exc["receipt_sha256"] and r[4:6]==(200,"NON_REGULATION_MATCH")
         and r[7] is None and r[6] and r[8] and exc["raw_retained"] is False,
         "ORIGINAL_REJECTION_DRIFT")
    need(db.execute("SELECT 1 FROM checkpoints WHERE endpoint=?",(r[1],)).fetchone() is None,
         "ORIGINAL_REJECTION_CHECKPOINT_CONFLICT")
    observed=schema.utc(r[8]).timestamp()
    need(observed>=r[2],"ORIGINAL_REJECTION_CLOCK")
    q=c.quota_snapshot(schema.decode(r[6]),observed)
    need(q["day"]["limit"]==1000 and q["minute"]["limit"]==60,"ORIGINAL_REJECTION_QUOTA")
    return result,(r[0],r[1],200,"NON_REGULATION_MATCH",r[6],r[3],r[8])


def arows(db):
    return db.execute("""
        SELECT a.id,a.endpoint,a.started,r.id,r.status,r.decision,r.quota,
               r.raw_sha,r.observed_utc,r.sha
        FROM attempts a LEFT JOIN receipts r ON r.request_id=a.id
        WHERE a.approval_sha=? ORDER BY a.id
    """,(APPROVAL_SHA,)).fetchall()


def used(db):
    return db.execute("SELECT COUNT(*) FROM attempts WHERE approval_sha=?",
                      (APPROVAL_SHA,)).fetchone()[0]


def negative(payload,t,now):
    # Positive parser checks scope, identity, kickoff, teams and page BEFORE regulation.
    try:
        x.normalize(payload,t,now)
    except schema.Stop as exc:
        need(str(exc)=="NON_REGULATION_MATCH","NOT_A_VERIFIED_REGULATION_EXCLUSION")
    else:
        raise schema.Stop("NOT_A_REGULATION_EXCLUSION")
    row=schema.obj(schema.rows(payload["data"])[0])
    score=schema.obj(row["score"])
    for k in ("went_to_extra_time","went_to_penalties"):
        need(type(score.get(k)) is bool,"REGULATION_SCOPE_UNVERIFIED")
    need(all(k in score for k in ("after_extra_time","penalty_shootout")),
         "REGULATION_SCOPE_UNVERIFIED")
    regulation=schema.obj(score.get("regulation"))
    for side in schema.SIDES:
        schema.integer(regulation.get(side),0,30)
    # True flags OR populated non-regulation segments justify conservative exclusion.
    # This records a provider scope rejection, not a claim that extra time really occurred.
    reasons=[k for k in ("went_to_extra_time","went_to_penalties") if score[k]]
    reasons += [k for k in ("after_extra_time","penalty_shootout","extra_time","penalties")
                if score.get(k) is not None]
    need(bool(reasons),"REGULATION_EXCLUSION_UNVERIFIED")
    return {"scope":t["scope"],"season":t["season"],"competition_id":t["competition_id"],
            "season_id":t["season_id"],"match_id":schema.native(row["id"],"match"),
            "kickoff_utc":schema.stamp(schema.utc(row["utc_date"]).timestamp()),
            "classification":EXCLUDED,"reasons":reasons,"regulation_verified":False}


def classify(db,ep,t,status,headers,raw,key,observed,prior,started,seen):
    q,decision,normalized=x.classify(db,ep,t,status,headers,raw,key,observed,prior,started,seen)
    if decision=="NON_REGULATION_MATCH" and t is not None and q is not None:
        try:
            normalized=negative(schema.obj(schema.decode(raw)),t,observed)
            x.no_overlap(db,normalized["match_id"],seen)
            decision=EXCLUDED
        except (schema.Stop,ValueError,TypeError,KeyError,RecursionError) as exc:
            decision=str(exc) if isinstance(exc,schema.Stop) else "INVALID_RESPONSE"
            normalized=None
    return q,decision,normalized


def record(db,aid,ep,status,raw,observed,q,decision,normalized,retry):
    retain=normalized is not None and decision in ("ACCEPTED",EXCLUDED)
    need(not retain or ep.startswith("/v1/matches?"),"PROBE_MUST_NOT_BE_RETAINED")
    digest=c.digest(raw)
    db.execute("BEGIN IMMEDIATE")
    try:
        need(db.execute("SELECT endpoint,approval_sha FROM attempts WHERE id=?",(aid,)).fetchone()
             ==(ep,APPROVAL_SHA),"ATTEMPT_IDENTITY_MISMATCH")
        if retain:
            db.execute("INSERT OR IGNORE INTO raw(sha,body) VALUES(?,?)",(digest,raw))
            need(db.execute("SELECT body FROM raw WHERE sha=?",(digest,)).fetchone()==(raw,),
                 "RAW_SHA_COLLISION")
            need(db.execute("SELECT 1 FROM checkpoints WHERE endpoint=?",(ep,)).fetchone() is None,
                 "CHECKPOINT_ALREADY_PRESENT")
        stamp=schema.stamp(observed)
        rid=db.execute("""
            INSERT INTO receipts(endpoint,sha,raw_sha,recorded_utc,observed_utc,
            file_mtime_utc,origin,status,decision,request_id,quota,source_file,retry_not_before)
            VALUES(?,?,?,?,?,NULL,?,?,?,?,?,NULL,?)
        """,(ep,digest,digest if retain else None,stamp,stamp if status else None,
             "LIVE_GET",status,decision,aid,c.json_text(q) if q is not None else None,retry)).lastrowid
        if retain and decision=="ACCEPTED":
            db.execute("INSERT INTO checkpoints VALUES(?,?,?)",(ep,rid,c.json_text(normalized)))
        # Negative receipts retain raw only; never masquerade as an accepted checkpoint.
        db.commit()
    except BaseException:
        db.rollback()
        raise


def verify_saved(db,r,t):
    row=db.execute("""SELECT r.endpoint,r.origin,r.status,r.decision,r.recorded_utc,r.observed_utc,
                             r.sha,r.raw_sha,b.body
                      FROM receipts r JOIN raw b ON b.sha=r.raw_sha
                      WHERE r.id=? AND r.request_id=?""",(r[3],r[0])).fetchone()
    need(row is not None and row[:4]==(r[1],"LIVE_GET",200,r[5]) and row[5]==r[8]
         and isinstance(row[8],bytes) and c.digest(row[8])==row[6]==row[7]==r[7]==r[9],
         "SUFFIX_RECEIPT_SHA_MISMATCH")
    observed=schema.utc(r[8]).timestamp()
    need(r[2]<=observed<=schema.utc(row[4]).timestamp(),"SUFFIX_RECEIPT_CLOCK")
    payload=schema.obj(schema.decode(row[8]))
    if r[5]==EXCLUDED:
        normalized=negative(payload,t,observed)
        need(db.execute("SELECT 1 FROM checkpoints WHERE endpoint=?",(r[1],)).fetchone() is None,
             "EXCLUDED_MUST_NOT_HAVE_CHECKPOINT")
    else:
        normalized=x.normalize(payload,t,observed)
        saved=b0.receipt(db,r[1])
        need(saved is not None and saved[1]==normalized and
             db.execute("SELECT receipt_id FROM checkpoints WHERE endpoint=?",(r[1],)).fetchone()==(r[3],),
             "ACCEPTED_CHECKPOINT_DRIFT")
    return normalized


def audit(db,p,original):
    targets=validate(p,original)
    original_result,original_bad=anchor(db,p,original)
    seen={v["match_id"] for v in original_result["samples"]}
    endpoints=[b1.PROBE]+[t["endpoint"] for t in targets]
    rows=arows(db)
    need(len(rows)<=CAP and [r[1] for r in rows]==endpoints[:len(rows)],"SUFFIX_ENDPOINT_DRIFT")
    accepted,negatives,bad=[],[],[original_bad]
    quota=None
    for i,r in enumerate(rows):
        if r[4]!=200 or r[5] not in ("ACCEPTED",EXCLUDED):
            continue
        need(r[6] and r[8],"SUFFIX_QUOTA_RECEIPT_MISSING")
        observed=schema.utc(r[8]).timestamp()
        newq=c.quota_snapshot(schema.decode(r[6]),observed)
        need(observed>=r[2] and newq["day"]["limit"]==1000 and newq["minute"]["limit"]==60,
             "SUFFIX_QUOTA_INVALID")
        if quota:
            for w in ("day","minute"):
                if quota[w]["reset"]==newq[w]["reset"]:
                    need(newq[w]["remaining"]<quota[w]["remaining"],"SUFFIX_QUOTA_SEQUENCE_INVALID")
        quota=newq
        if i==0:
            need(r[5]=="ACCEPTED" and r[7] is None,"SUFFIX_PROBE_INVALID")
            continue
        t=targets[i-1]
        x.verify_catalog(db,t)
        value=verify_saved(db,r,t)
        need(value["match_id"] not in seen,"SUFFIX_DUPLICATE_MATCH")
        seen.add(value["match_id"])
        if r[5]==EXCLUDED:
            negatives.append(value)
            bad.append((r[0],r[1],r[4],r[5],r[6],r[3],r[8]))
        else:
            accepted.append(value)
    complete=(len(rows)==CAP and len(accepted)+len(negatives)==18
              and all(r[4]==200 and r[5] in ("ACCEPTED",EXCLUDED) for r in rows))
    return {"status":"COMPLETE_WITH_EXCLUSIONS" if complete else "INCOMPLETE_REVIEW_REQUIRED",
            "attempts":len(rows),"accepted":accepted,"negatives":negatives,
            "original_accepted":original_result["samples"],"quota":quota,"reviewed_bad":bad,
            "seen":seen}


def check_local(db,epoch,required,allowed_bad):
    s=pre.preflight(db,pilot.now_utc(epoch))
    need(1<=required<=CAP and s["POL_LOCAL_ACCOUNT_BINDING_PRESENT"]
         and s["POL_LOCAL_PENDING_ATTEMPTS"]==s["POL_LOCAL_PENDING_PROBES"]==0
         and s["POL_LOCAL_LATEST_ATTEMPT_HTTP"]==s["POL_LOCAL_LATEST_PROBE_HTTP"]==200,
         "LOCAL_ACCOUNT_REVIEW_REQUIRED")
    need(s["POL_LOCAL_UTC_DAY_CAP"]==800 and s["POL_LOCAL_ROLLING_MINUTE_CAP"]==30
         and s["POL_LOCAL_UTC_DAY_RESERVATIONS"]+required<=800
         and s["POL_LOCAL_ROLLING_MINUTE_RESERVATIONS"]+required<=30,"LOCAL_QUOTA_STOP")
    # Scoped review only: no modifications to auto.check_history or the legacy ledger.
    # Every explicitly allowed unresolved row is verified by audit() on this transaction.
    need(auto.unresolved_attempts(db)==allowed_bad and not auto.unresolved_probes(db),
         "OTHER_UNRESOLVED_HISTORY_REVIEW_REQUIRED")


def reserve(db,p,original,i,epoch,prior):
    targets=validate(p,original)
    endpoints=[b1.PROBE]+[t["endpoint"] for t in targets]
    need(0<=i<CAP,"ATTEMPT_CAP")
    db.execute("BEGIN IMMEDIATE")
    try:
        out=audit(db,p,original)
        previous=arows(db)
        need(len(previous)==i and [r[1] for r in previous]==endpoints[:i],
             "APPROVAL_ALREADY_USED")
        check_local(db,epoch,CAP-i,out["reviewed_bad"])
        if i:
            need(all(r[4]==200 and r[5] in ("ACCEPTED",EXCLUDED) and r[6] for r in previous)
                 and out["quota"]==prior,"PREVIOUS_RECEIPT_REQUIRED")
            pilot.quota_valid(prior,epoch,CAP-i)
            t=targets[i-1]
            ids=x.verify_catalog(db,t)
            need(not any(planner.known_lists(db,t["competition_id"],t["season_id"],ids)),
                 "LIST_ALREADY_OBSERVED_REUSE_REQUIRED")
        else:
            for t in targets:
                ids=x.verify_catalog(db,t)
                need(not any(planner.known_lists(db,t["competition_id"],t["season_id"],ids)),
                     "LIST_ALREADY_OBSERVED_REUSE_REQUIRED")
        aid=db.execute("INSERT INTO attempts(endpoint,started,approval_sha) VALUES(?,?,?)",
                       (endpoints[i],epoch,APPROVAL_SHA)).lastrowid
        db.commit()
        return aid,out["seen"]
    except BaseException:
        db.rollback()
        raise


def run(db,directory,key,*,send,clock):
    need(not directory.exists() and used(db)==0,"APPROVAL_ALREADY_USED")
    original=original_marker(directory.parent)
    planner.verify_b1_marker(db,directory.parent)
    p,_,_,ok,_=review.verify_stop(db,original,pilot.now_utc(clock()))
    need(ok,"ORIGINAL_LOCAL_GUARDS_STOP")
    targets=validate(p,original)
    endpoints=[b1.PROBE]+[t["endpoint"] for t in targets]
    directory.mkdir(mode=0o700,exist_ok=False)
    pilot.write_once(directory/"approval.json",{"approval":APPROVAL,"approval_sha":APPROVAL_SHA,
                    "plan":p,"started_utc":schema.stamp(clock())})
    prior=None
    for i,ep in enumerate(endpoints):
        t=targets[i-1] if i else None
        started=clock()
        aid,seen=reserve(db,p,original,i,started,prior)
        before=clock()
        need(before>=started and before-started<=5 and c.day_window(before)==c.day_window(started),
             "RESERVATION_EXPIRED_BEFORE_SEND")
        if i:
            pilot.quota_valid(prior,before,CAP-i)
        status,headers,raw=send(ep,key)
        observed=clock()
        q,decision,normalized=classify(db,ep,t,status,headers,raw,key,observed,prior,started,seen)
        record(db,aid,ep,status,raw,observed,q,decision,normalized,c.retry_deadline(headers,observed))
        need(decision in ("ACCEPTED",EXCLUDED),decision)
        prior=q
        if i+1<CAP:
            pilot.quota_valid(prior,clock(),CAP-i-1)
    return audit(db,p,original)


def read_audit(store,directory):
    c.verify_private_dir(store)
    c.verify_private_dir(directory)
    pilot.secure_db_file(store/"history.sqlite")
    raw,_=c.private_file(directory/"approval.json")
    marker=schema.obj(schema.decode(raw))
    need(marker["approval"]==APPROVAL and marker["approval_sha"]==APPROVAL_SHA,
         "SUFFIX_APPROVAL_MARKER_MISMATCH")
    original=original_marker(store)
    with closing(sqlite3.connect((store/"history.sqlite").resolve().as_uri()+"?mode=ro",uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        planner.verify_b1_marker(db,store)
        return audit(db,marker["plan"],original)


def report(out):
    print("T15_2B2_SUFFIX_STATUS",out["status"])
    print("T15_2B2_SUFFIX_PLAN_SHA256",PLAN_SHA)
    print("T15_2B2_SUFFIX_ATTEMPTS",out["attempts"])
    print("T15_2B2_SUFFIX_ACCEPTED_LISTS",len(out["accepted"]))
    print("T15_2B2_SUFFIX_EXCLUDED_LISTS",len(out["negatives"]))
    print("T15_2B2_TOTAL_NATIVE_PROVISIONAL",len(out["original_accepted"])+len(out["accepted"]))
    print("T15_2B2_TOTAL_EXCLUDED",1+len(out["negatives"]))
    print("T15_2B2_SCOPE SEASON STATUS")
    for scope in b1.COMPETITIONS:
        for season in planner.SEASONS:
            if (scope,season)==("BEL","2025/2026"):
                status="ORIGINAL_EXCLUDED_NO_RAW"
            elif any(s["scope"]==scope and s["season"]==season for s in out["original_accepted"]+out["accepted"]):
                status="SOURCE_NATIVE_PROVISIONAL"
            elif any(s["scope"]==scope and s["season"]==season for s in out["negatives"]):
                status=EXCLUDED
            else:
                status="NOT_VERIFIED"
            print(scope,season,status)
    for w in ("day","minute"):
        print("T15_2B2_PROVIDER_"+w.upper()+"_REMAINING_LAST_RECEIPT",
              out["quota"][w]["remaining"] if out["quota"] else "UNKNOWN")
    print("T15_2B2_NO_STATS_NO_DETAILS_NO_TRAINING_NO_PIT_CERTIFICATION True")
    print("T15_2B2_LEGACY_HISTORY_GUARD_UNCHANGED True")
    print("T15_2B2_PHASE_CROSS_PROVIDER_QUALIFICATION_PENDING True")


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--approved-plan",required=True,choices=[PLAN_SHA])
    parser.add_argument("--audit",action="store_true")
    args=parser.parse_args()
    store=Path.home()/"KB3/private/soccer-data"
    directory=store/DIRNAME
    try:
        if args.audit:
            out=read_audit(store,directory)
            print("T15_2B2_SUFFIX_READ_ONLY_NO_PROVIDER_CALLS")
        else:
            with pilot.account(store) as db:
                try:
                    out=run(db,directory,pilot.bound_key(db,store.parent/"soccer-data.key"),
                            send=c.transport,clock=time.time)
                except (schema.Stop,pre.Stop,OSError,sqlite3.Error,ValueError,KeyError,TypeError):
                    print("T15_2B2_SUFFIX_ATTEMPTS",used(db))
                    raise
        report(out)
        if out["status"]!="COMPLETE_WITH_EXCLUSIONS":
            raise SystemExit(1)
    except (schema.Stop,pre.Stop,OSError,sqlite3.Error,ValueError,KeyError,TypeError) as exc:
        code=str(exc) if isinstance(exc,(schema.Stop,pre.Stop)) else type(exc).__name__
        print("T15_2B2_SUFFIX_STOP",code)
        raise SystemExit(1) from None

if __name__=="__main__":
    main()
