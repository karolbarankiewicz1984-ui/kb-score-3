"""T15.2B2 read-only plan from the actual B1 receipts, no provider transport.
Exact plan is derived from immutable coverage season IDs on the owner's phone.
"""
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
from urllib.parse import urlencode, parse_qs

import kb3_t15_2b1_coverage as b1
b0, pilot, c, pre, auto, schema = b1.b0, b1.pilot, b1.c, b1.pre, b1.auto, b1.schema
need = schema.require
SEASONS = tuple(sorted(b0.SEASONS))
CAP = 22
EXPECTED = {
    "BEL": ((320,320),(320,318),(321,321)),
    "ESP": ((380,380),(380,380),(380,380)),
    "FRA": ((310,310),(310,309),(309,309)),
    "GER": ((308,308),(308,307),(308,308)),
    "ITA": ((380,380),(380,380),(380,380)),
    "NED": ((321,321),(321,321),(321,321)),
    "TUR": ((379,379),(342,342),(306,306)),
}


def verify_b1_marker(db, store):
    directory=store/b1.DIRNAME
    c.verify_private_dir(directory)
    raw,_=c.private_file(directory/"approval.json")
    marker=schema.obj(schema.decode(raw))
    need(marker["plan"]==b1.PLAN and marker["plan_sha256"]==b1.PLAN_SHA,
         "B1_APPROVAL_MARKER_MISMATCH")
    b1.prior_a(db,store)
    return b1.audit(db)


def known_lists(db, cid, sid, all_sids):
    """Read only scoped endpoint metadata, not fixtures/results.
    Include previous equivalent, narrower or unqualified league lists;
    uncertain prior requests block rather than force a new call.
    """
    counts=[]
    needles=["competition_id="+cid]+["season_id="+s for s in all_sids]
    where=" OR ".join("instr(endpoint,?)>0" for _ in needles)
    for table in ("checkpoints","attempts","receipts"):
        total=0
        for (ep,) in db.execute("SELECT endpoint FROM "+table+
                                " WHERE substr(endpoint,1,12)='/v1/matches?' AND ("+where+")",needles):
            p=parse_qs(ep.split("?",1)[1],keep_blank_values=True)
            comps=p.get("competition_id",[])
            seasons=p.get("season_id",[])
            if cid in comps:
                if not seasons or sid in seasons or any(s not in all_sids for s in seasons):
                    total+=1
            elif sid in seasons:
                # A cross-competition conflict also needs review before new HTTP.
                total+=1
        counts.append(total)
    return counts


def make_plan(db, report, now):
    need(report["status"]=="COMPLETE" and report["attempts"]==8
         and set(report["catalogs"])==set(EXPECTED),"B1_NOT_COMPLETE")
    q=report["quota"]
    need(q is not None and q["day"]["remaining"]==992 and q["minute"]["remaining"]==52,
         "B1_OWNER_QUOTA_RECEIPT_MISMATCH")
    rows=b1.arows(db)
    need(len(rows)==8 and [r[1] for r in rows]==b1.ENDPOINTS and
         all(r[4:6]==(200,"ACCEPTED") for r in rows),"B1_RECEIPT_SEQUENCE_MISMATCH")
    proposed=[]
    inventory=[]
    for i,(scope,cid) in enumerate(b1.COMPETITIONS.items(),1):
        m=report["catalogs"][scope]
        need(set(m)==set(SEASONS),"B1_HISTORICAL_SEASONS_INCOMPLETE")
        all_sids={v["id"] for v in m.values()}
        receipt_sha=rows[i][7]
        need(isinstance(receipt_sha,str) and receipt_sha==rows[i][9],
             "B1_COVERAGE_HASH_MISMATCH")
        for label,(finished,stats) in zip(SEASONS,EXPECTED[scope]):
            value=m[label]
            need((value["finished"],value["team_stats"])==(finished,stats),
                 "B1_OWNER_COUNTS_MISMATCH")
            sid=schema.native(value["id"],"season")
            counts=known_lists(db,cid,sid,all_sids)
            ep="/v1/matches?"+urlencode({"competition_id":cid,"season_id":sid,
                        "status":"finished","page":1,"per_page":1})
            status="REUSE_REVIEW_REQUIRED" if any(counts) else (
                "PROPOSED" if finished>0 and stats>0 else "NO_DECLARED_STATS")
            inventory.append({"scope":scope,"season":label,"status":status,
                              "existing_lists":counts,"declared_finished":finished,
                              "declared_team_stats":stats})
            if status=="PROPOSED":
                proposed.append({"scope":scope,"season":label,"competition_id":cid,
                                 "season_id":sid,"coverage_sha256":receipt_sha,
                                 "declared_finished":finished,"declared_team_stats":stats,
                                 "endpoint":ep})
    need(len(proposed)<=21 and len({t["endpoint"] for t in proposed})==len(proposed),
         "PLAN_ENDPOINT_CONFLICT")
    required=1+len(proposed) if proposed else 0
    s=pre.preflight(db,now)
    auto.check_history(db)
    local_ok=(s["POL_LOCAL_ACCOUNT_BINDING_PRESENT"] and
              s["POL_LOCAL_PENDING_ATTEMPTS"]==s["POL_LOCAL_PENDING_PROBES"]==0 and
              s["POL_LOCAL_LATEST_ATTEMPT_HTTP"]==s["POL_LOCAL_LATEST_PROBE_HTTP"]==200 and
              s["POL_LOCAL_UTC_DAY_CAP"]==800 and s["POL_LOCAL_ROLLING_MINUTE_CAP"]==30 and
              s["POL_LOCAL_UTC_DAY_RESERVATIONS"]+required<=800 and
              s["POL_LOCAL_ROLLING_MINUTE_RESERVATIONS"]+required<=30)
    p={"schema":"kb3.t15.2b2.list-plan.v1","b1_sha256":b1.PLAN_SHA,
       "probe":b1.PROBE if proposed else None,"targets":proposed,
       "proposed_max_http_attempts":required,"no_retry":True,
       "selection":"first returned record from page 1, per_page 1, per season; not based on score",
       "classification":"SOURCE_NATIVE_PROVISIONAL; no cross-provider or PIT certification",
       "local_caps":{"utc_day":800,"rolling_minute":30}}
    need(required<=CAP,"HTTP_CAP")
    return p,inventory,local_ok,s


