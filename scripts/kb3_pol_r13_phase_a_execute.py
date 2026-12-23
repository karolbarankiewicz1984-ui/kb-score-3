"""One-use, owner-approved POL discovery A; no freeze or model changes.

Shared account lock/reservations in soccer-data/history.sqlite; only append
attempts, receipts and accepted raw bytes. Historical fixtures/checkpoints and
model artifacts are never written. Private evidence directory is exclusive.
CLI uses real UTC, a fixed HTTPS host and the already bound local key.
"""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone, timedelta
import fcntl
from hashlib import sha256
import http.client
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import stat

from scripts import kb3_pol_r13_contract as c
from scripts import kb3_pol_r13_phase_a_plan as p
from scripts import kb3_pol_r13_preflight as pre

APPROVAL_REF = "04bad647b202e22b9f81d155935c36845e85057b"
PLAN_REF = "ab08b4b249933ada3977ec8da650d57617e5d43a"
ORIGIN = "POL_R13_PHASE_A_20261223"
HOST = "api.soccer-data.co"
MAX_BODY = 8*1024*1024
DIRNAME = "pol-r13-phase-a-20261223"


def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False)


def digest(raw):
    return sha256(raw).hexdigest()


APPROVAL_SHA = digest(canonical({"owner_approval_commit":APPROVAL_REF,
                                 "plan_commit":PLAN_REF,"plan":p.plan()}).encode())


def need(ok, code):
    if not ok:
        raise c.Rejected(code)


def real_clock():
    return datetime.now(timezone.utc)


def timestamp(now):
    need(now.tzinfo is not None and now.utcoffset()==timedelta(0), "UTC_REQUIRED")
    return now.isoformat()


def transport(endpoint,key):
    need(endpoint in (p.PROBE,p.plan()["list_path"]), "ENDPOINT_NOT_AUTHORIZED")
    connection = http.client.HTTPSConnection(HOST,timeout=20)
    try:
        # http.client does not follow redirects or perform application retries.
        p.plan_time(timestamp(real_clock()))
        connection.request("GET",endpoint,headers={"X-Api-Key":key,"Accept":"application/json"})
        response=connection.getresponse()
        return response.status,response.getheaders(),response.read(MAX_BODY+1)
    except (OSError,http.client.HTTPException):
        return 0,[],b""
    finally:
        connection.close()


def secure_file(path):
    need(not path.is_symlink() and path.is_file(), "PRIVATE_FILE_REQUIRED")
    info=path.stat()
    need(info.st_uid == os.getuid() and stat.S_ISREG(info.st_mode)
         and info.st_mode & 0o077 == 0, "PRIVATE_FILE_MODE_REQUIRED")


