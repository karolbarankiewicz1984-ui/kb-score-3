"""T15.4: read-only native POL chronological feature feasibility, never a fit.

EVENT_PROXY uses event-time maturity, not original publication. OBSERVED_HISTORY
additionally gates past receipts by explicit observation AND recording time.
Both are conditional on retrospective target identity, not certified assignment.
Only aggregate diagnostics/digests leave memory; outcome labels are separate.
"""
from collections import Counter
from contextlib import closing
from datetime import timedelta, datetime, timezone
from fractions import Fraction
from itertools import groupby
from pathlib import Path
import sqlite3

import kb3_t15_3d_pol_season_execute as x

a,p,b,schema=x.a,x.p,x.b,x.schema
need=schema.require
FIELDS=a.FIELDS
SEASON=x.d.TARGET_SEASON
CUTOFF=timedelta(minutes=90)
MATURITY=timedelta(hours=3)
K=10
MODES=("EVENT_PROXY","OBSERVED_HISTORY")
SPLITS=("DEV","VALID_DIAGNOSTIC","RESERVE_DIAGNOSTIC")
EXPECTED={
    "2023/2024":(306,1,1,0,1,1),
    "2024/2025":(306,2,2,1,2,2),
    "2025/2026":(306,305,23,225,302,305),
    "TOTAL":(918,308,24,226,305,308),
}

def receipt_clock(saved):
    return (saved[2],schema.utc(saved[3]) if saved[3] is not None else None)

def visible(clock,cutoff):
    return clock is not None and clock[1] is not None and clock[1]<=clock[0]<=cutoff

def ordered(rows):
    return sorted(rows,key=lambda r:(r["ko"],r["id"]))

def split_targets(rows):
    # Boundaries by predeclared 60/20/20 fixture ranks; move boundary later
    # rather than split simultaneous matches. Never filter by target outcome.
    targets=ordered(r for r in rows if r["season"]==SEASON)
    n=len(targets);count=0;out=[]
    for _,group in groupby(targets,key=lambda r:r["ko"]):
        block=list(group)
        split=SPLITS[0 if 5*count<3*n else 1 if 5*count<4*n else 2]
        out.extend((t,split) for t in block)
        count+=len(block)
    need(len({t["id"] for t,_ in out})==n,"DUPLICATE_TARGET")
    return out

def rational(value):
    return None if value is None else [value.numerator,value.denominator]

def mean(values):
    return Fraction(sum(values),len(values)) if values else None

def field_profile(league,history):
    n=len(history);prior=mean(league)
    # No prior => no shrinkage. No referee support => league-only fallback.
    adjusted=(Fraction(sum(history))+K*prior)/(n+K) if prior is not None else None
    return {"league_n":len(league),"league_mean":rational(prior),
            "ref_n":n,"ref_mean":rational(mean(history)),
            "last5":rational(mean(history[-5:])) if n>=5 else None,
            "last10":rational(mean(history[-10:])) if n>=10 else None,
            "shrunk":rational(adjusted),
            "delta":rational(adjusted-prior) if adjusted is not None and n else None,
            "fallback":n==0,"low_support":n<5}

def make_features(rows):
    ordered_rows=ordered(rows)
    need(len({r["id"] for r in ordered_rows})==len(rows),"DUPLICATE_FIXTURE")
    result={mode:[] for mode in MODES}
    for t,split in split_targets(ordered_rows):
        cutoff=t["ko"]-CUTOFF
        earlier=[r for r in ordered_rows if r["id"]!=t["id"] and r["ko"]+MATURITY<=cutoff]
        # All earlier matches contribute to league prior regardless of referee.
        # Assignment of the target is retrospective in BOTH modes.
        for mode in MODES:
            base=[r for r in earlier if mode==MODES[0] or visible(r["stats_clock"],cutoff)]
            ref=[r for r in base if t["ref"] is not None and r["ref"]==t["ref"]
                 and (mode==MODES[0] or visible(r["detail_clock"],cutoff))]
            fields={}
            for f in FIELDS:
                fields[f]=field_profile([r["values"][f] for r in base if r["values"][f] is not None],
                                        [r["values"][f] for r in ref if r["values"][f] is not None])
            result[mode].append({"id":t["id"],"cutoff":cutoff.isoformat(),"split":split,
                                 "ref_missing":t["ref"] is None,"assignment_certified":False,
                                 "fields":fields})
    return result

def materialize(db,by,now):
    rows=[]
    for season,items in by.items():
        for r in items:
            t=r["target"];m=t["fixture"];ep=t["endpoint"]
            detail=b.b0.receipt(db,ep);stats=b.b0.receipt(db,ep+"/stats")
            rid=None
            if detail is not None and not r["ref_conflict"] and a.observation_ok(detail,m,now):
                shape,native=a.referee_shape(schema.obj(detail[0]["data"]))
                if shape=="ID":
                    need(native==r["ref_id"],"NATIVE_DETAIL_ID_DRIFT");rid=native
            need(rid==r["ref_id"],"REQUIRE_NATIVE_DETAIL_ID_NOT_LIST_ONLY")
            vals={f:None for f in FIELDS}
            if stats is not None and r["stats_ok"]:
                item=schema.obj(stats[0]["data"])
                need(p.raw_sha(db,ep+"/stats")==t["stats_sha256"],"STATS_PIN_DRIFT")
                for f in FIELDS:
                    exact=p.exact_periods(item,f)
                    need(exact==t["period_sum_available"][f],"FIELD_EXACT_DRIFT")
                    if exact:
                        vals[f]=sum(item["overview"][f]["all"][s] for s in schema.SIDES)
            rows.append({"id":m["id"],"season":season,"ko":schema.utc(m["kickoff_utc"]),
                         "ref":rid,"values":vals,
                         "stats_clock":receipt_clock(stats) if stats is not None and r["stats_ok"] else None,
                         "detail_clock":receipt_clock(detail) if rid is not None else None})
    return rows

