"""T15.3L: one-use exact K suffix, scoped fresh diagnostic quota check."""
import argparse
from collections import Counter
from contextlib import closing
from pathlib import Path
import sqlite3
import time

import re
import http.client
import socket
import ssl
import kb3_t15_3k_pol_probe_stop_plan as planner
j=planner.j
h=planner.h
d=h.d
e,a,p,b,schema,c=h.e,h.a,h.p,h.b,h.schema,h.c
pilot=h.pilot
need=schema.require
sha=p.sha
PLAN_SHA="118d998cba806318b5cd913c545b360e740af902aecb9b5cb6358281f664896a"
PLAN_REF="a253779a2f95c75eae310ac9cd94b930dfb79189"
CAP=296
BATCH=25
BATCHES=12
DIRNAME="t15-3l-pol-oldest-suffix-20261227"
EXPECTED_FIELDS=(0,282,284)
SIZES=[25]*11+[9]
DETAILS=284
APPROVAL={"owner_approval":"2026-12-27: Zatwierdzam T15.3L, maksymalnie 296 nowych zapytań, łączny budżet 318 prób oraz ograniczoną procedurę diagnostycznego wznowienia.",
          "scope":"T15.3L exact 284 untouched POL 2023/24 details and 12 probes; one scoped fresh diagnostic probe; no retry",
          "plan_ref":PLAN_REF,"plan_sha256":PLAN_SHA,"max_http_attempts":CAP,"cumulative_http_cap":318}
APPROVAL_SHA=sha(APPROVAL)

# Use the same host, HTTP method, timeout, headers, response body cap and
# verified TLS context as the pinned original transport. Never retry.
STAGES={"CONNECTION_SETUP","DNS","DNS_TCP_CONNECT","TLS_HANDSHAKE","REQUEST_SEND","RESPONSE_HEADERS","RESPONSE_BODY"}
ERROR_TYPES={"gaierror","TimeoutError","ConnectionRefusedError","ConnectionResetError",
             "ConnectionAbortedError","BrokenPipeError","SSLCertVerificationError",
             "SSLError","SSLEOFError","SSLZeroReturnError","RemoteDisconnected",
             "BadStatusLine","LineTooLong","IncompleteRead","HTTPException","OSError"}
DIAG_FILE="transport-stop.json"

class StageConnection(http.client.HTTPSConnection):
    def connect(self):
        # No proxy/tunnel is configured; one direct socket and one verified TLS
        # handshake. Retain the stdlib context and SNI/hostname verification.
        self.diagnostic_stage="DNS_TCP_CONNECT"
        http.client.HTTPConnection.connect(self)
        self.diagnostic_stage="TLS_HANDSHAKE"
        self.sock=self._context.wrap_socket(self.sock,server_hostname=self.host)

class DiagnosticTransport:
    def __init__(self,connection_factory=StageConnection):
        self.factory=connection_factory
        self.last_failure=None

    def __call__(self,endpoint,key):
        self.last_failure=None
        stage="CONNECTION_SETUP";conn=None
        try:
            conn=self.factory(c.HOST,timeout=20)
            stage="DNS_TCP_CONNECT"
            conn.connect()
            # Disable implicit reconnect after explicit connection.
            conn.auto_open=0
            stage="REQUEST_SEND"
            conn.request("GET",endpoint,headers={"X-Api-Key":key,"Accept":"application/json"})
            stage="RESPONSE_HEADERS"
            response=conn.getresponse()
            stage="RESPONSE_BODY"
            raw=response.read(c.MAX_BODY+1)
            return response.status,response.getheaders(),raw
        except (OSError,http.client.HTTPException) as exc:
            if stage=="DNS_TCP_CONNECT":
                stage=getattr(conn,"diagnostic_stage","DNS_TCP_CONNECT")
                if isinstance(exc,socket.gaierror):stage="DNS"
            if stage not in STAGES:stage="DNS_TCP_CONNECT"
            kind=type(exc).__name__
            if kind not in ERROR_TYPES:
                kind="OSError" if isinstance(exc,OSError) else "HTTPException"
            number=getattr(exc,"errno",None)
            if type(number) is not int or not -65535<=number<=65535:number=None
            self.last_failure={"stage":stage,"exception_class":kind,"errno":number}
            # Never include exception text, URLs, request/response fields or key.
            print("T15_3L_EXEC_TRANSPORT_STOP_STAGE",stage,"EXCEPTION",kind,
                  "ERRNO",number if number is not None else "NONE",flush=True)
            return 0,[],b""
        finally:
            if conn is not None:
                try:conn.close()
                except OSError:pass

