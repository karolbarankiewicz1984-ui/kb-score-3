"""T15.6C — paired rare-event red-card uncertainty, research only.

Exact deterministic replay of original mature DEV fit; full frozen digests
and owner receipt required. UTC ISO week cluster resampling of paired losses,
no fitting during bootstrap, provider calls, private writes or promotion.
"""
from collections import defaultdict
import math
from pathlib import Path
import random

import kb3_t15_5c_pol_red_referee_benchmark as c

r,p,schema,m=c.r,c.p,c.schema,c.m
need=schema.require
DEV,VALID,RESERVE=c.DEV,c.VALID,c.RESERVE
SPLITS=(VALID,RESERVE)
MATRIX_SHA="4436f9ccb21e55b70bbca8a18a96ae961494f15991828b166c5c11b6633a145c"
FIT_SHA="e9881e5e291d19641a80c34b65146dd9b707c252b58f2d4dd4120c90241793db"
PREDICTIONS_SHA="2f25ecb59d2aafa511ac58911736ba8eb219dbcfa2758e0cd3236cd61fce85a4"
FIT_CUTOFF="2026-02-15T12:15:00+00:00"
SCALE_DISPLAY="0.69636083"
BETA_DISPLAY="0.29655789"
EXPECTED_N=306
MATURE_DEV=(183,20,163,178,20,158)
EXPECTED_SUPPORT={
    DEV:((184,20,164,179,20,159),(184,2,182,179,2,177)),
    VALID:((61,10,51,59,10,49),(61,0,61,59,0,59)),
    RESERVE:((61,13,48,61,13,48),(61,0,61,61,0,61)),
}
SCORE_EXPECTED={
    DEV:(.11957,.21462,.21353,.35875,.35685,.38823,.38278,.12000,.12004),
    VALID:(.16393,.23704,.23630,.37247,.37167,.46651,.46429,.11113,.11119),
    RESERVE:(.21311,.28038,.27768,.42116,.42009,.58166,.57993,.11722,.11508),
}
MARKET_EXPECTED={
    VALID:(.16393,.10496,.10493,.13948,.13893,.45691,.45448),
    RESERVE:(.21311,.11040,.10842,.17871,.17797,.56904,.56716),
}
SIGNAL_EXPECTED="CONSISTENT_DESCRIPTIVE_RED_EVENT_SIGNAL_FOR_UNCERTAINTY"
REPS=20000
MIN_WEEKS=7
MIN_N=50
MIN_CLASS_WEEKS=3
MAX_DEGENERATE_FRACTION=.025
SEEDS={VALID:156201,RESERVE:156202}
METRICS=("LOGLOSS_0.5","BRIER_0.5","NLL","MAE","RMSE")
PRIMARY=METRICS[0]

def close_numbers(got,expected):
    return len(got)==len(expected) and all(math.isfinite(a) and abs(a-b)<=.5e-5+1e-9
                                          for a,b in zip(got,expected))

def verify_support(paired):
    need(len(paired)==EXPECTED_N and len({v["id"] for v in paired})==EXPECTED_N,
         "T15_5C_PAIR_DRIFT")
    need({v["split"] for v in paired}==set(EXPECTED_SUPPORT),"T15_5C_SPLIT_DRIFT")
    for split,expected in EXPECTED_SUPPORT.items():
        group=[v for v in paired if v["split"]==split]
        need(tuple(c.distribution(group,line) for line in c.LINES)==expected,
             "T15_5C_RARE_SUPPORT_DRIFT_"+split)

