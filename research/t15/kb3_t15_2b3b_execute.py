"""One-use T15.2B3b: one fresh quota + 16 pinned fixture detail GETs.
No retry, stats, lineup, odds, training, phase/cross-provider/PIT certification.
Only local research receipts and checkpoints; no fixture or model writes.
"""
import argparse
from contextlib import closing
from pathlib import Path
import sqlite3
import time

import kb3_t15_2b3b_plan as p
a,s,b0,b1,pilot,c,pre,auto,schema=p.a,p.s,p.b0,p.b1,p.pilot,p.c,p.pre,p.auto,p.schema
need=schema.require
sha=p.sha
PLAN_SHA="1238b06e3a77508ffd9cbdbbfec42a1758ba4720fe28801ada04de0d9c26b298"
PLAN_REF="d74dc45a28204ad0bff21d17272484a78673503d"
CAP=17
DIRNAME="t15-2b3b-details-20261226"
APPROVAL={"owner_approval":"2026-12-26: Zatwierdzam",
          "scope":"T15.2B3b one fresh quota plus 16 exact approved fixture details; no retry or stats",
          "plan_ref":PLAN_REF,"plan_sha256":PLAN_SHA,"max_http_attempts":CAP}
APPROVAL_SHA=sha(APPROVAL)

def validate(plan):
    need(sha(plan)==PLAN_SHA and plan["schema"]=="kb3.t15.2b3b.details-plan.v1"
         and plan["source_b3a_plan_sha256"]==p.BOUND_PLAN
         and plan["max_http_attempts"]==CAP and plan["probe"]==b1.PROBE
         and plan["no_retry"] is True and plan["no_stats"] is True
         and plan["no_lineups"] is True and plan["independent_pit_certification"] is False
         and not plan["reused"] and not plan["prior_history_blocked"],
         "APPROVED_PLAN_CHANGED")
    targets=plan["targets"]
    need(targets==plan["source_targets"] and len(targets)==16
         and [(v["sample"]["scope"],v["sample"]["season"]) for v in targets]==
         [(scope,year) for scope,years in sorted(a.EXPECTED.items()) for year in years],
         "APPROVED_TARGETS_CHANGED")
    for t in targets:
        m=t["sample"]
        mid=schema.native(m["match_id"],"match")
        schema.native(t["list_referee_id"],"referee")
        need(m["competition_id"]==b1.COMPETITIONS[m["scope"]]
             and t["detail_endpoint"]=="/v1/matches/"+mid
             and t["stats_endpoint"]==t["detail_endpoint"]+"/stats"
             and m["regulation_verified"] is True,"APPROVED_ENDPOINT_CHANGED")
    need(len({t["detail_endpoint"] for t in targets})==16,
         "APPROVED_TARGET_DUPLICATE")
    return [b1.PROBE]+[t["detail_endpoint"] for t in targets]

def check_source(db,plan,store):
    source,bad,result=p.read_b3a(db,store)
    rows=p.verify_result(result)
    current=[p.target_for(db,t,rows[t["sample"]["match_id"]])
             for t in sorted(source,key=lambda x:(x["sample"]["scope"],x["sample"]["season"]))]
    need(current==plan["source_targets"],"APPROVED_SOURCE_DRIFT")
    return bad

def normalize(db,payload,t,observed):
    summary=p.detail_summary(payload,t,pilot.now_utc(observed))
    saved=b0.receipt(db,t["list_endpoint"])
    need(saved is not None and saved[1]==t["sample"] and
         pilot.plan.raw_sha(db,t["list_endpoint"])==t["list_sha256"],
         "LIST_RECEIPT_DRIFT")
    listed=schema.obj(schema.rows(saved[0]["data"])[0])
    item=schema.obj(payload["data"])
    common=sorted(set(p.phase_fields(listed)) & set(summary["phase_fields_present"]))
    equal=[k for k in common if pilot.plan.canonical(listed[k])==pilot.plan.canonical(item[k])]
    ref=item.get("referee")
    has_name=isinstance(ref,dict) and isinstance(ref.get("name"),str) and bool(ref["name"].strip())
    # Canonical field equality is only a comparison of native metadata, not
    # a semantic phase mapping or proof of pre-match assignment.
    return dict(summary,scope=t["sample"]["scope"],season=t["sample"]["season"],
                match_id=t["sample"]["match_id"],list_sha256=t["list_sha256"],
                stats_sha256=t["stats_sha256"],referee_name_present=has_name,
                phase_shared_equal_fields=equal,
                phase_shared_conflict_fields=[k for k in common if k not in equal])

