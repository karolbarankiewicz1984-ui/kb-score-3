"""Read-only native POL referee profile feasibility and bounded detail intake plan.

Do not mix providers or train. Select only missing details in a fixed chronological
block of 27 historical fixtures (2025/26), with accepted exact-period stats.
No transport or private writes. All results are retrospective/provisional.
"""
from collections import Counter, defaultdict
from contextlib import closing
from datetime import datetime, timezone, timedelta
from pathlib import Path
import sqlite3

import kb3_t15_2b3b_plan as b
from kb3_t15_pol_context_audit import scoped_fixtures, subresource_identity, referee_shape, list_endpoint, SEASONS

p=b.pilot.plan
schema=b.schema
need=schema.require
FIELDS=p.FIELDS
BLOCK_SEASON="2025/2026"
BLOCK_SIZE=27
CAP=28
COLS=("FIXTURES","STATS_ACCEPTED","STATS_CLOCK_INVALID","DETAIL_CACHED","PRIOR_DETAIL_HISTORY",
      "REF_ID_CONFLICT","REF_ID_KNOWN","FOULS_EXACT","YELLOW_EXACT","RED_EXACT",
      "REF_FOULS_EXACT","REF_YELLOW_EXACT","REF_RED_EXACT","DETAIL_ELIGIBLE")


def observation_ok(saved,match,now):
    ko=schema.utc(match["kickoff_utc"])
    recorded=saved[2]
    observed=schema.utc(saved[3]) if saved[3] is not None else None
    # Recording time, not inferred original publishing time. Legacy read clock
    # may remain unknown; only actual recorded post-maturity receipts are used.
    return (ko+timedelta(hours=3)<=recorded<=now and
            (observed is None or ko+timedelta(hours=3)<=observed<=recorded))


def inspect_match(db,m,season_id,listed,now):
    ep="/v1/matches/"+m["id"]
    stats=b.b0.receipt(db,ep+"/stats")
    detail=b.b0.receipt(db,ep)
    flags={f:False for f in FIELDS}
    stats_ok=False
    if stats is not None:
        item=schema.obj(stats[0]["data"])
        subresource_identity(stats[0],item,m,season_id)
        need(schema.stats(item)==stats[1],"STATS_NORMALIZED_DRIFT")
        stats_ok=observation_ok(stats,m,now)
        if stats_ok:
            flags={f:p.exact_periods(item,f) for f in FIELDS}
    ref=None
    conflict=len(listed)>1
    if detail is not None:
        item=schema.obj(detail[0]["data"])
        need(schema.fixture(item,m["season"],season_id,detail[2].timestamp())==m
             and detail[1]=={"fixture":m},"DETAIL_IDENTITY_DRIFT")
        _,rid=referee_shape(item)
        if rid is not None and listed and listed!={rid}:conflict=True
        if observation_ok(detail,m,now) and not conflict:
            ref=rid or (next(iter(listed)) if len(listed)==1 else None)
    elif len(listed)==1 and not conflict:
        # Verified finished-list ID, not prematch assignment evidence.
        ref=next(iter(listed))
    seen=p.was_seen(db,ep)
    eligible=detail is None and not seen and ref is None and not conflict and any(flags.values())
    target={"fixture":m,"season_id":season_id,"endpoint":ep,
            "stats_sha256":p.raw_sha(db,ep+"/stats") if stats is not None else None,
            "period_sum_available":flags}
    return {"target":target,"stats_accepted":stats is not None,"stats_ok":stats_ok,
            "detail_cached":detail is not None,"prior_detail_history":seen and detail is None,
            "ref_conflict":conflict,"ref_id":ref,"eligible":eligible}


def profile_summary(rows):
    n=Counter(FIXTURES=len(rows))
    per={f:Counter() for f in FIELDS}
    distinct=set()
    for r in rows:
        n["STATS_ACCEPTED"]+=r["stats_accepted"]
        n["STATS_CLOCK_INVALID"]+=r["stats_accepted"] and not r["stats_ok"]
        n["DETAIL_CACHED"]+=r["detail_cached"]
        n["PRIOR_DETAIL_HISTORY"]+=r["prior_detail_history"]
        n["REF_ID_CONFLICT"]+=r["ref_conflict"]
        n["REF_ID_KNOWN"]+=r["ref_id"] is not None
        n["DETAIL_ELIGIBLE"]+=r["eligible"]
        if r["ref_id"]:distinct.add(r["ref_id"])
        for f,label in zip(FIELDS,("FOULS","YELLOW","RED")):
            yes=r["target"]["period_sum_available"][f]
            n[label+"_EXACT"]+=yes
            if yes and r["ref_id"] is not None:
                n["REF_"+label+"_EXACT"]+=1
                per[f][r["ref_id"]]+=1
    # Distinct IDs and repeated *historical* pairs, not proven prematch features.
    support={f:(sum(v.values()),len(v),sum(k>=2 for k in v.values()),
                sum(k>=5 for k in v.values()),sum(k>=10 for k in v.values())) for f,v in per.items()}
    return n,len(distinct),support