def verify_scores(predictions):
    verify_support(predictions)
    for split,expected in SCORE_EXPECTED.items():
        group=[v for v in predictions if v["split"]==split]
        u,v=m.scores(group,"mu_base"),m.scores(group,"mu_ref")
        actual=(u["obs"],u["mae"],v["mae"],u["rmse"],v["rmse"],
                u["nll"],v["nll"],u["mean"],v["mean"])
        need(close_numbers(actual,expected),"T15_5C_ALL_SCORE_DRIFT_"+split)
        if split in MARKET_EXPECTED:
            need(c.eval_eligible(group,.5) and not c.eval_eligible(group,1.5)
                 and c.distribution(group,1.5)[1]==0,
                 "T15_5C_MARKET_CLASS_SUPPORT_DRIFT_"+split)
            u,v=c.market(group,"mu_base",.5),c.market(group,"mu_ref",.5)
            actual=(u[0],u[1],v[1],u[2],v[2],u[3],v[3])
            need(close_numbers(actual,MARKET_EXPECTED[split]),
                 "T15_5C_MARKET_SCORE_DRIFT_"+split)
    need(c.diagnostic_signal(predictions)==SIGNAL_EXPECTED,"T15_5C_SIGNAL_DRIFT")

def frozen_predictions(rows,add):
    features,labels=c.verify_refresh(rows,add)
    matrix=c.matrix(rows,features[c.EVENT])
    need(p.sha(matrix)==MATRIX_SHA,"T15_5C_MATRIX_SHA_DRIFT")
    paired=c.pair(matrix,labels)
    verify_support(paired)
    train,cut=c.training_rows(matrix,paired)
    need(c.distribution(train)==MATURE_DEV and
         all(v["split"]==DEV for v in train) and c.dev_eligible(train) and
         sum(v["split"]==DEV for v in paired)-len(train)==1 and
         cut.isoformat()==FIT_CUTOFF,"T15_5C_MATURE_DEV_DRIFT")
    # Only the original T15.5C deterministic fitter, once; no approximation
    # using the printed 8 decimals or selection using diagnostic outcomes.
    scale,beta=m.fit(train)
    need(p.sha([scale,beta,cut.isoformat()])==FIT_SHA,"T15_5C_FIT_PARAMETERS_SHA_DRIFT")
    need(f"{scale:.8f}"==SCALE_DISPLAY and f"{beta:.8f}"==BETA_DISPLAY and
         abs(beta)<m.BETAMAX-m.EPS,"T15_5C_DISPLAYED_FIT_DRIFT")
    predictions=m.predict(paired,scale,beta)
    need(p.sha(predictions)==PREDICTIONS_SHA,"T15_5C_PREDICTIONS_SHA_DRIFT")
    verify_scores(predictions)
    return predictions

def match_losses(v):
    count=v["y"];u=v["mu_base"];w=v["mu_ref"]
    need(type(count) is int and count>=0 and type(v["active"]) is bool and
         all(math.isfinite(q) and q>0 for q in (u,w)),"INVALID_PAIRED_LOSS_INPUT")
    observed=int(count>0)
    probs=[c.probability(mu,.5) for mu in (u,w)]
    clipped=[min(1-m.EPS,max(m.EPS,q)) for q in probs]
    return (tuple(-math.log(q if observed else 1-q) for q in clipped),
            tuple((q-observed)**2 for q in probs),
            (m.poisson_nll(count,u),m.poisson_nll(count,w)),
            (abs(count-u),abs(count-w)),((count-u)**2,(count-w)**2))

def week_key(v):
    iso=schema.utc(v["ko"]).date().isocalendar()
    return f"{iso[0]}-W{iso[1]:02d}"

def week_blocks(group):
    need(len(group)==len({v["id"] for v in group}),"DUPLICATE_PAIRED_MATCH")
    need(bool(group) and len({v["split"] for v in group})==1 and
         group[0]["split"] in SPLITS,"INVALID_DIAGNOSTIC_SPLIT")
    by=defaultdict(list)
    for v in sorted(group,key=lambda q:(schema.utc(q["ko"]),q["id"])):
        by[week_key(v)].append(v)
    out=[]
    for week,rows in sorted(by.items()):
        losses=[match_losses(v) for v in rows]
        sums=tuple((sum(z[i][0] for z in losses),sum(z[i][1] for z in losses))
                   for i in range(len(METRICS)))
        n,pos,neg,active,ap,an=c.distribution(rows)
        out.append(dict(week=week,n=n,pos=pos,neg=neg,active=active,ap=ap,an=an,sums=sums))
    return out

