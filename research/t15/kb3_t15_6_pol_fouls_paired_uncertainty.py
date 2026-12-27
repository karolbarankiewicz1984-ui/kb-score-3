"""T15.6: retrospective paired weekly-block uncertainty, no new model fit.

Use the displayed T15.5 eight-decimal frozen coefficients, verify prior
features, matrix, support and displayed score aggregates before diagnostics.
No PIT/independent holdout, external calls, private writes or promotion.
"""
from collections import defaultdict
import math
from pathlib import Path
import random

import kb3_t15_5_pol_fouls_referee_benchmark as t

r,p,schema=t.r,t.p,t.schema
need=schema.require
DEV,VALID,RESERVE=t.DEV,t.VALID,t.RESERVE
SCALE=1.05071875
BETA=0.43412456
MATRIX_SHA="62dbce0552a01aa802cd89842b24f2846d42eb7c430a794017304b2515ec46b8"
FIT_CUTOFF="2026-02-15T12:15:00+00:00"
MIN_WEEKS=7
MIN_N=50
REPS=20000
SEEDS={VALID:15601,RESERVE:15602}
METRICS=("NLL","MAE","RMSE",*(f"BRIER_{line}" for line in t.LINES),
         *(f"LOGLOSS_{line}" for line in t.LINES))
# Values in the actual owner screenshot; rounded coefficients may alter the
# last displayed decimal, so compare to half the printed unit plus 1e-6.
SCORE_EXPECTED={
    DEV:(103,24.6796,4.5327,4.4726,5.4603,5.3741,3.1362,3.1170,24.7329,24.7736),
    VALID:(61,25.1803,4.7207,4.6458,5.7812,5.6861,3.1837,3.1632,26.2779,26.2200),
    RESERVE:(61,25.1803,4.3089,4.3109,5.4346,5.4400,3.1039,3.1046,26.3496,26.4205),
}
MARKET_EXPECTED={
    VALID:((.80328,.90866,.90530,.15850,.15838,.49558,.49365),
           (.54098,.62253,.61712,.22278,.22123,.63506,.63149),
           (.24590,.26093,.25850,.17165,.17160,.52206,.52324)),
    RESERVE:((.78689,.90934,.91121,.18238,.18326,.59058,.60178),
             (.59016,.62661,.63145,.22961,.22614,.65151,.64473),
             (.22951,.26670,.27140,.16610,.16697,.50843,.51057)),
}

def close_numbers(got,expected,decimals):
    tol=.5*10**(-decimals)+1e-6
    return len(got)==len(expected) and all(math.isfinite(a) and abs(a-b)<=tol
                                          for a,b in zip(got,expected))

def verify_scores(predictions):
    need(len(predictions)==225 and len({v["id"] for v in predictions})==225,
         "T15_5_PAIR_DRIFT")
    for split,expected in SCORE_EXPECTED.items():
        group=[v for v in predictions if v["split"]==split]
        need(len(group)==expected[0],"T15_5_SPLIT_COUNT_DRIFT")
        u,v=t.scores(group,"mu_base"),t.scores(group,"mu_ref")
        actual=(u["obs"],u["mae"],v["mae"],u["rmse"],v["rmse"],
                u["nll"],v["nll"],u["mean"],v["mean"])
        need(close_numbers(actual,expected[1:],4),"T15_5_ALL_SCORE_DRIFT_"+split)
        if split in MARKET_EXPECTED:
            for i,line in enumerate(t.LINES):
                u,v=t.market(group,"mu_base",line),t.market(group,"mu_ref",line)
                actual=(u[0],u[1],v[1],u[2],v[2],u[3],v[3])
                need(close_numbers(actual,MARKET_EXPECTED[split][i],5),
                     "T15_5_MARKET_SCORE_DRIFT_"+split)
    need(not t.diagnostic_signal(predictions),"T15_5_SIGNAL_DRIFT")