def arows(db):
    return db.execute("""
        SELECT a.id,a.endpoint,a.started,r.id,r.status,r.decision,r.quota,
               r.raw_sha,r.observed_utc,r.sha,r.origin,r.endpoint,r.recorded_utc
        FROM attempts a LEFT JOIN receipts r ON r.request_id=a.id
        WHERE a.approval_sha=? ORDER BY a.id
    """,(APPROVAL_SHA,)).fetchall()

def used(db):
    return db.execute("SELECT COUNT(*) FROM attempts WHERE approval_sha=?",
                      (APPROVAL_SHA,)).fetchone()[0]

def audit_receipts(db,plan):
    endpoints=validate(plan)
    rows=arows(db)
    need(len(rows)<=CAP and [r[1] for r in rows]==endpoints[:len(rows)],
         "B3B_ENDPOINT_DRIFT")
    accepted=[]
    q=None
    for i,r in enumerate(rows):
        if r[4:6]!=(200,"ACCEPTED"):
            # Never mistake an interrupted/rejected request for a success.
            need(i==len(rows)-1,"ATTEMPT_AFTER_UNACCEPTED")
            continue
        need(r[6] and r[8] and r[10:12]==("LIVE_GET",r[1]) and r[12],
             "B3B_RECEIPT_IDENTITY_REQUIRED")
        observed=schema.utc(r[8]).timestamp()
        newq=c.quota_snapshot(schema.decode(r[6]),observed)
        need(r[2]<=observed<=schema.utc(r[12]).timestamp() and
             newq["day"]["limit"]==1000 and newq["minute"]["limit"]==60,
             "B3B_QUOTA_OR_RECEIPT_CLOCK_INVALID")
        if q:
            for w in ("day","minute"):
                if q[w]["reset"]==newq[w]["reset"]:
                    need(newq[w]["remaining"]<q[w]["remaining"],"B3B_QUOTA_SEQUENCE_INVALID")
        q=newq
        if i==0:
            need(r[7] is None,"PROBE_BODY_RETAINED")
            continue
        t=plan["targets"][i-1]
        saved=b0.receipt(db,r[1])
        need(saved is not None and
             db.execute("SELECT receipt_id FROM checkpoints WHERE endpoint=?",(r[1],)).fetchone()==(r[3],)
             and pilot.plan.raw_sha(db,r[1])==r[7]==r[9],
             "B3B_DETAIL_RECEIPT_DRIFT")
        summary=normalize(db,saved[0],t,observed)
        need(saved[1]==summary,"B3B_DETAIL_NORMALIZED_DRIFT")
        accepted.append(summary)
    complete=len(rows)==CAP and len(accepted)==16 and all(r[4:6]==(200,"ACCEPTED") for r in rows)
    return {"status":"COMPLETE" if complete else "INCOMPLETE_REVIEW_REQUIRED",
            "plan_sha256":sha(plan),"attempts":len(rows),"accepted":accepted,
            "distinct_corrob_referees":len({t["list_referee_id"] for t in plan["targets"]
                  if t["sample"]["match_id"] in {v["match_id"] for v in accepted}}),
            "quota":q}

def audit(db,plan,store):
    validate(plan)
    check_source(db,plan,store)
    return audit_receipts(db,plan)