def deltas(blocks):
    n=sum(v["n"] for v in blocks)
    need(n>0,"EMPTY_WEEK_SAMPLE")
    result=[]
    for i,metric in enumerate(METRICS):
        base=sum(v["sums"][i][0] for v in blocks)/n
        ref=sum(v["sums"][i][1] for v in blocks)/n
        # Pool squared errors per sampled match, NOT mean of weekly RMSEs.
        delta=math.sqrt(ref)-math.sqrt(base) if metric=="RMSE" else ref-base
        need(math.isfinite(delta),"NONFINITE_WEEK_DELTA")
        result.append(delta)
    return tuple(result)

def adequate(blocks):
    return (sum(v["pos"] for v in blocks)>=c.MIN_EVAL_POS and
            sum(v["neg"] for v in blocks)>=c.MIN_EVAL_NEG and
            sum(v["ap"] for v in blocks)>=c.MIN_EVAL_ACTIVE_POS and
            sum(v["an"] for v in blocks)>=c.MIN_EVAL_ACTIVE_NEG)

def percentile(sorted_values,q):
    need(bool(sorted_values) and 0<=q<=1,"INVALID_PERCENTILE")
    at=(len(sorted_values)-1)*q
    i=math.floor(at);j=min(i+1,len(sorted_values)-1)
    return sorted_values[i]+(at-i)*(sorted_values[j]-sorted_values[i])

def uncertainty(group,seed,*,reps=REPS):
    blocks=week_blocks(group)
    n=sum(v["n"] for v in blocks);k=len(blocks)
    need(n==len(group) and k>0 and type(reps) is int and reps>0,"EMPTY_DIAGNOSTIC_SAMPLE")
    points=deltas(blocks)
    weekly=[deltas([block]) for block in blocks]
    leaveout=[blocks[:i]+blocks[i+1:] for i in range(k)] if k>=2 else []
    loo=[deltas(b) for b in leaveout]
    enough=n>=MIN_N and k>=MIN_WEEKS and adequate(blocks)
    samples=[[] for _ in METRICS];zero_pos=zero_neg=degenerate=below_floors=0
    if enough:
        rng=random.Random(seed)
        for _ in range(reps):
            # One set of sampled week indices per replicate for ALL metrics.
            # Do not discard/re-draw event-free samples or resample classes:
            # that would condition on the outcome and hide rare-event risk.
            sample=[blocks[rng.randrange(k)] for __ in range(k)]
            zp=not any(v["pos"] for v in sample);zn=not any(v["neg"] for v in sample)
            zero_pos+=zp;zero_neg+=zn;degenerate+=zp or zn
            below_floors+=not adequate(sample)
            ds=deltas(sample)
            for j,d in enumerate(ds):samples[j].append(d)
    table={}
    for i,name in enumerate(METRICS):
        lo=hi=None
        if enough:
            s=sorted(samples[i]);lo=percentile(s,.025);hi=percentile(s,.975)
        table[name]=dict(delta=points[i],lo=lo,hi=hi,
             week_better=sum(v[i]<-m.EPS for v in weekly),
             week_worse=sum(v[i]>m.EPS for v in weekly),
             loo_min=min(v[i] for v in loo) if loo else None,
             loo_max=max(v[i] for v in loo) if loo else None)
    # Event/non-event LL diagnostics, not separate promotion gates.
    class_ll={}
    for label,positive in (("POS",True),("NEG",False)):
        subset=[v for v in group if (v["y"]>0)==positive]
        class_ll[label]=(len(subset),
            *(c.market(subset,key,.5)[3] if subset else None for key in ("mu_base","mu_ref")))
    observed,base,_,_=c.market(group,"mu_base",.5)
    _,ref,_,_=c.market(group,"mu_ref",.5)
    return dict(n=n,weeks=k,largest_week=max(v["n"] for v in blocks),
                blocks=blocks,positive_weeks=sum(v["pos"]>0 for v in blocks),
                negative_weeks=sum(v["neg"]>0 for v in blocks),
                loo_adequate=sum(adequate(s) for s in leaveout),
                loo_count=len(leaveout),interval_available=enough,metrics=table,
                reps=reps if enough else 0,zero_pos=zero_pos,zero_neg=zero_neg,
                degenerate=degenerate,below_floors=below_floors,class_ll=class_ll,
                calibration=(observed,base,ref,base-observed,ref-observed))