def frozen_predictions(rows):
    features=r.make_features(rows);t.verify_t154(rows,features)
    matrix=t.feature_rows(rows,features[t.EVENT])
    need(p.sha(matrix)==MATRIX_SHA,"T15_5_MATRIX_SHA_DRIFT")
    paired=t.attach_labels(matrix,rows)
    train,cut=t.training_rows(matrix,paired)
    need(len(train)==102 and sum(v["active"] for v in train)==63
         and sum(v["ref_n"]>=5 for v in train)==21 and cut.isoformat()==FIT_CUTOFF,
         "T15_5_MATURE_DEV_DRIFT")
    # Do NOT call t.fit. These are precisely the rounded owner-reported values.
    predictions=t.predict(paired,SCALE,BETA)
    verify_scores(predictions)
    return predictions

def match_losses(v):
    y=v["y"];u=v["mu_base"];w=v["mu_ref"]
    need(type(y) is int and y>=0 and all(math.isfinite(q) and q>0 for q in (u,w)),
         "INVALID_PAIRED_LOSS_INPUT")
    result=[(t.poisson_nll(y,u),t.poisson_nll(y,w)),
            (abs(y-u),abs(y-w)),((y-u)**2,(y-w)**2)]
    briers=[];logs=[]
    for line in t.LINES:
        observed=int(y>line)
        qs=[t.over_probability(mu,line) for mu in (u,w)]
        briers.append(tuple((q-observed)**2 for q in qs))
        qs=[min(1-t.EPS,max(t.EPS,q)) for q in qs]
        logs.append(tuple(-math.log(q if observed else 1-q) for q in qs))
    return result+briers+logs

def week_key(v):
    iso=schema.utc(v["ko"]).date().isocalendar()
    return f"{iso[0]}-W{iso[1]:02d}"

def week_blocks(group):
    # Full paired match loss vectors, grouped by non-empty UTC ISO week.
    need(len(group)==len({v["id"] for v in group}),"DUPLICATE_PAIRED_MATCH")
    need(len({v["split"] for v in group})<=1,"MIXED_SPLIT_BLOCKS")
    by=defaultdict(list)
    for v in sorted(group,key=lambda q:(schema.utc(q["ko"]),q["id"])):
        by[week_key(v)].append(match_losses(v))
    out=[]
    for week,losses in sorted(by.items()):
        sums=tuple((sum(z[i][0] for z in losses),sum(z[i][1] for z in losses))
                   for i in range(len(METRICS)))
        out.append({"week":week,"n":len(losses),"sums":sums})
    return out

def deltas(blocks):
    n=sum(v["n"] for v in blocks)
    need(n>0,"EMPTY_WEEK_SAMPLE")
    result=[]
    for i,metric in enumerate(METRICS):
        base=sum(v["sums"][i][0] for v in blocks)/n
        ref=sum(v["sums"][i][1] for v in blocks)/n
        delta=math.sqrt(ref)-math.sqrt(base) if metric=="RMSE" else ref-base
        need(math.isfinite(delta),"NONFINITE_WEEK_DELTA")
        result.append(delta)
    return tuple(result)

def percentile(sorted_values,q):
    # Deterministic linear interpolation, no normality assumption.
    need(bool(sorted_values) and 0<=q<=1,"INVALID_PERCENTILE")
    at=(len(sorted_values)-1)*q
    i=math.floor(at)
    j=min(i+1,len(sorted_values)-1)
    return sorted_values[i]+(sorted_values[j]-sorted_values[i])*(at-i)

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
            # Sample entire paired calendar-week clusters, with replacement;
            # keep actual block counts (match-weighted ratio of sums).
            ds=deltas([blocks[rng.randrange(k)] for __ in range(k)])
            for j,d in enumerate(ds):samples[j].append(d)
    table={}
    for i,name in enumerate(METRICS):
        lo=hi=None
        if enough:
            s=sorted(samples[i]);lo=percentile(s,.025);hi=percentile(s,.975)
        table[name]={"delta":points[i],"lo":lo,"hi":hi,
                     "week_better":sum(v[i]<-t.EPS for v in weekly),
                     "week_worse":sum(v[i]>t.EPS for v in weekly),
                     "loo_min":min(v[i] for v in leaveout) if leaveout else None,
                     "loo_max":max(v[i] for v in leaveout) if leaveout else None}
    return {"n":n,"weeks":k,"largest_week":max(v["n"] for v in blocks),
            "first_week":blocks[0]["week"],"last_week":blocks[-1]["week"],
            "interval_available":enough,"metrics":table}

