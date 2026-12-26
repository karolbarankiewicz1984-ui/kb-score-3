"""One-use B2 (1 quota + 21 one-record finished lists), exact owner-approved plan.
Only isolated native provisional sample checkpoints; never write POL fixtures,
train or claim cross-provider/PIT certification. No retries or other requests.
"""
import argparse
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import re
import sqlite3
import time

import kb3_t15_2b2_plan as planner
b1, b0, pilot, c, pre, auto, schema = (planner.b1, planner.b0, planner.pilot,
                                         planner.c,planner.pre,planner.auto,planner.schema)
need=schema.require
PLAN_SHA="3687c4861261199a42fa054185343937f82ba7a5eed8bbfdf08def2ffd5818a1"
CAP=22
DIRNAME="t15-2b2-list-20261226"
APPROVAL={"owner_approval":"2026-12-26: tak, zatwierdzam 22 zapytania",
          "plan_sha256":PLAN_SHA,"max_http_attempts":CAP,
          "scope":"one fresh quota + 21 source-native first-page finished lists; no retries"}
APPROVAL_SHA=pilot.plan.sha(APPROVAL)


def validate_plan(p):
    need(pilot.plan.sha(p)==PLAN_SHA and p["schema"]=="kb3.t15.2b2.list-plan.v1"
         and p["proposed_max_http_attempts"]==CAP and p["probe"]==b1.PROBE
         and p["b1_sha256"]==b1.PLAN_SHA and p["no_retry"] is True,
         "APPROVED_PLAN_CHANGED")
    targets=p["targets"]
    need(len(targets)==21 and [(t["scope"],t["season"]) for t in targets]==
         [(scope,season) for scope in b1.COMPETITIONS for season in planner.SEASONS],
         "APPROVED_TARGETS_CHANGED")
    from urllib.parse import urlencode
    for target in targets:
        cid=b1.COMPETITIONS[target["scope"]]
        sid=schema.native(target["season_id"],"season")
        ep="/v1/matches?"+urlencode({"competition_id":cid,"season_id":sid,
                        "status":"finished","page":1,"per_page":1})
        need(target["competition_id"]==cid and target["endpoint"]==ep,
             "APPROVED_ENDPOINT_CHANGED")
    need(len({t["endpoint"] for t in targets})==len({t["season_id"] for t in targets})==21,
         "APPROVED_TARGET_CONFLICT")
    return targets


def check_local(db, now, required):
    s=pre.preflight(db,pilot.now_utc(now))
    need(1<=required<=CAP and s["POL_LOCAL_ACCOUNT_BINDING_PRESENT"]
         and s["POL_LOCAL_PENDING_ATTEMPTS"]==s["POL_LOCAL_PENDING_PROBES"]==0
         and s["POL_LOCAL_LATEST_ATTEMPT_HTTP"]==s["POL_LOCAL_LATEST_PROBE_HTTP"]==200,
         "LOCAL_ACCOUNT_REVIEW_REQUIRED")
    need(s["POL_LOCAL_UTC_DAY_CAP"]==800 and s["POL_LOCAL_ROLLING_MINUTE_CAP"]==30
         and s["POL_LOCAL_UTC_DAY_RESERVATIONS"]+required<=800
         and s["POL_LOCAL_ROLLING_MINUTE_RESERVATIONS"]+required<=30,"LOCAL_QUOTA_STOP")
    auto.check_history(db)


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


def verify_catalog(db,t):
    ep="/v1/coverage/leagues/"+t["competition_id"]
    saved=b0.receipt(db,ep)
    need(saved is not None,"B1_COVERAGE_REQUIRED")
    payload,normalized,_,_=saved
    need(normalized==b1.catalog(payload,t["competition_id"]),"B1_CATALOG_DRIFT")
    row=db.execute("""SELECT r.sha FROM checkpoints c JOIN receipts r ON r.id=c.receipt_id
                      WHERE c.endpoint=?""",(ep,)).fetchone()
    need(row==(t["coverage_sha256"],),"B1_COVERAGE_HASH_MISMATCH")
    season=normalized["historical_seasons"].get(t["season"])
    need(season=={"id":t["season_id"],"finished":t["declared_finished"],
                  "team_stats":t["declared_team_stats"]},"B1_SEASON_DRIFT")
    return {v["id"] for v in normalized["historical_seasons"].values()}


