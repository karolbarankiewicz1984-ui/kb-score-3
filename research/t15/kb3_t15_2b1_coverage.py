"""One-use T15.2B1: one quota probe + seven Soccer Data Pro coverage GETs.
No fixtures, stats, details, odds, workflows, fitting or production changes.
The existing account lock, quota guards and append-only receipts are reused.
"""
from contextlib import closing
import argparse
import re
import sqlite3
import time
from pathlib import Path

import kb3_t15_2_pol_referee_execute as pilot
import kb3_t15_2b_cache_inventory as b0

schema, c, pre, auto = pilot.schema, pilot.c, pilot.pre, pilot.auto
need = schema.require
DIRNAME = "t15-2b1-coverage-20261226"
CAP = 8
PROBE = pilot.PROBE
COMPETITIONS = dict(b0.COMPETITIONS)
COVERAGES = ["/v1/coverage/leagues/" + cid for cid in COMPETITIONS.values()]
ENDPOINTS = [PROBE] + COVERAGES
PLAN = {"schema": "kb3.t15.2b1.coverage.v1",
        "owner_approval": "2026-12-26: Wykonuj następny krok",
        "b0_ref": "56d2bd7f96e47ee260aea42487c4a6f42799fcb4",
        "competition_ids": COMPETITIONS, "endpoints": ENDPOINTS,
        "max_http_attempts": CAP, "local_day_cap": 800, "local_minute_cap": 30,
        "provider_day_cap": 1000, "provider_minute_cap": 60,
        "expected_b0": {scope: [0]*7 for scope in COMPETITIONS},
        "no_retry": True, "no_other_endpoints": True}
PLAN_SHA = pilot.plan.sha(PLAN)


def catalog(payload, cid):
    """Validate the existing coverage wire contract for the exact competition.
    A missing historical season is reported as absent, never synthesized.
    """
    data = schema.obj(payload.get("data"))
    need(data.get("id") == cid, "CATALOG_COMPETITION_CONFLICT")
    todo = [payload]
    while todo:
        value = todo.pop()
        if isinstance(value, dict):
            for key, child in value.items():
                k = re.sub(r"[^a-z]", "", key.lower())
                need(k not in {"authorization","apikey","xapikey","accesstoken",
                               "token","password","secret"}, "CREDENTIAL_FIELD_WITHHELD")
                if key in ("competition_id", "competition"):
                    actual = child.get("id") if isinstance(child, dict) else child
                    need(actual == cid, "CATALOG_COMPETITION_CONFLICT")
                todo.append(child)
        elif isinstance(value,list):
            todo.extend(value)
    ids = b0.season_map(payload,cid)
    out = {}
    seen_ids = set()
    seen_labels = set()
    for entry in schema.rows(data.get("seasons")):
        row = schema.obj(entry)
        sid = schema.native(row.get("id"),"season")
        need(sid not in seen_ids, "CATALOG_SEASON_CONFLICT")
        seen_ids.add(sid)
        year = row.get("year")
        need(isinstance(year,str), "CATALOG_YEAR_INVALID")
        m = re.fullmatch(r"(?:20)?(\d{2})/(?:20)?(\d{2})",year)
        if m is None:
            continue
        label = "20"+m[1]+"/20"+m[2]
        need(label not in seen_labels, "CATALOG_SEASON_CONFLICT")
        seen_labels.add(label)
        if label not in ids:
            continue
        finished = schema.integer(schema.obj(row.get("events")).get("finished"),0,10000)
        dataset = schema.obj(schema.obj(row.get("data_types")).get("team_stats"))
        stats = schema.integer(dataset.get("covered_events"),0,finished)
        out[label] = {"id": sid,"finished": finished,"team_stats": stats}
    need(set(out) == set(ids),"CATALOG_SEASON_CONFLICT")
    return {"competition_id":cid,"historical_seasons":out}


def prior_a(db, store):
    directory = store/pilot.DIRNAME
    c.verify_private_dir(directory)
    raw,_ = c.private_file(directory/"approval.json")
    marker = schema.obj(schema.decode(raw))
    need(marker["approval"] == pilot.APPROVAL and
         marker["approval_sha"] == pilot.APPROVAL_SHA, "A_APPROVAL_MISMATCH")
    a = pilot.verify_audit(db, marker["plan"])
    need(a["T15_2A_PILOT_STATUS"] == "COMPLETE" and a["T15_2A_ATTEMPTS"] == 5
         and a["T15_2A_ACCEPTED_DETAILS"] == a["T15_2A_REFEREE_ID"] == 4
         and a["T15_2A_DISTINCT_REFEREES"] == 3, "A_AUDIT_MISMATCH")