def fmt(value):
    return "NA" if value is None else f"{value:.6f}"

def report(predictions):
    print("T15_6_SCOPE POL FOULS EVENT_PROXY PAIRED_RETROSPECTIVE_ONLY")
    print("T15_6_T15_5_MATRIX_AND_ROUNDED_SCORES_VERIFIED True")
    print("T15_6_FIXED_SCALE",f"{SCALE:.8f}","FIXED_REF_BETA",f"{BETA:.8f}","NO_REFIT True")
    print("T15_6_CONFIG UTC_ISO_WEEK_CLUSTER_BOOTSTRAP REPS",REPS,"MIN_WEEKS",MIN_WEEKS,
          "MIN_N",MIN_N,"SEEDS",SEEDS[VALID],SEEDS[RESERVE])
    weeksets=[{week_key(v) for v in predictions if v["split"]==split} for split in (VALID,RESERVE)]
    print("T15_6_SHARED_ISO_WEEKS_ACROSS_SPLITS",len(weeksets[0]&weeksets[1]))
    for split in (VALID,RESERVE):
        group=[v for v in predictions if v["split"]==split]
        result=uncertainty(group,SEEDS[split])
        print("T15_6_SPLIT",split,"N",result["n"],"WEEKS",result["weeks"],
              "MAX_WEEK_N",result["largest_week"],"RANGE",result["first_week"],result["last_week"])
        print("T15_6_INTERVAL",split,"DESCRIPTIVE_95_PERCENTILE" if result["interval_available"]
              else "INSUFFICIENT_WEEKS_OR_N")
        print("T15_6_METRIC DELTA_R_MINUS_B CI_LOW CI_HIGH WEEK_BETTER WEEK_WORSE LOO_MIN LOO_MAX")
        for metric,value in result["metrics"].items():
            print(metric,fmt(value["delta"]),fmt(value["lo"]),fmt(value["hi"]),
                  value["week_better"],value["week_worse"],fmt(value["loo_min"]),fmt(value["loo_max"]))
    print("T15_6_INTERVALS_EXPLORATORY_NOT_SIMULTANEOUS True")
    print("T15_6_WEEK_DEPENDENCE_AND_SMALL_CLUSTER_LIMIT True")
    print("T15_6_T15_5_SIGNAL NO_CONSISTENT_DESCRIPTIVE_SIGNAL")
    print("T15_6_GATE NO_GO_PROMOTION NO_INDEPENDENT_HOLDOUT NO_PIT")
    print("T15_6_PREMATCH_ASSIGNMENT_CERTIFIED 0")
    print("T15_6_NO_PROVIDER_CALLS_NO_PRIVATE_WRITES_NO_REFIT_NO_PRODUCTION_CHANGES True")
    print("T15_6_STATUS PAIRED_RETROSPECTIVE_DIAGNOSTIC_COMPLETE")

def main():
    try:
        predictions=frozen_predictions(t.read(Path.home()/"KB3/private/soccer-data"))
        report(predictions)
    except (schema.Stop,t.b.pre.Stop,OSError,t.sqlite3.Error,ValueError,TypeError,KeyError,ArithmeticError) as exc:
        print("T15_6_STOP",str(exc) if isinstance(exc,(schema.Stop,t.b.pre.Stop)) else type(exc).__name__)
        raise SystemExit(1) from None

if __name__=="__main__":main()
