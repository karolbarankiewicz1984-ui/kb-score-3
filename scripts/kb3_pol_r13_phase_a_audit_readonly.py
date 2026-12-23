"""Audit the local owner-approved phase A receipts; stdlib, no provider access."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
from urllib.parse import urlencode

APPROVAL_REF="04bad647b202e22b9f81d155935c36845e85057b"
PLAN_REF="ab08b4b249933ada3977ec8da650d57617e5d43a"
ORIGIN="POL_R13_PHASE_A_20261223"
DIRNAME="pol-r13-phase-a-20261223"
COMPETITION="competition_lvmv7dytkozr"
SEASON="season_kzv4964z789z"
PROBE="/v1/competitions?per_page=1"
LIST="/v1/matches?"+urlencode({"competition_id":COMPETITION,"season_id":SEASON,
    "status":"scheduled","stage":"regular","date_from":"2026-12-23",
    "date_to":"2027-02-28","utc_offset":"+00:00","sort":"utc_date","page":1,"per_page":100})
START=datetime(2026,12,23,tzinfo=timezone.utc)
END=datetime(2026,12,24,tzinfo=timezone.utc)
WINDOW_END=datetime(2027,3,1,tzinfo=timezone.utc)


class Stop(ValueError):
    pass


def need(ok,code):
    if not ok:
        raise Stop(code)


def canonical(x):
    return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False)


def digest(x):
    return sha256(x).hexdigest()


def obj(x):
    need(isinstance(x,dict),"INVALID_OBJECT")
    return x


def decode(raw):
    def pairs(xs):
        d=dict(xs)
        need(len(d)==len(xs),"DUPLICATE_JSON_KEYS")
        return d
    return json.loads(raw,object_pairs_hook=pairs)


def utc(s):
    need(isinstance(s,str) and "T" in s and s.endswith(("Z","+00:00")),"UTC_REQUIRED")
    return datetime.fromisoformat(s.replace("Z","+00:00"))


def read(path):
    need(path.is_file() and not path.is_symlink(),"EVIDENCE_MISSING")
    return obj(decode(path.read_bytes()))


def valid_id(x,kind):
    need(isinstance(x,str) and re.fullmatch(kind+r"_[A-Za-z0-9]{1,48}",x),"INVALID_ID")
    return x


def name(team):
    value=team.get("name")
    return value if isinstance(value,str) and 0<len(value)<=150 and value.isprintable() else "NAME_UNAVAILABLE"


def audit(db,folder):
    manifest=read(folder/"approval.json")
    probe=read(folder/"probe.json")
    listing=read(folder/"list.json")
    plan=obj(manifest.get("plan"))
    need(manifest.get("approval_ref")==APPROVAL_REF and manifest.get("plan_ref")==PLAN_REF
         and manifest.get("owner_authorized_attempts")==2
         and plan.get("authorized_attempts")==0 and plan.get("max_proposed_attempts")==2
         and plan.get("probe_path")==PROBE and plan.get("list_path")==LIST
         and plan.get("retry") is False and plan.get("pagination") is False,
         "APPROVAL_MANIFEST_MISMATCH")
    signature=digest(canonical({"owner_approval_commit":APPROVAL_REF,"plan_commit":PLAN_REF,
                  "plan":plan}).encode())
    need(manifest.get("approval_sha")==signature,"APPROVAL_SHA_MISMATCH")
    rows=db.execute("""
        SELECT a.id,a.endpoint,a.started,r.endpoint,r.sha,r.raw_sha,r.recorded_utc,
               r.observed_utc,r.origin,r.status,r.decision,r.quota,r.source_file
        FROM attempts a LEFT JOIN receipts r ON r.request_id=a.id
        WHERE a.approval_sha=? ORDER BY a.id
    """,(signature,)).fetchall()
    need(len(rows)==2,"RESERVATION_COUNT_MISMATCH")
    last=utc(manifest["started_utc"])
    for row,receipt,endpoint,filename in zip(rows,(probe,listing),(PROBE,LIST),("probe.json","list.json")):
        aid,path,started,rpath,sha,rawsha,recorded,observed,origin,status,decision,quota,source=row
        need(path==rpath==endpoint and receipt["attempt_id"]==aid
             and origin==ORIGIN and status==receipt["http"]==200
             and decision==receipt["decision"]=="ACCEPTED"
             and source==DIRNAME+"/"+filename,"RECEIPT_IDENTITY_MISMATCH")
        at=utc(receipt["started_utc"])
        obs=utc(receipt["observed_utc"])
        need(at.timestamp()==started and START<=last<=at<=obs<END
             and utc(recorded)==utc(observed)==obs,"RECEIPT_TIME_MISMATCH")
        need(receipt["body_sha256"]==sha and isinstance(sha,str)
             and re.fullmatch(r"[a-f0-9]{64}",sha)
             and receipt["body_complete"] is True
             and obj(decode(quota))==receipt["quota"],"RECEIPT_SHA_OR_QUOTA_MISMATCH")
        need(rawsha==(None if filename=="probe.json" else sha),"RAW_LINK_MISMATCH")
        last=obs
    need(db.execute("SELECT COUNT(*) FROM checkpoints WHERE endpoint=?",(LIST,)).fetchone()[0]==0,
         "HISTORICAL_CHECKPOINT_UNEXPECTED")
    rawsha=rows[1][5]
    stored=db.execute("SELECT body FROM raw WHERE sha=?",(rawsha,)).fetchone()
    need(stored is not None and isinstance(stored[0],bytes) and digest(stored[0])==rawsha
         and len(stored[0])==listing["body_bytes_read"],"LIST_BODY_SHA_MISMATCH")
    payload=obj(decode(stored[0]))
    items,meta=payload.get("data"),obj(payload.get("meta"))
    need(isinstance(items,list) and meta.get("page")==1 and meta.get("per_page")==100
         and meta.get("total")==len(items)<=100 and meta.get("total_pages")==1,
         "LIST_PAGINATION_MISMATCH")
    need(listing.get("status")=="CANDIDATE_DISCOVERY_ONLY","NO_CANDIDATE_TO_AUDIT")
    need([v for k,v in listing["safe_headers"] if k=="x-cache"]==["MISS"],
         "LIST_FRESHNESS_MISMATCH")
    all_fixtures=[]
    seen=set()
    for item in items:
        item=obj(item)
        need(item.get("competition_id")==COMPETITION and item.get("season_id")==SEASON
             and item.get("stage")=="regular" and item.get("status")=="scheduled","LIST_SCOPE_MISMATCH")
        mid=valid_id(item.get("id"),"match")
        need(mid not in seen,"DUPLICATE_MATCH")
        seen.add(mid)
        kickoff=utc(item.get("utc_date"))
        need(START<=kickoff<WINDOW_END,"LIST_WINDOW_MISMATCH")
        home,away=obj(item.get("home_team")),obj(item.get("away_team"))
        h,a=valid_id(home.get("id"),"team"),valid_id(away.get("id"),"team")
        need(h!=a,"SAME_TEAM")
        all_fixtures.append((kickoff,mid,home,away))
    keys=[(k,m) for k,m,_,_ in all_fixtures]
    need(keys==sorted(keys),"LIST_ORDER_MISMATCH")
    eligible=[x for x in all_fixtures if last<=x[0]-timedelta(minutes=90)]
    need(bool(eligible),"NO_ELIGIBLE_FIXTURE")
    kick,mid,h,a=eligible[0]
    cutoff=kick-timedelta(minutes=90)
    candidate={"match_id":mid,"kickoff_utc":kick.isoformat(),"cutoff_utc":cutoff.isoformat(),
               "home":h["id"],"away":a["id"]}
    need(listing["candidate"]==candidate,"CANDIDATE_EVIDENCE_MISMATCH")
    return {"POL_A_RESERVATIONS":len(rows),"POL_A_RECEIPTS_MATCH":True,
            "POL_A_LIST_SHA256":rawsha,"POL_A_LIST_TOTAL":len(items),
            "POL_A_ELIGIBLE_COUNT":len(eligible),"POL_A_CANDIDATE_MATCH_ID":mid,
            "POL_A_HOME":name(h),"POL_A_AWAY":name(a),
            "POL_A_KICKOFF_UTC":kick.isoformat(),"POL_A_CUTOFF_UTC":cutoff.isoformat(),
            "POL_A_MATURITY_UTC":(kick+timedelta(hours=3)).isoformat()}


def main():
    store=Path.home()/"KB3/private/soccer-data"
    file=store/"history.sqlite"
    need(file.is_file() and not file.is_symlink(),"HISTORY_DB_MISSING")
    with sqlite3.connect(file.resolve().as_uri()+"?mode=ro",uri=True) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        result=audit(db,store/DIRNAME)
    for k,v in result.items():
        print(k,v)
    print("POL_PHASE_A_AUDIT_READ_ONLY_PASS")


if __name__=="__main__":
    try:
        main()
    except (Stop,ValueError,TypeError,KeyError,OSError,sqlite3.Error) as exc:
        raise SystemExit("POL_A_AUDIT_STOP "+(str(exc) if isinstance(exc,Stop)
                                             else type(exc).__name__)) from None
