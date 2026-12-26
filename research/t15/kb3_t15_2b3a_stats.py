"""One-use B3a: max 16 source-native stats + one fresh quota.
Exact targets are derived from independently verified B2 immutable receipts.
No details, lineups, odds, training, phase/cross-provider or PIT certification.
"""
import argparse
from contextlib import closing
from pathlib import Path
import sqlite3
import time

import kb3_t15_2b2_suffix_execute as s
x,planner,b1,b0,pilot,c,pre,auto,schema=(s.x,s.planner,s.b1,s.b0,s.pilot,s.c,s.pre,s.auto,s.schema)
from kb3_t15_pol_context_audit import referee_shape
need=schema.require
CAP=17
DIRNAME="t15-2b3a-stats-20261226"
FIELDS=("fouls","yellow_cards","red_cards")
EXPECTED={
    "BEL":("2023/2024","2024/2025"),
    "ESP":("2023/2024","2024/2025","2025/2026"),
    "FRA":("2023/2024","2025/2026"),
    "GER":("2024/2025",),
    "ITA":("2023/2024","2024/2025","2025/2026"),
    "NED":("2023/2024","2024/2025"),
    "TUR":("2023/2024","2024/2025","2025/2026"),
}
APPROVAL={"owner_approval":"2026-12-26: Tak, zatwierdzam do 17 zapytań",
          "suffix_plan_sha256":s.PLAN_SHA,"max_http_attempts":CAP,
          "scope":"fresh quota plus at most one stats GET per 16 exact verified source-native B2 matches; reuse/no retry"}
APPROVAL_SHA=pilot.plan.sha(APPROVAL)


def source_state(db,store):
    original=s.original_marker(store)
    directory=store/s.DIRNAME
    c.verify_private_dir(directory)
    raw,_=c.private_file(directory/"approval.json")
    marker=schema.obj(schema.decode(raw))
    need(marker["approval"]==s.APPROVAL and marker["approval_sha"]==s.APPROVAL_SHA,
         "SUFFIX_APPROVAL_MARKER_MISMATCH")
    planner.verify_b1_marker(db,store)
    result=s.audit(db,marker["plan"],original)
    all_samples=result["original_accepted"]+result["accepted"]
    need(result["status"]=="COMPLETE_WITH_EXCLUSIONS" and result["attempts"]==19
         and len(result["original_accepted"])==2 and len(result["accepted"])==14
         and len(result["negatives"])==4 and len(all_samples)==16
         and len({v["match_id"] for v in all_samples})==16,
         "B2_OWNER_COMPLETION_MISMATCH")
    need({(v["scope"],v["season"]) for v in all_samples}==
         {(scope,year) for scope,years in EXPECTED.items() for year in years},
         "B2_OWNER_SAMPLE_SCOPE_MISMATCH")
    need(result["quota"]["day"]["remaining"]==969 and result["quota"]["minute"]["remaining"]==41,
         "B2_OWNER_QUOTA_RECEIPT_MISMATCH")
    source=[]
    by_key={(t["scope"],t["season"]):t for t in original["targets"]}
    for m in all_samples:
        t=by_key[m["scope"],m["season"]]
        ep=t["endpoint"]
        saved=b0.receipt(db,ep)
        need(saved is not None and saved[1]==m,"B2_POSITIVE_LIST_DRIFT")
        row=schema.obj(schema.rows(saved[0]["data"])[0])
        shape,_=referee_shape(row)
        need(shape in ("ID","MISSING","NAME_OR_TEXT_ONLY","OTHER_ID_SHAPE","OTHER_SHAPE"),
             "REFEREE_SHAPE_UNKNOWN")
        source.append({"sample":m,"list_endpoint":ep,"list_sha256":pilot.plan.raw_sha(db,ep),
                       "stats_endpoint":"/v1/matches/"+m["match_id"]+"/stats",
                       "list_referee_shape":shape})
    return source,result["reviewed_bad"]