def reserve(db, endpoints, targets, index, epoch, prior):
    need(0<=index<CAP and len(endpoints)==CAP,"ATTEMPT_CAP")
    db.execute("BEGIN IMMEDIATE")
    try:
        check_local(db,epoch,CAP-index)
        previous=arows(db)
        need(len(previous)==index and [r[1] for r in previous]==endpoints[:index],
             "APPROVAL_ALREADY_USED")
        if index:
            need(all(r[4:6]==(200,"ACCEPTED") and r[6] for r in previous)
                 and schema.decode(previous[-1][6])==prior,"PREVIOUS_RECEIPT_REQUIRED")
            pilot.quota_valid(prior,epoch,CAP-index)
            t=targets[index-1]
            all_sids=verify_catalog(db,t)
            need(not any(planner.known_lists(db,t["competition_id"],t["season_id"],all_sids)),
                 "LIST_ALREADY_OBSERVED_REUSE_REQUIRED")
        else:
            for t in targets:
                all_sids=verify_catalog(db,t)
                need(not any(planner.known_lists(db,t["competition_id"],t["season_id"],all_sids)),
                     "LIST_ALREADY_OBSERVED_REUSE_REQUIRED")
        aid=db.execute("INSERT INTO attempts(endpoint,started,approval_sha) VALUES(?,?,?)",
                       (endpoints[index],epoch,APPROVAL_SHA)).lastrowid
        db.commit()
        return aid
    except BaseException:
        db.rollback()
        raise


def secure_scope(payload,cid):
    pending=[payload]
    while pending:
        v=pending.pop()
        if isinstance(v,dict):
            for k,child in v.items():
                normal=re.sub(r"[^a-z]","",k.lower())
                need(normal not in {"authorization","apikey","xapikey","accesstoken",
                                    "token","password","secret"},"CREDENTIAL_FIELD_WITHHELD")
                if k in ("competition_id","competition"):
                    actual=child.get("id") if isinstance(child,dict) else child
                    need(actual==cid,"FOREIGN_COMPETITION")
                pending.append(child)
        elif isinstance(v,list):
            pending.extend(v)


def normalize(payload,t,now):
    secure_scope(payload,t["competition_id"])
    meta=schema.obj(payload.get("meta"))
    maximum=schema.integer(meta.get("total_pages"),1,10000)
    need(maximum==t["declared_finished"],"LIST_CATALOG_COUNT_MISMATCH")
    need(schema.integer(meta.get("current_page",meta.get("page")),1)==1,"PAGE_MISMATCH")
    if "per_page" in meta:
        need(schema.integer(meta["per_page"],1,100)==1,"PAGE_SIZE_MISMATCH")
    matches=schema.rows(payload.get("data"))
    need(len(matches)==1,"ONE_RECORD_REQUIRED")
    row=schema.obj(matches[0])
    need(row.get("competition_id")==t["competition_id"] and
         row.get("season_id")==t["season_id"],"LIST_SCOPE_MISMATCH")
    need(isinstance(row.get("status"),str) and row["status"].lower()=="finished",
         "MATCH_NOT_FINISHED")
    kickoff=schema.utc(row.get("utc_date"))
    year=int(t["season"][:4])
    need(datetime(year,7,1,tzinfo=timezone.utc)<=kickoff<
         datetime(year+1,7,1,tzinfo=timezone.utc) and kickoff.timestamp()<now,
         "OUTSIDE_HISTORIC_WINDOW")
    mid=schema.native(row.get("id"),"match")
    teams=[]
    for side in schema.SIDES:
        team=schema.obj(row.get(side+"_team"))
        name=team.get("name")
        need(isinstance(name,str) and name.strip(),"TEAM_NAME_MISSING")
        team_id=schema.native(team.get("id"),"team")
        need(row.get(side+"_team_id",team_id)==team_id,"TEAM_ID_CONFLICT")
        teams.append(team_id)
    need(teams[0]!=teams[1],"SAME_PROVIDER_TEAM")
    # Require explicit regulation flags; do not retain or print scores in normalized data.
    schema.regulation_score(row)
    return {"scope":t["scope"],"competition_id":t["competition_id"],"season":t["season"],
            "season_id":t["season_id"],"match_id":mid,"kickoff_utc":schema.stamp(kickoff.timestamp()),
            "home":teams[0],"away":teams[1],"total_pages":maximum,
            "classification":"SOURCE_NATIVE_PROVISIONAL","phase_scope":"UNVERIFIED",
            "regulation_verified":True}


