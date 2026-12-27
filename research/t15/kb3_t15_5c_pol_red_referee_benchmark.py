"""T15.5C — exact native red cards: rare-event and count paired diagnostic.

Frozen T15.4B cohort and clocks, identical team baseline/labels for both
variants. Fit only if mature DEV has sufficient observed events/non-events.
No production change, PIT claim, provider query or private writes.
"""
from contextlib import closing
from datetime import datetime, timezone
from fractions import Fraction
import math
from pathlib import Path
import sqlite3

import kb3_t15_5b_pol_yellow_referee_benchmark as y

x,r,l,p,b,schema,m=y.x,y.r,y.l,y.p,y.b,y.schema,y.m
need=schema.require
EVENT,OBSERVED=y.EVENT,y.OBSERVED
DEV,VALID,RESERVE=y.DEV,y.VALID,y.RESERVE
FIELD="red_cards"
EXPECTED_SUPPORT={
    DEV:(184,184,179,175,168,164),
    VALID:(61,61,59,59,57,57),
    RESERVE:(61,61,61,58,58,58),
}
EXPECTED_TOTAL=(306,306,299,292,283,279)
THRESHOLDS=(2,5,10,20)
LINES=(.5,1.5)
# Red cards are sparse; retain the shared shrinkage model but avoid the
# yellow/fouls 0.1 intensity floor. Predeclared, never tuned on diagnostics.
FLOOR=.01
MIN_TRAIN=100
MIN_ACTIVE=80
MIN_DEV_POS=15
MIN_DEV_NEG=15
MIN_DEV_ACTIVE_POS=10
MIN_DEV_ACTIVE_NEG=10
MIN_EVAL_POS=5
MIN_EVAL_NEG=5
MIN_EVAL_ACTIVE_POS=3
MIN_EVAL_ACTIVE_NEG=3

def attach_sides(db,by,rows):
    lookup={v["id"]:v for v in rows};seen=set()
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
                need(saved is not None and p.raw_sha(db,ep)==t["stats_sha256"],"RED_RECEIPT_DRIFT")
                data=schema.obj(saved[0]["data"])
                need(p.exact_periods(data,FIELD),"RED_PERIOD_DRIFT")
                both=data["overview"][FIELD]["all"]
                sides=(both["home"],both["away"])
                need(all(type(k) is int and k>=0 for k in sides) and
                     sum(sides)==v["values"][FIELD],"RED_SIDE_SUM_DRIFT")
                v["sides"]=sides
    need(seen==set(lookup),"TEAM_FIXTURE_COVERAGE_DRIFT")

def read(store,now=None):
    """Same single read-only snapshot and strict anchors as T15.4B/T15.5B."""
    now=now or datetime.now(timezone.utc)
    directory=store/l.DIRNAME;plan=l.marker_plan(store,directory)
    path=store/"history.sqlite";l.pilot.secure_db_file(path)
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)) as db:
        db.execute("PRAGMA query_only=ON");db.execute("BEGIN")
        bad,jp,hp,ha,fp,fr=l.immutable_anchor(db,plan,store,now,True)
        l.e.old.check_pins(db,plan["source_anchor"])
        out=l.audit_receipts(db,plan);diag=l.read_diagnostic(db,directory)
        x.verify_complete(out,diag,bad)
        need(b.auto.unresolved_attempts(db)==bad and not b.auto.unresolved_probes(db),
             "REVIEWED_HISTORY_DRIFT")
        by,_,_,_=x.a.make_plan(db,now,bad)
        l.verify_inventory(by,plan,out["accepted"],jp,hp,ha,fp,fr)
        x.verify_inventory(by)
        add=x.added_identities(fp,fr,hp,ha,plan,out["accepted"])
        rows=r.materialize(db,by,now);attach_sides(db,by,rows)
    return rows,add

def support_tuple(features,labels):
    c=x.counts(features,labels,FIELD)
    return tuple(c[k] for k in ("targets","label","joint2","joint5","joint10","joint20"))

