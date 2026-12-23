"""Research-only FIT then diagnostic EVAL against pinned T05 membership.

Use python -m research.t16.run_platt fit DB --output CANDIDATE
then python -m research.t16.run_platt evaluate DB --candidate CANDIDATE
--candidate-sha SHA --output REPORT. Outputs created exclusively; DB immutable.
The original HOLDOUT50 is excluded from all training/scoring. EVAL224 was
previously viewed under T05; this is NOT confirmatory or a future freeze.
"""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timedelta
import hashlib
import json
from pathlib import Path
import sqlite3

from research.t16.kb3_platt import fit,predict
from src.kb3_step14_m1_math_calibration import (
    CLASSES, order_probability, temperature_probabilities, score_predictions)

DB_SHA="7f88ede26c2fb4c64c025b8f0c0981fe7aa843332bd1c0ac822f0b1a8472b8da"
FIT_PIN="cb9f836130bd08241f9aa41c06438278d72320df0e6be55ea8eb570c77fee6c2"
HOLDOUT_PIN="1848541813f14d0c8bf1064d61c37f3d01ae9af6c7cf0b6402e39a4c11544e55"
AS_OF="2026-12-23T02:22:48.199790Z"
MODEL="M0_ELO_POISSON_RESEARCH_720TRAIN_V1"
LEAGUES=set("BEL ESP FRA GER ITA NED POL TUR".split())
PROTOCOL="T16_2_FIXED_PLATT_FIT100_DIAGNOSTIC224_V1"

def sha(d):
    return hashlib.sha256(json.dumps(d,sort_keys=True,separators=(",",":"),
                           ensure_ascii=False,allow_nan=False).encode()).hexdigest()

def need(value,msg):
    if not value: raise ValueError(msg)

def utc(s):
    d=datetime.fromisoformat(s.replace("Z","+00:00"))
    need(d.utcoffset()==timedelta(0),"UTC")
    return d