def stats_summary(payload,target,require_echo=False):
    m=target["sample"]
    x.secure_scope(payload,m["competition_id"])
    item=schema.obj(payload.get("data"))
    parents=[payload,item]
    for v in (payload,item):
        if "event" in v:
            e=schema.obj(v["event"])
            if "id" in e:
                need(e["id"]==m["match_id"],"STATS_MATCH_ID_CONFLICT")
            parents.append(e)
    echoed=False
    for v in parents:
        for k,expected in (("match_id",m["match_id"]),("competition_id",m["competition_id"]),
                           ("season_id",m["season_id"]),("home_team_id",m["home"]),
                           ("away_team_id",m["away"])):
            if k in v:
                need(v[k]==expected,"STATS_SUBRESOURCE_IDENTITY_CONFLICT")
                echoed |= k=="match_id"
        if isinstance(v.get("id"),str) and v["id"].startswith("match_"):
            need(v["id"]==m["match_id"],"STATS_MATCH_ID_CONFLICT")
            echoed=True
        for side in schema.SIDES:
            if side+"_team" in v:
                team=schema.obj(v[side+"_team"])
                need(team.get("id")==m[side],"STATS_TEAM_ID_CONFLICT")
    need(echoed or not require_echo,"LEGACY_STATS_MATCH_ECHO_REQUIRED")
    overview=schema.obj(item.get("overview"))
    need(any(f in overview for f in schema.FIELDS),"STATS_OVERVIEW_EMPTY")
    return {"scope":m["scope"],"season":m["season"],"match_id":m["match_id"],
            "list_sha256":target["list_sha256"],"list_referee_shape":target["list_referee_shape"],
            "identity":"MATCH_ID_ECHO" if echoed else "LIVE_ENDPOINT_BOUND_TO_VERIFIED_LIST",
            "period_sum_available":{f:pilot.plan.exact_periods(item,f) for f in FIELDS},
            "classification":"SOURCE_NATIVE_PROVISIONAL","phase_scope":"UNVERIFIED"}


def cache(db,target):
    ep=target["stats_endpoint"]
    saved=b0.receipt(db,ep)
    if saved is not None:
        payload,_,_,observed=saved
        summary=stats_summary(payload,target,require_echo=observed is None)
        return {"sha256":pilot.plan.raw_sha(db,ep),"summary":summary}
    return None


def make_plan(db,source,bad,now):
    need(auto.unresolved_attempts(db)==bad and not auto.unresolved_probes(db),
         "OTHER_UNRESOLVED_HISTORY_REVIEW_REQUIRED")
    todo,reused,blocked=[],[],[]
    for t in source:
        v=cache(db,t)
        if v:
            reused.append({"target":t,"receipt":v})
        elif pilot.plan.was_seen(db,t["stats_endpoint"]):
            blocked.append(t)
        else:
            todo.append(t)
    count=1+len(todo) if todo else 0
    need(count<=CAP,"ATTEMPT_CAP")
    if count:
        s.check_local(db,now,count,bad)
    p={"schema":"kb3.t15.2b3a.stats.v1","approval_sha256":APPROVAL_SHA,
       "source_targets":source,"targets":todo,"reused":reused,"prior_history_blocked":blocked,
       "probe":b1.PROBE if todo else None,"max_http_attempts":count,"no_retry":True,
       "no_details":True}
    return p


def validate(p,source):
    need(p["schema"]=="kb3.t15.2b3a.stats.v1" and p["approval_sha256"]==APPROVAL_SHA
         and p["source_targets"]==source and p["no_retry"] is True and p["no_details"] is True,
         "B3A_SOURCE_PLAN_DRIFT")
    combined=p["targets"]+[v["target"] for v in p["reused"]]+p["prior_history_blocked"]
    need(len(combined)==len(source)==16 and
         {v["stats_endpoint"] for v in combined}=={v["stats_endpoint"] for v in source}
         and all(v in source for v in combined),"B3A_TARGET_PLAN_DRIFT")
    count=1+len(p["targets"]) if p["targets"] else 0
    need(p["max_http_attempts"]==count<=CAP and p["probe"]==(b1.PROBE if count else None),
         "B3A_CAP_DRIFT")
    return ([p["probe"]]+[v["stats_endpoint"] for v in p["targets"]]) if count else []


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