def diagnostic_gate(results):
    need(set(results)==set(SPLITS),"MISSING_DIAGNOSTIC_SPLIT")
    for split in SPLITS:
        q=results[split]
        if not q["interval_available"]:
            return "INSUFFICIENT_WEEK_OR_CLASS_SUPPORT"
        if (min(q["positive_weeks"],q["negative_weeks"])<MIN_CLASS_WEEKS or
            q["loo_adequate"]!=q["loo_count"] or
            q["degenerate"]/q["reps"]>MAX_DEGENERATE_FRACTION):
            return "RARE_EVENT_SUPPORT_FRAGILE"
    # Both splits must clear the same preregistered primary event LL gate;
    # Brier and count NLL must not worsen for ANY leave-one-week-out sample.
    # This is descriptive only and never permits promotion.
    for split in SPLITS:
        metrics=results[split]["metrics"];ll=metrics[PRIMARY]
        if not (ll["hi"] < -m.EPS and ll["loo_max"] < -m.EPS and
                metrics["BRIER_0.5"]["loo_max"] <= m.EPS and
                metrics["NLL"]["loo_max"] <= m.EPS):
            return "DESCRIPTIVE_RED_EVENT_SIGNAL_UNCERTAIN_OR_UNSTABLE"
    return "STABLE_DESCRIPTIVE_RED_EVENT_SIGNAL_FORWARD_ONLY"

def fmt(value):
    return "NA" if value is None else f"{value:.6f}"