def no_overlap(db,mid,seen):
    need(mid not in seen,"DUPLICATE_SAMPLE_MATCH")
    need(db.execute("SELECT 1 FROM fixtures WHERE match_id=?",(mid,)).fetchone() is None,
         "MATCH_ALREADY_IN_EXISTING_FIXTURES")
    ep="/v1/matches/"+mid
    for table in ("attempts","receipts","checkpoints"):
        need(db.execute("SELECT 1 FROM "+table+
             " WHERE endpoint=? OR substr(endpoint,1,?)=? LIMIT 1",
             (ep,len(ep)+1,ep+"/")).fetchone() is None,"MATCH_PRIOR_SUBRESOURCE_REVIEW_REQUIRED")


def classify(db,ep,t,status,headers,raw,key,observed,prior,started,seen):
    q=normalized=None
    decision="ACCEPTED"
    try:
        need(type(status) is int and status==200,"HTTP_STOP")
        need(isinstance(raw,bytes) and 0<len(raw)<=c.MAX_BODY and key.encode() not in raw,
             "RESPONSE_BODY_WITHHELD")
        need(observed>=started,"CLOCK_MOVED_BACKWARDS")
        q=c.response_quota(headers,observed)
        need(q["day"]["limit"]==1000 and q["minute"]["limit"]==60,"PROVIDER_PLAN_CHANGED")
        if prior is not None:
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
            need(ep==t["endpoint"],"ENDPOINT_OUTSIDE_PLAN")
            normalized=normalize(payload,t,observed)
            no_overlap(db,normalized["match_id"],seen)
    except (schema.Stop,ValueError,TypeError,KeyError,RecursionError) as exc:
        decision=str(exc) if isinstance(exc,schema.Stop) else "INVALID_RESPONSE"
        normalized=None
    return q,decision,normalized


def record(db, aid, ep, status, raw, observed, q, decision, normalized, retry):
    retain=normalized is not None and decision=="ACCEPTED"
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
        if retain:
            db.execute("INSERT INTO checkpoints VALUES(?,?,?)",(ep,rid,c.json_text(normalized)))
        db.commit()
    except BaseException:
        db.rollback()
        raise


def audit(db,p):
    targets=validate_plan(p)
    endpoints=[b1.PROBE]+[t["endpoint"] for t in targets]
    rows=arows(db)
    need(len(rows)<=CAP and [r[1] for r in rows]==endpoints[:len(rows)],"AUDIT_ENDPOINT_MISMATCH")
    seen=set()
    samples=[]
    q=None
    for i,r in enumerate(rows):
        if r[4:6]!=(200,"ACCEPTED"):
            continue
        need(r[6] and r[8],"AUDIT_RECEIPT_MISSING")
        observed=schema.utc(r[8]).timestamp()
        need(observed>=r[2],"AUDIT_CLOCK_INVALID")
        newq=c.quota_snapshot(schema.decode(r[6]),observed)
        need(newq["day"]["limit"]==1000 and newq["minute"]["limit"]==60,"AUDIT_QUOTA_INVALID")
        if q:
            for w in ("day","minute"):
                if newq[w]["reset"]==q[w]["reset"]:
                    need(newq[w]["remaining"]<q[w]["remaining"],"AUDIT_QUOTA_SEQUENCE_INVALID")
        q=newq
        if i==0:
            need(r[7] is None,"PROBE_BODY_MUST_NOT_BE_RETAINED")
            continue
        t=targets[i-1]
        verify_catalog(db,t)
        saved=b0.receipt(db,r[1])
        need(saved is not None and db.execute("SELECT receipt_id FROM checkpoints WHERE endpoint=?",
             (r[1],)).fetchone()==(r[3],),"LIST_RECEIPT_NOT_VERIFIED")
        payload,normalized,_,_=saved
        need(normalized==normalize(payload,t,observed),"LIST_NORMALIZED_DRIFT")
        need(normalized["match_id"] not in seen,"DUPLICATE_SAMPLE_MATCH")
        seen.add(normalized["match_id"])
        samples.append(normalized)
    complete=len(rows)==CAP and len(samples)==21 and all(r[4:6]==(200,"ACCEPTED") for r in rows)
    # No claims of actual pre-match publication, cross-provider identity or league-phase equivalence.
    return {"status":"COMPLETE" if complete else "INCOMPLETE_REVIEW_REQUIRED",
            "attempts":len(rows),"samples":samples,"quota":q}


