"""Research-only regularized, binned OVR isotonic regression for 1X2.

Protocol: minimum 100 training rows, 10 positives and negatives/class,
minimum 20 observations/bin, at most five bins, never split tied scores.
Shrink each bin rate 1:1 toward its mean input probability, apply weighted
pool-adjacent-violators, interpolate monotonically between bin centers and
clip outside them. Normalize the three maps to a simplex. No hyperparameter
search, external dependencies, live integration or production approval.
"""
import math
from bisect import bisect_right
from itertools import groupby
from src.kb3_step14_m1_math_calibration import CLASSES, order_probability

SCHEMA = "kb3-t16-3-isotonic-binned-ovr-v1"
MIN_ROWS = 100
MIN_CLASS = 10
MIN_BIN = 20
MAX_BINS = 5
SHRINK = 1.0


def _need(x, message):
    if not x:
        raise ValueError(message)


def _pav(targets, weights):
    _need(len(targets) == len(weights) and bool(targets), "PAV_SHAPE")
    _need(all(type(t) in (float, int) and math.isfinite(t) and 0 <= t <= 1
              for t in targets) and all(type(w) in (int, float)
              and math.isfinite(w) and w > 0 for w in weights), "PAV_BAD_INPUT")
    blocks = []
    for i, (t, w) in enumerate(zip(targets, weights)):
        blocks.append([i, i+1, w*t, w])
        while len(blocks) > 1 and blocks[-2][2]/blocks[-2][3] > blocks[-1][2]/blocks[-1][3]:
            a,b = blocks[-2:]
            blocks[-2:] = [[a[0], b[1], a[2]+b[2], a[3]+b[3]]]
    result = [None]*len(targets)
    for start, end, mass, weight in blocks:
        result[start:end] = [mass/weight]*(end-start)
    return result


def _fit_class(scores, outcomes):
    pos = sum(outcomes)
    _need(len(scores) == len(outcomes) and min(pos,len(outcomes)-pos) >= MIN_CLASS,
          "INSUFFICIENT_CLASS_SUPPORT")
    # Use at most five groups for any training n; groups of exactly tied
    # scores are indivisible. No outcome-based bin boundaries.
    target_size = max(MIN_BIN, math.ceil(len(scores)/MAX_BINS))
    groups = []
    for q,g in groupby(sorted(zip(scores,outcomes)),key=lambda t:t[0]):
        g=list(g)
        groups.append((q,len(g),sum(y for _,y in g)))
    bins=[]; current=[]; count=0; consumed=0
    for group in groups:
        current.append(group);count+=group[1];consumed+=group[1]
        if count >= target_size and len(scores)-consumed >= MIN_BIN and len(bins)<MAX_BINS-1:
            bins.append(current);current=[];count=0
    if current:
        if sum(x[1] for x in current)<MIN_BIN and bins:
            bins[-1].extend(current)
        else:
            bins.append(current)
    _need(3<=len(bins)<=MAX_BINS,"INSUFFICIENT_SCORE_SUPPORT")
    stats=[]
    for group in bins:
        n=sum(x[1] for x in group);p=math.fsum(x[0]*x[1] for x in group)/n
        rate=sum(x[2] for x in group)/n
        _need(n>=MIN_BIN,"BIN_SUPPORT")
        stats.append({"count":n,"positive":sum(x[2] for x in group),
                      "min_score":group[0][0],"max_score":group[-1][0],
                      "center":p,"empirical_rate":rate,
                      "target":(rate+SHRINK*p)/(1+SHRINK)})
    fitted=_pav([v["target"] for v in stats],[v["count"] for v in stats])
    for s,f in zip(stats,fitted):s["fitted"]=f
    return {"positive":pos,"negative":len(outcomes)-pos,"bins":stats}


def fit(probabilities, outcomes):
    _need(len(probabilities)==len(outcomes) and len(outcomes)>=MIN_ROWS,"NOT_ENOUGH_CALIBRATION_ROWS")
    _need(all(y in CLASSES for y in outcomes),"INVALID_OUTCOME")
    rows=[order_probability(p) for p in probabilities]
    pars={c:_fit_class([p[i] for p in rows],[int(y==c) for y in outcomes])
          for i,c in enumerate(CLASSES)}
    model={"schema":SCHEMA,"n":len(rows),"min_bin":MIN_BIN,"max_bins":MAX_BINS,
           "shrink":SHRINK,"classes":pars,"production_approved":False}
    validate(model)
    return model


def validate(model):
    _need(model.get("schema")==SCHEMA and model.get("min_bin")==MIN_BIN
          and model.get("max_bins")==MAX_BINS and model.get("shrink")==SHRINK
          and model.get("production_approved") is False
          and set(model.get("classes",{}))==set(CLASSES)
          and type(model.get("n")) is int and model["n"]>=MIN_ROWS,"MODEL_CONTRACT")
    for c in CLASSES:
        m=model["classes"][c];b=m["bins"]
        _need(3<=len(b)<=MAX_BINS,"BIN_COUNT")
        _need(all(type(i["count"]) is int and i["count"]>=MIN_BIN and
                  type(i["positive"]) is int and 0<=i["positive"]<=i["count"] and
                  all(type(i[k]) in (float,int) and math.isfinite(i[k]) and
                      0<=i[k]<=1 for k in ("min_score","center","max_score","fitted","target","empirical_rate"))
                  and i["min_score"]<=i["center"]<=i["max_score"] for i in b),"INVALID_BIN")
        _need(sum(i["count"] for i in b)==model["n"] and
              sum(i["positive"] for i in b)==m["positive"] and
              m["positive"]+m["negative"]==model["n"] and
              min(m["positive"],m["negative"])>=MIN_CLASS,"COUNT_DRIFT")
        _need(all(a["max_score"]<z["min_score"] and a["center"]<z["center"]
                  and a["fitted"]<=z["fitted"] for a,z in zip(b,b[1:])),"NON_MONOTONIC_MAP")
        _need(all(math.isclose(i["empirical_rate"],i["positive"]/i["count"],rel_tol=0,abs_tol=1e-14)
                  and math.isclose(i["target"],(i["empirical_rate"]+SHRINK*i["center"])/(1+SHRINK),
                                   rel_tol=0,abs_tol=1e-14) for i in b),"TARGET_DRIFT")
        expected=_pav([i["target"] for i in b],[i["count"] for i in b])
        _need(all(math.isclose(i["fitted"],v,rel_tol=0,abs_tol=1e-14)
                  for i,v in zip(b,expected)),"PAV_DRIFT")


def mapped(q,bins):
    centers=[v["center"] for v in bins]
    levels=[v["fitted"] for v in bins]
    if q <= centers[0]:return levels[0]
    if q >= centers[-1]:return levels[-1]
    j=bisect_right(centers,q)
    ratio=(q-centers[j-1])/(centers[j]-centers[j-1])
    return levels[j-1]+ratio*(levels[j]-levels[j-1])


def predict(p,model):
    validate(model)
    raw=order_probability(p)
    q=[mapped(v,model["classes"][c]["bins"]) for c,v in zip(CLASSES,raw)]
    total=math.fsum(q)
    _need(math.isfinite(total) and total>0,"INVALID_NORMALIZER")
    result=dict(zip(CLASSES,[v/total for v in q]))
    order_probability(result)
    return result