def validate_diagnostic(diag):
    need(set(diag)=={"stage","exception_class","errno"} and diag["stage"] in STAGES
         and diag["exception_class"] in ERROR_TYPES and
         (diag["errno"] is None or type(diag["errno"]) is int and -65535<=diag["errno"]<=65535),
         "TRANSPORT_DIAGNOSTIC_INVALID")

def save_diagnostic(db,directory,aid,details):
    validate_diagnostic(details)
    row=arows(db)[-1]
    need(row[0]==aid and row[3] is not None and row[4:6]==(0,"HTTP_STOP")
         and row[6:9]==(None,None,None) and row[9]==c.digest(b""),
         "TRANSPORT_DIAGNOSTIC_RECEIPT_MISMATCH")
    pilot.write_once(directory/DIAG_FILE,{"approval_sha":APPROVAL_SHA,
                      "attempt_id":aid,"receipt_id":row[3],"diagnostic":details})

def read_diagnostic(db,directory):
    path=directory/DIAG_FILE
    if not path.exists() and not path.is_symlink():return None
    raw,_=c.private_file(path);saved=schema.obj(schema.decode(raw))
    need(set(saved)=={"approval_sha","attempt_id","receipt_id","diagnostic"}
         and saved["approval_sha"]==APPROVAL_SHA,"TRANSPORT_DIAGNOSTIC_MARKER_DRIFT")
    rows=arows(db)
    need(bool(rows) and rows[-1][0]==saved["attempt_id"] and rows[-1][3]==saved["receipt_id"]
         and rows[-1][4:6]==(0,"HTTP_STOP") and rows[-1][6:9]==(None,None,None)
         and rows[-1][9]==c.digest(b""),"TRANSPORT_DIAGNOSTIC_RECEIPT_MISMATCH")
    diag=schema.obj(saved["diagnostic"]);validate_diagnostic(diag);return diag

def bounds():
    result=[];start=0
    for size in SIZES:
        end=start+size+1
        result.append((start,end));start=end
    need(start==CAP and len(result)==BATCHES,"BATCH_LAYOUT_CHANGED")
    return result

def validate(plan):
    need(sha(plan)==PLAN_SHA and plan["schema"]=="kb3.t15.3k.pol.untouched-oldest-suffix.proposal.v1"
         and plan["scope"]=="POL" and plan["season"]==h.planner.TARGET
         and plan["selection"]=="EXACT_UNTOUCHED_H_J_SUFFIX_CHRONOLOGICAL"
         and plan["batch_detail_sizes"]==SIZES and plan["max_http_attempts"]==CAP
         and plan["hard_cap_http"]==CAP and plan["batch_detail_cap"]==BATCH
         and plan["probe"]==pilot.PROBE and plan["no_retry"] is True
         and plan["no_stats"] is True and plan["no_lineups"] is True and plan["pit_certified"] is False
         and plan["requires_separate_owner_guard_review_and_approval"] is True
         and plan["requires_scoped_diagnostic_transport_before_details"] is True
         and plan["previous_attempts"]==22 and plan["original_total_cap"]==317
         and plan["proposed_cumulative_cap"]==318==22+CAP
         and plan["additional_over_original_cap"]==1,"APPROVED_PLAN_CHANGED")
    ts=plan["targets"];source=plan["source_anchor"];ex=source["failed_probe"];he=source["prior_anchor"]["excluded"]
    ids=[t["fixture"]["id"] for t in ts]
    need(len(ts)==DETAILS and len(set(ids))==DETAILS
         and source["plan_sha256"]==j.PLAN_SHA and source["approval_sha256"]==j.APPROVAL_SHA
         and len(source["reviewed_exclusions"])==8 and len(source["prior_anchor"]["accepted_receipts"])==20
         and ex["status"]==0 and ex["decision"]=="HTTP_STOP" and ex["sha256"]==c.digest(b"")
         and ex["disposition"]=="UNCONFIRMED_PROBE_NO_RETRY_NO_RECONSTRUCTION"
         and ex["endpoint"]==pilot.PROBE and ex["attempt_id"]>he["attempt_id"]
         and he["endpoint"] not in [t["endpoint"] for t in ts]
         and re.fullmatch("[0-9a-f]{64}",plan["inventory_sha256"]),"APPROVED_TARGETS_CHANGED")
    need(ts==sorted(ts,key=lambda t:(schema.utc(t["fixture"]["kickoff_utc"]),t["fixture"]["id"])),
         "CHRONOLOGICAL_ORDER_CHANGED")
    for t in ts:
        f=t["fixture"]
        schema.native(f["id"],"match");schema.native(t["season_id"],"season")
        need(f["season"]==h.planner.TARGET and t["endpoint"]=="/v1/matches/"+f["id"]
             and set(t["period_sum_available"])==set(a.FIELDS)
             and all(type(v) is bool for v in t["period_sum_available"].values())
             and any(t["period_sum_available"].values())
             and isinstance(t["stats_sha256"],str) and re.fullmatch("[0-9a-f]{64}",t["stats_sha256"]),
             "APPROVED_ENDPOINT_CHANGED")
    need(tuple(sum(t["period_sum_available"][f] for t in ts) for f in a.FIELDS)==EXPECTED_FIELDS,
         "APPROVED_FIELD_COUNTS_CHANGED")
    sequence=[];offset=0
    for n in SIZES:
        sequence.extend([None,*ts[offset:offset+n]])
        offset+=n
    need(offset==DETAILS and len(sequence)==CAP,"APPROVED_HTTP_CAP_CHANGED")
    return sequence