def verify_refresh(rows,add):
    # Reuse the earlier exact four SHA checks on ALL fields; does not execute
    # the yellow benchmark or fit. Then independently bind red support.
    features,labels=y.verify_refresh(rows,add)
    event=features[EVENT]
    for s,expected in EXPECTED_SUPPORT.items():
        need(support_tuple([q for q in event if q["split"]==s],labels)==expected,
             "T15_4B_RED_SPLIT_SUPPORT_DRIFT")
    need(support_tuple(event,labels)==EXPECTED_TOTAL,"T15_4B_RED_TOTAL_SUPPORT_DRIFT")
    need(all(q["fields"][FIELD]["league_n"]==q["fields"][FIELD]["ref_n"]==0 and
             not q["assignment_certified"] for q in features[OBSERVED]),
         "OBSERVED_HISTORY_RED_SCOPE_DRIFT")
    return features,labels

def team_base(earlier,home,away,league):
    # Identical role-pooled shrinkage as T15.5B but red-specific common floor.
    prior=league/2
    profiles={home:[[],[]],away:[[],[]]}
    for v in earlier:
        h,aw=v["sides"]
        if v["home"] in profiles:
            profiles[v["home"]][0].append(h);profiles[v["home"]][1].append(aw)
        if v["away"] in profiles:
            profiles[v["away"]][0].append(aw);profiles[v["away"]][1].append(h)
    hc,hcon=(m.shrunk(ys,prior) for ys in profiles[home])
    ac,acon=(m.shrunk(ys,prior) for ys in profiles[away])
    return max(FLOOR,float((hc+acon+ac+hcon)/2))

def matrix(rows,event):
    ordered=r.ordered(rows);lookup={v["id"]:v for v in rows}
    need(len(lookup)==len(rows),"DUPLICATE_FIXTURE")
    for q in rows:
        v=q["values"][FIELD];s=q["sides"]
        need((v is None and s is None) or
             (type(v) is int and v>=0 and isinstance(s,tuple) and len(s)==2
              and all(type(k) is int and k>=0 for k in s) and sum(s)==v),
             "RED_SIDE_SUM_DRIFT")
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
        base=team_base(earlier,t["home"],t["away"],league)
        supported=q["ref_n"]>=m.MIN_REF and not f["ref_missing"]
        z=math.log(max(FLOOR,float(Fraction(*q["shrunk"])))/max(FLOOR,float(league))) if supported else 0.0
        need(math.isfinite(z) and math.isfinite(base),"NONFINITE_FEATURE")
        result.append(dict(id=t["id"],split=f["split"],ko=t["ko"].isoformat(),
                           base=base,z=z,ref_n=q["ref_n"],active=supported))
    need(len(result)==len(event)==len({v["id"] for v in result}),"TARGET_MATRIX_DRIFT")
    return result

def pair(matrix,labels):
    result=[dict(q,y=labels[q["id"]][FIELD]) for q in matrix if labels[q["id"]][FIELD] is not None]
    need(len(result)==EXPECTED_TOTAL[1] and all(sum(v["split"]==s for v in result)==e[1]
                                              for s,e in EXPECTED_SUPPORT.items()),
         "PAIR_COUNT_DRIFT")
    need(all(type(v["y"]) is int and v["y"]>=0 for v in result),"INVALID_RED_COUNT")
    return result

def distribution(group,line=.5):
    """Event/non-event counts, including active-profile counts."""
    n=len(group);positive=sum(v["y"]>line for v in group)
    active=sum(v["active"] for v in group)
    active_positive=sum(v["active"] and v["y"]>line for v in group)
    return (n,positive,n-positive,active,active_positive,active-active_positive)

def training_rows(matrix,paired):
    cut=min(schema.utc(v["ko"])-r.CUTOFF for v in matrix if v["split"]==VALID)
    train=[v for v in paired if v["split"]==DEV and schema.utc(v["ko"])+r.MATURITY<=cut]
    return train,cut

def dev_eligible(group):
    n,pos,neg,active,ap,an=distribution(group)
    return (n>=MIN_TRAIN and active>=MIN_ACTIVE and pos>=MIN_DEV_POS and neg>=MIN_DEV_NEG
            and ap>=MIN_DEV_ACTIVE_POS and an>=MIN_DEV_ACTIVE_NEG)