def report(predictions):
    print("T15_6C_SCOPE POL NATIVE_RED_CARDS EVENT_PROXY PAIRED_RETROSPECTIVE_ONLY")
    print("T15_6C_T15_5C_MATRIX_FIT_PREDICTIONS_SHA_RARE_SUPPORT_AND_SCORES_VERIFIED True")
    print("T15_6C_EXACT_DEV_REPLAY_NO_NEW_PARAMETER_SELECTION_NO_BOOTSTRAP_REFIT True")
    print("T15_6C_FIXED_SCALE",SCALE_DISPLAY,"FIXED_REF_BETA",BETA_DISPLAY)
    print("T15_6C_CONFIG UTC_ISO_WEEK_CLUSTER_BOOTSTRAP REPS",REPS,"MIN_WEEKS",MIN_WEEKS,
          "MIN_N",MIN_N,"SEEDS",SEEDS[VALID],SEEDS[RESERVE])
    print("T15_6C_RARE_GATE MIN_CLASS_WEEKS",MIN_CLASS_WEEKS,
          "MAX_DEGENERATE_FRACTION",MAX_DEGENERATE_FRACTION,
          "LOO_ALL_ORIGINAL_CLASS_FLOORS",True)
    weeksets=[{week_key(v) for v in predictions if v["split"]==split} for split in SPLITS]
    print("T15_6C_SHARED_ISO_WEEKS_ACROSS_SPLITS",len(weeksets[0]&weeksets[1]))
    results={}
    for split in SPLITS:
        group=[v for v in predictions if v["split"]==split]
        result=uncertainty(group,SEEDS[split]);results[split]=result
        blocks=result["blocks"]
        print("T15_6C_SPLIT",split,"N",result["n"],"WEEKS",result["weeks"],
              "MAX_WEEK_N",result["largest_week"],"RANGE",blocks[0]["week"],blocks[-1]["week"])
        print("T15_6C_WEEK_SUPPORT",split,"WEEK N POS NEG ACTIVE ACTIVE_POS ACTIVE_NEG")
        for b in blocks:
            print(b["week"],*(b[key] for key in ("n","pos","neg","active","ap","an")))
        print("T15_6C_CLASS_WEEKS",split,"POS",result["positive_weeks"],
              "NEG",result["negative_weeks"],"LOO_ADEQUATE",result["loo_adequate"],
              "LOO_TOTAL",result["loo_count"])
        print("T15_6C_BOOTSTRAP_CLASS_SUPPORT",split,"REPS",result["reps"],
              "ZERO_POS",result["zero_pos"],"ZERO_NEG",result["zero_neg"],
              "DEGENERATE",result["degenerate"],"BELOW_ORIGINAL_CLASS_FLOORS",result["below_floors"])
        print("T15_6C_INTERVAL",split,"DESCRIPTIVE_95_PERCENTILE" if result["interval_available"]
              else "INSUFFICIENT_WEEKS_N_OR_CLASS")
        print("T15_6C_METRIC DELTA_R_MINUS_B CI_LOW CI_HIGH WEEK_BETTER WEEK_WORSE LOO_MIN LOO_MAX")
        for metric,value in result["metrics"].items():
            print(metric,fmt(value["delta"]),fmt(value["lo"]),fmt(value["hi"]),
                  value["week_better"],value["week_worse"],fmt(value["loo_min"]),fmt(value["loo_max"]))
        print("T15_6C_CLASS_LOGLOSS",split,"CLASS N LOGLOSS_B LOGLOSS_R DELTA")
        for label,(n,b,w) in result["class_ll"].items():
            print(label,n,fmt(b),fmt(w),fmt(w-b if n else None))
        print("T15_6C_CALIBRATION_IN_LARGE",split,"ACTUAL P_B P_R B_MINUS_ACTUAL R_MINUS_ACTUAL",
              *(fmt(v) for v in result["calibration"]))
        print("T15_6C_LINE_1.5",split,"SPARSE_DIAGNOSTIC_NOT_SCORED")
    print("T15_6C_ALL_BOOTSTRAP_REPLICATES_RETAINED True")
    print("T15_6C_INTERVALS_EXPLORATORY_NOT_SIMULTANEOUS True")
    print("T15_6C_WEEK_DEPENDENCE_AND_SMALL_CLUSTER_LIMIT True")
    print("T15_6C_T15_5C_SIGNAL",SIGNAL_EXPECTED)
    print("T15_6C_STABILITY_GATE",diagnostic_gate(results))
    print("T15_6C_GATE NO_GO_PROMOTION NO_INDEPENDENT_HOLDOUT NO_PIT")
    print("T15_6C_PREMATCH_ASSIGNMENT_CERTIFIED 0")
    print("T15_6C_NO_PROVIDER_CALLS_NO_PRIVATE_WRITES_NO_PRODUCTION_CHANGES True")
    print("T15_6C_STATUS PAIRED_RETROSPECTIVE_DIAGNOSTIC_COMPLETE")

def main():
    try:
        rows,add=c.read(Path.home()/"KB3/private/soccer-data")
        predictions=frozen_predictions(rows,add)
        report(predictions)
    except (schema.Stop,c.b.pre.Stop,OSError,c.sqlite3.Error,ValueError,TypeError,KeyError,ArithmeticError) as exc:
        print("T15_6C_STOP",str(exc) if isinstance(exc,(schema.Stop,c.b.pre.Stop)) else type(exc).__name__)
        raise SystemExit(1) from None

if __name__=="__main__":main()
