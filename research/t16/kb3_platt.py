"""Research-only one-vs-rest Platt/logit scaling for 1X2.

Fixed protocol: logit of each raw class probability, Platt target smoothing,
ridge 0.001 toward identity, normalized sigmoid outputs. No hyperparameter
search, auto-training, storage, clock, network or production integration.
"""
import math
from src.kb3_step14_m1_math_calibration import CLASSES, order_probability

EPS = 1e-12
RIDGE = 0.001
MIN_ROWS = 100
MIN_CLASS = 10
SCHEMA = "kb3-t16-2-platt-ovr-logit-v1"


def sigmoid(z):
    if z >= 0:
        return 1.0 / (1.0 + math.exp(-z))
    e = math.exp(z)
    return e / (1.0 + e)


def logit(q):
    p = min(1.0-EPS, max(EPS, q))
    return math.log(p) - math.log1p(-p)


def _objective(x, t, a, b):
    # Stable binary cross-entropy, regularized around identity.
    z = [a*v+b for v in x]
    n = len(x)
    return (math.fsum(max(v, 0.)-y*v+math.log1p(math.exp(-abs(v)))
                      for v, y in zip(z, t))/n
            + RIDGE*((a-1.)**2 + b*b)/2)


def _binary_fit(x, y):
    pos = sum(y)
    neg = len(y)-pos
    if min(pos, neg) < MIN_CLASS:
        raise ValueError("INSUFFICIENT_CLASS_SUPPORT")
    # Standard Platt positive and negative smoothed target levels.
    target = [(pos+1)/(pos+2) if v else 1/(neg+2) for v in y]
    a, b = 1., 0.
    n = len(x)
    for it in range(100):
        p = [sigmoid(a*v+b) for v in x]
        e = [q-t for q,t in zip(p,target)]
        w = [q*(1-q) for q in p]
        g1 = math.fsum(v*r for v,r in zip(x,e))/n+RIDGE*(a-1)
        g2 = math.fsum(e)/n+RIDGE*b
        if max(abs(g1),abs(g2)) < 1e-10:
            if a <= 0 or not math.isfinite(a+b):
                raise ValueError("NON_MONOTONIC_OR_NONFINITE_FIT")
            return {"a":a,"b":b,"positive":pos,"negative":neg,
                    "iterations":it,"gradient_inf":max(abs(g1),abs(g2))}
        h11 = math.fsum(ww*v*v for ww,v in zip(w,x))/n+RIDGE
        h12 = math.fsum(ww*v for ww,v in zip(w,x))/n
        h22 = math.fsum(w)/n+RIDGE
        det = h11*h22-h12*h12
        if not math.isfinite(det) or det <= 0:
            raise ValueError("BAD_HESSIAN")
        da, db = (h22*g1-h12*g2)/det, (h11*g2-h12*g1)/det
        old = _objective(x,target,a,b)
        descent = g1*da+g2*db
        step=1.
        for _ in range(60):
            aa, bb = a-step*da, b-step*db
            if _objective(x,target,aa,bb) <= old-1e-4*step*descent:
                a,b=aa,bb
                break
            step *= .5
        else:
            raise ValueError("NO_OPTIMIZER_DESCENT")
    raise ValueError("FIT_DID_NOT_CONVERGE")


def fit(probabilities, outcomes):
    if len(probabilities) != len(outcomes) or len(outcomes)<MIN_ROWS:
        raise ValueError("NOT_ENOUGH_CALIBRATION_ROWS")
    if any(v not in CLASSES for v in outcomes):
        raise ValueError("INVALID_OUTCOME")
    rows = [order_probability(p) for p in probabilities]
    pars = {c:_binary_fit([logit(row[i]) for row in rows],
                         [int(y==c) for y in outcomes])
            for i,c in enumerate(CLASSES)}
    return {"schema":SCHEMA,"ridge":RIDGE,"epsilon":EPS,
            "n":len(rows),"classes":pars,"production_approved":False}


def predict(p, model):
    if (model.get("schema")!=SCHEMA or model.get("ridge")!=RIDGE
            or model.get("epsilon")!=EPS or set(model.get("classes",{}))!=set(CLASSES)
            or model.get("production_approved") is not False):
        raise ValueError("MODEL_CONTRACT")
    vals = order_probability(p)
    q=[]
    for c,v in zip(CLASSES,vals):
        a,b = (model["classes"][c][k] for k in ("a","b"))
        if (type(a) not in (int,float) or type(b) not in (int,float)
                or a<=0 or not math.isfinite(a) or not math.isfinite(b)):
            raise ValueError("INVALID_COEFFICIENTS")
        q.append(sigmoid(a*logit(v)+b))
    total=math.fsum(q)
    if not math.isfinite(total) or total<=0:
        raise ValueError("INVALID_NORMALIZER")
    result=dict(zip(CLASSES,[v/total for v in q]))
    order_probability(result)
    return result
