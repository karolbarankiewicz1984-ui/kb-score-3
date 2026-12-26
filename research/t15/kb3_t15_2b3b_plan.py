"""T15.2B3b: read-only plan for detail/list referee corroboration.

Exact audited B3a cohort only. No transport, key read, persistent write,
new match, sports API, training, phase/cross-provider or PIT certification.
"""
from collections import Counter
from contextlib import closing
from pathlib import Path
import sqlite3
import time

import kb3_t15_2b3a_stats as a
s, b0, b1, pilot, c, pre, auto, schema = a.s, a.b0, a.b1, a.pilot, a.c, a.pre, a.auto, a.schema
need = schema.require
sha = pilot.plan.sha
BOUND_PLAN = "cbbf8eb0c66b4ec64409fc173ad7c7c3e6ccc0e1df2791f05a349a9cacf2ef2b"
CAP = 17
EXPECTED = {
    "BEL": (2,0,2,2,2), "ESP": (3,1,3,3,3), "FRA": (2,1,1,2,2),
    "GER": (1,0,1,1,1), "ITA": (3,1,3,3,3), "NED": (2,0,2,2,2),
    "TUR": (3,1,3,3,3),
}
PHASE_FIELDS = ("stage", "stage_id", "phase", "phase_id", "round", "round_id",
                "group", "group_id", "matchday", "round_name", "stage_name", "phase_name")


def phase_fields(row):
    # Presence only: a round number/name is not proof of canonical phase.
    return sorted(k for k in PHASE_FIELDS if k in row and row[k] is not None
                  and row[k] != "" and row[k] != {} and row[k] != [])


def verify_result(out):
    need(out["status"] == "COMPLETE" and out["plan_sha256"] == BOUND_PLAN
         and out["attempts"] == CAP and len(out["accepted"]) == 16
         and not out["reused"] and not out["blocked"], "B3A_OWNER_RESULT_MISMATCH")
    need(out["quota"]["day"]["remaining"] == 952 and
         out["quota"]["minute"]["remaining"] == 43, "B3A_OWNER_QUOTA_MISMATCH")
    rows = out["accepted"]
    need(len({r["match_id"] for r in rows}) == 16 and
         {(r["scope"], r["season"]) for r in rows} ==
         {(k,v) for k,years in a.EXPECTED.items() for v in years},
         "B3A_OWNER_SCOPE_MISMATCH")
    for scope, expected in EXPECTED.items():
        group = [r for r in rows if r["scope"] == scope]
        numbers = (len(group), *(sum(r["period_sum_available"][f] for r in group)
                    for f in a.FIELDS), sum(r["list_referee_shape"]=="ID" for r in group))
        need(numbers == expected, "B3A_OWNER_AGGREGATE_MISMATCH "
             + scope + " actual=" + "/".join(map(str,numbers))
             + " expected=" + "/".join(map(str,expected)))
    return {r["match_id"]: r for r in rows}


def read_b3a(db, store):
    directory = store / a.DIRNAME
    c.verify_private_dir(directory)
    raw, _ = c.private_file(directory/"approval.json")
    marker = schema.obj(schema.decode(raw))
    need(marker["approval"] == a.APPROVAL and marker["approval_sha"] == a.APPROVAL_SHA
         and marker["plan_sha256"] == sha(marker["plan"]) == BOUND_PLAN,
         "B3A_MARKER_MISMATCH")
    source, bad = a.source_state(db,store)
    result = a.audit(db,marker["plan"],source)
    verify_result(result)
    return source, bad, result