def select_block(rows):
    # Outcome-independent prefix. Never replace missing rows by another match.
    ordered=sorted(rows,key=lambda r:(schema.utc(r["target"]["fixture"]["kickoff_utc"]),
                                      r["target"]["fixture"]["id"]))
    need(len(ordered)>=BLOCK_SIZE,"BLOCK_TOO_SHORT")
    block=ordered[:BLOCK_SIZE]
    return block,[r["target"] for r in block if r["eligible"]]


def check_local(db,now,count,reviewed_bad):
    # Existing shared caps and counters, not the earlier suffix-specific cap 19.
    state=b.pre.preflight(db,now)
    need(1<=count<=CAP and state["POL_LOCAL_ACCOUNT_BINDING_PRESENT"]
         and state["POL_LOCAL_PENDING_ATTEMPTS"]==state["POL_LOCAL_PENDING_PROBES"]==0
         and state["POL_LOCAL_LATEST_ATTEMPT_HTTP"]==state["POL_LOCAL_LATEST_PROBE_HTTP"]==200,
         "LOCAL_ACCOUNT_REVIEW_REQUIRED")
    need(state["POL_LOCAL_UTC_DAY_CAP"]==800 and state["POL_LOCAL_ROLLING_MINUTE_CAP"]==30
         and state["POL_LOCAL_UTC_DAY_RESERVATIONS"]+count<=800
         and state["POL_LOCAL_ROLLING_MINUTE_RESERVATIONS"]+count<=30,"LOCAL_QUOTA_STOP")
    need(b.auto.unresolved_attempts(db)==reviewed_bad and not b.auto.unresolved_probes(db),
         "OTHER_UNRESOLVED_HISTORY_REVIEW_REQUIRED")


def make_plan(db,now,reviewed_bad):
    ep="/v1/coverage/leagues/"+schema.COMPETITION
    cov=b.b0.receipt(db,ep)
    need(cov is not None,"POL_COVERAGE_REQUIRED")
    catalog=schema.coverage(cov[0])
    need(catalog==cov[1] and set(catalog)==set(SEASONS) and cov[2]<=now,"COVERAGE_DRIFT")
    by_season={}
    ids=set()
    list_pins=[]
    for season in SEASONS:
        meta=catalog[season]
        matches,pages,total,refs,shapes=scoped_fixtures(db,season,meta)
        need(meta["finished"]==306 and pages==total==4 and len(matches)==306,
             "INCOMPLETE_POL_CANONICAL_LIST")
        need(not(ids&set(matches)),"CROSS_SEASON_ID_CONFLICT")
        ids.update(matches)
        for page in [None,1,2,3,4]:
            le=list_endpoint(meta["id"],page)
            saved=b.b0.receipt(db,le)
            if saved is not None:
                need(saved[2]<=now,"LIST_CLOCK_INVALID")
                list_pins.append([le,p.raw_sha(db,le)])
        by_season[season]=[inspect_match(db,m,meta["id"],refs[mid],now)
                           for mid,m in sorted(matches.items())]
    block,targets=select_block(by_season[BLOCK_SEASON])
    count=len(targets)+1 if targets else 0
    need(count<=CAP and len({t["endpoint"] for t in targets})==len(targets),"PLAN_CAP_OR_DUPLICATE")
    local_ok=True
    if count:
        try:check_local(db,now,count,reviewed_bad)
        except (schema.Stop,b.pre.Stop):local_ok=False
    plan={"schema":"kb3.t15.3a.pol.native-profile-block.v1","scope":"POL",
          "competition_id":schema.COMPETITION,"coverage_sha256":p.raw_sha(db,ep),
          "list_pins":list_pins,"block_season":BLOCK_SEASON,"block_size":BLOCK_SIZE,
          "block_match_ids":[r["target"]["fixture"]["id"] for r in block],"targets":targets,
          "probe":b.b1.PROBE if count else None,"max_http_attempts":count,
          "no_retry":True,"no_stats":True,"no_lineups":True,"pit_certified":False}
    return by_season,block,plan,local_ok