def used(db):
    return db.execute("SELECT COUNT(*) FROM attempts WHERE approval_sha=?",
                      (PLAN_SHA,)).fetchone()[0]


def check_fresh_b0(db):
    need({k:list(v) for k,v in b0.inventory(db).items()} == PLAN["expected_b0"],
         "B0_CHANGED_REVIEW_NO_DUPLICATE_CALLS")


def check_local(db, now, required):
    s = pre.preflight(db, pilot.now_utc(now))
    need(1 <= required <= CAP and s["POL_LOCAL_ACCOUNT_BINDING_PRESENT"]
         and s["POL_LOCAL_PENDING_ATTEMPTS"] == s["POL_LOCAL_PENDING_PROBES"] == 0
         and s["POL_LOCAL_LATEST_ATTEMPT_HTTP"] == s["POL_LOCAL_LATEST_PROBE_HTTP"] == 200,
         "LOCAL_ACCOUNT_REVIEW_REQUIRED")
    need(s["POL_LOCAL_UTC_DAY_CAP"] == PLAN["local_day_cap"]
         and s["POL_LOCAL_ROLLING_MINUTE_CAP"] == PLAN["local_minute_cap"]
         and s["POL_LOCAL_UTC_DAY_RESERVATIONS"]+required <= PLAN["local_day_cap"]
         and s["POL_LOCAL_ROLLING_MINUTE_RESERVATIONS"]+required <= PLAN["local_minute_cap"],
         "LOCAL_QUOTA_STOP")
    auto.check_history(db)


def arows(db):
    return db.execute("""
        SELECT a.id,a.endpoint,a.started,r.id,r.status,r.decision,r.quota,
               r.raw_sha,r.observed_utc,r.sha
        FROM attempts a LEFT JOIN receipts r ON r.request_id=a.id
        WHERE a.approval_sha=? ORDER BY a.id
    """,(PLAN_SHA,)).fetchall()


def reserve(db, i, epoch, prior):
    need(0 <= i < CAP, "ATTEMPT_CAP")
    db.execute("BEGIN IMMEDIATE")
    try:
        check_local(db,epoch,CAP-i)
        previous = arows(db)
        need(len(previous)==i and [r[1] for r in previous]==ENDPOINTS[:i],
             "APPROVAL_ALREADY_USED")
        if i:
            need(all(r[4:6]==(200,"ACCEPTED") and r[6] is not None for r in previous)
                 and schema.decode(previous[-1][6]) == prior,"PREVIOUS_RECEIPT_REQUIRED")
            pilot.quota_valid(prior,epoch,CAP-i)
            ep = ENDPOINTS[i]
            need(all(db.execute("SELECT 1 FROM "+t+" WHERE endpoint=?",(ep,)).fetchone() is None
                     for t in ("attempts","receipts","checkpoints")),
                 "COVERAGE_ALREADY_OBSERVED")
        else:
            check_fresh_b0(db)
        aid = db.execute("INSERT INTO attempts(endpoint,started,approval_sha) VALUES(?,?,?)",
                         (ENDPOINTS[i],epoch,PLAN_SHA)).lastrowid
        db.commit()
        return aid
    except BaseException:
        db.rollback()
        raise