def endpoint(t):return pilot.PROBE if t is None else t["endpoint"]

def arows(db):
    return db.execute("""
        SELECT a.id,a.endpoint,a.started,r.id,r.status,r.decision,r.quota,
               r.raw_sha,r.observed_utc,r.sha,r.origin,r.endpoint,r.recorded_utc
        FROM attempts a LEFT JOIN receipts r ON r.request_id=a.id
        WHERE a.approval_sha=? ORDER BY a.id
    """,(APPROVAL_SHA,)).fetchall()

def used(db):return db.execute("SELECT COUNT(*) FROM attempts WHERE approval_sha=?",(APPROVAL_SHA,)).fetchone()[0]

def immutable_anchor(db,plan,store,now,strict):
    bad,source,jp,hp,ha,fp,fr=planner.anchor(db,store,now,strict)
    need(sha(source)==sha(plan["source_anchor"]) and jp["targets"]==plan["targets"]
         and hp["targets"][20:]==plan["targets"] and len(bad)==8,"T15_3K_SOURCE_ANCHOR_DRIFT")
    return bad,jp,hp,ha,fp,fr

def initial_guard(db,plan,epoch,bad):
    # This exception is available only for the first reservation in L.
    # The historic unresolved HTTP0 row is never modified.
    ex=plan["source_anchor"]["failed_probe"]
    last=j.arows(db)[-1]
    state=b.pre.preflight(db,pilot.now_utc(epoch))
    need(used(db)==0 and db.execute("SELECT MAX(id) FROM attempts").fetchone()[0]==ex["attempt_id"]
         and last[0]==ex["attempt_id"] and last[1]==ex["endpoint"] and last[3]==ex["receipt_id"]
         and last[4:6]==(0,"HTTP_STOP") and last[6:9]==(None,None,None)
         and last[9]==ex["sha256"] and last[10:12]==("LIVE_GET",ex["endpoint"])
         and last[12]==ex["recorded_utc"] and state["POL_LOCAL_ACCOUNT_BINDING_PRESENT"]
         and state["POL_LOCAL_PENDING_ATTEMPTS"]==state["POL_LOCAL_PENDING_PROBES"]==0
         and state["POL_LOCAL_LATEST_ATTEMPT_HTTP"]==0 and state["POL_LOCAL_LATEST_PROBE_HTTP"]==200,
         "SCOPED_RECOVERY_ACCOUNT_STOP")
    need(state["POL_LOCAL_UTC_DAY_CAP"]==800 and state["POL_LOCAL_ROLLING_MINUTE_CAP"]==30
         and state["POL_LOCAL_UTC_DAY_RESERVATIONS"]+CAP<=800
         and state["POL_LOCAL_ROLLING_MINUTE_RESERVATIONS"]+SIZES[0]+1<=30,"LOCAL_QUOTA_STOP")
    need(len(bad)==8 and b.auto.unresolved_attempts(db)==bad and not b.auto.unresolved_probes(db),
         "OTHER_UNRESOLVED_HISTORY_REVIEW_REQUIRED")