def hashfile(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def load_meta(db):
    f=db.execute("select * from m0720_calibrators").fetchall()
    h=db.execute("select * from m0720_holdout_reviews").fetchall()
    need(len(f)==len(h)==1,"EXACT_FIT_REVIEW_REQUIRED")
    f,h=f[0],h[0]
    a,b=json.loads(f["payload_json"]),json.loads(h["payload_json"])
    need(sha(a)==f["candidate_sha256"]==h["candidate_sha256"]==FIT_PIN and
         sha(b)==h["review_sha256"]==HOLDOUT_PIN,"IMMUTABLE_FIT_REVIEW")
    fit_ids=a["training_forecast_ids"]; hold=b["holdout_forecast_ids"]
    need(len(set(fit_ids))==len(fit_ids)==100 and len(set(hold))==len(hold)==50
         and not set(fit_ids)&set(hold)
         and sha(fit_ids)==a["training_ids_sha256"]==f["sample_ids_sha256"]
         and sha(hold)==b["holdout_ids_sha256"]==h["forecast_ids_sha256"],"FIT_REVIEW_MEMBERS")
    need(f["production_approved"]==h["production_approved"]==0 and
         a["production_approved"] is b["production_approved"] is False and
         a["model"]==b["model"]==MODEL and a["phase"]==b["phase"]=="EARLY" and
         a["fitted_at_utc"]==f["fitted_at_utc"] and
         a["fitted_temperature"]==f["temperature"]==.7 and
         b["reviewed_at_utc"]==h["reviewed_at_utc"]=="2026-11-23T02:47:33.184434Z",
         "FIT_METADATA")
    return a,b

def checked_row(r, cutoff):
    f=json.loads(r["payload_json"]); fid=r["id"]
    need(r["league"] in LEAGUES and f["model_version"]==r["model"]==MODEL and
         f["league_country"]==r["league"] and f["provider_match_id"]==r["native_match_id"] and
         f["phase"]=="EARLY" and f["kickoff_utc"]==r["kickoff_utc"] and
         f["generated_at_utc"]==r["captured_at_utc"] and
         f["params_sha256"]==r["params_sha256"]==r["parameters_sha256"] and
         f["forecast_sha256"]==r["original_forecast_sha256"]==fid and
         sha({k:v for k,v in f.items() if k!="forecast_sha256"})==fid,"FORECAST_HASH_SCOPE")
    need(utc(r["captured_at_utc"])<=utc(r["github_server_event_utc"])<=utc(r["kickoff_utc"])-timedelta(minutes=90)
         and utc(r["kickoff_utc"])+timedelta(hours=3)<=utc(r["settled_utc"])<=utc(r["observed_utc"])<=cutoff
         and utc(r["github_server_event_utc"])<=utc(r["audit_utc"])<=cutoff,"CLOCK_EVIDENCE")
    expected="1" if r["score_home"]>r["score_away"] else "2" if r["score_home"]<r["score_away"] else "X"
    need(r["outcome"]==expected and r["settle_league"]==r["league"] and
         r["settle_native"]==r["native_match_id"],"SETTLEMENT_ID_RESULT")
    order_probability(f["p_1x2"])
    return {"fid":fid,"league":r["league"],"native":r["native_match_id"],
            "kick":r["kickoff_utc"],"capture":r["captured_at_utc"],"settled":r["observed_utc"],
            "proof":r["proof_id"],"settlement":r["settlement_sha256"],
            "p":f["p_1x2"],"y":expected}

SQL="""select f.*,s.outcome,s.score_home,s.score_away,s.league as settle_league,
 s.native_match_id as settle_native,s.settlement_sha256,s.settled_utc,s.observed_utc,
 p.original_forecast_sha256,p.github_server_event_utc,p.audit_utc,p.proof_id,m.parameters_sha256
 from forecasts f join model_meta m on f.model=m.model
 join settlements s on s.forecast_id=f.id
 join m0720_github_push_proofs p on p.forecast_id=f.id
 where f.model=?"""

def read_members(db,ids,cutoff):
    rs=[checked_row(r,cutoff) for r in db.execute(SQL+" and f.id in ("+",".join("?" for _ in ids)+")",
                                                    [MODEL]+list(ids))]
    by={r["fid"]:r for r in rs}
    need(set(by)==set(ids) and len(by)==len(ids)==len(rs),"MEMBERS_MISSING_OR_DUPLICATED")
    need(len({(r["league"],r["native"]) for r in rs})==len(rs),"FIXTURE_DUPLICATE")
    return [by[f] for f in ids]

def member_pin(rows):
    return sha({r["fid"]:[r["proof"],r["settlement"]] for r in rows})

def fitting(db):
    a,b=load_meta(db)
    rows=read_members(db,a["training_forecast_ids"],utc(a["fitted_at_utc"]))
    p=[r["p"] for r in rows];y=[r["y"] for r in rows]
    candidate=fit(p,y)
    return {"protocol":PROTOCOL,"source_db_sha256":DB_SHA,
            "source_calibrator_sha256":FIT_PIN,"excluded_holdout_sha256":HOLDOUT_PIN,
            "source_fit_ids_sha256":a["training_ids_sha256"],"source_train_member_pin":member_pin(rows),
            "fit_n":len(rows),"fit_class_counts":dict(Counter(y)),
            "training_data_cutoff_utc":a["fitted_at_utc"],
            "fit_execution_date":"2026-12-23","historical_reconstruction":True,
            "candidate":candidate,"research_only":True,"production_approved":False,
            "fit_metrics_in_sample":metrics(rows,candidate),"future_frozen":False}

def classwise(p,y):
    output={}
    for c in CLASSES:
        bins=defaultdict(list)
        for q,o in zip(p,y):bins[min(9,int(q[c]*10))].append((q[c],int(o==c)))
        vals=[{"bin":k,"count":len(v),"mean_probability":sum(a for a,b in v)/len(v),
               "observed_rate":sum(b for a,b in v)/len(v)} for k,v in sorted(bins.items())]
        output[c]={"ece10":sum(x["count"]/len(p)*abs(x["mean_probability"]-x["observed_rate"]) for x in vals),
                   "reliability":vals}
    return output

def metrics(rows,candidate):
    raw=[r["p"] for r in rows]; y=[r["y"] for r in rows]
    variants={"raw":raw,"temperature_0_7":[temperature_probabilities(p,.7) for p in raw],
              "platt":[predict(p,candidate) for p in raw]}
    return {name:{**score_predictions(p,y),"classwise":classwise(p,y)}
                    for name,p in variants.items()}

def diagnostic(db,manifest,pin):
    need(sha(manifest)==pin and manifest["protocol"]==PROTOCOL and
         manifest["source_db_sha256"]==DB_SHA and manifest["source_calibrator_sha256"]==FIT_PIN and
         manifest["excluded_holdout_sha256"]==HOLDOUT_PIN and manifest["production_approved"] is False
         and manifest["research_only"] is True and manifest["future_frozen"] is False,"CANDIDATE_PIN")
    a,b=load_meta(db)
    forbidden=set(a["training_forecast_ids"])|set(b["holdout_forecast_ids"])
    need(manifest["source_fit_ids_sha256"]==a["training_ids_sha256"],"TRAIN_PIN_CHANGED")
    # Select only strict-post-review IDs using timestamp metadata (not labels).
    fids=[r[0] for r in db.execute("""select f.id from forecasts f join settlements s on s.forecast_id=f.id
         join m0720_github_push_proofs p on p.forecast_id=f.id where f.model=?""",(MODEL,))
         if r[0] not in forbidden] # actual forecast clock selection below, before labels are read
    marks=",".join("?" for _ in fids)
    dates=db.execute("select id,captured_at_utc,kickoff_utc from forecasts where id in ("+marks+")",fids)
    cutoff=utc(b["reviewed_at_utc"])
    ids=sorted(r["id"] for r in dates if utc(r["captured_at_utc"])>cutoff and utc(r["kickoff_utc"])>cutoff)
    need(len(ids)==224 and len(set(ids))==224 and not (set(ids)&forbidden),"DIAGNOSTIC_COHORT_DRIFT")
    rows=read_members(db,ids,utc(AS_OF))
    scores=metrics(rows,manifest["candidate"])
    # Baseline parity with T05 report to 6 decimal precision.
    for name,key,expected in [("raw","brier_sum3",.607183),("raw","log_loss",1.015213),
            ("temperature_0_7","brier_sum3",.603747),("temperature_0_7","log_loss",1.011366)]:
        need(abs(scores[name][key]-expected)<.000001,"T05_BASELINE_DRIFT")
    groups=defaultdict(list);weeks=defaultdict(list)
    for r in rows:
        groups[r["league"]].append(r)
        iso=utc(r["kick"]).isocalendar()
        weeks[f"{iso.year}-W{iso.week:02}"].append(r)
    return {"protocol":PROTOCOL,"candidate_sha256":pin,"diagnostic_n":len(rows),
            "diagnostic_membership_sha256":sha(ids),"diagnostic_proof_settlement_sha256":member_pin(rows),
            "fit_overlap":0,"holdout50_overlap":0,"coverage":1.0,
            "coverage_scope":"LOCKED_REPLAY_224_ONLY","week_blocks":len(weeks),
            "metrics":scores,"per_league":{k:metrics(v,manifest["candidate"]) for k,v in sorted(groups.items())},
            "per_iso_week":{k:metrics(v,manifest["candidate"]) for k,v in sorted(weeks.items())},
            "formal_ci95":None,"reason":"PREVIOUSLY_VIEWED_DIAGNOSTIC_AND_INSUFFICIENT_BLOCKS",
            "production_approved":False,"future_test_performed":False,"automatic_selection":False}

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("stage",choices=["fit","evaluate"])
    parser.add_argument("db",type=Path);parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--candidate",type=Path);parser.add_argument("--candidate-sha")
    args=parser.parse_args()
    need(args.output.resolve()!=args.db.resolve(),"NO_SOURCE_WRITE")
    need(hashfile(args.db)==DB_SHA,"DB_SHA256")
    with sqlite3.connect(args.db.resolve().as_uri()+"?mode=ro&immutable=1",uri=True) as db:
        db.row_factory=sqlite3.Row
        db.execute("pragma query_only=ON")
        need(db.execute("pragma integrity_check").fetchall()[0][0]=="ok","DB_INTEGRITY")
        need(not db.execute("pragma foreign_key_check").fetchall(),"DB_FOREIGN_KEYS")
        if args.stage=="fit":
            result=fitting(db)
        else:
            need(args.candidate and args.candidate_sha,"CANDIDATE_REQUIRED")
            result=diagnostic(db,json.loads(args.candidate.read_text()),args.candidate_sha)
    need(hashfile(args.db)==DB_SHA,"DB_MUTATED")
    with args.output.open("x") as f:json.dump(result,f,sort_keys=True,indent=2,allow_nan=False);f.write("\n")
    print(args.stage.upper(),sha(result),args.output)
if __name__=="__main__":main()
