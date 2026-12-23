"""One fixed T16.7 candidate against the already-viewed T16.6 common160.
No fitting, new forecasts, API, promotion, or protected data scoring.
"""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import sqlite3

from research.t16_6 import audit_fixed_ensemble as a
from research.t16_7 import fit_learned_ensemble as m
from src.kb3_step17_engine_comparison import MIN_BLOCKS

PROTOCOL = "T16_8_PINNED_LEARNED_DIAGNOSTIC160_V1"
CANDIDATE_COMMIT = "e828b626656615fd9033b81ed91b9b0e0257d344"
PREFIT_COMMIT = "c6de17200685f85bfd89f5441cccf90c5b033134"
LEARNED = "LEARNED_FIXED_T16_7_DIAGNOSTIC"
METHODS = a.METHODS + (LEARNED,)
KEYS = ("log_loss", "brier_sum3", "top1_accuracy", "top1_ece_5_bins")
PINS = {
    "candidate": "0b174eebaea0fb63d583512b670aeba217961c2a30aebbf3688d6ed29c852c0e",
    "protocol": "170cdbdaeea0b5fcac2df77db6070bef3fbc33c46d8a580f0545feb76306896a",
    "selection": "f812be6aefab154db2d38da689f085e67984efa4ab13a431bf9ad5eee92d3ab9",
    "fit-report": "d53ee4f75e7f77a529bd9ee7fd11155f4ca899d93cce05abefd00ea4bf07263b",
    "equal-three": "e41a640b6ad1b4fa7e9f655585f86324f32356f274bc9eaea79291c2fc58245e",
}
TRAIN_PIN = "0a197799a149b90323942df7e8055c86afc5d21c6331e11e4e7906860ca64ab8"
TRAIN_PROOF = "4cbe18a9fc20c6e30d7614ff62e6b060ed48826fc1365d52a4fb5e05f27bd180"
EVAL_PIN = "9f36d33692e33f98a22fad1a107e24a2e5dc22d8b10c7aeafe7fb87c113e9466"
EVAL_PROOF = "06ce2638d496dbf2fc9f1d50457b0ea03bde4c9bdc0c8ecf5ffedce170b8ceb4"
EVIDENCE_PATHS = {k:Path("research/t16_7/evidence")/(k+".json") for k in PINS if k!="equal-three"}
EVIDENCE_PATHS["equal-three"] = Path("research/t16_6/evidence/equal-three.json")


def verify_inputs(evidence):
    a.need(set(evidence)==set(PINS), "EVIDENCE_SET")
    for k,v in evidence.items():
        a.need(a.sha(v)==PINS[k], "EVIDENCE_PIN_"+k)
    c,s,r,p,old = (evidence[k] for k in ("candidate","selection","fit-report","protocol","equal-three"))
    a.need(p==m.SPEC and a.sha(p)==m.SPEC_PIN and c["protocol_sha256"]==PINS["protocol"]
           and c["selection_sha256"]==PINS["selection"]==r["selection_sha256"]
           and r["candidate_sha256"]==PINS["candidate"]
           and c["source_db_sha256"]==s["source_db_sha256"]==old["source_db_sha256"]==a.DB_SHA,
           "PROTOCOL_LINEAGE")
    a.need(c["schema"]=="kb3-t16-7-research-candidate-v1" and c["version"]==m.VERSION
           and c["base_order"]==list(a.BASES) and c["base_versions"]==old["base_versions"]==a.VERSIONS
           and c["base_pins"]==old["base_pins"]==a.PINS
           and c["m0_manifest_sha256"]==old["m0_manifest_sha256"]==a.M0_MANIFEST,
           "BASE_LINEAGE")
    units=c["weight_units"]
    m.validate_units(units)
    a.need(units==[13,20,27] and c["grid_denominator"]==m.GRID
           and c["weights"]=={e:u/m.GRID for e,u in zip(a.BASES,units)}, "FIXED_WEIGHT_PIN")
    a.need(c["training_n"]==r["train_count"]==s["qualified_train"]==85
           and c["training_class_counts"]==r["class_counts"]
           and c["train_membership_sha256"]==s["train_membership_sha256"]==TRAIN_PIN
           and c["train_proof_settlement_sha256"]==r["train_proof_settlement_sha256"]==TRAIN_PROOF
           and c["training_data_cutoff_utc"]==s["cutoff_utc"]==m.CUTOFF
           and c["latest_training_outcome_utc"]==s["last_train_observed_utc"]
           and a.utc(s["last_train_clock_utc"])<=a.utc(m.CUTOFF)<a.utc(s["first_strict_capture_utc"]),
           "TRAIN_LINEAGE")
    a.need(c["research_only"] is c["historical_reconstruction"] is True
           and all(c[k] is False for k in ("p3_approved_manifest","production_approved","future_frozen","future_test_performed"))
           and r["weights_fit_executed"] is True
           and all(r[k] is False for k in ("diagnostic160_labels_read","strict224_labels_read","holdout50_labels_read","eng_test_read")),
           "RESEARCH_ONLY_FLAGS")
    a.need(old["common_membership_sha256"]==s["excluded_strict160_sha256"]==EVAL_PIN
           and old["common_proof_settlement_sha256"]==EVAL_PROOF and old["diagnostic_n"]==160
           and old["week_blocks"]==5 and old["fresh_independent_eval_n"]==0, "EVAL_LINEAGE")
    return units


