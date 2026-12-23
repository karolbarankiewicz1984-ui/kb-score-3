"""Fixed FIT100 -> historical diagnostic224 for T16.3, isolated and read-only.
Use the exact T16.2 source and metadata verifiers. No protected ENG TEST,
original HOLDOUT50 scoring, source writes, new data or automatic promotion.
"""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import sqlite3

from research.t16 import kb3_isotonic as iso
from research.t16.kb3_platt import predict as platt_predict
from research.t16.run_platt import (DB_SHA,FIT_PIN,HOLDOUT_PIN,AS_OF,MODEL,
    sha,need,utc,hashfile,load_meta,read_members,member_pin,classwise)
from src.kb3_step14_m1_math_calibration import temperature_probabilities,score_predictions,CLASSES

PROTOCOL="T16_3_FIXED_BINNED_ISOTONIC_FIT100_DIAGNOSTIC224_V1"
PLATT_PIN="973ce79b639cef7fc5a2a382234d285efb58cfe410659ba4311a23e54c71a687"
PREVIOUS_REPORT_PIN="5f52c2850d04052ef5487d43ebcc0e4ac74af4fbf2f451719442d6637725f270"
FIT_MEMBER_PIN="a2ed0c3ff4c8d95935588058f003a9b46ca8cf3f0e973edadc340f1e42075d0e"
EVAL_IDS_PIN="fa1710dbc7136295630b55c40385274608893ed7f3dd08b2bfca39a95f1f360e"
EVAL_MEMBER_PIN="ca083d2323de001cdc98baea10960eeac7e176c65b228b98e87aaeb5d7834979"
METRICS=("n","brier_sum3","log_loss","top1_ece_10bins","top1_accuracy")


def source_pins():
    root=Path(__file__).resolve().parent
    return {"algorithm_file_sha256":hashfile(root/"kb3_isotonic.py"),
            "source_reader_sha256":hashfile(root/"run_platt.py"),
            "runner_file_sha256":hashfile(Path(__file__))}


def summaries(rows,candidate,platt=None):
    raw=[r["p"] for r in rows];y=[r["y"] for r in rows]
    predictions={"raw":raw,"temperature_0_7":[temperature_probabilities(p,.7) for p in raw],
                 "isotonic":[iso.predict(p,candidate) for p in raw]}
    if platt is not None:predictions["platt"]=[platt_predict(p,platt) for p in raw]
    return {name:{**score_predictions(pred,y),"classwise":classwise(pred,y)}
            for name,pred in predictions.items()}


def fitting(db):
    f,h=load_meta(db)
    rows=read_members(db,f["training_forecast_ids"],utc(f["fitted_at_utc"]))
    need(member_pin(rows)==FIT_MEMBER_PIN,"FIT_MEMBERS_DRIFT")
    c=iso.fit([r["p"] for r in rows],[r["y"] for r in rows])
    return {"protocol":PROTOCOL,"source_db_sha256":DB_SHA,
            "source_calibrator_sha256":FIT_PIN,"excluded_holdout_sha256":HOLDOUT_PIN,
            "fit_ids_sha256":f["training_ids_sha256"],"fit_member_pin":member_pin(rows),
            "fit_n":len(rows),"fit_class_counts":dict(Counter(r["y"] for r in rows)),
            "training_data_cutoff_utc":f["fitted_at_utc"],
            "experiment_date":"2026-12-23","historical_reconstruction":True,
            **source_pins(),"candidate":c,"fit_metrics_in_sample":summaries(rows,c),
            "research_only":True,"production_approved":False,"future_frozen":False}


def check_baselines(new,old):
    for name in ("raw","temperature_0_7","platt"):
        for key in METRICS:
            need(abs(new[name][key]-old[name][key])<1e-11,"BASELINE_PARITY_"+name+"_"+key)