def verify_a_marker(db,store):
    pilot=b.pilot
    directory=store/pilot.DIRNAME
    pilot.c.verify_private_dir(directory)
    raw,_=pilot.c.private_file(directory/"approval.json")
    marker=schema.obj(schema.decode(raw))
    need(marker["approval"]==pilot.APPROVAL and marker["approval_sha"]==pilot.APPROVAL_SHA,
         "T15_2A_APPROVAL_MARKER_MISMATCH")
    out=pilot.verify_audit(db,marker["plan"])
    need(out["T15_2A_PILOT_STATUS"]=="COMPLETE" and out["T15_2A_ATTEMPTS"]==5
         and out["T15_2A_ACCEPTED_DETAILS"]==4 and out["T15_2A_REFEREE_ID"]==4
         and out["T15_2A_DISTINCT_REFEREES"]==3,"T15_2A_COMPLETION_DRIFT")


def report(by_season,block,plan,ok):
    print("T15_3A_SCOPE POL SOURCE_NATIVE_ONLY")
    print("T15_3A_SEASON",*COLS)
    for season,rows in [*by_season.items(),("TOTAL",[r for group in by_season.values() for r in group])]:
        n,distinct,support=profile_summary(rows)
        print(season,*(n[k] for k in COLS))
    print("T15_3A_PROFILE_SUPPORT SEASON FIELD HISTORICAL_PAIRS DISTINCT_REFEREES AT_LEAST2 AT_LEAST5 AT_LEAST10")
    for season,rows in [*by_season.items(),("TOTAL",[r for group in by_season.values() for r in group])]:
        _,_,support=profile_summary(rows)
        for f in FIELDS:print(season,f,*support[f])
    print("T15_3A_BLOCK",BLOCK_SEASON,"FIRST_CHRONOLOGICAL",len(block))
    print("T15_3A_BLOCK_KNOWN_REFEREE",sum(r["ref_id"] is not None for r in block))
    print("T15_3A_BLOCK_PRIOR_DETAIL_HISTORY",sum(r["prior_detail_history"] for r in block))
    print("T15_3A_BLOCK_ELIGIBLE_DETAIL_GETS",len(plan["targets"]))
    for f in FIELDS:
        print("T15_3A_BLOCK_PROPOSED_"+f.upper(),sum(t["period_sum_available"][f] for t in plan["targets"]))
    print("T15_3A_PLAN_SHA256",p.sha(plan))
    print("T15_3A_LOCAL_GUARDS_OK",ok)
    print("T15_3A_PROVIDER_REMAINING UNKNOWN_NO_FRESH_PROBE")
    print("T15_3A_PROPOSED_HTTP_CAP",plan["max_http_attempts"])
    print("T15_3A_AUTHORIZED_HTTP_ATTEMPTS 0")
    print("T15_3A_PREMATCH_ASSIGNMENT_CERTIFIED 0")
    print("T15_3A_STATUS","PLAN_BLOCKED_REVIEW_REQUIRED" if not ok else
          "PLAN_READY_FOR_SEPARATE_HTTP_APPROVAL" if plan["targets"] else "NO_NEW_HTTP_NEEDED_IN_BLOCK")
    print("T15_3A_READ_ONLY_PASS NO_PROVIDER_CALLS NO_TRAINING NO_PIT_CERTIFICATION")


def main():
    store=Path.home()/"KB3/private/soccer-data"
    try:
        b.c.verify_private_dir(store)
        path=store/"history.sqlite"
        b.pilot.secure_db_file(path)
        with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("BEGIN")
            verify_a_marker(db,store)
            # Verify only the already reviewed exclusions, without replaying B4.
            _,bad,_=b.read_b3a(db,store)
            need(b.auto.unresolved_attempts(db)==bad and not b.auto.unresolved_probes(db),
                 "OTHER_UNRESOLVED_HISTORY_REVIEW_REQUIRED")
            by_season,block,plan,ok=make_plan(db,datetime.now(timezone.utc),bad)
        report(by_season,block,plan,ok)
    except (schema.Stop,b.pre.Stop,OSError,sqlite3.Error,ValueError,TypeError,KeyError) as exc:
        code=str(exc) if isinstance(exc,(schema.Stop,b.pre.Stop)) else type(exc).__name__
        print("T15_3A_STOP",code)
        raise SystemExit(1) from None

if __name__=="__main__":
    main()