def main():
    store=Path.home()/"KB3/private/soccer-data"
    c.verify_private_dir(store)
    pilot.secure_db_file(store/"history.sqlite")
    with closing(sqlite3.connect((store/"history.sqlite").resolve().as_uri()+"?mode=ro",uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        report=verify_b1_marker(db,store)
        p,inventory,local_ok,s=make_plan(db,report,datetime.now(timezone.utc))
        print("T15_2B1_INDEPENDENT_READ_ONLY_AUDIT_PASS")
        print("T15_2B2_SCOPE SEASON FINISHED TEAM_STATS CACHE_CHECKPOINTS CACHE_ATTEMPTS CACHE_RECEIPTS STATUS")
        for r in inventory:
            print(r["scope"],r["season"],r["declared_finished"],r["declared_team_stats"],
                  *r["existing_lists"],r["status"])
        print("T15_2B2_PROPOSED_LIST_GETS",len(p["targets"]))
        print("T15_2B2_REUSE_REVIEW",sum(r["status"]=="REUSE_REVIEW_REQUIRED" for r in inventory))
        print("T15_2B2_PROPOSED_HTTP_CAP",p["proposed_max_http_attempts"])
        print("T15_2B2_PLAN_SHA256",pilot.plan.sha(p))
        print("T15_2B2_LOCAL_GUARDS_OK",bool(local_ok))
        for k in ("POL_LOCAL_UTC_DAY_RESERVATIONS","POL_LOCAL_ROLLING_MINUTE_RESERVATIONS",
                  "POL_LOCAL_PENDING_ATTEMPTS","POL_LOCAL_PENDING_PROBES"):
            print(k,s[k])
        print("T15_2B2_PROVIDER_REMAINING UNKNOWN_NO_FRESH_PROBE")
        print("T15_2B2_STATUS","PLAN_READY_FOR_REVIEW" if p["targets"] and local_ok else "BLOCKED_REVIEW_REQUIRED")
        print("T15_2B2_AUTHORIZED_HTTP_ATTEMPTS 0")
        print("T15_2B2_READ_ONLY_PASS NO_PROVIDER_CALLS NO_TRAINING NO_PIT_CERTIFICATION")


if __name__=="__main__":
    try:
        main()
    except (schema.Stop,pre.Stop,OSError,sqlite3.Error,KeyError,ValueError,TypeError) as exc:
        print("T15_2B2_STOP",str(exc) if isinstance(exc,(schema.Stop,pre.Stop)) else type(exc).__name__)
        raise SystemExit(1) from None
