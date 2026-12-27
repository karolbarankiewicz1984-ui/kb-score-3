"""T15.5 native POL: isolated retrospective matched-pair fouls diagnostic.

One shared team-context baseline; one pooled referee slope fitted on matured
DEV labels only. No private writes, credentials, provider calls, PIT claim or
production model changes. Both historical outcomes and assignment are proxies.
"""
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
from fractions import Fraction
import math
from pathlib import Path
import sqlite3

import kb3_t15_4_pol_rolling_profiles as r

x,a,p,b,schema=r.x,r.a,r.p,r.b,r.schema
need=schema.require
EVENT,OBSERVED=r.MODES
DEV,VALID,RESERVE=r.SPLITS
EXPECTED_HASHES={
    EVENT:"ca29e4050f1949654046a08456ff313c3cea2c153bd5cfb904d1fa0900957ddd",
    OBSERVED:"675b811a67cd01cb859dad0b66b8669f0032639209235153b51f2f7b1b3303ca",
}
EXPECTED_SUPPORT={
    DEV:(184,103,64,22,1),VALID:(61,61,58,49,13),RESERVE:(61,61,61,56,39)
}
TEAM_K=10
MIN_REF=2
RIDGE=10.0
BETAMAX=2.0
FLOOR=.1
LINES=(19.5,24.5,29.5)
EPS=1e-12

def read(store):
    # Reuse the exact T15.4 verification path in a single read-only snapshot.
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
             and all(q["shape"]=="ID" for q in out["accepted"])
             and len({q["ref_id"] for q in out["accepted"]})==23
             and len(prior)==26,"T15_3D_COMPLETION_DRIFT")
        by,_,_,_=a.make_plan(db,now,bad)
        r.verify_inventory(by)
        rows=r.materialize(db,by,now)
        lookup={v["id"]:v for v in rows}
        for group in by.values():
            for item in group:
                t=item["target"];m=t["fixture"];v=lookup[m["id"]]
                v["home"]=schema.native(m["home"],"team")
                v["away"]=schema.native(m["away"],"team")
                need(v["home"]!=v["away"],"TEAM_ID_CONFLICT")
                v["sides"]=None
                if v["values"]["fouls"] is not None:
                    ep=t["endpoint"]+"/stats";saved=b.b0.receipt(db,ep)
                    data=schema.obj(saved[0]["data"])
                    need(p.raw_sha(db,ep)==t["stats_sha256"] and
                         p.exact_periods(data,"fouls"),"FOULS_RECEIPT_DRIFT")
                    all_=data["overview"]["fouls"]["all"]
                    v["sides"]=(all_["home"],all_["away"])
                    need(sum(v["sides"])==v["values"]["fouls"],"FOULS_SIDE_SUM_DRIFT")
    return rows

def verify_t154(rows,features):
    need(len(rows)==918 and all(len(features[m])==306 for m in r.MODES),
         "T15_4_SCOPE_DRIFT")
    for mode,expected in EXPECTED_HASHES.items():
        need(p.sha(features[mode])==expected,"T15_4_FEATURE_SHA_DRIFT_"+mode)
    labels={v["id"]:v["values"] for v in rows}
    for split,expected in EXPECTED_SUPPORT.items():
        subset=[z for z in features[EVENT] if z["split"]==split]
        c=r.counts(subset,labels,"fouls")
        need(tuple(c[k] for k in ("targets","label","joint2","joint5","joint10"))==expected,
             "T15_4_SUPPORT_DRIFT")
    need(all(z["fields"]["fouls"]["league_n"]==z["fields"]["fouls"]["ref_n"]==0
             and not z["assignment_certified"] for z in features[OBSERVED]),
         "OBSERVED_HISTORY_SCOPE_DRIFT")

def shrunk(values,prior):
    return (sum(values)+TEAM_K*prior)/(len(values)+TEAM_K)

def team_base(earlier,home,away,league):
    # Pool home/away roles within each team; use committed/conceded sides.
    prior=league/2
    profiles={home:[[],[]],away:[[],[]]}
    for v in earlier:
        if v["sides"] is None:continue
        h,aw=v["sides"]
        if v["home"] in profiles:
            profiles[v["home"]][0].append(h);profiles[v["home"]][1].append(aw)
        if v["away"] in profiles:
            profiles[v["away"]][0].append(aw);profiles[v["away"]][1].append(h)
    hc,hcon=(shrunk(ys,prior) for ys in profiles[home])
    ac,acon=(shrunk(ys,prior) for ys in profiles[away])
    return max(FLOOR,float((hc+acon+ac+hcon)/2))

