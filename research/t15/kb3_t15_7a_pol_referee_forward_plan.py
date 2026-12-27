"""T15.7A: read-only discovery reuse and pure prospective referee contract.

No transport, key, API reservation, private write, actual freeze or fit.
The in-memory validation types do NOT authenticate caller clocks/receipts.
Future live capture needs a separate authorized, shared-ledger writer.
"""
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import stat

import kb3_pol_r13_phase_a_audit_readonly as old
import kb3_pol_r13_preflight as pre
import kb3_pol_r13_contract as c

need=c.need
EXPECTED_LIST_SHA="aa0639cd1a288af44432075c268cabd36d4bc0d2ad4ff306718990715b1d2046"
EXPECTED_MATCH="match_svjpdsqewg7d"
EXPECTED_KICK="2027-01-29T17:00:00+00:00"
SEASON=old.SEASON
FIELDS=("fouls","yellow_cards","red_cards")
SLOTS=("EARLY","FINAL","RESULT")
MAX_BODY=8*1024*1024
DIRNAME="t15-7-pol-forward"

def digest(value):
    return sha256(json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()

def private_path(path,kind):
    need(not path.is_symlink(),"PRIVATE_SYMLINK")
    resolved=path.resolve()
    need(all(not ((parent/".git").is_file() or (parent/".git/HEAD").exists())
             for parent in (resolved,*resolved.parents)),"PRIVATE_REPOSITORY_PATH")
    info=path.stat()
    need((stat.S_ISDIR(info.st_mode) if kind=="dir" else stat.S_ISREG(info.st_mode))
         and info.st_uid==os.getuid() and info.st_mode&0o077==0,"PRIVATE_MODE_REQUIRED")

def slot_window(f,slot):
    if slot=="EARLY":return f.kickoff-timedelta(hours=48),f.kickoff-timedelta(hours=24)
    if slot=="FINAL":return f.kickoff-timedelta(minutes=120),f.cutoff
    if slot=="RESULT":return f.mature_at,None
    raise c.Rejected("UNKNOWN_SLOT")

def referee(row):
    """Only explicit native ID, never a name-based crosswalk."""
    expanded=row.get("referee")
    scalar=row.get("referee_id")
    nested=expanded.get("id") if isinstance(expanded,dict) else None
    ids=[v for v in (scalar,nested) if v is not None]
    if ids:
        need(all(c.native(v,"referee")==ids[0] for v in ids),"REFEREE_ID_CONFLICT")
        need(expanded is None or isinstance(expanded,dict),"REFEREE_SHAPE_CONFLICT")
        return "ID",ids[0]
    if expanded is None or expanded=={}:return "MISSING",None
    if (isinstance(expanded,str) and expanded.strip()) or (
        isinstance(expanded,dict) and isinstance(expanded.get("name"),str) and expanded["name"].strip()):
        return "NAME_OR_TEXT_ONLY",None
    return "OTHER_SHAPE",None

@dataclass(frozen=True)
class Envelope:
    raw:bytes
    sha:str
    endpoint:str
    attempt_id:int
    started_utc:str
    observed_utc:str
    recorded_utc:str
    http_status:int
    x_cache:str
    # Assertions for contract tests, not trusted provider metadata by themselves.
    # No generic updated_at is accepted as proof of assignment publication.
    def read(self,f,resource,as_of):
        endpoint="/v1/matches/"+f.match_id+("/stats" if resource=="stats" else "")
        need(resource in ("details","stats") and self.endpoint==endpoint and
             type(self.attempt_id) is int and self.attempt_id>0,"REQUEST_IDENTITY_MISMATCH")
        need(type(self.http_status) is int and self.http_status==200 and self.x_cache=="MISS",
             "HTTP_OR_FRESHNESS_UNVERIFIED")
        need(isinstance(self.raw,bytes) and len(self.raw)<=MAX_BODY and
             sha256(self.raw).hexdigest()==self.sha,"BODY_SHA_MISMATCH")
        start,obs,rec=(c.utc(s) for s in (self.started_utc,self.observed_utc,self.recorded_utc))
        need(start<=obs<=rec<=c.utc(as_of),"RECEIPT_TIME_ORDER")
        return c.decode(self.raw),start,obs,rec

@dataclass(frozen=True)
class Capture:
    candidate:c.Candidate
    slot:str
    attempt_id:int
    raw_sha:str
    started:datetime
    observed:datetime
    recorded:datetime
    sealed:datetime
    shape:str
    ref_id:str|None
    source_published_utc:str|None=None

def capture(candidate,envelope,slot,sealed_utc):
    need(slot in ("EARLY","FINAL"),"INVALID_PREMATCH_SLOT")
    f=candidate.fixture;payload,start,obs,rec=envelope.read(f,"details",sealed_utc)
    lower,upper=slot_window(f,slot);sealed=c.utc(sealed_utc)
    need(candidate.listed_at<=start and lower<=start<=obs<=rec<=sealed<=upper,
         "PREMATCH_SLOT_OR_COMMIT_PASSED")
    row=c.obj(payload.get("data"))
    need(c.fixture(row,f.season_id)==f,"FIXTURE_CHANGED_REPLAN_REQUIRED")
    c.scheduled(row)
    shape,rid=referee(row)
    return Capture(candidate,slot,envelope.attempt_id,envelope.sha,start,obs,rec,sealed,shape,rid)

def frozen_assignment(early,final):
    # Final capture stays immutable even if a different referee officiates.
    need(early.slot=="EARLY" and final.slot=="FINAL" and early.candidate==final.candidate
         and early.attempt_id!=final.attempt_id and early.sealed<=final.started,
         "PAIR_IDENTITY_OR_CHRONOLOGY")
    # Explicitly preserve missing and changed states; do not substitute earlier ID.
    change=("SAME" if early.ref_id is not None and early.ref_id==final.ref_id
            else "CHANGED" if early.ref_id is not None and final.ref_id is not None
            else "FINAL_ID_UNAVAILABLE" if final.ref_id is None else "ID_NEWLY_OBSERVED")
    return {"ref_id":final.ref_id,"shape":final.shape,"early_to_final":change,
            "assignment_candidate":final.shape=="ID","source_published_utc":None}

def exact_field(data,field):
    # Independent fields; missing/inexact is None, legitimate zero retained.
    try:
        v=c.obj(c.obj(data.get("overview")).get(field))
        sums=[]
        for side in c.SIDES:
            a,h1,h2=(c.integer(c.obj(v.get(period)).get(side))
                     for period in ("all","first_half","second_half"))
            need(a==h1+h2,"PERIOD_SUM_MISMATCH")
            sums.append(a)
        return tuple(sums)
    except (c.Rejected,KeyError,TypeError):
        return None

def result_observation(early,final,detail,stats,sealed_utc):
    frozen=frozen_assignment(early,final);f=final.candidate.fixture
    dp,ds,do,dr=detail.read(f,"details",sealed_utc)
    sp,ss,so,sr=stats.read(f,"stats",sealed_utc)
    need(len({early.attempt_id,final.attempt_id,detail.attempt_id,stats.attempt_id})==4
         and f.mature_at<=ds<=do<=dr<=ss<=so<=sr<=c.utc(sealed_utc),
         "RESULT_MATURITY_ORDER_OR_ATTEMPT_REUSE")
    row=c.obj(dp.get("data"));need(c.fixture(row,f.season_id)==f,"FIXTURE_CHANGED_REPLAN_REQUIRED")
    need(row.get("status")=="finished","MATCH_NOT_FINISHED")
    c.regulation(row);shape,rid=referee(row)
    data=c.obj(sp.get("data"));c.stats_identity(sp,data,f)
    # Preserve the frozen ID; a late replacement is a diagnostic flag, never overwrite.
    relation=("SAME" if rid is not None and rid==frozen["ref_id"] else
              "CHANGED" if rid is not None and frozen["ref_id"] is not None else "UNVERIFIED")
    return {"frozen_ref_id":frozen["ref_id"],"finished_ref_id":rid,
            "finished_ref_shape":shape,"assignment_relation":relation,
            "fields":{field:exact_field(data,field) for field in FIELDS},
            "result_detail_sha":detail.sha,"stats_sha":stats.sha,
            "recorded_utc":sr.isoformat()}

def build_plan(candidate):
    f=candidate.fixture
    need(f.season_id==SEASON,"OUTSIDE_FORWARD_SEASON")
    slots=[]
    for slot in SLOTS:
        lo,hi=slot_window(f,slot)
        paths=[old.PROBE,"/v1/matches/"+f.match_id]
        if slot=="RESULT":paths.append("/v1/matches/"+f.match_id+"/stats")
        slots.append({"slot":slot,"from_utc":lo.isoformat(),"through_utc":hi.isoformat() if hi else None,
                      "endpoints":paths,"max_attempts":len(paths)})
    return {"schema":"kb3.t15.7a.pol.forward-plan.v1","scope":"POL_NATIVE_2026_2027",
            "match_id":f.match_id,"season_id":f.season_id,"home":f.home,"away":f.away,
            "kickoff_utc":f.kickoff.isoformat(),"cutoff_utc":f.cutoff.isoformat(),
            "list_sha256":candidate.list_sha,"list_observed_utc":candidate.listed_at.isoformat(),
            "slots":slots,"max_proposed_http":sum(s["max_attempts"] for s in slots),
            "authorized_http":0,"no_retry":True,"no_production_changes":True,
            "fresh_probe_per_slot":True,"reuse_existing_verified_receipt_if_eligible":True}

def classify_plan(plan,now,counts,guards_ok):
    # A previous attempt is not permission to retry; inspect any exact receipt.
    if any(counts):return "EXISTING_TARGET_EVIDENCE_REVIEW_REQUIRED"
    if not guards_ok:return "LOCAL_GUARD_REVIEW_REQUIRED"
    cutoff=c.utc(plan["cutoff_utc"]);early=c.utc(plan["slots"][0]["from_utc"])
    if now>cutoff:return "CUTOFF_PASSED_NO_BACKFILL"
    if now<early:return "WAIT_FOR_EARLY_WINDOW_SEPARATE_APPROVAL"
    if now>c.utc(plan["slots"][0]["through_utc"]):return "EARLY_WINDOW_MISSED_REVIEW_REQUIRED"
    return "EARLY_WINDOW_OPEN_SEPARATE_APPROVAL"

def read_plan(store,now):
    path=store/"history.sqlite";folder=store/old.DIRNAME
    for d in (store,folder):private_path(d,"dir")
    for p in (path,folder/"approval.json",folder/"probe.json",folder/"list.json"):private_path(p,"file")
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)) as db:
        db.execute("PRAGMA query_only=ON");db.execute("BEGIN")
        out=old.audit(db,folder)
        need(out["POL_A_RESERVATIONS"]==2 and out["POL_A_RECEIPTS_MATCH"] and
             out["POL_A_LIST_SHA256"]==EXPECTED_LIST_SHA and out["POL_A_LIST_TOTAL"]==2
             and out["POL_A_ELIGIBLE_COUNT"]==2 and out["POL_A_CANDIDATE_MATCH_ID"]==EXPECTED_MATCH
             and out["POL_A_KICKOFF_UTC"]==EXPECTED_KICK,"OWNER_PHASE_A_EVIDENCE_DRIFT")
        li=old.read(folder/"list.json")
        raw=db.execute("SELECT body FROM raw WHERE sha=?",(EXPECTED_LIST_SHA,)).fetchone()
        need(raw is not None and sha256(raw[0]).hexdigest()==EXPECTED_LIST_SHA,"LIST_SHA_DRIFT")
        rows=c.decode(raw[0])["data"]
        selected=[v for v in rows if v.get("id")==EXPECTED_MATCH]
        need(len(selected)==1,"CANDIDATE_ID_DRIFT");row=selected[0]
        f=c.fixture(row,SEASON);c.scheduled(row)
        at=c.utc(li["observed_utc"]);need(at<=now and at<=f.cutoff,"LIST_TIME_DRIFT")
        candidate=c.Candidate(f,at,EXPECTED_LIST_SHA);plan=build_plan(candidate)
        # Exact target only. Prior R13/T15.7 receipt, if present, must be reviewed.
        paths=("/v1/matches/"+f.match_id,"/v1/matches/"+f.match_id+"/stats")
        counts=tuple(db.execute("SELECT COUNT(*) FROM "+table+" WHERE endpoint IN (?,?)",paths).fetchone()[0]
                     for table in ("attempts","receipts","checkpoints"))
        local=pre.preflight(db,now)
        need(local["POL_SEASON_ID_HISTORICAL_CATALOG"]==SEASON,"CATALOG_SEASON_DRIFT")
        ok=(local["POL_LOCAL_ACCOUNT_BINDING_PRESENT"] and
            local["POL_LOCAL_PENDING_ATTEMPTS"]==local["POL_LOCAL_PENDING_PROBES"]==0 and
            local["POL_LOCAL_UTC_DAY_CAP"]==800 and local["POL_LOCAL_ROLLING_MINUTE_CAP"]==30 and
            local["POL_LOCAL_UTC_DAY_RESERVATIONS"]+2<=800 and
            local["POL_LOCAL_ROLLING_MINUTE_RESERVATIONS"]+2<=30 and
            local["POL_LOCAL_LATEST_ATTEMPT_HTTP"]==local["POL_LOCAL_LATEST_PROBE_HTTP"]==200)
        # Do not silently overwrite an existing forward ledger (future adapter).
        forward=store/DIRNAME
        exists=forward.exists() or forward.is_symlink()
        status="EXISTING_FORWARD_LEDGER_REVIEW_REQUIRED" if exists else classify_plan(plan,now,counts,ok)
    return out,plan,counts,local,status,referee(row)[0]