def run(db,directory,key,*,send,clock):
    need(not directory.exists() and used(db)==0,"APPROVAL_ALREADY_USED")
    report=planner.verify_b1_marker(db,directory.parent)
    p,_,local_ok,_=planner.make_plan(db,report,pilot.now_utc(clock()))
    need(local_ok,"ORIGINAL_LOCAL_GUARDS_STOP")
    targets=validate_plan(p)
    endpoints=[b1.PROBE]+[t["endpoint"] for t in targets]
    check_local(db,clock(),CAP)
    directory.mkdir(mode=0o700,exist_ok=False)
    pilot.write_once(directory/"approval.json",{"approval":APPROVAL,"approval_sha":APPROVAL_SHA,
                    "plan":p,"started_utc":schema.stamp(clock())})
    prior=None
    seen=set()
    for i,ep in enumerate(endpoints):
        t=targets[i-1] if i else None
        started=clock()
        aid=reserve(db,endpoints,targets,i,started,prior)
        before=clock()
        need(before>=started and before-started<=5 and c.day_window(before)==c.day_window(started),
             "RESERVATION_EXPIRED_BEFORE_SEND")
        if i:
            pilot.quota_valid(prior,before,CAP-i)
        status,headers,raw=send(ep,key)
        observed=clock()
        q,decision,normalized=classify(db,ep,t,status,headers,raw,key,observed,prior,started,seen)
        record(db,aid,ep,status,raw,observed,q,decision,normalized,c.retry_deadline(headers,observed))
        need(decision=="ACCEPTED",decision)
        if normalized:
            seen.add(normalized["match_id"])
        prior=q
        if i+1<CAP:
            pilot.quota_valid(prior,clock(),CAP-i-1)
    return audit(db,p)


def read_audit(store,directory):
    c.verify_private_dir(store)
    c.verify_private_dir(directory)
    pilot.secure_db_file(store/"history.sqlite")
    raw,_=c.private_file(directory/"approval.json")
    marker=schema.obj(schema.decode(raw))
    need(marker["approval"]==APPROVAL and marker["approval_sha"]==APPROVAL_SHA,
         "APPROVAL_MARKER_MISMATCH")
    with closing(sqlite3.connect((store/"history.sqlite").resolve().as_uri()+"?mode=ro",uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        planner.verify_b1_marker(db,store)
        return audit(db,marker["plan"])


def report(out):
    print("T15_2B2_STATUS",out["status"])
    print("T15_2B2_PLAN_SHA256",PLAN_SHA)
    print("T15_2B2_ATTEMPTS",out["attempts"])
    print("T15_2B2_ACCEPTED_LISTS",len(out["samples"]))
    print("T15_2B2_DISTINCT_SOURCE_NATIVE_MATCHES",len({s["match_id"] for s in out["samples"]}))
    print("T15_2B2_SCOPE SEASON STATUS")
    for scope in b1.COMPETITIONS:
        for season in planner.SEASONS:
            active=any(s["scope"]==scope and s["season"]==season for s in out["samples"])
            print(scope,season,"SOURCE_NATIVE_PROVISIONAL" if active else "NOT_VERIFIED")
    for w in ("day","minute"):
        print("T15_2B2_PROVIDER_"+w.upper()+"_REMAINING_LAST_RECEIPT",
              out["quota"][w]["remaining"] if out["quota"] else "UNKNOWN")
    print("T15_2B2_NO_STATS_NO_DETAILS_NO_TRAINING_NO_PIT_CERTIFICATION True")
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
            print("T15_2B2_READ_ONLY_NO_PROVIDER_CALLS")
        else:
            with pilot.account(store) as db:
                try:
                    out=run(db,directory,pilot.bound_key(db,store.parent/"soccer-data.key"),
                            send=c.transport,clock=time.time)
                except (schema.Stop,pre.Stop,OSError,sqlite3.Error,ValueError,KeyError,TypeError):
                    print("T15_2B2_ATTEMPTS",used(db))
                    raise
        report(out)
        if out["status"]!="COMPLETE":
            raise SystemExit(1)
    except (schema.Stop,pre.Stop,OSError,sqlite3.Error,ValueError,KeyError,TypeError) as exc:
        print("T15_2B2_STOP",str(exc) if isinstance(exc,(schema.Stop,pre.Stop)) else type(exc).__name__)
        raise SystemExit(1) from None

if __name__=="__main__":
    main()