def check_scope(ids,train,forbidden,fit_ids,hold_ids):
    a.need(len(ids)==len(set(ids))==160 and a.sha(ids)==EVAL_PIN, "EVAL_MEMBERSHIP")
    a.need(len(train)==len(set(train))==85 and a.sha(train)==TRAIN_PIN, "TRAIN_MEMBERSHIP")
    a.need(set(ids)<=forbidden and not set(ids)&(set(train)|fit_ids|hold_ids), "EVAL_OVERLAP")


def grouped(games):
    leagues,weeks=defaultdict(list),defaultdict(list)
    for g in games:
        leagues[g["league"]].append(g)
        weeks[a.iso_week(g["kickoff_utc"])].append(g)
    return leagues,weeks


def check_baselines(games,old):
    leagues,weeks=grouped(games)
    a.need(a.summary(games)==old["scores"]
           and {k:a.summary(v) for k,v in sorted(leagues.items())}==old["per_league"]
           and {k:a.summary(v) for k,v in sorted(weeks.items())}==old["per_week"]
           and a.diversity(games)==old["diversity"]
           and dict(Counter(g["outcome_1x2"] for g in games))==old["outcome_counts"],
           "BASELINE_PARITY")
    return leagues,weeks


def add_candidate(games,units):
    for g in games:
        a.need(set(g["predictions"])==set(a.METHODS), "PREEXISTING_OR_MISSING_PREDICTION")
        g["predictions"][LEARNED]={"p_1x2":m.predict({e:g["predictions"][e]["p_1x2"] for e in a.BASES},units)}


def score(games):
    return {e:a.metric(games,e) for e in METHODS}


def deltas(scores):
    return {e:{k:scores[LEARNED][k]-scores[e][k] for k in KEYS} for e in a.METHODS}


