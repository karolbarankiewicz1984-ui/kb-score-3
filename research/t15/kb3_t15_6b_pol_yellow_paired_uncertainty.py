"""T15.6B: frozen yellow-card benchmark paired week-cluster uncertainty.

Recover the exact T15.5B fit by replaying its unchanged deterministic
procedure on the same mature DEV rows, requiring all three full SHA256s.
No tuning, resampled fitting, provider HTTP, private writes or promotion.
"""
from collections import defaultdict
import math
from pathlib import Path
import random

import kb3_t15_5b_pol_yellow_referee_benchmark as y

r,p,schema,m=y.r,y.p,y.schema,y.m
need=schema.require
DEV,VALID,RESERVE=y.DEV,y.VALID,y.RESERVE
MATRIX_SHA="7570a0297843cc8fcb7d33f6dd7913ed2a5a817c54ea71520a31735955c621e7"
FIT_SHA="d88acd5ec12b95e088aa9500b35c0033ded8b209dd54cda35a1115615676aeb1"
PREDICTIONS_SHA="3884d2c1ebc1408c7ece972fc2da53b39a7a9df1c4f9095d54e4b4a69f5df1f3"
FIT_CUTOFF="2026-02-15T12:15:00+00:00"
SCALE_DISPLAY="1.00864305"
BETA_DISPLAY="0.60061604"
EXPECTED_FIT=(182,177,162,1)
EXPECTED_N=303
REPS=20000
MIN_WEEKS=7
MIN_N=50
SEEDS={VALID:156101,RESERVE:156102}
METRICS=("NLL","MAE","RMSE",*(f"BRIER_{line}" for line in y.LINES),
         *(f"LOGLOSS_{line}" for line in y.LINES))
SIGNAL_EXPECTED="CONSISTENT_DESCRIPTIVE_SIGNAL_FOR_UNCERTAINTY"
SCORE_EXPECTED={
    DEV:(183,4.25683,1.82438,1.77263,2.21719,2.14843,2.20286,2.16921,4.22614,4.25138),
    VALID:(61,3.72131,1.84919,1.81293,2.25444,2.25537,2.22054,2.21752,4.20197,4.24452),
    RESERVE:(59,4.03390,1.70219,1.68282,2.08051,1.99980,2.15198,2.11240,4.16803,4.17963),
}
MARKET_EXPECTED={
    VALID:((.49180,.60390,.60921,.26695,.26113,.72796,.71799),
           (.29508,.41038,.41791,.22147,.21925,.63532,.63029),
           (.22951,.24782,.25590,.17787,.17468,.54152,.53257)),
    RESERVE:((.57627,.59739,.59819,.24497,.23468,.68335,.66146),
             (.38983,.40379,.40578,.22941,.22688,.65067,.64506),
             (.27119,.24246,.24510,.19429,.18569,.57526,.55143)),
}

def close_numbers(got,expected):
    # The full digests are authoritative; this checks the human receipt too.
    return len(got)==len(expected) and all(math.isfinite(a) and abs(a-b)<=.5e-5+1e-9
                                          for a,b in zip(got,expected))

def verify_scores(predictions):
    need(len(predictions)==EXPECTED_N and len({v["id"] for v in predictions})==EXPECTED_N,
         "T15_5B_PAIR_DRIFT")
    for split,expected in SCORE_EXPECTED.items():
        group=[v for v in predictions if v["split"]==split]
        need(len(group)==expected[0],"T15_5B_SPLIT_COUNT_DRIFT")
        u,v=m.scores(group,"mu_base"),m.scores(group,"mu_ref")
        actual=(u["obs"],u["mae"],v["mae"],u["rmse"],v["rmse"],
                u["nll"],v["nll"],u["mean"],v["mean"])
        need(close_numbers(actual,expected[1:]),"T15_5B_ALL_SCORE_DRIFT_"+split)
        if split in MARKET_EXPECTED:
            for i,line in enumerate(y.LINES):
                u,v=m.market(group,"mu_base",line),m.market(group,"mu_ref",line)
                actual=(u[0],u[1],v[1],u[2],v[2],u[3],v[3])
                need(close_numbers(actual,MARKET_EXPECTED[split][i]),
                     "T15_5B_MARKET_SCORE_DRIFT_"+split)
    need(y.signal(predictions)==SIGNAL_EXPECTED,"T15_5B_SIGNAL_DRIFT")

