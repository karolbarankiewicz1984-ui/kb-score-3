"""One-use approved native POL historical detail block. No model or PIT changes."""
import argparse
from collections import Counter
from contextlib import closing
from datetime import timedelta
from pathlib import Path
import sqlite3
import time

import kb3_t15_3a_pol_profile_plan as a
p,b,schema=a.p,a.b,a.schema
pilot,c,pre=b.pilot,b.c,b.pre
need=schema.require
sha=p.sha
PLAN_SHA="d92c7f7f2fc252df99deab3dcf240cf8f92ca197f87145371b21e015b0d28784"
PLAN_REF="83b780d13519857db9838ab51c8995100202614c"
CAP=28
DIRNAME="t15-3b-pol-profile-20261226"
APPROVAL={"owner_approval":"2026-12-26: Tak, zatwierdzam do 28 zapytań",
          "scope":"T15.3B POL 2025/2026 first 27 chronological detail GETs + 1 quota, no retry",
          "plan_ref":PLAN_REF,"plan_sha256":PLAN_SHA,"max_http_attempts":CAP}
APPROVAL_SHA=sha(APPROVAL)

def validate(plan):
    need(sha(plan)==PLAN_SHA and plan["schema"]=="kb3.t15.3a.pol.native-profile-block.v1"
         and plan["scope"]=="POL" and plan["competition_id"]==schema.COMPETITION
         and plan["block_season"]==a.BLOCK_SEASON and plan["block_size"]==27
         and plan["max_http_attempts"]==CAP and plan["probe"]==pilot.PROBE
         and plan["no_retry"] is True and plan["no_stats"] is True
         and plan["no_lineups"] is True and plan["pit_certified"] is False,
         "APPROVED_PLAN_CHANGED")
    ts=plan["targets"]
    ids=[t["fixture"]["id"] for t in ts]
    need(len(ts)==27 and len(set(ids))==27 and ids==plan["block_match_ids"],
         "APPROVED_TARGETS_CHANGED")
    need(ts==sorted(ts,key=lambda t:(schema.utc(t["fixture"]["kickoff_utc"]),t["fixture"]["id"])),
         "CHRONOLOGICAL_ORDER_CHANGED")
    for t in ts:
        f=t["fixture"]
        schema.native(f["id"],"match");schema.native(t["season_id"],"season")
        need(f["season"]==a.BLOCK_SEASON and t["endpoint"]=="/v1/matches/"+f["id"]
             and set(t["period_sum_available"])==set(a.FIELDS)
             and all(type(v) is bool for v in t["period_sum_available"].values())
             and any(t["period_sum_available"].values()),"APPROVED_ENDPOINT_CHANGED")
    need([sum(t["period_sum_available"][f] for t in ts) for f in a.FIELDS]==[3,26,27],
         "APPROVED_FIELD_COUNTS_CHANGED")
    return [pilot.PROBE]+[t["endpoint"] for t in ts]

def verified_history(db,store):
    a.verify_a_marker(db,store)
    _,bad,_=b.read_b3a(db,store)
    return bad

def check_pins(db,plan):
    ep="/v1/coverage/leagues/"+schema.COMPETITION
    saved=b.b0.receipt(db,ep)
    need(saved is not None and p.raw_sha(db,ep)==plan["coverage_sha256"]
         and schema.coverage(saved[0])==saved[1],"COVERAGE_PIN_DRIFT")
    for ep,digest in plan["list_pins"]:
        need(b.b0.receipt(db,ep) is not None and p.raw_sha(db,ep)==digest,"LIST_PIN_DRIFT")

