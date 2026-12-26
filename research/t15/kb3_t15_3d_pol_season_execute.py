"""One-use T15.3D exact 275 details / 11 quota probes, audited and fail-closed."""
import argparse
from collections import Counter
from contextlib import closing
from pathlib import Path
import sqlite3
import time

import kb3_t15_3d_pol_season_plan as d

e,a,p,b,schema,c=d.e,d.a,d.p,d.b,d.schema,d.c
pilot=e.pilot
need=schema.require
sha=p.sha
PLAN_SHA="f12fa636aae27e755874bfdc434ccc654e7e88f2ab5e3ad07a0a623457bf00a6"
PLAN_REF="4b0b2da1197a04a86ad48c46b4f6c4f6f5305b0b"
CAP=286
BATCH=25
BATCHES=11
DIRNAME="t15-3d-pol-season-20261226"
EXPECTED_FIELDS=(218,273,275)
APPROVAL={"owner_approval":"2026-12-26: Przejdź do kroku t15.3d. masz zgodę na zapytania. Ustaw tyle zapytań ile faktycznie pomoże wyszkolić model",
          "scope":"T15.3D exact eligible 2025/26 POL details, 275 details and 11 probes, no retry",
          "plan_ref":PLAN_REF,"plan_sha256":PLAN_SHA,"max_http_attempts":CAP}
APPROVAL_SHA=sha(APPROVAL)

