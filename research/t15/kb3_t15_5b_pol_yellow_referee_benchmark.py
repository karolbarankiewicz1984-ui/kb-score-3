"""T15.5B: preregistered POL yellow-card retrospective paired diagnostic.

Use the frozen T15.4B cohort and both profile hashes. Only a single shared
team-context scale and one pooled referee slope are fitted in memory on matured
DEV labels; no provider HTTP, private writes, production or PIT claim.
"""
from contextlib import closing
from datetime import datetime, timezone
from fractions import Fraction
import math
from pathlib import Path
import sqlite3

import kb3_t15_4b_pol_rolling_profiles_refresh as x
import kb3_t15_5_pol_fouls_referee_benchmark as m

r,l,p,b,schema=x.r,x.l,x.p,x.b,x.schema
need=schema.require
EVENT,OBSERVED=x.MODES
DEV,VALID,RESERVE=x.SPLITS
FIELD="yellow_cards"
EXPECTED_HASHES={
    EVENT:"10d9675a477345f3441191c786b64a84e3e4ddf5689196c94c73cd43efa8a7b8",
    OBSERVED:"675b811a67cd01cb859dad0b66b8669f0032639209235153b51f2f7b1b3303ca",
}
IDENTITY_SHA="ded7e3f297d012f57b1496293e4c29abea272fc95d89edd258fe058f0d0506b2"
LABEL_SHA="f72d8480fa74deb4a13892484b78cdf43c5c048636c3f2b1da57845fe9450c36"
EXPECTED_SUPPORT={
    DEV:(184,183,178,173,167,163),
    VALID:(61,61,59,59,57,57),
    RESERVE:(61,59,59,56,56,56),
}
EXPECTED_TOTAL=(306,303,296,288,280,276)
LINES=(3.5,4.5,5.5)
THRESHOLDS=(2,5,10,20)
MIN_TRAIN=100
MIN_ACTIVE=80

def attach_sides(db,by,rows):
    """Retain native home/away side counts from the same pinned receipt."""
    lookup={v["id"]:v for v in rows}
    seen=set()
    for group in by.values():
        for item in group:
            t=item["target"];f=t["fixture"];v=lookup[f["id"]]
            need(v["id"] not in seen,"DUPLICATE_TEAM_FIXTURE");seen.add(v["id"])
            v["home"]=schema.native(f["home"],"team")
            v["away"]=schema.native(f["away"],"team")
            need(v["home"]!=v["away"],"TEAM_ID_CONFLICT")
            v["sides"]=None
            if v["values"][FIELD] is not None:
                ep=t["endpoint"]+"/stats";saved=b.b0.receipt(db,ep)
                need(saved is not None and p.raw_sha(db,ep)==t["stats_sha256"],"YELLOW_RECEIPT_DRIFT")
                data=schema.obj(saved[0]["data"])
                need(p.exact_periods(data,FIELD),"YELLOW_PERIOD_DRIFT")
                both=data["overview"][FIELD]["all"]
                sides=(both["home"],both["away"])
                need(all(type(k) is int and k>=0 for k in sides) and
                     sum(sides)==v["values"][FIELD],"YELLOW_SIDE_SUM_DRIFT")
                v["sides"]=sides
    need(seen==set(lookup),"TEAM_FIXTURE_COVERAGE_DRIFT")

def read(store,now=None):
    """Same single read-only snapshot as T15.4B, plus pinned native sides."""
    now=now or datetime.now(timezone.utc)
    directory=store/l.DIRNAME;plan=l.marker_plan(store,directory)
    path=store/"history.sqlite";l.pilot.secure_db_file(path)
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)) as db:
        db.execute("PRAGMA query_only=ON");db.execute("BEGIN")
        bad,jp,hp,ha,fp,fr=l.immutable_anchor(db,plan,store,now,True)
        l.e.old.check_pins(db,plan["source_anchor"])
        out=l.audit_receipts(db,plan)
        diag=l.read_diagnostic(db,directory)
        x.verify_complete(out,diag,bad)
        need(b.auto.unresolved_attempts(db)==bad and not b.auto.unresolved_probes(db),
             "REVIEWED_HISTORY_DRIFT")
        by,_,_,_=x.a.make_plan(db,now,bad)
        l.verify_inventory(by,plan,out["accepted"],jp,hp,ha,fp,fr)
        x.verify_inventory(by)
        add=x.added_identities(fp,fr,hp,ha,plan,out["accepted"])
        rows=r.materialize(db,by,now)
        attach_sides(db,by,rows)
    return rows,add