def feature_rows(rows,event):
    """No label/label availability used to select target rows or form features."""
    ordered=r.ordered(rows);lookup={v["id"]:v for v in rows}
    need(len(lookup)==len(rows),"DUPLICATE_FIXTURE")
    result=[]
    for f in event:
        t=lookup[f["id"]];cutoff=t["ko"]-r.CUTOFF
        need(f["cutoff"]==cutoff.isoformat() and not f["assignment_certified"],
             "TARGET_CUTOFF_DRIFT")
        earlier=[v for v in ordered if v["id"]!=t["id"] and v["ko"]+r.MATURITY<=cutoff
                 and v["sides"] is not None]
        q=f["fields"]["fouls"]
        need(q["league_n"]==len(earlier) and q["league_mean"] is not None,
             "LEAGUE_PRIOR_DRIFT")
        league=Fraction(*q["league_mean"])
        need(sum(sum(v["sides"]) for v in earlier)==league*len(earlier),
             "LEAGUE_SIDE_TOTAL_DRIFT")
        base=team_base(earlier,t["home"],t["away"],league)
        supported=q["ref_n"]>=MIN_REF and not f["ref_missing"]
        # Scale the already shrunk referee profile by league mean (log ratio).
        # Missing/low support gets exactly the baseline; no estimated ID effects.
        z=math.log(max(FLOOR,float(Fraction(*q["shrunk"])))/
                   max(FLOOR,float(league))) if supported else 0.0
        need(math.isfinite(z) and math.isfinite(base),"NONFINITE_FEATURE")
        result.append({"id":t["id"],"split":f["split"],"ko":t["ko"].isoformat(),
                       "base":base,"z":z,"ref_n":q["ref_n"],"active":supported})
    need(len(result)==len(event)==len({v["id"] for v in result}),"TARGET_MATRIX_DRIFT")
    return result

def attach_labels(matrix,rows):
    lookup={v["id"]:v["values"]["fouls"] for v in rows}
    return [dict(f,y=lookup[f["id"]]) for f in matrix if lookup[f["id"]] is not None]

def training_rows(matrix,paired):
    # Fit only DEV labels mature before the earliest VALID prediction cutoff.
    cut=min(schema.utc(v["ko"])-r.CUTOFF for v in matrix if v["split"]==VALID)
    train=[v for v in paired if v["split"]==DEV and schema.utc(v["ko"])+r.MATURITY<=cut]
    need(len(train)>=60 and sum(v["active"] for v in train)>=25,
         "INSUFFICIENT_MATURE_DEV_SUPPORT")
    return train,cut

def fit(train):
    need(all(v["split"]==DEV for v in train),"FIT_OUTSIDE_DEV")
    need(len(train)>0 and sum(v["y"] for v in train)>0,"NO_DEV_OUTCOMES")
    scale=sum(v["y"] for v in train)/sum(v["base"] for v in train)
    # Shared baseline calibration, fixed for both models. Candidate fits only
    # one ridge-penalized Poisson slope (bounded), no validation hyperparameters.
    def gradient(beta):
        return RIDGE*beta+sum(v["z"]*(scale*v["base"]*math.exp(beta*v["z"])-v["y"])
                             for v in train)
    lo,hi=-BETAMAX,BETAMAX
    if gradient(lo)>=0:beta=lo
    elif gradient(hi)<=0:beta=hi
    else:
        for _ in range(80):
            mid=(lo+hi)/2
            if gradient(mid)>0:hi=mid
            else:lo=mid
        beta=(lo+hi)/2
    need(math.isfinite(scale) and scale>0 and math.isfinite(beta),"FIT_NONFINITE")
    return scale,beta

def predict(matrix,scale,beta):
    out=[]
    for v in matrix:
        mu=scale*v["base"];candidate=mu*math.exp(beta*v["z"])
        need(all(math.isfinite(m) and m>0 for m in (mu,candidate)),"PREDICTION_NONFINITE")
        out.append(dict(v,mu_base=mu,mu_ref=candidate))
    return out

def poisson_nll(y,mu):
    return mu-y*math.log(mu)+math.lgamma(y+1)

def over_probability(mu,line):
    # Fixed half-integer lines; P(Y>line) for a Poisson count, not actual odds.
    term=math.exp(-mu);cdf=term
    for k in range(1,math.floor(line)+1):
        term*=mu/k;cdf+=term
    return min(1.0,max(0.0,1.0-cdf))

def average(xs):
    return sum(xs)/len(xs)

def scores(group,key):
    return {"n":len(group),"obs":average([v["y"] for v in group]),
            "mean":average([v[key] for v in group]),
            "mae":average([abs(v["y"]-v[key]) for v in group]),
            "rmse":math.sqrt(average([(v["y"]-v[key])**2 for v in group])),
            "nll":average([poisson_nll(v["y"],v[key]) for v in group])}

def market(group,key,line):
    pairs=[(int(v["y"]>line),over_probability(v[key],line)) for v in group]
    def logloss(y,q):
        q=min(1-EPS,max(EPS,q))
        return -math.log(q if y else 1-q)
    return (average([y for y,_ in pairs]),average([q for _,q in pairs]),
            average([(y-q)**2 for y,q in pairs]),average([logloss(y,q) for y,q in pairs]))