def diagnostic(db,candidate,pin,platt,old):
    need(sha(candidate)==pin and candidate["protocol"]==PROTOCOL and
         candidate["source_db_sha256"]==DB_SHA and candidate["source_calibrator_sha256"]==FIT_PIN and
         candidate["excluded_holdout_sha256"]==HOLDOUT_PIN and candidate["fit_member_pin"]==FIT_MEMBER_PIN
         and candidate["research_only"] is True and candidate["production_approved"] is False
         and candidate["future_frozen"] is False,"CANDIDATE_PIN")
    need(all(candidate[k]==v for k,v in source_pins().items()),"CODE_PIN_DRIFT")
    iso.validate(candidate["candidate"])
    need(sha(platt)==PLATT_PIN and sha(old)==PREVIOUS_REPORT_PIN and old["candidate_sha256"]==PLATT_PIN,
         "PREVIOUS_EVIDENCE_PIN")
    f,h=load_meta(db)
    need(candidate["fit_ids_sha256"]==f["training_ids_sha256"],"FIT_IDS_DRIFT")
    forbidden=set(f["training_forecast_ids"])|set(h["holdout_forecast_ids"])
    cutoff=utc(h["reviewed_at_utc"])
    # Determine membership from forecast clock and existence of proof+settlement,
    # BEFORE accessing later outcomes. No outcome-based inclusion.
    ids=sorted(r["id"] for r in db.execute("""select f.id,f.captured_at_utc,f.kickoff_utc
      from forecasts f join settlements s on s.forecast_id=f.id
      join m0720_github_push_proofs p on p.forecast_id=f.id where f.model=?""",(MODEL,))
      if r["id"] not in forbidden and utc(r["captured_at_utc"])>cutoff and utc(r["kickoff_utc"])>cutoff)
    need(len(ids)==len(set(ids))==224 and sha(ids)==old["diagnostic_membership_sha256"]==EVAL_IDS_PIN
         and not set(ids)&forbidden,"EVAL_MEMBERS_DRIFT")
    rows=read_members(db,ids,utc(AS_OF))
    need(member_pin(rows)==old["diagnostic_proof_settlement_sha256"]==EVAL_MEMBER_PIN,"EVAL_PROOF_PIN")
    c=candidate["candidate"];p=platt["candidate"]
    scores=summaries(rows,c,p)
    check_baselines(scores,old["metrics"])
    groups=defaultdict(list);weeks=defaultdict(list)
    for r in rows:
        groups[r["league"]].append(r)
        w=utc(r["kick"]).isocalendar()
        weeks[f"{w.year}-W{w.week:02}"].append(r)
    by_l={k:summaries(v,c,p) for k,v in sorted(groups.items())}
    by_w={k:summaries(v,c,p) for k,v in sorted(weeks.items())}
    for actual,previous in [(by_l,old["per_league"]),(by_w,old["per_iso_week"])]:
        need(set(actual)==set(previous),"GROUP_SCOPE_DRIFT")
        for k in actual:check_baselines(actual[k],previous[k])
    clipped={}
    for cl in CLASSES:
        b=c["classes"][cl]["bins"]
        clipped[cl]={"below_first_center":sum(r["p"][cl]<b[0]["center"] for r in rows),
                     "above_last_center":sum(r["p"][cl]>b[-1]["center"] for r in rows)}
    return {"protocol":PROTOCOL,"candidate_sha256":pin,"platt_candidate_sha256":PLATT_PIN,
            "prior_report_sha256":PREVIOUS_REPORT_PIN,"diagnostic_n":len(rows),
            "diagnostic_membership_sha256":sha(ids),"diagnostic_proof_settlement_sha256":member_pin(rows),
            "fit_overlap":0,"holdout50_overlap":0,"coverage":1.0,
            "coverage_scope":"LOCKED_REPLAY_224_ONLY","week_blocks":len(weeks),
            "metrics":scores,"per_league":by_l,"per_iso_week":by_w,"class_endpoint_clipping":clipped,
            "baseline_parity_t16_2":"PASS","formal_ci95":None,
            "reason":"PREVIOUSLY_VIEWED_DIAGNOSTIC_AND_INSUFFICIENT_BLOCKS",
            "production_approved":False,"future_test_performed":False,"automatic_selection":False}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("stage",choices=["fit","evaluate"])
    parser.add_argument("db",type=Path)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--candidate",type=Path);parser.add_argument("--candidate-sha")
    parser.add_argument("--platt-candidate",type=Path);parser.add_argument("--platt-report",type=Path)
    a=parser.parse_args()
    need(a.output.resolve()!=a.db.resolve(),"NO_SOURCE_WRITE")
    need(hashfile(a.db)==DB_SHA,"DB_SHA256")
    with sqlite3.connect(a.db.resolve().as_uri()+"?mode=ro&immutable=1",uri=True) as db:
        db.row_factory=sqlite3.Row;db.execute("pragma query_only=ON")
        need(db.execute("pragma integrity_check").fetchall()[0][0]=="ok","DB_INTEGRITY")
        need(not db.execute("pragma foreign_key_check").fetchall(),"DB_FOREIGN_KEYS")
        if a.stage=="fit":
            r=fitting(db)
        else:
            need(a.candidate and a.candidate_sha and a.platt_candidate and a.platt_report,"CANDIDATE_AND_PRIOR_REQUIRED")
            r=diagnostic(db,json.loads(a.candidate.read_text()),a.candidate_sha,
                         json.loads(a.platt_candidate.read_text()),json.loads(a.platt_report.read_text()))
    need(hashfile(a.db)==DB_SHA,"DB_MUTATED")
    with a.output.open("x") as f:json.dump(r,f,sort_keys=True,indent=2,allow_nan=False);f.write("\n")
    print(a.stage.upper(),sha(r),a.output)
if __name__=="__main__":main()