def audit_receipts(db,plan):
    seq=validate(plan);rows=arows(db)
    need(len(rows)<=CAP and [r[1] for r in rows]==[endpoint(t) for t in seq[:len(rows)]],
         "AUDIT_ENDPOINT_DRIFT")
    accepted=[];q=None;probes=0;good=0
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
        q=newq;good+=1
        t=seq[i]
        if t is None:
            need(r[7] is None,"PROBE_BODY_RETAINED")
            probes+=1;continue
        saved=b.b0.receipt(db,r[1])
        need(saved is not None and db.execute("SELECT receipt_id FROM checkpoints WHERE endpoint=?",
             (r[1],)).fetchone()==(r[3],) and p.raw_sha(db,r[1])==r[7]==r[9],"DETAIL_RECEIPT_DRIFT")
        req=e.request(db,t,observed,False)
        need(saved[1]=={"fixture":t["fixture"]} and schema.fixture(schema.obj(saved[0]["data"]),
             req.season,req.season_id,observed)==t["fixture"],"DETAIL_NORMALIZED_DRIFT")
        need(a.observation_ok(saved,t["fixture"],pilot.now_utc(observed)),"DETAIL_CLOCK_INVALID")
        shape,rid=a.referee_shape(schema.obj(saved[0]["data"]))
        need(shape in ("ID","MISSING","NAME_OR_TEXT_ONLY"),"UNRECOGNIZED_REFEREE_SHAPE")
        accepted.append({"shape":shape,"ref_id":rid,"fields":t["period_sum_available"]})
    complete=len(rows)==good==CAP and len(accepted)==DETAILS and probes==BATCHES
    return {"status":"COMPLETE" if complete else "INCOMPLETE_REVIEW_REQUIRED",
            "attempts":len(rows),"accepted":accepted,"probes":probes,
            "completed_batches":sum(end<=good for _,end in bounds()),"plan_sha256":sha(plan),"quota":q,
            "last_http":rows[-1][4] if rows else None,
            "last_accepted":bool(rows and rows[-1][4:6]==(200,"ACCEPTED"))}

def full_day_guard(db,now,remaining):
    state=b.pre.preflight(db,now)
    need(state["POL_LOCAL_UTC_DAY_CAP"]==800 and state["POL_LOCAL_ROLLING_MINUTE_CAP"]==30
         and state["POL_LOCAL_UTC_DAY_RESERVATIONS"]+remaining<=800,"FULL_PLAN_LOCAL_DAY_HEADROOM_STOP")

def provider_guard(q,epoch,remaining_batch,remaining_total):
    pilot.quota_valid(q,epoch,remaining_batch)
    need(q["day"]["remaining"]>=remaining_total,"FULL_PLAN_PROVIDER_DAY_HEADROOM_STOP")

def reserve(db,plan,seq,i,epoch,prior,bad):
    need(0<=i<CAP and len(seq)==CAP,"ATTEMPT_CAP")
    start,end=next((start,end) for start,end in bounds() if start<=i<end)
    pos=i-start;remaining=end-i
    db.execute("BEGIN IMMEDIATE")
    try:
        previous=arows(db)
        need(len(previous)==i and [r[1] for r in previous]==[endpoint(t) for t in seq[:i]]
             and all(r[4:6]==(200,"ACCEPTED") and r[6] for r in previous),
             "APPROVAL_PREFIX_CHANGED")
        if i==0:initial_guard(db,plan,epoch,bad)
        else:a.check_local(db,pilot.now_utc(epoch),remaining,bad)
        full_day_guard(db,pilot.now_utc(epoch),CAP-i)
        e.old.check_pins(db,plan["source_anchor"])
        t=seq[i]
        if pos:
            need(t is not None and prior is not None and schema.decode(previous[-1][6])==prior,
                 "PREVIOUS_RECEIPT_REQUIRED")
            provider_guard(prior,epoch,remaining,CAP-i)
            e.request(db,t,epoch,True)
        else:
            need(t is None and prior is None,"BATCH_PROBE_REQUIRED")
            need(all(not p.was_seen(db,target["endpoint"]) for target in seq[i+1:end]),
                 "DETAIL_ALREADY_OBSERVED")
        aid=db.execute("INSERT INTO attempts(endpoint,started,approval_sha) VALUES(?,?,?)",
                       (endpoint(t),epoch,APPROVAL_SHA)).lastrowid
        db.commit()
        return aid
    except BaseException:
        db.rollback();raise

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
            need(db.execute("SELECT body FROM raw WHERE sha=?",(digest,)).fetchone()==(raw,),"RAW_SHA_COLLISION")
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
        db.rollback();raise

