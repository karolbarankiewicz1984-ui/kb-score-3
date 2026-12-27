"""T15.4B: read-only three-season POL refresh using the pinned T15.4 builder.

Reconstruct the original profile inputs in memory by removing only the 607
verified F/H/L backfilled native referee identities. Compare both old SHA256s
before computing refreshed features with unchanged configuration and targets.
No new provider access, persistence, fitting or prematch certification.
"""
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import sqlite3

import kb3_t15_3l_pol_oldest_suffix_execute as l
import kb3_t15_4_pol_rolling_profiles as r

a,p,b,schema=l.a,l.p,l.b,l.schema
need=schema.require
FIELDS=r.FIELDS
MODES=r.MODES
SPLITS=r.SPLITS
TARGETS=306
SPLIT_COUNTS=(184,61,61)
THRESHOLDS=(2,5,10,20)
BASELINE_SHA={
    "EVENT_PROXY":"ca29e4050f1949654046a08456ff313c3cea2c153bd5cfb904d1fa0900957ddd",
    "OBSERVED_HISTORY":"675b811a67cd01cb859dad0b66b8669f0032639209235153b51f2f7b1b3303ca",
}
EXPECTED={
    "2023/2024":(306,304,19,0,302,304),
    "2024/2025":(306,306,26,2,301,306),
    "2025/2026":(306,305,23,225,302,305),
    "TOTAL":(918,915,29,227,905,915),
}
EXPECTED_TOTAL_SUPPORT=((227,22,21,16,13),(905,29,25,21,19),(915,29,25,21,20))
EXPECTED_L_SUPPORT=((0,0,0,0,0),(282,19,19,19,14),(284,19,19,19,14))
EXPECTED_BACKFILL=(304,19,284)
EXPECTED_TARGET_LABELS=(225,303,306)

def verify_complete(out,diag,bad):
    rows=out["accepted"]
    need(len(bad)==8 and out["status"]=="COMPLETE" and out["attempts"]==296
         and out["probes"]==out["completed_batches"]==12 and len(rows)==284
         and out["last_http"]==200 and out["last_accepted"] and diag is None
         and out["quota"]["day"]["remaining"]==367 and out["quota"]["minute"]["remaining"]==50
         and all(q["shape"]=="ID" and q["ref_id"] is not None for q in rows)
         and len({q["ref_id"] for q in rows})==19 and l.d.support(rows)==EXPECTED_L_SUPPORT,
         "T15_3L_OWNER_COMPLETION_DRIFT")

def verify_inventory(by):
    need(set(by)==set(EXPECTED)-{"TOTAL"},"SEASON_SCOPE_DRIFT")
    for season,rows in [*by.items(),("TOTAL",[q for group in by.values() for q in group])]:
        n,distinct,supp=a.profile_summary(rows)
        got=(n["FIXTURES"],n["REF_ID_KNOWN"],distinct,n["REF_FOULS_EXACT"],
             n["REF_YELLOW_EXACT"],n["REF_RED_EXACT"])
        need(got==EXPECTED[season] and n["REF_ID_CONFLICT"]==0 and n["STATS_CLOCK_INVALID"]==0
             and n["DETAIL_ELIGIBLE"]==0,"T15_3L_FINAL_INVENTORY_DRIFT")
        if season=="TOTAL":
            need(n["STATS_ACCEPTED"]==917 and tuple(supp[f] for f in FIELDS)==EXPECTED_TOTAL_SUPPORT,
                 "T15_3L_TOTAL_SUPPORT_DRIFT")

def added_identities(fp,fr,hp,ha,lp,la):
    add={}
    packs=((fp["targets"],fr,"2024/2025"),(hp["targets"][:len(ha)],ha,"2023/2024"),
           (lp["targets"],la,"2023/2024"))
    need(tuple(len(results) for _,results,_ in packs)==EXPECTED_BACKFILL,"BACKFILL_COUNT_DRIFT")
    for targets,results,season in packs:
        need(len(targets)==len(results),"BACKFILL_PREFIX_DRIFT")
        for t,q in zip(targets,results):
            m=t["fixture"];mid=m["id"]
            need(mid not in add and m["season"]==season and q["ref_id"] is not None,
                 "BACKFILL_IDENTITY_DRIFT")
            add[mid]=(season,q["ref_id"])
    need(len(add)==sum(EXPECTED_BACKFILL),"BACKFILL_IDENTITY_COUNT_DRIFT")
    return add