def audit(db,p,source):
    endpoints=validate(p,source)
    rows=arows(db)
    need(len(rows)<=len(endpoints) and [r[1] for r in rows]==endpoints[:len(rows)],
         "B3A_ENDPOINT_DRIFT")
    reused=[]
    for v in p["reused"]:
        need(cache(db,v["target"])==v["receipt"],"B3A_REUSED_RECEIPT_DRIFT")
        reused.append(v["receipt"]["summary"])
    accepted=[]
    q=None
    for i,r in enumerate(rows):
        if r[4:6]!=(200,"ACCEPTED"):
            continue
        need(r[6] and r[8],"B3A_QUOTA_RECEIPT_REQUIRED")
        observed=schema.utc(r[8]).timestamp()
        newq=c.quota_snapshot(schema.decode(r[6]),observed)
        need(observed>=r[2] and newq["day"]["limit"]==1000 and newq["minute"]["limit"]==60,
             "B3A_QUOTA_INVALID")
        if q:
            for w in ("day","minute"):
                if q[w]["reset"]==newq[w]["reset"]:
                    need(newq[w]["remaining"]<q[w]["remaining"],"B3A_QUOTA_SEQUENCE_INVALID")
        q=newq
        if i==0:
            need(r[7] is None,"B3A_PROBE_BODY_RETAINED")
            continue
        t=p["targets"][i-1]
        saved=b0.receipt(db,r[1])
        need(saved is not None and saved[1]==stats_summary(saved[0],t) and
             db.execute("SELECT receipt_id FROM checkpoints WHERE endpoint=?",(r[1],)).fetchone()==(r[3],)
             and pilot.plan.raw_sha(db,r[1])==r[7]==r[9],"B3A_STATS_RECEIPT_DRIFT")
        accepted.append(saved[1])
    complete=len(rows)==len(endpoints) and len(accepted)==len(p["targets"]) and all(
             r[4:6]==(200,"ACCEPTED") for r in rows)
    return {"status":"COMPLETE" if complete else "INCOMPLETE_REVIEW_REQUIRED",
            "plan_sha256":pilot.plan.sha(p),"attempts":len(rows),"accepted":accepted,
            "reused":reused,"blocked":p["prior_history_blocked"],"quota":q}


def reserve(db,p,store,i,epoch,prior):
    db.execute("BEGIN IMMEDIATE")
    try:
        source,bad=source_state(db,store)
        endpoints=validate(p,source)
        need(0<=i<len(endpoints),"ATTEMPT_CAP")
        out=audit(db,p,source)
        previous=arows(db)
        need(len(previous)==i and [r[1] for r in previous]==endpoints[:i],
             "APPROVAL_ALREADY_USED")
        s.check_local(db,epoch,len(endpoints)-i,bad)
        if i:
            need(all(r[4:6]==(200,"ACCEPTED") and r[6] for r in previous)
                 and out["quota"]==prior,"PREVIOUS_RECEIPT_REQUIRED")
            pilot.quota_valid(prior,epoch,len(endpoints)-i)
            need(not pilot.plan.was_seen(db,endpoints[i]),"STATS_ALREADY_OBSERVED_REUSE_REQUIRED")
        else:
            need(all(not pilot.plan.was_seen(db,ep) for ep in endpoints[1:]),
                 "STATS_ALREADY_OBSERVED_REUSE_REQUIRED")
        aid=db.execute("INSERT INTO attempts(endpoint,started,approval_sha) VALUES(?,?,?)",
                       (endpoints[i],epoch,APPROVAL_SHA)).lastrowid
        db.commit()
        return aid
    except BaseException:
        db.rollback()
        raise


def classify(ep,t,status,headers,raw,key,observed,prior,started):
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
            need(ep==t["stats_endpoint"],"ENDPOINT_OUTSIDE_PLAN")
            normalized=stats_summary(payload,t)
    except (schema.Stop,ValueError,TypeError,KeyError,RecursionError) as exc:
        decision=str(exc) if isinstance(exc,schema.Stop) else "INVALID_RESPONSE"
        normalized=None
    return q,decision,normalized