def frozen_predictions(rows,add):
    # Reuse the exact T15.4B/T15.5B gates, then compare the receipt before any
    # uncertainty calculation. Don't approximate with printed coefficients.
    features,labels=y.verify_refresh(rows,add)
    matrix=y.matrix(rows,features[y.EVENT])
    need(p.sha(matrix)==MATRIX_SHA,"T15_5B_MATRIX_SHA_DRIFT")
    paired=y.pair(matrix,labels)
    # Validate which rows are allowed in the replay *before* invoking the
    # unchanged T15.5B fitter. No selection using diagnostic outcomes.
    train,cut=m.training_rows(matrix,paired)
    need((len(train),sum(v["active"] for v in train),sum(v["ref_n"]>=20 for v in train),
          sum(v["split"]==DEV for v in paired)-len(train))==EXPECTED_FIT
         and cut.isoformat()==FIT_CUTOFF,"T15_5B_MATURE_DEV_DRIFT")
    replay_train,replay_cut,scale,beta=y.fit(matrix,paired)
    need(replay_train==train and replay_cut==cut,"T15_5B_REPLAY_SCOPE_DRIFT")
    need(p.sha([scale,beta,cut.isoformat()])==FIT_SHA,"T15_5B_FIT_PARAMETERS_SHA_DRIFT")
    need(f"{scale:.8f}"==SCALE_DISPLAY and f"{beta:.8f}"==BETA_DISPLAY and
         abs(beta)<m.BETAMAX-m.EPS,"T15_5B_DISPLAYED_FIT_DRIFT")
    predictions=m.predict(paired,scale,beta)
    need(p.sha(predictions)==PREDICTIONS_SHA,"T15_5B_PREDICTIONS_SHA_DRIFT")
    verify_scores(predictions)
    return predictions

def match_losses(v):
    count=v["y"];u=v["mu_base"];w=v["mu_ref"]
    need(type(count) is int and count>=0 and all(math.isfinite(q) and q>0 for q in (u,w)),
         "INVALID_PAIRED_LOSS_INPUT")
    result=[(m.poisson_nll(count,u),m.poisson_nll(count,w)),
            (abs(count-u),abs(count-w)),((count-u)**2,(count-w)**2)]
    briers=[];logs=[]
    for line in y.LINES:
        observed=int(count>line)
        qs=[m.over_probability(mu,line) for mu in (u,w)]
        briers.append(tuple((q-observed)**2 for q in qs))
        qs=[min(1-m.EPS,max(m.EPS,q)) for q in qs]
        logs.append(tuple(-math.log(q if observed else 1-q) for q in qs))
    return result+briers+logs

def week_key(v):
    iso=schema.utc(v["ko"]).date().isocalendar()
    return f"{iso[0]}-W{iso[1]:02d}"

def week_blocks(group):
    # Entire paired match loss vector, nonempty UTC ISO weeks.
    need(len(group)==len({v["id"] for v in group}),"DUPLICATE_PAIRED_MATCH")
    need(len({v["split"] for v in group})<=1,"MIXED_SPLIT_BLOCKS")
    by=defaultdict(list)
    for v in sorted(group,key=lambda q:(schema.utc(q["ko"]),q["id"])):
        by[week_key(v)].append(match_losses(v))
    out=[]
    for week,losses in sorted(by.items()):
        sums=tuple((sum(z[i][0] for z in losses),sum(z[i][1] for z in losses))
                   for i in range(len(METRICS)))
        out.append(dict(week=week,n=len(losses),sums=sums))
    return out

def deltas(blocks):
    n=sum(v["n"] for v in blocks)
    need(n>0,"EMPTY_WEEK_SAMPLE")
    result=[]
    for i,metric in enumerate(METRICS):
        base=sum(v["sums"][i][0] for v in blocks)/n
        ref=sum(v["sums"][i][1] for v in blocks)/n
        # Pool squared errors across ALL sampled match rows, not week RMSEs.
        delta=math.sqrt(ref)-math.sqrt(base) if metric=="RMSE" else ref-base
        need(math.isfinite(delta),"NONFINITE_WEEK_DELTA")
        result.append(delta)
    return tuple(result)

def percentile(sorted_values,q):
    need(bool(sorted_values) and 0<=q<=1,"INVALID_PERCENTILE")
    at=(len(sorted_values)-1)*q
    i=math.floor(at);j=min(i+1,len(sorted_values)-1)
    return sorted_values[i]+(at-i)*(sorted_values[j]-sorted_values[i])

def uncertainty(group,seed,*,reps=REPS):
    blocks=week_blocks(group)
    n=sum(v["n"] for v in blocks);k=len(blocks)
    need(n==len(group) and k>0 and reps>0,"EMPTY_DIAGNOSTIC_SAMPLE")
    points=deltas(blocks)
    weekly=[deltas([block]) for block in blocks]
    leaveout=[deltas(blocks[:i]+blocks[i+1:]) for i in range(k)] if k>=2 else []
    enough=n>=MIN_N and k>=MIN_WEEKS
    samples=[[] for _ in METRICS]
    if enough:
        rng=random.Random(seed)
        for _ in range(reps):
            # One set of sampled week indices per replicate for ALL metrics;
            # preserve match pairing and unequal week sizes.
            ds=deltas([blocks[rng.randrange(k)] for __ in range(k)])
            for j,d in enumerate(ds):samples[j].append(d)
    table={}
    for i,name in enumerate(METRICS):
        lo=hi=None
        if enough:
            s=sorted(samples[i]);lo=percentile(s,.025);hi=percentile(s,.975)
        table[name]=dict(delta=points[i],lo=lo,hi=hi,
             week_better=sum(v[i]<-m.EPS for v in weekly),
             week_worse=sum(v[i]>m.EPS for v in weekly),
             loo_min=min(v[i] for v in leaveout) if leaveout else None,
             loo_max=max(v[i] for v in leaveout) if leaveout else None)
    return dict(n=n,weeks=k,largest_week=max(v["n"] for v in blocks),
                first_week=blocks[0]["week"],last_week=blocks[-1]["week"],
                interval_available=enough,metrics=table)