def read_snapshot(store,now=None):
    """Single read-only snapshot; reuse all immutable receipt/inventory checks."""
    now=now or datetime.now(timezone.utc)
    directory=store/l.DIRNAME
    lp=l.marker_plan(store,directory)
    path=store/"history.sqlite";l.pilot.secure_db_file(path)
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)) as db:
        db.execute("PRAGMA query_only=ON");db.execute("BEGIN")
        bad,jp,hp,ha,fp,fr=l.immutable_anchor(db,lp,store,now,True)
        l.e.old.check_pins(db,lp["source_anchor"])
        out=l.audit_receipts(db,lp)
        diag=l.read_diagnostic(db,directory)
        verify_complete(out,diag,bad)
        need(b.auto.unresolved_attempts(db)==bad and not b.auto.unresolved_probes(db),
             "REVIEWED_HISTORY_DRIFT")
        by,_,_,_=a.make_plan(db,now,bad)
        l.verify_inventory(by,lp,out["accepted"],jp,hp,ha,fp,fr)
        verify_inventory(by)
        add=added_identities(fp,fr,hp,ha,lp,out["accepted"])
        rows=r.materialize(db,by,now)
    return rows,add

def restore_baseline(rows,add):
    need(len({q["id"] for q in rows})==len(rows),"DUPLICATE_FIXTURE")
    targets=r.split_targets(rows)
    need(bool(targets),"NO_TARGETS")
    max_cutoff=max(q["ko"]-r.CUTOFF for q,_ in targets)
    old=[];seen=set()
    for q in rows:
        mid=q["id"]
        if mid in add:
            season,ref=add[mid]
            clock=q["detail_clock"]
            need(q["season"]==season and season!=r.SEASON and q["ref"]==ref
                 and ref is not None and clock is not None and clock[1] is not None
                 and clock[1]<=clock[0] and clock[0]>max_cutoff,
                 "BACKFILL_IDENTITY_OR_OBSERVATION_CLOCK_DRIFT")
            # Do not change labels, fixture identity, statistics or clocks of
            # any retained source. Only restore the original missing identity.
            q=dict(q,ref=None,detail_clock=None);seen.add(mid)
        old.append(q)
    need(seen==set(add),"BACKFILL_TARGET_MISSING")
    return old

def identity(q):
    return tuple(q[k] for k in ("id","cutoff","split","ref_missing","assignment_certified"))

def compare(rows,add):
    old_rows=restore_baseline(rows,add)
    before=r.make_features(old_rows)
    need(all(p.sha(before[m])==BASELINE_SHA[m] for m in MODES),"T15_4_BASELINE_FEATURE_SHA_DRIFT")
    after=r.make_features(rows)
    labels={q["id"]:q["values"] for q in rows}
    target_labels=tuple(sum(labels[q["id"]][f] is not None for q in after[MODES[0]]) for f in FIELDS)
    need(target_labels==EXPECTED_TARGET_LABELS,"TARGET_LABEL_COUNT_DRIFT")
    for mode in MODES:
        old,new=before[mode],after[mode]
        need(len(old)==len(new)==TARGETS and
             tuple(sum(q["split"]==s for q in new) for s in SPLITS)==SPLIT_COUNTS
             and [identity(q) for q in old]==[identity(q) for q in new]
             and not any(q["assignment_certified"] for q in new),"TARGET_OR_SPLIT_DRIFT")
        for u,v in zip(old,new):
            for f in FIELDS:
                x,y=u["fields"][f],v["fields"][f]
                need(x["league_n"]==y["league_n"] and x["league_mean"]==y["league_mean"]
                     and y["ref_n"]>=x["ref_n"],"LEAGUE_PRIOR_OR_REF_SUPPORT_DRIFT")
                if x["ref_n"]==y["ref_n"]:
                    need(x==y,"UNCHANGED_SUPPORT_PROFILE_DRIFT")
    # Backfills were acquired well after the latest historical target cutoff.
    # OBSERVED_HISTORY therefore must be byte-identical; no backdating.
    need(before["OBSERVED_HISTORY"]==after["OBSERVED_HISTORY"],"OBSERVED_HISTORY_CHANGED")
    return before,after,labels

def counts(features,labels,field):
    # Reuse original counts, extend only report thresholds (no new feature/fit).
    c=r.counts(features,labels,field)
    for q in features:
        n=q["fields"][field]["ref_n"]
        c["n20"]+=n>=20
        c["joint20"]+=n>=20 and labels[q["id"]][field] is not None
    return c