def reserve(db,plan,store,i,epoch,prior):
    endpoints=validate(plan)
    need(0<=i<CAP,"ATTEMPT_CAP")
    db.execute("BEGIN IMMEDIATE")
    try:
        # Re-read source pins for every reservation, not the now-changing
        # detail inventory. Approval cannot be resumed by calling run again.
        bad=check_source(db,plan,store)
        previous=arows(db)
        need(len(previous)==i and [r[1] for r in previous]==endpoints[:i],
             "APPROVAL_ALREADY_USED")
        s.check_local(db,epoch,CAP-i,bad)
        if i:
            out=audit_receipts(db,plan)
            need(all(r[4:6]==(200,"ACCEPTED") and r[6] for r in previous)
                 and out["quota"]==prior,"PREVIOUS_RECEIPT_REQUIRED")
            pilot.quota_valid(prior,epoch,CAP-i)
            need(not pilot.plan.was_seen(db,endpoints[i]),"DETAIL_ALREADY_OBSERVED_REUSE_REQUIRED")
        else:
            need(all(not pilot.plan.was_seen(db,ep) for ep in endpoints[1:]),
                 "DETAIL_ALREADY_OBSERVED_REUSE_REQUIRED")
        aid=db.execute("INSERT INTO attempts(endpoint,started,approval_sha) VALUES(?,?,?)",
                       (endpoints[i],epoch,APPROVAL_SHA)).lastrowid
        db.commit()
        return aid
    except BaseException:
        db.rollback()
        raise

def classify(db,ep,t,status,headers,raw,key,observed,prior,started):
    q=normalized=None
    decision="ACCEPTED"
    try:
        need(type(status) is int and status==200,"HTTP_STOP")
        need(isinstance(raw,bytes) and 0<len(raw)<=c.MAX_BODY and key.encode() not in raw,
             "RESPONSE_BODY_WITHHELD")
        need(observed>=started,"CLOCK_MOVED_BACKWARDS")
        q=c.response_quota(headers,observed)
        need(q["day"]["limit"]==1000 and q["minute"]["limit"]==60,"PROVIDER_PLAN_CHANGED")
        if prior:
            for w in ("day","minute"):
                if q[w]["reset"]==prior[w]["reset"]:
                    need(q[w]["remaining"]<prior[w]["remaining"],"QUOTA_DID_NOT_DECREASE")
        payload=schema.obj(schema.decode(raw))
        need(key.encode() not in pilot.plan.canonical(payload),"RESPONSE_BODY_WITHHELD")
        if t is None:
            need(ep==b1.PROBE,"PROBE_SCOPE_MISMATCH")
            schema.check_private_payload(payload)
            need(schema.obj(payload.get("data")).get("id")==schema.COMPETITION,"PROBE_SCOPE_MISMATCH")
        else:
            need(ep==t["detail_endpoint"],"ENDPOINT_OUTSIDE_PLAN")
            normalized=normalize(db,payload,t,observed)
    except (schema.Stop,ValueError,TypeError,KeyError,RecursionError) as exc:
        decision=str(exc) if isinstance(exc,schema.Stop) else "INVALID_RESPONSE"
        normalized=None
    return q,decision,normalized

def record(db,aid,ep,status,raw,observed,q,decision,normalized,retry):
    retain=normalized is not None and decision=="ACCEPTED"
    need(not retain or ep.startswith("/v1/matches/match_") and
         "/" not in ep[len("/v1/matches/"):],"NON_DETAIL_BODY_MUST_NOT_BE_RETAINED")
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
        if retain:
            db.execute("INSERT INTO checkpoints VALUES(?,?,?)",(ep,rid,c.json_text(normalized)))
        db.commit()
    except BaseException:
        db.rollback()
        raise

def run(db,directory,key,*,send,clock):
    need(not directory.exists() and used(db)==0,"APPROVAL_ALREADY_USED")
    db.execute("BEGIN")
    try:
        source,bad,result=p.read_b3a(db,directory.parent)
        plan,ok=p.make_plan(db,source,bad,result,clock())
        need(ok,"ORIGINAL_LOCAL_GUARDS_STOP")
        endpoints=validate(plan)
        db.commit()
    except BaseException:
        db.rollback()
        raise
    directory.mkdir(mode=0o700,exist_ok=False)
    pilot.write_once(directory/"approval.json",{"approval":APPROVAL,"approval_sha":APPROVAL_SHA,
               "plan":plan,"plan_sha256":sha(plan),"started_utc":schema.stamp(clock())})
    print("T15_2B3B_BOUND_PLAN_SHA256",sha(plan),flush=True)
    print("T15_2B3B_BOUND_HTTP_CAP",len(endpoints),flush=True)
    prior=None
    for i,ep in enumerate(endpoints):
        t=plan["targets"][i-1] if i else None
        started=clock()
        aid=reserve(db,plan,directory.parent,i,started,prior)
        before=clock()
        need(before>=started and before-started<=5 and c.day_window(before)==c.day_window(started),
             "RESERVATION_EXPIRED_BEFORE_SEND")
        if i:
            pilot.quota_valid(prior,before,CAP-i)
        status,headers,raw=send(ep,key)
        observed=clock()
        q,decision,normalized=classify(db,ep,t,status,headers,raw,key,observed,prior,started)
        record(db,aid,ep,status,raw,observed,q,decision,normalized,c.retry_deadline(headers,observed))
        need(decision=="ACCEPTED",decision)
        prior=q
        if i+1<CAP:
            pilot.quota_valid(prior,clock(),CAP-i-1)
    return audit(db,plan,directory.parent)