def validate(plan):
    need(sha(plan)==PLAN_SHA and plan["schema"]=="kb3.t15.3d.pol.full-eligible-season.v1"
         and plan["scope"]=="POL" and plan["season"]==d.TARGET_SEASON
         and plan["season_size"]==306 and plan["selection"]=="WHOLE_SEASON_NATIVE_ELIGIBLE_CHRONOLOGICAL"
         and plan["batch_detail_sizes"]==[BATCH]*BATCHES and plan["max_http_attempts"]==CAP
         and plan["hard_cap_http"]==CAP and plan["batch_detail_cap"]==BATCH
         and plan["probe"]==pilot.PROBE and plan["no_retry"] is True
         and plan["no_stats"] is True and plan["no_lineups"] is True and plan["pit_certified"] is False,
         "APPROVED_PLAN_CHANGED")
    ts=plan["targets"]
    ids=[t["fixture"]["id"] for t in ts]
    anchor=plan["prior_anchor"]
    need(len(ts)==BATCH*BATCHES==275 and len(set(ids))==275
         and not set(ids)&set(anchor["original_block_ids"])
         and len(anchor["original_block_ids"])==27
         and anchor["plan_sha256"]==e.PLAN_SHA and anchor["approval_sha256"]==e.APPROVAL_SHA
         and len(anchor["reviewed_exclusions"])==6 and len(anchor["receipt_pins"])==11
         and anchor["coverage_sha256"]==plan["coverage_sha256"]
         and anchor["list_pins"]==plan["list_pins"],"APPROVED_TARGETS_CHANGED")
    need(ts==sorted(ts,key=lambda t:(schema.utc(t["fixture"]["kickoff_utc"]),t["fixture"]["id"])),
         "CHRONOLOGICAL_ORDER_CHANGED")
    for t in ts:
        f=t["fixture"]
        schema.native(f["id"],"match");schema.native(t["season_id"],"season")
        need(f["season"]==d.TARGET_SEASON and t["endpoint"]=="/v1/matches/"+f["id"]
             and t["endpoint"]!=anchor["excluded_endpoint"]
             and set(t["period_sum_available"])==set(a.FIELDS)
             and all(type(v) is bool for v in t["period_sum_available"].values())
             and any(t["period_sum_available"].values()),"APPROVED_ENDPOINT_CHANGED")
    need(tuple(sum(t["period_sum_available"][f] for t in ts) for f in a.FIELDS)==EXPECTED_FIELDS,
         "APPROVED_FIELD_COUNTS_CHANGED")
    # None = quota probe, otherwise exact approved target.
    sequence=[]
    for i in range(0,len(ts),BATCH):
        sequence.extend([None,*ts[i:i+BATCH]])
    need(len(sequence)==CAP,"APPROVED_HTTP_CAP_CHANGED")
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
    # Recheck T15.3C marker and original receipts independently; audit of a
    # failed D may have a NEW unresolved row, which must not be hidden.
    directory=store/e.DIRNAME
    c.verify_private_dir(directory)
    raw,_=c.private_file(directory/"approval.json")
    marker=schema.obj(schema.decode(raw))
    cp=marker["plan"]
    need(marker["approval"]==e.APPROVAL and marker["approval_sha"]==e.APPROVAL_SHA
         and marker["plan_sha256"]==e.sha(cp)==e.PLAN_SHA,"T15_3C_MARKER_DRIFT")
    e.validate(cp)
    prior,bad=e.source_anchor(db,cp,store,now)
    e.old.check_pins(db,cp)
    out=e.audit_receipts(db,cp)
    d.verify_owner_out(out,prior["accepted"])
    original=e.original_marker(store)
    anchor={"approval_sha256":e.APPROVAL_SHA,"plan_sha256":e.PLAN_SHA,
            "receipt_pins":[[r[0],r[3],r[9]] for r in e.arows(db)],
            "reviewed_exclusions":bad,"original_block_ids":original["block_match_ids"],
            "coverage_sha256":cp["coverage_sha256"],"list_pins":cp["list_pins"],
            "excluded_endpoint":cp["excluded"]["endpoint"]}
    need(sha(anchor)==sha(plan["prior_anchor"]) and len(bad)==6,"T15_3D_PRIOR_ANCHOR_DRIFT")
    if strict:
        need(b.auto.unresolved_attempts(db)==bad and not b.auto.unresolved_probes(db),
             "OTHER_UNRESOLVED_HISTORY_REVIEW_REQUIRED")
    return bad,prior["accepted"]+out["accepted"]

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
    complete=len(rows)==good==CAP and len(accepted)==275 and probes==11
    return {"status":"COMPLETE" if complete else "INCOMPLETE_REVIEW_REQUIRED",
            "attempts":len(rows),"accepted":accepted,"probes":probes,
            "completed_batches":good//(BATCH+1),"plan_sha256":sha(plan),"quota":q,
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
    pos=i%(BATCH+1);remaining=BATCH+1-pos
    db.execute("BEGIN IMMEDIATE")
    try:
        previous=arows(db)
        need(len(previous)==i and [r[1] for r in previous]==[endpoint(t) for t in seq[:i]]
             and all(r[4:6]==(200,"ACCEPTED") and r[6] for r in previous),
             "APPROVAL_PREFIX_CHANGED")
        a.check_local(db,pilot.now_utc(epoch),remaining,bad)
        full_day_guard(db,pilot.now_utc(epoch),CAP-i)
        e.old.check_pins(db,plan)
        t=seq[i]
        if pos:
            need(t is not None and prior is not None and schema.decode(previous[-1][6])==prior,
                 "PREVIOUS_RECEIPT_REQUIRED")
            provider_guard(prior,epoch,remaining,CAP-i)
            e.request(db,t,epoch,True)
        else:
            need(t is None and prior is None,"BATCH_PROBE_REQUIRED")
            need(all(not p.was_seen(db,target["endpoint"]) for target in seq[i+1:i+BATCH+1]),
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

def run_batch(db,plan,seq,batch,key,bad,*,send,clock):
    start=batch*(BATCH+1);end=start+BATCH+1
    need(0<=batch<BATCHES and used(db)==start,"BATCH_PREFIX_CHANGED")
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
            _,plan,_,day_ok,first_ok=d.make_plan(db,store,pilot.now_utc(clock()))
            seq=validate(plan)
            need(day_ok and first_ok,"PLAN_LOCAL_GUARD_STOP")
            bad,_=immutable_anchor(db,plan,store,pilot.now_utc(clock()),True)
            db.commit()
        except BaseException:
            db.rollback();raise
        directory.mkdir(mode=0o700,exist_ok=False)
        pilot.write_once(directory/"approval.json",{"approval":APPROVAL,"approval_sha":APPROVAL_SHA,
                         "plan":plan,"plan_sha256":sha(plan),"started_utc":schema.stamp(clock())})
        print("T15_3D_EXEC_BOUND_PLAN_SHA256",sha(plan),flush=True)
        print("T15_3D_EXEC_BOUND_HTTP_CAP",CAP,flush=True)
    for batch in range(BATCHES):
        # Wait outside the shared lock so unrelated existing processes can run.
        # A fresh probe is obligatory at every boundary; never reuse an expired
        # provider window or reserve more than the ordinary local allowance.
        if batch:sleep(65)
        with account(store) as db:
            need(sha(marker_plan(store,directory))==sha(plan),"APPROVAL_MARKER_DRIFT")
            bad,_=immutable_anchor(db,plan,store,pilot.now_utc(clock()),True)
            out=audit_receipts(db,plan)
            need(out["attempts"]==batch*(BATCH+1) and out["completed_batches"]==batch
                 and len(out["accepted"])==batch*BATCH,"BATCH_PRIOR_AUDIT_STOP")
            a.check_local(db,pilot.now_utc(clock()),BATCH+1,bad)
            full_day_guard(db,pilot.now_utc(clock()),CAP-batch*(BATCH+1))
            key=pilot.bound_key(db,store.parent/"soccer-data.key")
            print("T15_3D_EXEC_BATCH_START",batch+1,BATCHES,flush=True)
            run_batch(db,plan,seq,batch,key,bad,send=send,clock=clock)
            print("T15_3D_EXEC_BATCH_COMPLETE",batch+1,BATCHES,"ATTEMPTS",used(db),flush=True)
    return read_audit(store,directory,clock=clock)

def read_audit(store,directory,*,clock=time.time):
    plan=marker_plan(store,directory)
    path=store/"history.sqlite";pilot.secure_db_file(path)
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)) as db:
        db.execute("PRAGMA query_only=ON");db.execute("BEGIN")
        bad,prior=immutable_anchor(db,plan,store,pilot.now_utc(clock()),False)
        e.old.check_pins(db,plan)
        out=audit_receipts(db,plan)
        out["prior"]=prior
        history_exact=b.auto.unresolved_attempts(db)==bad and not b.auto.unresolved_probes(db)
        out["history_exact"]=history_exact
        if out["status"]=="COMPLETE" and history_exact:
            by,_,_,_=a.make_plan(db,pilot.now_utc(clock()),bad)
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
    print("T15_3D_EXEC_STATUS",out["status"])
    print("T15_3D_EXEC_PLAN_SHA256",out["plan_sha256"])
    print("T15_3D_EXEC_ATTEMPTS",out["attempts"])
    print("T15_3D_EXEC_ACCEPTED_PROBES",out["probes"])
    print("T15_3D_EXEC_COMPLETED_BATCHES",out["completed_batches"])
    print("T15_3D_EXEC_ACCEPTED_DETAILS",len(rows))
    for label,group in (("NEW",rows),("T15_3BCD_COMBINED",out["prior"]+rows)):
        print("T15_3D_EXEC_"+label+"_DETAILS",len(group))
        for shape in ("ID","MISSING","NAME_OR_TEXT_ONLY"):
            print("T15_3D_EXEC_"+label+"_REFEREE_"+shape,sum(r["shape"]==shape for r in group))
        print("T15_3D_EXEC_"+label+"_DISTINCT_REFEREES",len({r["ref_id"] for r in group if r["ref_id"] is not None}))
        print("T15_3D_EXEC_"+label+"_SUPPORT FIELD PAIRS DISTINCT AT_LEAST2 AT_LEAST5 AT_LEAST10")
        for f,values in zip(a.FIELDS,d.support(group)):print(f,*values)
    for s,entry in (out["whole_profile"] or {}).items():
        print("T15_3D_EXEC_PROFILE",s,"FIXTURES",entry["fixtures"],"REF_ID",entry["ref_id"],"DISTINCT",entry["distinct"])
        for f,values in entry["support"].items():print(s,f,*values)
    for w in ("day","minute"):
        print("T15_3D_EXEC_PROVIDER_"+w.upper()+"_REMAINING_LAST_RECEIPT",
              out["quota"][w]["remaining"] if out["quota"] else "UNKNOWN")
    print("T15_3D_EXEC_LAST_HTTP",out["last_http"])
    print("T15_3D_EXEC_REVIEWED_HISTORY_EXACT",out["history_exact"])
    print("T15_3D_EXEC_GLOBAL_GUARDS_UNCHANGED True")
    print("T15_3D_EXEC_PREMATCH_ASSIGNMENT_CERTIFIED 0")
    print("T15_3D_EXEC_NO_RETRY_NO_STATS_NO_LINEUPS_NO_TRAINING_NO_PIT_CERTIFICATION True")

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--approved-plan",required=True,choices=[PLAN_SHA])
    parser.add_argument("--audit",action="store_true")
    args=parser.parse_args()
    store=Path.home()/"KB3/private/soccer-data";directory=store/DIRNAME
    try:
        if args.audit:
            out=read_audit(store,directory)
            print("T15_3D_EXEC_READ_ONLY_NO_PROVIDER_CALLS")
        else:out=run(store,directory,send=c.transport,clock=time.time,sleep=time.sleep)
        report(out)
        if out["status"]!="COMPLETE":raise SystemExit(1)
    except (schema.Stop,b.pre.Stop,OSError,sqlite3.Error,ValueError,TypeError,KeyError) as exc:
        print("T15_3D_EXEC_STOP",str(exc) if isinstance(exc,(schema.Stop,b.pre.Stop)) else type(exc).__name__)
        raise SystemExit(1) from None

if __name__=="__main__":main()