def support_tuple(features,labels):
    c=x.counts(features,labels,FIELD)
    return tuple(c[k] for k in ("targets","label","joint2","joint5","joint10","joint20"))

def verify_refresh(rows,add):
    # Reconstruct the original T15.4 and rerun all T15.4B checks first.
    _,features,labels=x.compare(rows,add)
    event=features[EVENT]
    for mode,expected in EXPECTED_HASHES.items():
        need(p.sha(features[mode])==expected,"T15_4B_FEATURE_SHA_DRIFT_"+mode)
    need(p.sha([x.identity(q) for q in event])==IDENTITY_SHA,"TARGET_IDENTITY_SHA_DRIFT")
    need(p.sha([[q["id"],labels[q["id"]]] for q in event])==LABEL_SHA,"TARGET_LABEL_SHA_DRIFT")
    for s,expected in EXPECTED_SUPPORT.items():
        need(support_tuple([q for q in event if q["split"]==s],labels)==expected,
             "T15_4B_SPLIT_SUPPORT_DRIFT")
    need(support_tuple(event,labels)==EXPECTED_TOTAL,"T15_4B_TOTAL_SUPPORT_DRIFT")
    need(all(q["fields"][FIELD]["league_n"]==q["fields"][FIELD]["ref_n"]==0 and
             not q["assignment_certified"] for q in features[OBSERVED]),
         "OBSERVED_HISTORY_SCOPE_DRIFT")
    return features,labels

def matrix(rows,event):
    ordered=r.ordered(rows);lookup={v["id"]:v for v in rows}
    need(len(lookup)==len(rows),"DUPLICATE_FIXTURE")
    # Check every native side pair, including target labels, independently of
    # constructing historical features; missing exact data remain missing.
    for q in rows:
        v=q["values"][FIELD];s=q["sides"]
        need((v is None and s is None) or
             (type(v) is int and v>=0 and isinstance(s,tuple) and len(s)==2
              and all(type(k) is int and k>=0 for k in s) and sum(s)==v),
             "YELLOW_SIDE_SUM_DRIFT")
        need(q["home"]!=q["away"],"TEAM_ID_CONFLICT")
    result=[]
    for f in event:
        t=lookup[f["id"]];cutoff=t["ko"]-r.CUTOFF
        need(f["cutoff"]==cutoff.isoformat() and not f["assignment_certified"],
             "TARGET_CUTOFF_DRIFT")
        earlier=[v for v in ordered if v["id"]!=t["id"] and
                 v["ko"]+r.MATURITY<=cutoff and v["sides"] is not None]
        q=f["fields"][FIELD]
        need(q["league_n"]==len(earlier) and q["league_mean"] is not None,
             "LEAGUE_PRIOR_DRIFT")
        league=Fraction(*q["league_mean"])
        need(sum(sum(v["sides"]) for v in earlier)==league*len(earlier),
             "LEAGUE_SIDE_TOTAL_DRIFT")
        base=m.team_base(earlier,t["home"],t["away"],league)
        supported=q["ref_n"]>=m.MIN_REF and not f["ref_missing"]
        z=math.log(max(m.FLOOR,float(Fraction(*q["shrunk"])))/max(m.FLOOR,float(league))) if supported else 0.0
        need(math.isfinite(z) and math.isfinite(base),"NONFINITE_FEATURE")
        result.append(dict(id=t["id"],split=f["split"],ko=t["ko"].isoformat(),
                           base=base,z=z,ref_n=q["ref_n"],active=supported))
    need(len(result)==len(event)==len({v["id"] for v in result}),"TARGET_MATRIX_DRIFT")
    return result

def pair(matrix,labels):
    # Pair only after forming all target features, never choose rows by signal.
    result=[dict(q,y=labels[q["id"]][FIELD]) for q in matrix if labels[q["id"]][FIELD] is not None]
    need(len(result)==EXPECTED_TOTAL[1] and all(sum(v["split"]==s for v in result)==e[1]
                                              for s,e in EXPECTED_SUPPORT.items()),
         "PAIR_COUNT_DRIFT")
    return result

def fit(matrix,paired):
    train,cut=m.training_rows(matrix,paired)
    need(len(train)>=MIN_TRAIN and sum(v["active"] for v in train)>=MIN_ACTIVE,
         "INSUFFICIENT_MATURE_YELLOW_DEV_SUPPORT")
    scale,beta=m.fit(train)
    return train,cut,scale,beta

def signal(predictions):
    # Primary NLL + non-worse MAE on ALL paired rows, in BOTH diagnostic
    # splits. Fixed market lines reported separately, never used to tune fit.
    return ("CONSISTENT_DESCRIPTIVE_SIGNAL_FOR_UNCERTAINTY"
            if m.diagnostic_signal(predictions) else "NO_CONSISTENT_DESCRIPTIVE_SIGNAL")