def report(out,plan,counts,local,status,shape):
    print("T15_7A_REUSED_R13_A_RECEIPTS_VERIFIED True")
    print("T15_7A_LIST_SHA256",plan["list_sha256"])
    print("T15_7A_CANDIDATE",out["POL_A_HOME"],"vs",out["POL_A_AWAY"])
    print("T15_7A_HISTORICAL_SCHEDULE_NOT_FRESH",plan["kickoff_utc"])
    print("T15_7A_CUTOFF_UTC",plan["cutoff_utc"])
    print("T15_7A_LIST_REFEREE_HINT",shape,"NOT_CERTIFIED")
    print("T15_7A_TARGET_PRIOR_ATTEMPTS_RECEIPTS_CHECKPOINTS",*counts)
    print("T15_7A_PLAN_SHA256",digest(plan))
    for slot in plan["slots"]:
        print("T15_7A_SLOT",slot["slot"],slot["from_utc"],slot["through_utc"] or "AFTER_MATURITY",
              "PROPOSED_HTTP",slot["max_attempts"])
    print("T15_7A_PROPOSED_TOTAL_HTTP",plan["max_proposed_http"])
    print("T15_7A_AUTHORIZED_HTTP 0")
    for k in ("POL_LOCAL_ACCOUNT_BINDING_PRESENT","POL_LOCAL_PENDING_ATTEMPTS","POL_LOCAL_PENDING_PROBES",
              "POL_LOCAL_UTC_DAY_RESERVATIONS","POL_LOCAL_ROLLING_MINUTE_RESERVATIONS",
              "POL_LOCAL_LATEST_ATTEMPT_HTTP","POL_LOCAL_LATEST_PROBE_HTTP"):
        print(k,local[k])
    print("T15_7A_PROVIDER_REMAINING UNKNOWN_NO_FRESH_PROBE")
    print("T15_7A_STATUS",status)
    print("T15_7A_PREMATCH_ASSIGNMENT_CERTIFIED 0 ACTUAL_FREEZE 0")
    print("T15_7A_NO_PROVIDER_CALLS_NO_PRIVATE_WRITES_NO_TRAINING_NO_PRODUCTION_CHANGES True")

def main():
    try:report(*read_plan(Path.home()/"KB3/private/soccer-data",datetime.now(timezone.utc)))
    except (old.Stop,pre.Stop,c.Rejected,ValueError,TypeError,KeyError,OSError,sqlite3.Error) as exc:
        print("T15_7A_STOP",str(exc) if isinstance(exc,(old.Stop,pre.Stop,c.Rejected)) else type(exc).__name__)
        raise SystemExit(1) from None

if __name__=="__main__":main()