def record(db,aid,ep,status,raw,observed,q,decision,normalized,retry):
    retain=normalized is not None and decision=="ACCEPTED"
    need(not retain or ep.endswith("/stats"),"PROBE_MUST_NOT_BE_RETAINED")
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
    source,bad=source_state(db,directory.parent)
    p=make_plan(db,source,bad,clock())
    endpoints=validate(p,source)
    directory.mkdir(mode=0o700,exist_ok=False)
    pilot.write_once(directory/"approval.json",{"approval":APPROVAL,"approval_sha":APPROVAL_SHA,
         "plan":p,"plan_sha256":pilot.plan.sha(p),"started_utc":schema.stamp(clock())})
    print("T15_2B3A_BOUND_PLAN_SHA256",pilot.plan.sha(p),flush=True)
    print("T15_2B3A_BOUND_HTTP_CAP",len(endpoints),flush=True)
    prior=None
    for i,ep in enumerate(endpoints):
        t=p["targets"][i-1] if i else None
        started=clock()
        aid=reserve(db,p,directory.parent,i,started,prior)
        before=clock()
        need(before>=started and before-started<=5 and c.day_window(before)==c.day_window(started),
             "RESERVATION_EXPIRED_BEFORE_SEND")
        if i:
            pilot.quota_valid(prior,before,len(endpoints)-i)
        status,headers,raw=send(ep,key)
        observed=clock()
        q,decision,normalized=classify(ep,t,status,headers,raw,key,observed,prior,started)
        record(db,aid,ep,status,raw,observed,q,decision,normalized,c.retry_deadline(headers,observed))
        need(decision=="ACCEPTED",decision)
        prior=q
        if i+1<len(endpoints):
            pilot.quota_valid(prior,clock(),len(endpoints)-i-1)
    return audit(db,p,source)


def read_audit(store,directory):
    c.verify_private_dir(store)
    c.verify_private_dir(directory)
    pilot.secure_db_file(store/"history.sqlite")
    raw,_=c.private_file(directory/"approval.json")
    marker=schema.obj(schema.decode(raw))
    need(marker["approval"]==APPROVAL and marker["approval_sha"]==APPROVAL_SHA
         and marker["plan_sha256"]==pilot.plan.sha(marker["plan"]),"B3A_APPROVAL_MARKER_MISMATCH")
    with closing(sqlite3.connect((store/"history.sqlite").resolve().as_uri()+"?mode=ro",uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        source,_=source_state(db,store)
        return audit(db,marker["plan"],source)


def report(out):
    print("T15_2B3A_STATUS",out["status"])
    print("T15_2B3A_PLAN_SHA256",out["plan_sha256"])
    print("T15_2B3A_ATTEMPTS",out["attempts"])
    print("T15_2B3A_ACCEPTED_STATS",len(out["accepted"]))
    print("T15_2B3A_REUSED_STATS",len(out["reused"]))
    print("T15_2B3A_PRIOR_HISTORY_BLOCKED",len(out["blocked"]))
    print("T15_2B3A_SCOPE STATS FOULS_SUM YELLOW_SUM RED_SUM LIST_REFEREE_ID")
    for scope in EXPECTED:
        rows=[v for v in out["accepted"]+out["reused"] if v["scope"]==scope]
        print(scope,len(rows),*(sum(v["period_sum_available"][f] for v in rows) for f in FIELDS),
              sum(v["list_referee_shape"]=="ID" for v in rows))
    for w in ("day","minute"):
        print("T15_2B3A_PROVIDER_"+w.upper()+"_REMAINING_LAST_RECEIPT",
              out["quota"][w]["remaining"] if out["quota"] else "UNKNOWN")
    print("T15_2B3A_NO_DETAILS_NO_TRAINING_NO_PIT_CERTIFICATION True")
    print("T15_2B3A_PHASE_CROSS_PROVIDER_QUALIFICATION_PENDING True")


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--approved-source",required=True,choices=[s.PLAN_SHA])
    parser.add_argument("--audit",action="store_true")
    args=parser.parse_args()
    store=Path.home()/"KB3/private/soccer-data"
    directory=store/DIRNAME
    try:
        if args.audit:
            out=read_audit(store,directory)
            print("T15_2B3A_READ_ONLY_NO_PROVIDER_CALLS")
        else:
            with pilot.account(store) as db:
                try:
                    out=run(db,directory,pilot.bound_key(db,store.parent/"soccer-data.key"),
                            send=c.transport,clock=time.time)
                except (schema.Stop,pre.Stop,OSError,sqlite3.Error,ValueError,KeyError,TypeError):
                    print("T15_2B3A_ATTEMPTS",used(db))
                    raise
        report(out)
        if out["status"]!="COMPLETE":
            raise SystemExit(1)
    except (schema.Stop,pre.Stop,OSError,sqlite3.Error,ValueError,KeyError,TypeError) as exc:
        code=str(exc) if isinstance(exc,(schema.Stop,pre.Stop)) else type(exc).__name__
        print("T15_2B3A_STOP",code)
        raise SystemExit(1) from None

if __name__=="__main__":
    main()