def request(db,t,epoch,require_new):
    m=t["fixture"]
    r=c.Request("details",m["season"],t["season_id"],m["id"])
    need(r.endpoint==t["endpoint"] and c.known_fixture(db,m["id"])==m,"FIXTURE_DRIFT")
    observed=a.inspect_match(db,m,t["season_id"],set(),pilot.now_utc(epoch))
    need(observed["target"]==t and observed["stats_ok"],"TARGET_STATS_DRIFT")
    if require_new:
        need(observed["eligible"] and not p.was_seen(db,r.endpoint),"DETAIL_ALREADY_OBSERVED")
    return r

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
    need(len(rows)<=CAP and [r[1] for r in rows]==endpoints[:len(rows)],"AUDIT_ENDPOINT_DRIFT")
    accepted=[]
    q=None
    for i,r in enumerate(rows):
        if r[4:6]!=(200,"ACCEPTED"):
            need(i==len(rows)-1,"ATTEMPT_AFTER_UNACCEPTED")
            continue
        need(r[6] and r[8] and r[10:12]==("LIVE_GET",r[1]) and r[12],"RECEIPT_IDENTITY_REQUIRED")
        observed=schema.utc(r[8]).timestamp()
        newq=c.quota_snapshot(schema.decode(r[6]),observed)
        need(r[2]<=observed<=schema.utc(r[12]).timestamp()
             and newq["day"]["limit"]==1000 and newq["minute"]["limit"]==60,"QUOTA_OR_CLOCK_INVALID")
        if q:
            for w in ("day","minute"):
                if q[w]["reset"]==newq[w]["reset"]:
                    need(newq[w]["remaining"]<q[w]["remaining"],"QUOTA_SEQUENCE_INVALID")
        q=newq
        if not i:
            need(r[7] is None,"PROBE_BODY_RETAINED")
            continue
        t=plan["targets"][i-1]
        saved=b.b0.receipt(db,r[1])
        need(saved is not None and db.execute("SELECT receipt_id FROM checkpoints WHERE endpoint=?",
             (r[1],)).fetchone()==(r[3],) and p.raw_sha(db,r[1])==r[7]==r[9],"DETAIL_RECEIPT_DRIFT")
        req=request(db,t,observed,False)
        need(saved[1]=={"fixture":t["fixture"]} and schema.fixture(schema.obj(saved[0]["data"]),
             req.season,req.season_id,observed)==t["fixture"],"DETAIL_NORMALIZED_DRIFT")
        need(a.observation_ok(saved,t["fixture"],pilot.now_utc(observed)),"DETAIL_CLOCK_INVALID")
        shape,rid=a.referee_shape(schema.obj(saved[0]["data"]))
        need(shape in ("ID","MISSING","NAME_OR_TEXT_ONLY"),"UNRECOGNIZED_REFEREE_SHAPE")
        accepted.append({"shape":shape,"ref_id":rid,"fields":t["period_sum_available"]})
    complete=len(rows)==CAP and len(accepted)==27 and all(r[4:6]==(200,"ACCEPTED") for r in rows)
    return {"status":"COMPLETE" if complete else "INCOMPLETE_REVIEW_REQUIRED",
            "attempts":len(rows),"plan_sha256":sha(plan),"accepted":accepted,"quota":q}

def audit(db,plan,store):
    validate(plan)
    verified_history(db,store)
    check_pins(db,plan)
    return audit_receipts(db,plan)