def diagnostic_gate(results):
    # Conservative descriptive criterion, not a significance/promotion gate:
    # both NLL percentile intervals below zero AND every leave-one-week-out
    # NLL strictly improved; MAE non-worse after every leave-one-week-out.
    if not all(q["interval_available"] for q in results.values()):
        return "INSUFFICIENT_WEEK_SUPPORT"
    for split in (VALID,RESERVE):
        metrics=results[split]["metrics"];nll=metrics["NLL"];mae=metrics["MAE"]
        if not (nll["hi"] < -m.EPS and nll["loo_max"] < -m.EPS and
                mae["loo_max"] <= m.EPS):
            return "DESCRIPTIVE_SIGNAL_UNCERTAIN_OR_UNSTABLE"
    return "STABLE_DESCRIPTIVE_SIGNAL_FORWARD_ONLY"

def fmt(value):
    return "NA" if value is None else f"{value:.6f}"

def report(predictions):
    print("T15_6B_SCOPE POL YELLOW_CARDS EVENT_PROXY PAIRED_RETROSPECTIVE_ONLY")
    print("T15_6B_T15_5B_MATRIX_FIT_PREDICTIONS_SHA_AND_SCORES_VERIFIED True")
    print("T15_6B_EXACT_DEV_REPLAY_NO_NEW_PARAMETER_SELECTION_NO_BOOTSTRAP_REFIT True")
    print("T15_6B_FIXED_SCALE",SCALE_DISPLAY,"FIXED_REF_BETA",BETA_DISPLAY)
    print("T15_6B_CONFIG UTC_ISO_WEEK_CLUSTER_BOOTSTRAP REPS",REPS,"MIN_WEEKS",MIN_WEEKS,
          "MIN_N",MIN_N,"SEEDS",SEEDS[VALID],SEEDS[RESERVE])
    weeksets=[{week_key(v) for v in predictions if v["split"]==split} for split in (VALID,RESERVE)]
    print("T15_6B_SHARED_ISO_WEEKS_ACROSS_SPLITS",len(weeksets[0]&weeksets[1]))
    results={}
    for split in (VALID,RESERVE):
        group=[v for v in predictions if v["split"]==split]
        result=uncertainty(group,SEEDS[split]);results[split]=result
        print("T15_6B_SPLIT",split,"N",result["n"],"WEEKS",result["weeks"],
              "MAX_WEEK_N",result["largest_week"],"RANGE",result["first_week"],result["last_week"])
        print("T15_6B_INTERVAL",split,"DESCRIPTIVE_95_PERCENTILE" if result["interval_available"]
              else "INSUFFICIENT_WEEKS_OR_N")
        print("T15_6B_METRIC DELTA_R_MINUS_B CI_LOW CI_HIGH WEEK_BETTER WEEK_WORSE LOO_MIN LOO_MAX")
        for metric,value in result["metrics"].items():
            print(metric,fmt(value["delta"]),fmt(value["lo"]),fmt(value["hi"]),
                  value["week_better"],value["week_worse"],fmt(value["loo_min"]),fmt(value["loo_max"]))
    print("T15_6B_INTERVALS_EXPLORATORY_NOT_SIMULTANEOUS True")
    print("T15_6B_WEEK_DEPENDENCE_AND_SMALL_CLUSTER_LIMIT True")
    print("T15_6B_T15_5B_SIGNAL",SIGNAL_EXPECTED)
    print("T15_6B_STABILITY_GATE",diagnostic_gate(results))
    print("T15_6B_GATE NO_GO_PROMOTION NO_INDEPENDENT_HOLDOUT NO_PIT")
    print("T15_6B_PREMATCH_ASSIGNMENT_CERTIFIED 0")
    print("T15_6B_NO_PROVIDER_CALLS_NO_PRIVATE_WRITES_NO_PRODUCTION_CHANGES True")
    print("T15_6B_STATUS PAIRED_RETROSPECTIVE_DIAGNOSTIC_COMPLETE")

def main():
    try:
        rows,add=y.read(Path.home()/"KB3/private/soccer-data")
        predictions=frozen_predictions(rows,add)
        report(predictions)
    except (schema.Stop,y.b.pre.Stop,OSError,y.sqlite3.Error,ValueError,TypeError,KeyError,ArithmeticError) as exc:
        print("T15_6B_STOP",str(exc) if isinstance(exc,(schema.Stop,y.b.pre.Stop)) else type(exc).__name__)
        raise SystemExit(1) from None

if __name__=="__main__":main()