def eval_eligible(group,line=.5):
    _,pos,neg,_,ap,an=distribution(group,line)
    return pos>=MIN_EVAL_POS and neg>=MIN_EVAL_NEG and ap>=MIN_EVAL_ACTIVE_POS and an>=MIN_EVAL_ACTIVE_NEG

def probability(mu,line):
    need(math.isfinite(mu) and mu>0 and line in LINES,"INVALID_RED_PROBABILITY_INPUT")
    # P(X>=1) and P(X>=2). expm1 avoids cancellation for sparse counts.
    if line==.5:return -math.expm1(-mu)
    return min(1.0,max(0.0,-math.expm1(math.log1p(mu)-mu)))

def market(group,key,line):
    pairs=[(int(v["y"]>line),probability(v[key],line)) for v in group]
    def logloss(observed,q):
        q=min(1-m.EPS,max(m.EPS,q))
        return -math.log(q if observed else 1-q)
    return (m.average([a for a,_ in pairs]),m.average([q for _,q in pairs]),
            m.average([(a-q)**2 for a,q in pairs]),m.average([logloss(a,q) for a,q in pairs]))

def diagnostic_signal(predictions):
    # Primary 0.5 event Log Loss; Brier and count NLL are guard metrics.
    # No positive conclusion unless both diagnostic splits clear class floors.
    groups=[[v for v in predictions if v["split"]==s] for s in (VALID,RESERVE)]
    if not all(eval_eligible(g) for g in groups):return "INSUFFICIENT_DIAGNOSTIC_EVENT_SUPPORT"
    for g in groups:
        a,c=market(g,"mu_base",.5),market(g,"mu_ref",.5)
        u,v=m.scores(g,"mu_base"),m.scores(g,"mu_ref")
        if not (c[3]<a[3]-m.EPS and c[2]<=a[2]+m.EPS and v["nll"]<=u["nll"]+m.EPS):
            return "NO_CONSISTENT_DESCRIPTIVE_RED_EVENT_SIGNAL"
    return "CONSISTENT_DESCRIPTIVE_RED_EVENT_SIGNAL_FOR_UNCERTAINTY"

def report_feasibility(matrix,paired,train,cut):
    print("T15_5C_SCOPE POL NATIVE_RED_CARDS EVENT_PROXY RETROSPECTIVE_ONLY")
    print("T15_5C_T15_4B_BOTH_FEATURE_IDENTITY_LABEL_SHA_VERIFIED True")
    print("T15_5C_CONFIG TEAM_K",m.TEAM_K,"REF_K",r.K,"MIN_REF",m.MIN_REF,
          "RIDGE",m.RIDGE,"BETA_BOUND",m.BETAMAX,"FLOOR",FLOOR)
    print("T15_5C_DEV_MIN N ACTIVE POS NEG ACTIVE_POS ACTIVE_NEG",
          MIN_TRAIN,MIN_ACTIVE,MIN_DEV_POS,MIN_DEV_NEG,MIN_DEV_ACTIVE_POS,MIN_DEV_ACTIVE_NEG)
    print("T15_5C_EVAL_MIN POS NEG ACTIVE_POS ACTIVE_NEG",
          MIN_EVAL_POS,MIN_EVAL_NEG,MIN_EVAL_ACTIVE_POS,MIN_EVAL_ACTIVE_NEG)
    print("T15_5C_PAIRED_LABELS",len(paired),"BASE_REF_SAME_ROWS",True)
    print("T15_5C_RARE_SUPPORT SPLIT LINE N POS NEG ACTIVE ACTIVE_POS ACTIVE_NEG")
    for s in r.SPLITS:
        g=[v for v in paired if v["split"]==s]
        for line in LINES:print(s,line,*distribution(g,line))
    print("MATURE_DEV",.5,*distribution(train))
    print("T15_5C_FIT_DEV_MATURITY_EXCLUDED",sum(v["split"]==DEV for v in paired)-len(train))
    print("T15_5C_FIT_CUTOFF_UTC",cut.isoformat())
    print("T15_5C_MATRIX_SHA256",p.sha(matrix))