def run_batch(db,plan,seq,batch,key,bad,*,send,clock,directory):
    need(0<=batch<BATCHES,"BATCH_INDEX_CHANGED")
    start,end=bounds()[batch]
    need(used(db)==start,"BATCH_PREFIX_CHANGED")
    # Full target/source validation before timing the quota reservation.
    for target in seq[start+1:end]:
        e.request(db,target,clock(),True)
    prior=None
    rows=arows(db)
    probe_prior=schema.decode(rows[-1][6]) if rows else None
    for i in range(start,end):
        t=seq[i];ep=endpoint(t);started=clock()
        req=e.request(db,t,started,True) if t is not None else None
        aid=reserve(db,plan,seq,i,started,prior,bad)
        before=clock()
        need(before>=started and before-started<=5 and c.day_window(before)==c.day_window(started),
             "RESERVATION_EXPIRED_BEFORE_SEND")
        if i>start:provider_guard(prior,before,end-i,CAP-i)
        status,headers,raw=send(ep,key)
        observed=clock()
        q,decision,normalized,_=pilot.classify(db,ep,req,status,headers,raw,key,observed,
                                                       prior if i>start else probe_prior,started)
        record(db,aid,ep,status,raw,observed,q,decision,normalized,c.retry_deadline(headers,observed))
        if status==0 and isinstance(send,DiagnosticTransport) and send.last_failure is not None:
            save_diagnostic(db,directory,aid,send.last_failure)
        need(decision=="ACCEPTED",decision)
        prior=q
        if i+1<end:provider_guard(prior,clock(),end-i-1,CAP-i-1)
    need(used(db)==end,"BATCH_ATTEMPTS_DRIFT")
    return prior

def marker_plan(store,directory):
    c.verify_private_dir(store);c.verify_private_dir(directory)
    raw,_=c.private_file(directory/"approval.json")
    m=schema.obj(schema.decode(raw))
    need(m["approval"]==APPROVAL and m["approval_sha"]==APPROVAL_SHA
         and m["plan_sha256"]==sha(m["plan"])==PLAN_SHA,"APPROVAL_MARKER_MISMATCH")
    validate(m["plan"]);return m["plan"]

def run(store,directory,*,send,clock,sleep,account=pilot.account):
    # The durable marker makes the entire phase one-use. No resume/retry on
    # interruption; an independent read-only audit can recover completed prefix.
    with account(store) as db:
        need(not directory.exists() and not directory.is_symlink() and used(db)==0,"APPROVAL_ALREADY_USED")
        db.execute("BEGIN")
        try:
            _,plan,_,day_ok,first_ok,prereq=planner.make_plan(db,store,pilot.now_utc(clock()))
            seq=validate(plan)
            need(day_ok and first_ok and prereq,"SCOPED_RECOVERY_PREREQUISITES_STOP")
            bad,jp,hp,ha,fp,fr=immutable_anchor(db,plan,store,pilot.now_utc(clock()),True)
            initial_guard(db,plan,clock(),bad)
            pilot.bound_key(db,store.parent/"soccer-data.key")
            db.commit()
        except BaseException:
            db.rollback();raise
        directory.mkdir(mode=0o700,exist_ok=False)
        pilot.write_once(directory/"approval.json",{"approval":APPROVAL,"approval_sha":APPROVAL_SHA,
                         "plan":plan,"plan_sha256":sha(plan),"started_utc":schema.stamp(clock())})
        print("T15_3L_EXEC_BOUND_PLAN_SHA256",sha(plan),flush=True)
        print("T15_3L_EXEC_BOUND_HTTP_CAP",CAP,flush=True)
        print("T15_3L_EXEC_BOUND_CUMULATIVE_CAP",318,flush=True)
    for batch,(start,end) in enumerate(bounds()):
        # Wait outside the shared lock so unrelated existing processes can run.
        # A fresh probe is obligatory at every boundary; never reuse an expired
        # provider window or reserve more than the ordinary local allowance.
        if batch:sleep(65)
        with account(store) as db:
            need(sha(marker_plan(store,directory))==sha(plan),"APPROVAL_MARKER_DRIFT")
            bad,jp,hp,ha,fp,fr=immutable_anchor(db,plan,store,pilot.now_utc(clock()),True)
            out=audit_receipts(db,plan)
            need(out["attempts"]==start and out["completed_batches"]==batch
                 and len(out["accepted"])==sum(SIZES[:batch]),"BATCH_PRIOR_AUDIT_STOP")
            by,_,_,_=a.make_plan(db,pilot.now_utc(clock()),bad)
            verify_inventory(by,plan,out["accepted"],jp,hp,ha,fp,fr)
            if start==0:initial_guard(db,plan,clock(),bad)
            else:a.check_local(db,pilot.now_utc(clock()),end-start,bad)
            full_day_guard(db,pilot.now_utc(clock()),CAP-start)
            key=pilot.bound_key(db,store.parent/"soccer-data.key")
            print("T15_3L_EXEC_BATCH_START",batch+1,BATCHES,flush=True)
            run_batch(db,plan,seq,batch,key,bad,send=send,clock=clock,directory=directory)
            print("T15_3L_EXEC_BATCH_COMPLETE",batch+1,BATCHES,"ATTEMPTS",used(db),flush=True)
    return read_audit(store,directory,clock=clock)