def bound_key(db,keyfile):
    secure_file(keyfile)
    fd=os.open(keyfile,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as stream:
        info=os.fstat(stream.fileno())
        need(stat.S_ISREG(info.st_mode) and info.st_uid==os.getuid()
             and not info.st_mode & 0o077,"PRIVATE_FILE_MODE_REQUIRED")
        key=stream.read(1025).strip()
    need(re.fullmatch(rb"[A-Za-z0-9_.-]{8,256}",key) is not None,"INVALID_KEY_FORMAT")
    found=db.execute("SELECT value FROM settings WHERE name='key_sha'").fetchone()
    need(found==(digest(key),),"DIFFERENT_ACCOUNT_KEY")
    return key.decode("ascii")


@contextmanager
def account(store):
    need(store.is_dir() and not store.is_symlink(),"PRIVATE_DIRECTORY_REQUIRED")
    info=store.stat()
    need(info.st_uid==os.getuid() and not info.st_mode & 0o077,"PRIVATE_DIRECTORY_MODE_REQUIRED")
    dbfile=store/"history.sqlite"
    secure_file(dbfile)
    with os.fdopen(os.open(store/"collector.lock",os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600),"r+b") as lock:
        info=os.fstat(lock.fileno())
        need(stat.S_ISREG(info.st_mode) and info.st_uid==os.getuid()
             and not info.st_mode & 0o077,"PRIVATE_LOCK_MODE_REQUIRED")
        try:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            raise c.Rejected("COLLECTOR_ALREADY_RUNNING") from None
        db=sqlite3.connect(dbfile.resolve().as_uri()+"?mode=rw",uri=True,isolation_level=None,timeout=5)
        try:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA synchronous=FULL")
            yield db
        finally:
            db.close()


def write_once(path,data):
    raw=canonical(data).encode()+b"\n"
    with os.fdopen(os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600),"wb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    fd=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def quota(headers,observed):
    quotas={}
    end=int((observed.replace(hour=0,minute=0,second=0,microsecond=0)+timedelta(days=1)).timestamp())
    for name,prefix,maximum in (("day","X-Daily-Quota",1000),("minute","X-RateLimit",60)):
        item={}
        for field in ("limit","remaining","reset"):
            h=p.header_value(headers,prefix+"-"+field)
            need(re.fullmatch(r"[0-9]{1,10}",h) is not None,"UNKNOWN_RESPONSE_QUOTA")
            item[field]=int(h)
        need(item["limit"]==maximum and 0<=item["remaining"]<maximum,"PLAN_CHANGED_OR_QUOTA_INVALID")
        if name=="day":
            need(item["reset"]==end,"UNKNOWN_DAILY_RESET")
        else:
            need(observed.timestamp()<item["reset"]<=math.ceil(observed.timestamp()+60),
                 "UNKNOWN_MINUTE_RESET")
        quotas[name]=item
    return quotas


def safe_headers(headers):
    allowed={"x-cache","x-cache-age","retry-after"}
    allowed.update(prefix+"-"+field for prefix in ("x-daily-quota","x-ratelimit")
                   for field in ("limit","remaining","reset"))
    return [(k.lower(),v if re.fullmatch(r"[A-Z0-9]{1,16}",v) else "INVALID")
             for k,v in headers if k.lower() in allowed and isinstance(v,str)]


def safe_payload(raw):
    pending=[c.decode(raw)]
    while pending:
        item=pending.pop()
        if isinstance(item,dict):
            for k,v in item.items():
                normalized=re.sub(r"[^a-z]","",k.lower())
                need(normalized not in {"authorization","apikey","xapikey","accesstoken",
                                        "token","password","secret"},"CREDENTIAL_FIELD_WITHHELD")
                pending.append(v)
        elif isinstance(item,list):
            pending.extend(item)


def state(db,now,required):
    p.plan_time(timestamp(now))
    s=pre.preflight(db,now)
    need(s["POL_SEASON_ID_HISTORICAL_CATALOG"]==p.SEASON,"SEASON_MAPPING_CHANGED")
    need(s["POL_LOCAL_2627_FIXTURES"]==s["POL_LOCAL_2627_STATS_CHECKPOINTS"]==0,
         "CURRENT_CACHE_CHANGED_REVIEW")
    need(s["POL_LOCAL_ACCOUNT_BINDING_PRESENT"],"ACCOUNT_BINDING_MISSING")
    need(s["POL_LOCAL_LATEST_ATTEMPT_HTTP"]==200 and s["POL_LOCAL_LATEST_PROBE_HTTP"]==200,
         "ACCOUNT_HISTORY_REVIEW_REQUIRED")
    p.check_local(s["POL_LOCAL_UTC_DAY_RESERVATIONS"],s["POL_LOCAL_ROLLING_MINUTE_RESERVATIONS"],
                  s["POL_LOCAL_PENDING_ATTEMPTS"],s["POL_LOCAL_PENDING_PROBES"],required=required)
    return s


def attempt_count(db):
    return db.execute("SELECT COUNT(*) FROM attempts WHERE approval_sha=?",
                      (APPROVAL_SHA,)).fetchone()[0]


def reserve(db,endpoint,now,expected):
    need(endpoint==(p.PROBE if expected==0 else p.plan()["list_path"]),
         "ATTEMPT_ORDER_INVALID")
    db.execute("BEGIN IMMEDIATE")
    try:
        state(db,now,p.MAX_PHASE_A_ATTEMPTS-expected)
        need(attempt_count(db)==expected and expected in (0,1),"APPROVAL_ALREADY_USED")
        if expected==1:
            found=db.execute("""
                SELECT a.endpoint,r.status,r.decision,r.quota FROM attempts a
                JOIN receipts r ON r.request_id=a.id WHERE a.approval_sha=?
            """,(APPROVAL_SHA,)).fetchall()
            need(len(found)==1 and found[0][:3]==(p.PROBE,200,"ACCEPTED") and found[0][3],
                 "PROBE_RECEIPT_REQUIRED")
            need(db.execute("SELECT 1 FROM attempts WHERE endpoint=?",(endpoint,)).fetchone() is None,
                 "LIST_ALREADY_ATTEMPTED")
        aid=db.execute("INSERT INTO attempts(endpoint,started,approval_sha) VALUES(?,?,?)",
                       (endpoint,now.timestamp(),APPROVAL_SHA)).lastrowid
        db.commit()
        return aid
    except BaseException:
        db.rollback()
        raise


def record(db,aid,endpoint,status,raw,observed,quotas,decision,retain,filename):
    sha=digest(raw)
    db.execute("BEGIN IMMEDIATE")
    try:
        valid=db.execute("SELECT endpoint,approval_sha FROM attempts WHERE id=?",(aid,)).fetchone()
        need(valid==(endpoint,APPROVAL_SHA),"RESERVATION_IDENTITY_MISMATCH")
        if retain:
            db.execute("INSERT OR IGNORE INTO raw(sha,body) VALUES(?,?)",(sha,raw))
            need(db.execute("SELECT body FROM raw WHERE sha=?",(sha,)).fetchone()==(raw,),
                 "RAW_SHA_COLLISION")
        db.execute("""INSERT INTO receipts(endpoint,sha,raw_sha,recorded_utc,observed_utc,
                   file_mtime_utc,origin,status,decision,request_id,quota,source_file,retry_not_before)
                   VALUES(?,?,?,?,?,NULL,?,?,?,?,?,?,NULL)""",
                   (endpoint,sha,sha if retain else None,timestamp(observed),
                    timestamp(observed) if status else None,ORIGIN,status,decision,aid,
                    canonical(quotas) if quotas is not None else None,filename))
        db.commit()
    except BaseException:
        db.rollback()
        raise
    return sha


def run(db,dirpath,key,*,send,clock):
    """Dependency injection for offline tests; CLI always uses real_clock/transport."""
    now=clock()
    state(db,now,2)
    need(attempt_count(db)==0,"APPROVAL_ALREADY_USED")
    # Exclusive durable marker deliberately forbids automatic recovery/retry.
    dirpath.mkdir(mode=0o700,parents=False,exist_ok=False)
    write_once(dirpath/"approval.json",{"approval_ref":APPROVAL_REF,"approval_sha":APPROVAL_SHA,
               "plan_ref":PLAN_REF,"plan":p.plan(),"owner_authorized_attempts":2,
               "started_utc":timestamp(now)})
    probe_at=clock()
    aid=reserve(db,p.PROBE,probe_at,0)
    before_send=clock()
    p.plan_time(timestamp(before_send))
    need(before_send>=probe_at,"CLOCK_MOVED_BACKWARDS")
    status,headers,raw=send(p.PROBE,key)
    observed=clock()
    q=None
    decision="ACCEPTED"
    try:
        need(type(status) is int and status==200,"PROBE_HTTP_STOP")
        need(isinstance(raw,bytes) and len(raw)<=MAX_BODY,"PROBE_BODY_TOO_LARGE")
        p.plan_time(timestamp(observed))
        need(observed>=probe_at,"CLOCK_MOVED_BACKWARDS")
        q=quota(headers,observed)
    except c.Rejected as exc:
        decision=str(exc)
    sha=record(db,aid,p.PROBE,status,raw,observed,q,decision,False,DIRNAME+"/probe.json")
    write_once(dirpath/"probe.json",{"attempt_id":aid,"http":status,"decision":decision,
               "started_utc":timestamp(probe_at),"observed_utc":timestamp(observed),
               "body_sha256":sha,"body_bytes_read":len(raw),
               "body_complete":bool(status and len(raw)<=MAX_BODY),
               "quota":q,"safe_headers":safe_headers(headers)})
    need(decision=="ACCEPTED","PROBE_REVIEW_REQUIRED")
    now=clock()
    s=state(db,now,1)
    p.check_probe(status=status,headers=headers,observed_utc=timestamp(observed),as_of=timestamp(now),
                  day=s["POL_LOCAL_UTC_DAY_RESERVATIONS"],minute=s["POL_LOCAL_ROLLING_MINUTE_RESERVATIONS"],
                  pending_attempts=s["POL_LOCAL_PENDING_ATTEMPTS"],pending_probes=s["POL_LOCAL_PENDING_PROBES"])
    endpoint=p.plan()["list_path"]
    aid=reserve(db,endpoint,now,1)
    before_send=clock()
    p.plan_time(timestamp(before_send))
    need(before_send>=now,"CLOCK_MOVED_BACKWARDS")
    need(all(item["reset"]>before_send.timestamp() and item["remaining"]>0
             for item in q.values()),"PROBE_EXPIRED_BEFORE_SEND")
    list_status,list_headers,list_raw=send(endpoint,key)
    list_at=clock()
    result=None
    list_q=None
    decision="ACCEPTED"
    try:
        need(type(list_status) is int and list_status==200,"LIST_HTTP_STOP")
        need(isinstance(list_raw,bytes) and len(list_raw)<=MAX_BODY,"LIST_BODY_TOO_LARGE")
        need(list_at>=now,"CLOCK_MOVED_BACKWARDS")
        list_q=quota(list_headers,list_at)
        # Within the unchanged daily/minute quota window a successful call must
        # consume capacity. Never infer more budget from an inconsistent header.
        for w in ("day","minute"):
            if list_q[w]["reset"]==q[w]["reset"]:
                need(list_q[w]["remaining"]<q[w]["remaining"],"QUOTA_DID_NOT_DECREASE")
        safe_payload(list_raw)
        result=p.classify_listing(raw=list_raw,expected_sha=digest(list_raw),status=list_status,
                                  headers=list_headers,observed_utc=timestamp(list_at),as_of=timestamp(clock()))
    except c.Rejected as exc:
        decision=str(exc)
    sha=record(db,aid,endpoint,list_status,list_raw,list_at,list_q,decision,
               decision=="ACCEPTED",DIRNAME+"/list.json")
    summary={"attempt_id":aid,"http":list_status,"decision":decision,"body_sha256":sha,
             "body_bytes_read":len(list_raw),"body_complete":bool(list_status and len(list_raw)<=MAX_BODY),
             "started_utc":timestamp(now),"observed_utc":timestamp(list_at),
             "quota":list_q,"safe_headers":safe_headers(list_headers)}
    if result is not None:
        summary["status"]=result["status"]
        candidate=result["candidate"]
        if candidate is not None:
            f=candidate.fixture
            summary["candidate"]={"match_id":f.match_id,"kickoff_utc":timestamp(f.kickoff),
                                  "cutoff_utc":timestamp(f.cutoff),"home":f.home,"away":f.away}
    write_once(dirpath/"list.json",summary)
    need(decision=="ACCEPTED","LIST_REVIEW_REQUIRED")
    return {"POL_PHASE_A_STATUS":result["status"],"POL_PHASE_A_CANDIDATE":summary.get("candidate"),
            "POL_PHASE_A_ATTEMPTS":attempt_count(db),"POL_PHASE_A_LIST_SHA256":sha,
            "POL_PHASE_A_PROVIDER_DAY_REMAINING":list_q["day"]["remaining"],
            "POL_PHASE_A_PROVIDER_MINUTE_REMAINING":list_q["minute"]["remaining"],
            "POL_PHASE_A_NO_FREEZE_NO_SETTLEMENT":True}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--approved-phase-a",required=True)
    arg=parser.parse_args()
    need(arg.approved_phase_a==APPROVAL_REF,"OWNER_APPROVAL_REF_REQUIRED")
    store=Path.home()/"KB3/private/soccer-data"
    with account(store) as db:
        try:
            result=run(db,store/DIRNAME,bound_key(db,store.parent/"soccer-data.key"),
                       send=transport,clock=real_clock)
        except (c.Rejected,pre.Stop,OSError,sqlite3.Error) as exc:
            code=str(exc) if isinstance(exc,(c.Rejected,pre.Stop)) else type(exc).__name__
            print("POL_PHASE_A_STOP",code)
            print("POL_PHASE_A_ATTEMPTS",attempt_count(db))
            raise SystemExit(1) from None
        for k,v in result.items():
            print(k,canonical(v) if isinstance(v,dict) else v)


if __name__=="__main__":
    try:
        main()
    except c.Rejected as exc:
        raise SystemExit("POL_PHASE_A_STOP "+str(exc)) from None