def read_audit(store,directory):
    c.verify_private_dir(store)
    c.verify_private_dir(directory)
    pilot.secure_db_file(store/"history.sqlite")
    raw,_=c.private_file(directory/"approval.json")
    marker=schema.obj(schema.decode(raw))
    need(marker["approval"]==APPROVAL and marker["approval_sha"]==APPROVAL_SHA
         and marker["plan_sha256"]==sha(marker["plan"])==PLAN_SHA,"APPROVAL_MARKER_MISMATCH")
    with closing(sqlite3.connect((store/"history.sqlite").resolve().as_uri()+"?mode=ro",uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        return audit(db,marker["plan"],store)

def report(out):
    print("T15_2B3B_STATUS",out["status"])
    print("T15_2B3B_PLAN_SHA256",out["plan_sha256"])
    print("T15_2B3B_ATTEMPTS",out["attempts"])
    print("T15_2B3B_ACCEPTED_DETAILS",len(out["accepted"]))
    print("T15_2B3B_DISTINCT_CORROBORATED_REFEREES",out["distinct_corrob_referees"])
    print("T15_2B3B_SCOPE DETAILS REFEREE_ID_AGREES REFEREE_NAME_PRESENT DETAIL_PHASE_FIELD_PRESENT SHARED_PHASE_EQUAL_PRESENT SHARED_PHASE_CONFLICT_PRESENT")
    for scope in p.EXPECTED:
        rows=[v for v in out["accepted"] if v["scope"]==scope]
        print(scope,len(rows),sum(v["referee_agrees"] for v in rows),
              sum(v["referee_name_present"] for v in rows),
              sum(bool(v["phase_fields_present"]) for v in rows),
              sum(bool(v["phase_shared_equal_fields"]) for v in rows),
              sum(bool(v["phase_shared_conflict_fields"]) for v in rows))
    for w in ("day","minute"):
        print("T15_2B3B_PROVIDER_"+w.upper()+"_REMAINING_LAST_RECEIPT",
              out["quota"][w]["remaining"] if out["quota"] else "UNKNOWN")
    print("T15_2B3B_NO_STATS_NO_LINEUPS_NO_TRAINING_NO_PIT_CERTIFICATION True")
    print("T15_2B3B_PHASE_CROSS_PROVIDER_QUALIFICATION_PENDING True")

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
            print("T15_2B3B_READ_ONLY_NO_PROVIDER_CALLS")
        else:
            with pilot.account(store) as db:
                try:
                    out=run(db,directory,pilot.bound_key(db,store.parent/"soccer-data.key"),
                            send=c.transport,clock=time.time)
                except (schema.Stop,pre.Stop,OSError,sqlite3.Error,ValueError,KeyError,TypeError):
                    print("T15_2B3B_ATTEMPTS",used(db))
                    raise
        report(out)
        if out["status"]!="COMPLETE":
            raise SystemExit(1)
    except (schema.Stop,pre.Stop,OSError,sqlite3.Error,ValueError,TypeError,KeyError) as exc:
        code=str(exc) if isinstance(exc,(schema.Stop,pre.Stop)) else type(exc).__name__
        print("T15_2B3B_STOP",code)
        raise SystemExit(1) from None

if __name__=="__main__":
    main()