def detail_summary(payload,target,observed):
    m = target["sample"]
    a.x.secure_scope(payload,m["competition_id"])
    item = schema.obj(payload.get("data"))
    need(item.get("id") == m["match_id"] and
         item.get("competition_id") == m["competition_id"] and
         item.get("season_id") == m["season_id"], "DETAIL_IDENTITY_CONFLICT")
    need(isinstance(item.get("status"),str) and item["status"].lower()=="finished",
         "DETAIL_NOT_FINISHED")
    need(schema.utc(item.get("utc_date")) == schema.utc(m["kickoff_utc"])
         and schema.utc(item["utc_date"]) < observed, "DETAIL_KICKOFF_CONFLICT")
    for side in schema.SIDES:
        team = schema.obj(item.get(side+"_team"))
        need(team.get("id")==m[side] and item.get(side+"_team_id",m[side])==m[side],
             "DETAIL_TEAM_CONFLICT")
    schema.regulation_score(item)
    shape, rid = a.referee_shape(item)
    need(shape == "ID" and rid == target["list_referee_id"], "DETAIL_REFEREE_NOT_CORROBORATED")
    return {"referee_agrees":True,"phase_fields_present":phase_fields(item),
            "classification":"SOURCE_NATIVE_PROVISIONAL","phase_scope":"UNVERIFIED"}


def target_for(db,t,summary):
    m=t["sample"]
    need(summary["scope"]==m["scope"] and summary["season"]==m["season"]
         and summary["match_id"]==m["match_id"] and summary["list_sha256"]==t["list_sha256"]
         and summary["classification"]=="SOURCE_NATIVE_PROVISIONAL"
         and summary["phase_scope"]=="UNVERIFIED" and m["regulation_verified"] is True,
         "B3A_SAMPLE_DRIFT")
    saved=b0.receipt(db,t["list_endpoint"])
    need(saved is not None and saved[1]==m and
         pilot.plan.raw_sha(db,t["list_endpoint"])==t["list_sha256"],
         "B2_LIST_RECEIPT_DRIFT")
    row=schema.obj(schema.rows(saved[0]["data"])[0])
    shape, rid=a.referee_shape(row)
    need(shape=="ID" and t["list_referee_shape"]=="ID" and rid is not None,
         "B3A_LIST_REFEREE_DRIFT")
    stats=a.cache(db,t)
    need(stats is not None and stats["summary"]==summary,"B3A_STATS_RECEIPT_DRIFT")
    return {"sample":m,"detail_endpoint":"/v1/matches/"+m["match_id"],
            "list_endpoint":t["list_endpoint"],"list_sha256":t["list_sha256"],
            "stats_endpoint":t["stats_endpoint"],"stats_sha256":stats["sha256"],
            "stats_identity":summary["identity"],"period_sum_available":summary["period_sum_available"],
            "list_referee_id":rid,"list_phase_fields_present":phase_fields(row)}


def make_plan(db,source,bad,result,now):
    rows=verify_result(result)
    need(len(source)==16 and {t["sample"]["match_id"] for t in source}==set(rows),
         "B3A_SOURCE_MEMBERSHIP_DRIFT")
    need(auto.unresolved_attempts(db)==bad and not auto.unresolved_probes(db),
         "OTHER_UNRESOLVED_HISTORY_REVIEW_REQUIRED")
    targets, reused, blocked, all_targets = [], [], [], []
    for t in sorted(source,key=lambda x:(x["sample"]["scope"],x["sample"]["season"])):
        z=target_for(db,t,rows[t["sample"]["match_id"]])
        all_targets.append(z)
        ep=z["detail_endpoint"]
        saved=b0.receipt(db,ep)
        if saved is not None:
            # An accepted body must corroborate exact fixture and list ID.
            # A conflicting body is a STOP, not a reason to refetch.
            summary=detail_summary(saved[0],z,saved[2])
            reused.append({"target":z,"receipt_sha256":pilot.plan.raw_sha(db,ep),
                           "summary":summary})
        elif pilot.plan.was_seen(db,ep):
            blocked.append(z)
        else:
            targets.append(z)
    need(len({z["detail_endpoint"] for z in all_targets})==16,
         "DETAIL_ENDPOINT_DUPLICATE")
    count=1+len(targets) if targets else 0
    need(count<=CAP,"ATTEMPT_CAP")
    local_ok=True
    if count:
        try:
            s.check_local(db,now,count,bad)
        except (schema.Stop,pre.Stop):
            local_ok=False
    p={"schema":"kb3.t15.2b3b.details-plan.v1","source_b3a_plan_sha256":BOUND_PLAN,
       "source_targets":all_targets,"targets":targets,"reused":reused,
       "prior_history_blocked":blocked,"probe":b1.PROBE if count else None,
       "max_http_attempts":count,"no_retry":True,"no_stats":True,
       "no_lineups":True,"independent_pit_certification":False}
    return p,local_ok