def verify_inventory(by,plan,accepted,jp,hp,ha,fp,fr):
    # Reconstruct the exact pre-L inventory from the audited accepted prefix.
    # Check before each batch and at completion, so unrelated drift stops intake.
    targets={t["fixture"]["id"]:(t,r) for t,r in zip(plan["targets"],accepted)}
    need(len(targets)==len(accepted)<=DETAILS and set(by)==set(h.planner.EXPECTED)
         and all(len(rows)==306 for rows in by.values()),"FINAL_INVENTORY_INCOMPLETE")
    original={};seen=set();ids=set()
    for season,rows in by.items():
        restored=[]
        for r in rows:
            mid=r["target"]["fixture"]["id"]
            need(mid not in ids and r["target"]["fixture"]["season"]==season,"FINAL_INVENTORY_SCOPE_DRIFT")
            ids.add(mid)
            if mid in targets:
                t,result=targets[mid]
                need(season==h.planner.TARGET and r["target"]==t and r["detail_cached"]
                     and not r["prior_detail_history"] and not r["ref_conflict"] and not r["eligible"]
                     and r["stats_accepted"] and r["stats_ok"] and r["ref_id"]==result["ref_id"],
                     "FINAL_TARGET_INVENTORY_DRIFT")
                r=dict(r,detail_cached=False,ref_id=None,eligible=True)
                seen.add(mid)
            restored.append(r)
        original[season]=sorted(restored,key=lambda r:r["target"]["fixture"]["id"])
    need(seen==set(targets) and sha(original)==plan["inventory_sha256"],
         "NON_TARGET_INVENTORY_DRIFT_REVIEW_REQUIRED")
    # Verify the exact pre-L snapshot, then restore K/J/H accepted prefix
    # to prove the earlier G/F inventory without writing to the ledger.
    j.verify_inventory(original,jp,[],hp,ha,fp,fr)

def read_audit(store,directory,*,clock=time.time):
    plan=marker_plan(store,directory)
    path=store/"history.sqlite";pilot.secure_db_file(path)
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)) as db:
        db.execute("PRAGMA query_only=ON");db.execute("BEGIN")
        bad,jp,hp,ha,fp,fr=immutable_anchor(db,plan,store,pilot.now_utc(clock()),False)
        e.old.check_pins(db,plan["source_anchor"])
        out=audit_receipts(db,plan)
        history_exact=b.auto.unresolved_attempts(db)==bad and not b.auto.unresolved_probes(db)
        out["history_exact"]=history_exact
        out["transport_diagnostic"]=read_diagnostic(db,directory)
        if out["status"]=="COMPLETE" and history_exact:
            by,_,_,_=a.make_plan(db,pilot.now_utc(clock()),bad)
            verify_inventory(by,plan,out["accepted"],jp,hp,ha,fp,fr)
            out["whole_profile"]={}
            for s,rows in [*by.items(),("TOTAL",[r for group in by.values() for r in group])]:
                n,distinct,supp=a.profile_summary(rows)
                out["whole_profile"][s]={"fixtures":n["FIXTURES"],"ref_id":n["REF_ID_KNOWN"],
                                         "distinct":distinct,"support":supp}
        else:out["whole_profile"]=None
        if not history_exact and out["status"]=="COMPLETE":
            out["status"]="COMPLETE_RECEIPTS_HISTORY_REVIEW_REQUIRED"
        return out