def summaries(before,after,labels):
    out=[]
    for mode in MODES:
        for split in (*SPLITS,"TOTAL"):
            u=[q for q in before[mode] if split=="TOTAL" or q["split"]==split]
            v=[q for q in after[mode] if split=="TOTAL" or q["split"]==split]
            for f in FIELDS:
                old,new=counts(u,labels,f),counts(v,labels,f)
                out.append((mode,split,f,old,new))
    return out

def report(rows,add,before,after,labels):
    print("T15_4B_SCOPE POL NATIVE SOURCE 2025_2026 TARGETS")
    print("T15_4B_PRIOR_T15_3L_COMPLETE_AND_INVENTORY_VERIFIED True")
    print("T15_4B_BACKFILL_IDENTITIES",len(add))
    print("T15_4B_CONFIG CUTOFF_MINUTES 90 MATURITY_MINUTES 180 SHRINKAGE_K",r.K,"WINDOWS 5 10")
    print("T15_4B_HISTORY_FIXTURES",len(rows),"TARGETS",TARGETS)
    print("T15_4B_SPLITS DEV VALID_DIAGNOSTIC RESERVE_DIAGNOSTIC",*SPLIT_COUNTS)
    print("T15_4B_SPLITS_NOT_INDEPENDENT_HOLDOUT True")
    print("T15_4B_ORIGINAL_BOTH_FEATURE_SHA_VERIFIED True")
    print("T15_4B_LEAGUE_PRIORS_AND_TARGETS_UNCHANGED True")
    print("T15_4B_OBSERVED_HISTORY_UNCHANGED True")
    print("T15_4B_SUPPORT MODE SPLIT FIELD LABEL MISSING_REF OLD_ZERO NEW_ZERO",
          "OLD_N2 N5 N10 N20 NEW_N2 N5 N10 N20 OLD_JOINT2 J5 J10 J20 NEW_JOINT2 J5 J10 J20")
    for mode,split,f,u,v in summaries(before,after,labels):
        print(mode,split,f,v["label"],v["missing_ref"],u["zero"],v["zero"],
              *(u["n"+str(k)] for k in THRESHOLDS),*(v["n"+str(k)] for k in THRESHOLDS),
              *(u["joint"+str(k)] for k in THRESHOLDS),*(v["joint"+str(k)] for k in THRESHOLDS))
    print("T15_4B_TOTAL_EVENT_PROXY FIELD LABEL OLD_ZERO NEW_ZERO OLD_J2 J5 J10 J20 NEW_J2 J5 J10 J20")
    for mode,split,f,u,v in summaries(before,after,labels):
        if mode==MODES[0] and split=="TOTAL":
            print(f,v["label"],u["zero"],v["zero"],
                  *(u["joint"+str(k)] for k in THRESHOLDS),*(v["joint"+str(k)] for k in THRESHOLDS))
    for mode in MODES:
        print("T15_4B_FEATURE_SHA256",mode,p.sha(after[mode]))
    print("T15_4B_TARGET_IDENTITY_SHA256",p.sha([identity(q) for q in after[MODES[0]]]))
    print("T15_4B_TARGET_LABEL_SHA256",p.sha([[q["id"],labels[q["id"]]] for q in after[MODES[0]]]))
    print("T15_4B_RETROSPECTIVE_TARGET_ASSIGNMENT_BOTH_MODES True")
    print("T15_4B_PREMATCH_ASSIGNMENT_CERTIFIED 0")
    print("T15_4B_STATUS READ_ONLY_PROFILE_REFRESH_COMPLETE")
    print("T15_4B_NO_PROVIDER_CALLS_NO_PRIVATE_WRITES_NO_TRAINING_NO_PIT_CERTIFICATION True")

def main():
    try:
        rows,add=read_snapshot(Path.home()/"KB3/private/soccer-data")
        before,after,labels=compare(rows,add)
        report(rows,add,before,after,labels)
    except (schema.Stop,b.pre.Stop,OSError,sqlite3.Error,ValueError,TypeError,KeyError) as exc:
        print("T15_4B_STOP",str(exc) if isinstance(exc,(schema.Stop,b.pre.Stop)) else type(exc).__name__)
        raise SystemExit(1) from None

if __name__=="__main__":
    main()