def audit(db,evidence):
    # All candidate/protocol and membership checks before accessing EVAL outcome rows.
    units=verify_inputs(evidence)
    fit,hold=a.load_meta(db)
    ids,coverage=a.select_metadata(db,fit,hold)
    selected,train,forbidden=m.select(db)  # metadata only, checks fixture identity and clocks
    a.need(selected==evidence["selection"], "METADATA_SELECTION_PARITY")
    fids,hids=set(fit["training_forecast_ids"]),set(hold["holdout_forecast_ids"])
    check_scope(ids,train,forbidden,fids,hids)
    old=evidence["equal-three"]
    a.need(coverage==old["coverage"],"COVERAGE_PARITY")
    games,pin=a.read_common(db,ids,fids|hids|set(train))
    a.need(pin==EVAL_PROOF and len(games)==160, "EVAL_PROOF_SETTLEMENT_PIN")
    leagues,weeks=check_baselines(games,old)
    add_candidate(games,units)
    scores=score(games)
    per_league={k:score(v) for k,v in sorted(leagues.items())}
    per_week={k:score(v) for k,v in sorted(weeks.items())}
    ci={e:{k:a.paired_ci(games,LEARNED,e,k) for k in ("log_loss","brier_sum3","top1_accuracy")} for e in a.METHODS}
    a.need(len(weeks)==5<MIN_BLOCKS==7 and all(x["ci95"] is None for v in ci.values() for x in v.values()),
           "FORMAL_CI_NOT_AVAILABLE")
    return {
        "protocol":PROTOCOL,"candidate_commit":CANDIDATE_COMMIT,"prefit_commit":PREFIT_COMMIT,
        "input_canonical_sha256":PINS,"source_db_sha256":a.DB_SHA,"archive_as_of_utc":a.AS_OF,
        "candidate_weight_units":units,"grid_denominator":m.GRID,"base_order":list(a.BASES),
        "train_n":85,"train_membership_sha256":TRAIN_PIN,"train_proof_settlement_sha256":TRAIN_PROOF,
        "eval_membership_sha256":EVAL_PIN,"eval_proof_settlement_sha256":pin,"coverage":coverage,
        "train_eval_overlap":0,"train_eval_fixture_overlap":0,"fit100_overlap":0,"holdout50_overlap":0,
        "baseline_parity_global_league_week_diversity_outcomes":True,"diagnostic_n":len(games),
        "outcome_counts":dict(Counter(g["outcome_1x2"] for g in games)),
        "week_counts":{k:len(v) for k,v in sorted(weeks.items())},"week_blocks":len(weeks),
        "formal_min_week_blocks":MIN_BLOCKS,"scores":scores,"per_league":per_league,"per_week":per_week,
        "delta_learned_minus_reference":deltas(scores),
        "per_league_delta":{k:deltas(v) for k,v in per_league.items()},
        "paired_ci_diagnostic":ci,"formal_ci95":None,
        "comparison_scope":"ALREADY_VIEWED_EXACT160_RETROSPECTIVE_DIAGNOSTIC",
        "train_labels_read":False,"protected_holdout50_labels_read":False,"eng_test_read":False,
        "weights_refitted":False,"hyperparameter_search":False,"fresh_independent_eval_n":0,
        "candidate_host_attested_freeze":False,"p3_approved_manifest":False,
        "formal_gate_pass":False,"production_approved":False,"automatic_selection":False,
        "sport_provider_calls":0,"status":"T16_8_PINNED_DIAGNOSTIC_COMPLETE_NO_PROMOTION",
    }


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("db",type=Path)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    a.need(not args.output.exists() and args.output.resolve()!=args.db.resolve(),"NO_OVERWRITE")
    evidence={k:json.loads(p.read_text()) for k,p in EVIDENCE_PATHS.items()}
    verify_inputs(evidence)
    a.need(a.hashfile(args.db)==a.DB_SHA,"SOURCE_DB_PIN")
    with sqlite3.connect(args.db.resolve().as_uri()+"?mode=ro&immutable=1",uri=True) as db:
        db.row_factory=sqlite3.Row
        db.execute("PRAGMA query_only=ON")
        a.need(db.execute("PRAGMA integrity_check").fetchall()[0][0]=="ok","DB_INTEGRITY")
        a.need(not db.execute("PRAGMA foreign_key_check").fetchall(),"DB_FOREIGN_KEYS")
        result=audit(db,evidence)
    a.need(a.hashfile(args.db)==a.DB_SHA,"DB_MUTATED")
    m.write_exclusive(args.output,result)
    print(result["status"],a.sha(result))


if __name__=="__main__":
    main()