def report(out):
    rows=out["accepted"]
    print("T15_3L_EXEC_STATUS",out["status"])
    print("T15_3L_EXEC_PLAN_SHA256",out["plan_sha256"])
    print("T15_3L_EXEC_ATTEMPTS",out["attempts"])
    print("T15_3L_EXEC_ACCEPTED_PROBES",out["probes"])
    print("T15_3L_EXEC_COMPLETED_BATCHES",out["completed_batches"])
    print("T15_3L_EXEC_ACCEPTED_DETAILS",len(rows))
    for label,group in (("NEW",rows),):
        print("T15_3L_EXEC_"+label+"_DETAILS",len(group))
        for shape in ("ID","MISSING","NAME_OR_TEXT_ONLY"):
            print("T15_3L_EXEC_"+label+"_REFEREE_"+shape,sum(r["shape"]==shape for r in group))
        print("T15_3L_EXEC_"+label+"_DISTINCT_REFEREES",len({r["ref_id"] for r in group if r["ref_id"] is not None}))
        print("T15_3L_EXEC_"+label+"_SUPPORT FIELD PAIRS DISTINCT AT_LEAST2 AT_LEAST5 AT_LEAST10")
        for f,values in zip(a.FIELDS,d.support(group)):print(f,*values)
    for s,entry in (out["whole_profile"] or {}).items():
        print("T15_3L_EXEC_PROFILE",s,"FIXTURES",entry["fixtures"],"REF_ID",entry["ref_id"],"DISTINCT",entry["distinct"])
        for f,values in entry["support"].items():print(s,f,*values)
    for w in ("day","minute"):
        print("T15_3L_EXEC_PROVIDER_"+w.upper()+"_REMAINING_LAST_RECEIPT",
              out["quota"][w]["remaining"] if out["quota"] else "UNKNOWN")
    print("T15_3L_EXEC_LAST_HTTP",out["last_http"])
    print("T15_3L_EXEC_REVIEWED_HISTORY_EXACT",out["history_exact"])
    print("T15_3L_EXEC_FINAL_INVENTORY_EXACT",out["whole_profile"] is not None)
    diag=out["transport_diagnostic"]
    print("T15_3L_EXEC_TRANSPORT_DIAGNOSTIC",diag["stage"] if diag else "NONE",
          diag["exception_class"] if diag else "NONE",
          diag["errno"] if diag and diag["errno"] is not None else "NONE")
    print("T15_3L_EXEC_CUMULATIVE_ATTEMPTS",22+out["attempts"])
    print("T15_3L_EXEC_ORIGINAL_FAILED_DETAIL_RETRIED False")
    print("T15_3L_EXEC_GLOBAL_GUARDS_UNCHANGED True")
    print("T15_3L_EXEC_PREMATCH_ASSIGNMENT_CERTIFIED 0")
    print("T15_3L_EXEC_NO_RETRY_NO_STATS_NO_LINEUPS_NO_TRAINING_NO_PIT_CERTIFICATION True")

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--approved-plan",required=True,choices=[PLAN_SHA])
    parser.add_argument("--audit",action="store_true")
    args=parser.parse_args()
    store=Path.home()/"KB3/private/soccer-data";directory=store/DIRNAME
    try:
        if args.audit:
            out=read_audit(store,directory)
            print("T15_3L_EXEC_READ_ONLY_NO_PROVIDER_CALLS")
        else:out=run(store,directory,send=DiagnosticTransport(),clock=time.time,sleep=time.sleep)
        report(out)
        if out["status"]!="COMPLETE":raise SystemExit(1)
    except (schema.Stop,b.pre.Stop,OSError,sqlite3.Error,ValueError,TypeError,KeyError) as exc:
        print("T15_3L_EXEC_STOP",str(exc) if isinstance(exc,(schema.Stop,b.pre.Stop)) else type(exc).__name__)
        raise SystemExit(1) from None

if __name__=="__main__":main()