def report_scores(matrix,paired,train,cut,scale,beta,predictions):
    print("T15_5C_FIT_SHARED_SCALE",f"{scale:.8f}","REF_BETA",f"{beta:.8f}",
          "BETA_BOUNDARY",abs(beta)>=m.BETAMAX-m.EPS)
    print("T15_5C_SCORES SPLIT N OBS MAE_B MAE_R RMSE_B RMSE_R NLL_B NLL_R MEAN_B MEAN_R")
    for s in r.SPLITS:
        g=[v for v in predictions if v["split"]==s]
        u,v=m.scores(g,"mu_base"),m.scores(g,"mu_ref")
        print(s,len(g),*(f"{q:.5f}" for q in (u["obs"],u["mae"],v["mae"],u["rmse"],v["rmse"],
                                              u["nll"],v["nll"],u["mean"],v["mean"])))
    print("T15_5C_MARKETS SPLIT LINE N ACTUAL P_B P_R BRIER_B BRIER_R LOGLOSS_B LOGLOSS_R CLASS_SUPPORT")
    for s in (VALID,RESERVE):
        g=[v for v in predictions if v["split"]==s]
        for line in LINES:
            adequate=eval_eligible(g,line)
            if line==1.5 and not adequate:
                print(s,line,len(g),"SPARSE_DIAGNOSTIC_NOT_SCORED")
                continue
            u,v=market(g,"mu_base",line),market(g,"mu_ref",line)
            print(s,line,len(g),*(f"{q:.5f}" for q in (u[0],u[1],v[1],u[2],v[2],u[3],v[3])),
                  "ADEQUATE" if adequate else "SPARSE_NO_GATE")
    print("T15_5C_MATRIX_SHA256",p.sha(matrix))
    print("T15_5C_FIT_PARAMETERS_SHA256",p.sha([scale,beta,cut.isoformat()]))
    print("T15_5C_PAIRED_PREDICTIONS_SHA256",p.sha(predictions))
    print("T15_5C_SIGNAL",diagnostic_signal(predictions))

def finish(status):
    print("T15_5C_DEV_IN_SAMPLE VALID_RESERVE_DIAGNOSTIC_NOT_INDEPENDENT_HOLDOUT")
    print("T15_5C_GATE NO_GO_PROMOTION NO_INDEPENDENT_HOLDOUT NO_PIT")
    print("T15_5C_OBSERVED_HISTORY_FIT False PREMATCH_ASSIGNMENT_CERTIFIED 0")
    print("T15_5C_NO_PROVIDER_CALLS_NO_PRIVATE_WRITES_NO_PRODUCTION_CHANGES_NO_PIT_CERTIFICATION True")
    print("T15_5C_STATUS",status)

def run(rows,add):
    features,labels=verify_refresh(rows,add)
    data=matrix(rows,features[EVENT]);paired=pair(data,labels)
    train,cut=training_rows(data,paired)
    report_feasibility(data,paired,train,cut)
    if not dev_eligible(train):
        print("T15_5C_SIGNAL INSUFFICIENT_MATURE_DEV_EVENT_SUPPORT")
        finish("READ_ONLY_FEASIBILITY_COMPLETE_NO_FIT")
        return
    scale,beta=m.fit(train)
    pred=m.predict(paired,scale,beta)
    report_scores(data,paired,train,cut,scale,beta,pred)
    finish("RETROSPECTIVE_DIAGNOSTIC_COMPLETE")

def main():
    try:
        rows,add=read(Path.home()/"KB3/private/soccer-data")
        run(rows,add)
    except (schema.Stop,b.pre.Stop,OSError,sqlite3.Error,ValueError,TypeError,KeyError,ArithmeticError) as exc:
        print("T15_5C_STOP",str(exc) if isinstance(exc,(schema.Stop,b.pre.Stop)) else type(exc).__name__)
        raise SystemExit(1) from None

if __name__=="__main__":main()