def report(features,labels,matrix,paired,train,cut,scale,beta,predictions):
    print("T15_5B_SCOPE POL YELLOW_CARDS EVENT_PROXY RETROSPECTIVE_ONLY")
    print("T15_5B_T15_4B_BOTH_FEATURE_IDENTITY_LABEL_SHA_VERIFIED True")
    print("T15_5B_CONFIG TEAM_K",m.TEAM_K,"REF_K",r.K,"MIN_REF",m.MIN_REF,
          "RIDGE",m.RIDGE,"BETA_BOUND",m.BETAMAX,"FLOOR",m.FLOOR)
    print("T15_5B_MATURE_DEV_MIN",MIN_TRAIN,"ACTIVE_MIN",MIN_ACTIVE)
    print("T15_5B_FIT_DEV_N",len(train),"ACTIVE",sum(v["active"] for v in train),
          "REF_GE20",sum(v["ref_n"]>=20 for v in train))
    print("T15_5B_FIT_DEV_MATURITY_EXCLUDED",sum(v["split"]==DEV for v in paired)-len(train))
    print("T15_5B_FIT_CUTOFF_UTC",cut.isoformat())
    print("T15_5B_FIT_SHARED_SCALE",f"{scale:.8f}","REF_BETA",f"{beta:.8f}")
    print("T15_5B_FIT_BETA_BOUNDARY",abs(beta)>=m.BETAMAX-m.EPS)
    print("T15_5B_PAIRED_LABELS",len(paired),"BASE_REF_SAME_ROWS",True)
    print("T15_5B_SCORES SPLIT SAMPLE N OBS MAE_B MAE_R RMSE_B RMSE_R NLL_B NLL_R MEAN_B MEAN_R")
    for split in r.SPLITS:
        for threshold in (0,*THRESHOLDS):
            group=[v for v in predictions if v["split"]==split and v["ref_n"]>=threshold]
            if not group:continue
            u,v=m.scores(group,"mu_base"),m.scores(group,"mu_ref")
            print(split,"ALL" if threshold==0 else "GE"+str(threshold),len(group),
                  *(f"{q:.5f}" for q in (u["obs"],u["mae"],v["mae"],u["rmse"],v["rmse"],
                    u["nll"],v["nll"],u["mean"],v["mean"])))
    print("T15_5B_MARKETS SPLIT LINE N ACTUAL P_B P_R BRIER_B BRIER_R LOGLOSS_B LOGLOSS_R")
    for split in (VALID,RESERVE):
        group=[v for v in predictions if v["split"]==split]
        for line in LINES:
            u,v=m.market(group,"mu_base",line),m.market(group,"mu_ref",line)
            print(split,line,len(group),*(f"{q:.5f}" for q in (u[0],u[1],v[1],u[2],v[2],u[3],v[3])))
    print("T15_5B_MATRIX_SHA256",p.sha(matrix))
    print("T15_5B_FIT_PARAMETERS_SHA256",p.sha([scale,beta,cut.isoformat()]))
    print("T15_5B_PAIRED_PREDICTIONS_SHA256",p.sha(predictions))
    print("T15_5B_SIGNAL",signal(predictions))
    print("T15_5B_DEV_IN_SAMPLE VALID_RESERVE_DIAGNOSTIC_NOT_INDEPENDENT_HOLDOUT")
    print("T15_5B_OBSERVED_HISTORY_FIT False PREMATCH_ASSIGNMENT_CERTIFIED 0")
    print("T15_5B_NO_PROVIDER_CALLS_NO_PRIVATE_WRITES_NO_PRODUCTION_CHANGES_NO_PIT_CERTIFICATION True")
    print("T15_5B_STATUS RETROSPECTIVE_DIAGNOSTIC_COMPLETE")

def main():
    try:
        rows,add=read(Path.home()/"KB3/private/soccer-data")
        features,labels=verify_refresh(rows,add)
        data=matrix(rows,features[EVENT]);paired=pair(data,labels)
        train,cut,scale,beta=fit(data,paired)
        predictions=m.predict(paired,scale,beta)
        report(features,labels,data,paired,train,cut,scale,beta,predictions)
    except (schema.Stop,b.pre.Stop,OSError,sqlite3.Error,ValueError,TypeError,KeyError,ArithmeticError) as exc:
        print("T15_5B_STOP",str(exc) if isinstance(exc,(schema.Stop,b.pre.Stop)) else type(exc).__name__)
        raise SystemExit(1) from None

if __name__=="__main__":main()