def verify_inventory(by):
    for s,rows in [*by.items(),("TOTAL",[r for group in by.values() for r in group])]:
        n,distinct,_=a.profile_summary(rows)
        got=(n["FIXTURES"],n["REF_ID_KNOWN"],distinct,n["REF_FOULS_EXACT"],
             n["REF_YELLOW_EXACT"],n["REF_RED_EXACT"])
        need(got==EXPECTED[s] and n["REF_ID_CONFLICT"]==0 and n["STATS_CLOCK_INVALID"]==0,
             "T15_3D_INVENTORY_DRIFT")
    need(set(by)==set(EXPECTED)-{"TOTAL"},"SEASON_SCOPE_DRIFT")

def read(store):
    plan=x.marker_plan(store,store/x.DIRNAME)
    path=store/"history.sqlite";x.pilot.secure_db_file(path)
    now=datetime.now(timezone.utc)
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)) as db:
        db.execute("PRAGMA query_only=ON");db.execute("BEGIN")
        bad,prior=x.immutable_anchor(db,plan,store,now,True)
        x.e.old.check_pins(db,plan)
        out=x.audit_receipts(db,plan)
        need(out["status"]=="COMPLETE" and out["attempts"]==286 and out["probes"]==11
             and out["completed_batches"]==11 and len(out["accepted"])==275
             and all(r["shape"]=="ID" for r in out["accepted"])
             and len({r["ref_id"] for r in out["accepted"]})==23
             and len(prior)==26,"T15_3D_COMPLETION_DRIFT")
        by,_,_,_=a.make_plan(db,now,bad)
        verify_inventory(by)
        rows=materialize(db,by,now)
    return rows

def counts(features,labels,field):
    # Target label presence is NOT used in feature construction or partition.
    c=Counter()
    for r in features:
        q=r["fields"][field];n=q["ref_n"]
        y=labels[r["id"]][field] is not None
        c["targets"]+=1;c["label"]+=y;c["league"]+=q["league_n"]>0
        c["missing_ref"]+=r["ref_missing"];c["zero"]+=n==0
        for threshold in (2,5,10):
            c["n"+str(threshold)]+=n>=threshold
            c["joint"+str(threshold)]+=n>=threshold and y
        c["joint_league"]+=q["league_n"]>0 and y
    return c

def report(rows,features):
    labels={r["id"]:r["values"] for r in rows}
    print("T15_4_SCOPE POL NATIVE SOURCE 2025_2026 TARGETS")
    print("T15_4_PRIOR_T15_3D_COMPLETE_VERIFIED True")
    print("T15_4_CONFIG CUTOFF_MINUTES 90 MATURITY_MINUTES 180 SHRINKAGE_K",K)
    print("T15_4_HISTORY_FIXTURES",len(rows))
    print("T15_4_TARGETS",len(features[MODES[0]]))
    print("T15_4_SPLITS DEV VALID_DIAGNOSTIC RESERVE_DIAGNOSTIC",
          *(sum(r["split"]==s for r in features[MODES[0]]) for s in SPLITS))
    print("T15_4_SPLITS_NOT_INDEPENDENT_HOLDOUT True")
    for mode in MODES:
        print("T15_4_FEATURE_SHA256",mode,p.sha(features[mode]))
        columns=("targets","label","league","missing_ref","zero","n2","n5","n10",
                 "joint2","joint5","joint10","joint_league")
        print("T15_4_SUPPORT",mode,"SPLIT FIELD",*(s.upper() for s in columns))
        for split in ("TOTAL",*SPLITS):
            subset=[r for r in features[mode] if split=="TOTAL" or r["split"]==split]
            for f in FIELDS:
                c=counts(subset,labels,f)
                print(split,f,*(c[s] for s in columns))
    print("T15_4_RETROSPECTIVE_TARGET_ASSIGNMENT_BOTH_MODES True")
    print("T15_4_PREMATCH_ASSIGNMENT_CERTIFIED 0")
    print("T15_4_STATUS READ_ONLY_PROFILE_FEASIBILITY_COMPLETE")
    print("T15_4_NO_PROVIDER_CALLS_NO_PRIVATE_WRITES_NO_TRAINING_NO_PIT_CERTIFICATION True")

def main():
    try:
        rows=read(Path.home()/"KB3/private/soccer-data")
        features=make_features(rows)
        need(len(features[MODES[0]])==len(features[MODES[1]])==306,"TARGET_COUNT_DRIFT")
        report(rows,features)
    except (schema.Stop,b.pre.Stop,OSError,sqlite3.Error,ValueError,TypeError,KeyError) as exc:
        print("T15_4_STOP",str(exc) if isinstance(exc,(schema.Stop,b.pre.Stop)) else type(exc).__name__)
        raise SystemExit(1) from None

if __name__=="__main__":
    main()