def reserve(db,plan,store,i,epoch,prior,bad):
    endpoints=validate(plan)
    need(0<=i<CAP,"ATTEMPT_CAP")
    db.execute("BEGIN IMMEDIATE")
    try:
        # All collectors share the account lock; still recheck shared counters,
        # exact approval prefix and target evidence before each reservation.
        previous=arows(db)
        need(len(previous)==i and [r[1] for r in previous]==endpoints[:i],
             "APPROVAL_ALREADY_USED")
        a.check_local(db,pilot.now_utc(epoch),CAP-i,bad)
        check_pins(db,plan)
        if i:
            need(all(r[4:6]==(200,"ACCEPTED") and r[6] for r in previous)
                 and schema.decode(previous[-1][6])==prior,"PREVIOUS_RECEIPT_REQUIRED")
            pilot.quota_valid(prior,epoch,CAP-i)
            request(db,plan["targets"][i-1],epoch,True)
        else:
            need(all(not p.was_seen(db,ep) for ep in endpoints[1:]),"DETAIL_ALREADY_OBSERVED")
        aid=db.execute("INSERT INTO attempts(endpoint,started,approval_sha) VALUES(?,?,?)",
                       (endpoints[i],epoch,APPROVAL_SHA)).lastrowid
        db.commit()
        return aid
    except BaseException:
        db.rollback()
        raise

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
        bad=verified_history(db,directory.parent)
        _,_,plan,ok=a.make_plan(db,pilot.now_utc(clock()),bad)
        need(ok,"ORIGINAL_LOCAL_GUARDS_STOP")
        endpoints=validate(plan)
        db.commit()
    except BaseException:
        db.rollback()
        raise
    directory.mkdir(mode=0o700,exist_ok=False)
    pilot.write_once(directory/"approval.json",{"approval":APPROVAL,"approval_sha":APPROVAL_SHA,
               "plan":plan,"plan_sha256":sha(plan),"started_utc":schema.stamp(clock())})
    print("T15_3B_BOUND_PLAN_SHA256",sha(plan),flush=True)
    print("T15_3B_BOUND_HTTP_CAP",len(endpoints),flush=True)
    prior=None
    for i,ep in enumerate(endpoints):
        started=clock()
        req=request(db,plan["targets"][i-1],started,True) if i else None
        aid=reserve(db,plan,directory.parent,i,started,prior,bad)
        before=clock()
        need(before>=started and before-started<=5 and c.day_window(before)==c.day_window(started),
             "RESERVATION_EXPIRED_BEFORE_SEND")
        if i:
            pilot.quota_valid(prior,before,CAP-i)
        status,headers,raw=send(ep,key)
        observed=clock()
        q,decision,normalized,_=pilot.classify(db,ep,req,status,headers,raw,key,observed,prior,started)
        record(db,aid,ep,status,raw,observed,q,decision,normalized,c.retry_deadline(headers,observed))
        need(decision=="ACCEPTED",decision)
        prior=q
        if i+1<CAP:
            pilot.quota_valid(prior,clock(),CAP-i-1)
    return audit(db,plan,directory.parent)

def read_audit(store,directory):
    c.verify_private_dir(store);c.verify_private_dir(directory)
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
    rows=out["accepted"]
    refs=Counter(r["ref_id"] for r in rows if r["ref_id"] is not None)
    print("T15_3B_STATUS",out["status"])
    print("T15_3B_PLAN_SHA256",out["plan_sha256"])
    print("T15_3B_ATTEMPTS",out["attempts"])
    print("T15_3B_ACCEPTED_DETAILS",len(rows))
    for shape in ("ID","MISSING","NAME_OR_TEXT_ONLY"):
        print("T15_3B_REFEREE_"+shape,sum(r["shape"]==shape for r in rows))
    print("T15_3B_DISTINCT_NEW_BLOCK_REFEREES",len(refs))
    print("T15_3B_NEW_BLOCK_SUPPORT FIELD PAIRS DISTINCT_REFEREES AT_LEAST2 AT_LEAST5 AT_LEAST10")
    for f in a.FIELDS:
        per=Counter(r["ref_id"] for r in rows if r["ref_id"] is not None and r["fields"][f])
        print(f,sum(per.values()),len(per),*(sum(v>=k for v in per.values()) for k in (2,5,10)))
    for w in ("day","minute"):
        print("T15_3B_PROVIDER_"+w.upper()+"_REMAINING_LAST_RECEIPT",
              out["quota"][w]["remaining"] if out["quota"] else "UNKNOWN")
    print("T15_3B_PREMATCH_ASSIGNMENT_CERTIFIED 0")
    print("T15_3B_NO_STATS_NO_LINEUPS_NO_TRAINING_NO_PIT_CERTIFICATION True")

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
            print("T15_3B_READ_ONLY_NO_PROVIDER_CALLS")
        else:
            with pilot.account(store) as db:
                try:
                    out=run(db,directory,pilot.bound_key(db,store.parent/"soccer-data.key"),
                            send=c.transport,clock=time.time)
                except (schema.Stop,pre.Stop,OSError,sqlite3.Error,ValueError,TypeError,KeyError):
                    print("T15_3B_ATTEMPTS",used(db))
                    raise
        report(out)
        if out["status"]!="COMPLETE":
            raise SystemExit(1)
    except (schema.Stop,pre.Stop,OSError,sqlite3.Error,ValueError,TypeError,KeyError) as exc:
        code=str(exc) if isinstance(exc,(schema.Stop,pre.Stop)) else type(exc).__name__
        print("T15_3B_STOP",code)
        raise SystemExit(1) from None

if __name__=="__main__":
    main()