def diagnostic_signal(predictions):
    # Predeclared descriptive rule only; never promotion or statistical proof.
    for split in (VALID,RESERVE):
        group=[v for v in predictions if v["split"]==split]
        if not group:return False
        a1=scores(group,"mu_base");a2=scores(group,"mu_ref")
        if not (a2["nll"]<a1["nll"]-EPS and a2["mae"]<=a1["mae"]+EPS):
            return False
    return True

def report(rows,features,matrix,paired,train,cut,scale,beta,predictions):
    print("T15_5_SCOPE POL FOULS EVENT_PROXY RETROSPECTIVE_ONLY")
    print("T15_5_T15_4_BOTH_FEATURE_HASHES_VERIFIED True")
    print("T15_5_CONFIG TEAM_K",TEAM_K,"REF_K",r.K,"MIN_REF",MIN_REF,"RIDGE",RIDGE,"BETA_BOUND",BETAMAX)
    print("T15_5_MATRIX_SHA256",p.sha(matrix))
    print("T15_5_FIT_DEV_N",len(train),"ACTIVE",sum(v["active"] for v in train),
          "REF_GE5",sum(v["ref_n"]>=5 for v in train))
    print("T15_5_FIT_DEV_MATURITY_EXCLUDED",sum(v["split"]==DEV for v in paired)-len(train))
    print("T15_5_FIT_CUTOFF_UTC",cut.isoformat())
    print("T15_5_FIT_SHARED_SCALE",f"{scale:.8f}","REF_BETA",f"{beta:.8f}")
    print("T15_5_FIT_BETA_BOUNDARY",abs(beta)>=BETAMAX-EPS)
    print("T15_5_PAIRED_LABELS",len(paired),"BASE_REF_SAME_ROWS",True)
    print("T15_5_SCORES SPLIT SAMPLE N OBS MAE_B MAE_R RMSE_B RMSE_R NLL_B NLL_R MEAN_B MEAN_R")
    for split in r.SPLITS:
        for label in ("ALL","GE2","GE5"):
            group=[v for v in predictions if v["split"]==split and
                   (label=="ALL" or v["ref_n"]>=int(label[-1]))]
            if not group:continue
            u,v=scores(group,"mu_base"),scores(group,"mu_ref")
            print(split,label,len(group),*(f"{q:.4f}" for q in (
                u["obs"],u["mae"],v["mae"],u["rmse"],v["rmse"],u["nll"],v["nll"],u["mean"],v["mean"])))
    print("T15_5_MARKETS SPLIT LINE N ACTUAL P_B P_R BRIER_B BRIER_R LOGLOSS_B LOGLOSS_R")
    for split in (VALID,RESERVE):
        group=[v for v in predictions if v["split"]==split]
        for line in LINES:
            u,v=market(group,"mu_base",line),market(group,"mu_ref",line)
            print(split,line,len(group),*(f"{q:.5f}" for q in (u[0],u[1],v[1],u[2],v[2],u[3],v[3])))
    print("T15_5_SIGNAL","CONSISTENT_DESCRIPTIVE_SIGNAL_FOR_T15_6" if diagnostic_signal(predictions)
          else "NO_CONSISTENT_DESCRIPTIVE_SIGNAL")
    print("T15_5_DEV_IN_SAMPLE VALID_RESERVE_DIAGNOSTIC_NOT_INDEPENDENT_HOLDOUT")
    print("T15_5_OBSERVED_HISTORY_FIT False PREMATCH_ASSIGNMENT_CERTIFIED 0")
    print("T15_5_NO_PROVIDER_CALLS_NO_PRIVATE_WRITES_NO_PRODUCTION_CHANGES_NO_PIT_CERTIFICATION True")
    print("T15_5_STATUS RETROSPECTIVE_DIAGNOSTIC_COMPLETE")

def main():
    try:
        rows=read(Path.home()/"KB3/private/soccer-data")
        features=r.make_features(rows);verify_t154(rows,features)
        matrix=feature_rows(rows,features[EVENT]);paired=attach_labels(matrix,rows)
        need(len(paired)==225 and all(sum(v["split"]==s for v in paired)==e[1]
                                      for s,e in EXPECTED_SUPPORT.items()),"PAIR_COUNT_DRIFT")
        train,cut=training_rows(matrix,paired);scale,beta=fit(train)
        # Freeze fit before all evaluation; identical feature matrix and labels.
        predictions=predict(paired,scale,beta)
        report(rows,features,matrix,paired,train,cut,scale,beta,predictions)
    except (schema.Stop,b.pre.Stop,OSError,sqlite3.Error,ValueError,TypeError,KeyError,ArithmeticError) as exc:
        print("T15_5_STOP",str(exc) if isinstance(exc,(schema.Stop,b.pre.Stop)) else type(exc).__name__)
        raise SystemExit(1) from None

if __name__=="__main__":main()