def record(db, aid, ep, status, raw, observed, q, decision, normalized, retry):
    """Append only. Preserve the existing POL coverage checkpoint."""
    digest = c.digest(raw)
    retain = normalized is not None and decision == "ACCEPTED"
    need(not retain or ep in COVERAGES,"PROBE_MUST_NOT_BE_RETAINED")
    db.execute("BEGIN IMMEDIATE")
    try:
        need(db.execute("SELECT endpoint,approval_sha FROM attempts WHERE id=?",(aid,)).fetchone()
             == (ep,PLAN_SHA),"ATTEMPT_IDENTITY_MISMATCH")
        if retain:
            db.execute("INSERT OR IGNORE INTO raw(sha,body) VALUES(?,?)",(digest,raw))
            need(db.execute("SELECT body FROM raw WHERE sha=?",(digest,)).fetchone()==(raw,),
                 "RAW_SHA_COLLISION")
            need(db.execute("SELECT 1 FROM checkpoints WHERE endpoint=?",(ep,)).fetchone()
                 is None,"CHECKPOINT_ALREADY_PRESENT")
        stamp = schema.stamp(observed)
        rid = db.execute("""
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


def historical_ids(db):
    # Existing verified POL historical map, not fixtures or match results.
    pol = b0.receipt(db,PROBE)
    need(pol is not None,"POL_COVERAGE_REQUIRED")
    return set(b0.season_map(pol[0],schema.COMPETITION).values())


def classify(ep, status, headers, raw, key, observed, prior, started, seen_ids):
    q = normalized = None
    decision = "ACCEPTED"
    try:
        need(type(status) is int and status==200,"HTTP_STOP")
        need(isinstance(raw,bytes) and 0<len(raw)<=c.MAX_BODY and key.encode() not in raw,
             "RESPONSE_BODY_WITHHELD")
        need(observed>=started,"CLOCK_MOVED_BACKWARDS")
        q = c.response_quota(headers,observed)
        need(q["day"]["limit"]==1000 and q["minute"]["limit"]==60,"PROVIDER_PLAN_CHANGED")
        if prior is not None:
            for w in ("day","minute"):
                if q[w]["reset"]==prior[w]["reset"]:
                    need(q[w]["remaining"]<prior[w]["remaining"],"QUOTA_DID_NOT_DECREASE")
        payload = schema.obj(schema.decode(raw))
        need(key.encode() not in pilot.plan.canonical(payload),"RESPONSE_BODY_WITHHELD")
        if ep==PROBE:
            schema.check_private_payload(payload)
            need(schema.obj(payload.get("data")).get("id")==schema.COMPETITION,"PROBE_SCOPE_MISMATCH")
        else:
            need(ep in COVERAGES,"ENDPOINT_OUTSIDE_PLAN")
            normalized = catalog(payload,ep.rsplit("/",1)[1])
            ids = {x["id"] for x in normalized["historical_seasons"].values()}
            need(ids.isdisjoint(seen_ids),"CROSS_COMPETITION_SEASON_CONFLICT")
    except (schema.Stop,ValueError,TypeError,KeyError,RecursionError) as exc:
        decision = str(exc) if isinstance(exc,schema.Stop) else "INVALID_RESPONSE"
        normalized = None
    return q,decision,normalized


def audit(db):
    rows = arows(db)
    need(len(rows)<=CAP and [r[1] for r in rows]==ENDPOINTS[:len(rows)],"AUDIT_ENDPOINT_MISMATCH")
    seen = historical_ids(db)
    catalogs = {}
    q = None
    for i,r in enumerate(rows):
        if r[4:6] != (200,"ACCEPTED"):
            continue
        need(r[6] and r[8],"AUDIT_RECEIPT_MISSING")
        observed = schema.utc(r[8]).timestamp()
        need(observed>=r[2],"AUDIT_CLOCK_INVALID")
        newq = c.quota_snapshot(schema.decode(r[6]),observed)
        need(newq["day"]["limit"]==1000 and newq["minute"]["limit"]==60,"AUDIT_QUOTA_INVALID")
        if q:
            for w in ("day","minute"):
                if newq[w]["reset"]==q[w]["reset"]:
                    need(newq[w]["remaining"]<q[w]["remaining"],"AUDIT_QUOTA_SEQUENCE_INVALID")
        q = newq
        if i==0:
            need(r[7] is None,"PROBE_BODY_MUST_NOT_BE_RETAINED")
            continue
        scope = list(COMPETITIONS)[i-1]
        saved = b0.receipt(db,r[1])
        need(saved is not None and db.execute("SELECT receipt_id FROM checkpoints WHERE endpoint=?",
             (r[1],)).fetchone()==(r[3],),"COVERAGE_RECEIPT_NOT_VERIFIED")
        payload,normalized,_,_ = saved
        need(normalized==catalog(payload,COMPETITIONS[scope]),"CATALOG_NORMALIZED_DRIFT")
        ids = {x["id"] for x in normalized["historical_seasons"].values()}
        need(seen.isdisjoint(ids),"CROSS_COMPETITION_SEASON_CONFLICT")
        seen.update(ids)
        catalogs[scope]=normalized["historical_seasons"]
    complete = len(rows)==CAP and len(catalogs)==7 and all(r[4:6]==(200,"ACCEPTED") for r in rows)
    return {"status":"COMPLETE" if complete else "INCOMPLETE_REVIEW_REQUIRED",
            "attempts":len(rows),"catalogs":catalogs,"quota":q}


def run(db, directory, key, *, send, clock):
    need(not directory.exists() and used(db)==0,"APPROVAL_ALREADY_USED")
    prior_a(db,directory.parent)
    check_fresh_b0(db)
    check_local(db,clock(),CAP)
    seen = historical_ids(db)
    directory.mkdir(mode=0o700,exist_ok=False)
    pilot.write_once(directory/"approval.json",{"plan":PLAN,"plan_sha256":PLAN_SHA,
                                                "started_utc":schema.stamp(clock())})
    prior = None
    for i,ep in enumerate(ENDPOINTS):
        started = clock()
        aid = reserve(db,i,started,prior)
        before = clock()
        need(before>=started and before-started<=5 and c.day_window(before)==c.day_window(started),
             "RESERVATION_EXPIRED_BEFORE_SEND")
        if i:
            pilot.quota_valid(prior,before,CAP-i)
        status,headers,raw = send(ep,key)
        observed = clock()
        q,decision,normalized = classify(ep,status,headers,raw,key,observed,prior,started,seen)
        record(db,aid,ep,status,raw,observed,q,decision,normalized,c.retry_deadline(headers,observed))
        need(decision=="ACCEPTED",decision)
        if normalized is not None:
            seen.update(x["id"] for x in normalized["historical_seasons"].values())
        prior = q
        if i+1<CAP:
            pilot.quota_valid(prior,clock(),CAP-i-1)
    return audit(db)


def read_audit(store,directory):
    c.verify_private_dir(store)
    c.verify_private_dir(directory)
    pilot.secure_db_file(store/"history.sqlite")
    raw,_ = c.private_file(directory/"approval.json")
    marker = schema.obj(schema.decode(raw))
    need(marker["plan"]==PLAN and marker["plan_sha256"]==PLAN_SHA,"APPROVAL_MARKER_MISMATCH")
    with closing(sqlite3.connect((store/"history.sqlite").resolve().as_uri()+"?mode=ro",uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        prior_a(db,store)
        return audit(db)


def report(out):
    print("T15_2B1_STATUS",out["status"])
    print("T15_2B1_PLAN_SHA256",PLAN_SHA)
    print("T15_2B1_ATTEMPTS",out["attempts"])
    print("T15_2B1_COVERAGE_VERIFIED",len(out["catalogs"]))
    print("T15_2B1_SCOPE SEASON COVERAGE_STATUS DECLARED_FINISHED DECLARED_TEAM_STATS")
    for scope in COMPETITIONS:
        for label in sorted(b0.SEASONS):
            v=out["catalogs"].get(scope,{}).get(label)
            print(scope,label,"VERIFIED" if v else "NOT_VERIFIED",
                  v["finished"] if v else "-",v["team_stats"] if v else "-")
    for w in ("day","minute"):
        print("T15_2B1_PROVIDER_"+w.upper()+"_REMAINING_LAST_RECEIPT",
              out["quota"][w]["remaining"] if out["quota"] else "UNKNOWN")
    print("T15_2B1_NO_LIST_NO_DETAILS_NO_STATS_NO_TRAINING_NO_PIT_CERTIFICATION True")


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
            print("T15_2B1_READ_ONLY_NO_PROVIDER_CALLS")
        else:
            with pilot.account(store) as db:
                try:
                    out=run(db,directory,pilot.bound_key(db,store.parent/"soccer-data.key"),
                            send=c.transport,clock=time.time)
                except (schema.Stop,pre.Stop,OSError,sqlite3.Error,ValueError,KeyError,TypeError):
                    print("T15_2B1_ATTEMPTS",used(db))
                    raise
        report(out)
        if out["status"]!="COMPLETE":
            raise SystemExit(1)
    except (schema.Stop,pre.Stop,OSError,sqlite3.Error,ValueError,KeyError,TypeError) as exc:
        code=str(exc) if isinstance(exc,(schema.Stop,pre.Stop)) else type(exc).__name__
        print("T15_2B1_STOP",code)
        raise SystemExit(1) from None

if __name__=="__main__":
    main()