def report(p,ok):
    print("T15_2B3A_INDEPENDENT_READ_ONLY_AUDIT_PASS")
    print("T15_2B3B_SCOPE STATS FOULS_SUM YELLOW_SUM RED_SUM LIST_REFEREE_ID DISTINCT_LIST_REFEREE_ID PHASE_FIELD_PRESENT DETAIL_PROPOSED DETAIL_REUSED DETAIL_HISTORY_BLOCKED")
    for scope in EXPECTED:
        rows=[t for t in p["source_targets"] if t["sample"]["scope"]==scope]
        print(scope,len(rows),*(sum(t["period_sum_available"][f] for t in rows) for f in a.FIELDS),
              len(rows),len({t["list_referee_id"] for t in rows}),
              sum(bool(t["list_phase_fields_present"]) for t in rows),
              sum(t["sample"]["scope"]==scope for t in p["targets"]),
              sum(v["target"]["sample"]["scope"]==scope for v in p["reused"]),
              sum(t["sample"]["scope"]==scope for t in p["prior_history_blocked"]))
    print("T15_2B3B_DISTINCT_LIST_REFEREES",len({t["list_referee_id"] for t in p["source_targets"]}))
    print("T15_2B3B_PROPOSED_DETAIL_GETS",len(p["targets"]))
    print("T15_2B3B_REUSED_DETAILS",len(p["reused"]))
    print("T15_2B3B_PRIOR_HISTORY_BLOCKED",len(p["prior_history_blocked"]))
    print("T15_2B3B_PROPOSED_HTTP_CAP",p["max_http_attempts"])
    print("T15_2B3B_PLAN_SHA256",sha(p))
    print("T15_2B3B_LOCAL_GUARDS_OK",ok)
    print("T15_2B3B_PROVIDER_REMAINING UNKNOWN_NO_FRESH_PROBE")
    print("T15_2B3B_AUTHORIZED_HTTP_ATTEMPTS 0")
    status=("PLAN_BLOCKED_REVIEW_REQUIRED" if not ok or p["prior_history_blocked"] else
            "PLAN_READY_FOR_SEPARATE_HTTP_APPROVAL" if p["targets"] else "NO_NEW_HTTP_NEEDED")
    print("T15_2B3B_STATUS",status)
    print("T15_2B3B_PHASE_CROSS_PROVIDER_QUALIFICATION_PENDING True")
    print("T15_2B3B_READ_ONLY_PASS NO_PROVIDER_CALLS NO_TRAINING NO_PIT_CERTIFICATION")


def main():
    store=Path.home()/"KB3/private/soccer-data"
    try:
        c.verify_private_dir(store)
        path=store/"history.sqlite"
        pilot.secure_db_file(path)
        with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("BEGIN")
            source,bad,result=read_b3a(db,store)
            p,ok=make_plan(db,source,bad,result,time.time())
        report(p,ok)
    except (schema.Stop,pre.Stop,OSError,sqlite3.Error,ValueError,KeyError,TypeError) as exc:
        code=str(exc) if isinstance(exc,(schema.Stop,pre.Stop)) else type(exc).__name__
        print("T15_2B3B_STOP",code)
        raise SystemExit(1) from None

if __name__=="__main__":
    main()
