"""One TRAIN-only, regularized simplex fit on pinned T06 archive.
The later strict224 (including T16.6's 160), HOLDOUT50 and ENG TEST labels
are never selected. Selection is metadata-only, pinned before fit.
No inference on validation, approval, prospective freeze, or network.
"""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import sqlite3

from research.t16_6 import audit_fixed_ensemble as a
from src.kb3_step17_engine_comparison import LABELS, prob, metric, iso_week

PROTOCOL = "T16_7_POOLED_GRID60_L2_TRAIN_ONLY_V1"
CUTOFF = "2026-11-23T02:47:33.184434Z"
VERSION = "KB3_T16_7_REGULARIZED_LINEAR_POOL_RESEARCH_V1"
GRID = 60
FLOOR = 3
LAMBDA = .1
MIN_TRAIN = 80
MIN_CLASS = 10
MIN_WEEKS = 2
LEARNED = "LEARNED_TRAIN_ONLY"
CLOCKS = ("captured_at_utc", "kickoff_utc", "observed_utc", "settled_utc",
          "audit_utc", "child_audit")
SPEC = {
    "protocol":PROTOCOL,"base_order":list(a.BASES),"base_versions":a.VERSIONS,
    "base_pins":a.PINS,"source_db_sha256":a.DB_SHA,"cutoff_utc":CUTOFF,"clock_cutoff_inclusive":True,
    "grid_denominator":GRID,"minimum_weight_units":FLOOR,"l2_lambda":LAMBDA,
    "objective":"mean_negative_log_likelihood_plus_lambda_over_2_sum_squared_distance_from_equal",
    "tie_break":"objective_then_squared_distance_then_units_in_base_order",
    "min_train_pooled":MIN_TRAIN,"min_class_pooled":MIN_CLASS,"min_train_week_blocks":MIN_WEEKS,
    "scope":"ONE_EXPLORATORY_POOLED_FIT_NOT_FORMAL_GATE_NOT_T16_4_PER_LEAGUE",
    "exclude_holdout50":True,"exclude_strict224":True,
    "allow_previous_fit100_members":True,"no_eval_labels_read":True,
    "no_hyperparameter_search":True,"production_approved":False
}
SPEC_PIN = a.sha(SPEC)


def selection_rows(rows,fit_ids,hold_ids):
    cutoff=a.utc(CUTOFF)
    strict=a.strict_ids(rows,fit_ids,hold_ids,cutoff)
    forbidden=hold_ids | set(strict)
    earlier=[r for r in rows if r["settled"] and r["proof"] and r["children"]==2
             and r["id"] not in forbidden]
    train=[]; exclusions=Counter()
    for r in earlier:
        late=[k for k in CLOCKS if r[k] is None or a.utc(r[k])>cutoff]
        if late:
            exclusions.update(late)
        else:
            train.append(r)
    train.sort(key=lambda r:r["id"])
    a.need(len({r["id"] for r in train})==len(train),"DUPLICATE_TRAIN_ID")
    a.need(not {r["id"] for r in train}&forbidden,"PROTECTED_OR_DIAGNOSTIC_OVERLAP")
    return strict, earlier, train, dict(exclusions)


def select(db):
    fit,hold=a.load_meta(db)
    a.need(hold["reviewed_at_utc"]==CUTOFF,"REVIEW_CUTOFF_DRIFT")
    common,old=a.select_metadata(db,fit,hold)
    rs=db.execute("""SELECT f.id,f.league,f.native_match_id,f.captured_at_utc,f.kickoff_utc,
      s.observed_utc,s.settled_utc,p.audit_utc,
      (s.forecast_id IS NOT NULL) AS settled,(p.forecast_id IS NOT NULL) AS proof,
      (SELECT count(*) FROM step17_frozen_challengers c JOIN step17_challenger_host_proofs cp
        ON cp.challenger_sha256=c.challenger_sha256 WHERE c.source_m0_forecast_sha256=f.id) AS children,
      (SELECT max(cp.audited_at_utc) FROM step17_frozen_challengers c JOIN step17_challenger_host_proofs cp
        ON cp.challenger_sha256=c.challenger_sha256 WHERE c.source_m0_forecast_sha256=f.id) AS child_audit
      FROM forecasts f LEFT JOIN settlements s ON s.forecast_id=f.id
      LEFT JOIN m0720_github_push_proofs p ON p.forecast_id=f.id WHERE f.model=?""", (a.MODEL,)).fetchall()
    fids,hids=set(fit["training_forecast_ids"]),set(hold["holdout_forecast_ids"])
    strict,earlier,train,exclusions=selection_rows(rs,fids,hids)
    ids=[r["id"] for r in train]
    forbidden=hids|set(strict)
    by={r["id"]:r for r in rs}
    a.need(len(rs)==len(by)==503 and len(strict)==224 and a.sha(strict)==a.DIAG_IDS_PIN
           and a.sha(common)=="9f36d33692e33f98a22fad1a107e24a2e5dc22d8b10c7aeafe7fb87c113e9466"
           and len(earlier)==97 and len(ids)==85,"PINNED_SELECTION_DRIFT")
    fixtures={(r["league"],r["native_match_id"]) for r in train}
    a.need(len(fixtures)==len(ids) and not fixtures&{(by[f]["league"],by[f]["native_match_id"]) for f in forbidden},
           "PROTECTED_OR_DIAGNOSTIC_FIXTURE_OVERLAP")
    first_diag=min(a.utc(by[f]["captured_at_utc"]) for f in strict)
    a.need(max(a.utc(r[k]) for r in train for k in CLOCKS)<=a.utc(CUTOFF)<first_diag,
           "CHRONOLOGY_DRIFT")
    report={"protocol_sha256":SPEC_PIN,"source_db_sha256":a.DB_SHA,"cutoff_utc":CUTOFF,
            "earlier_common":len(earlier),"qualified_train":len(train),"excluded_by_clock":len(earlier)-len(train),
            "overlapping_exclusion_counts":exclusions,
            "train_membership_sha256":a.sha(ids),"train_clock_map_sha256":a.sha({r["id"]:{k:r[k] for k in CLOCKS} for r in train}),
            "excluded_holdout50_sha256":a.HOLDOUT_PIN,"excluded_strict224_sha256":a.DIAG_IDS_PIN,
            "excluded_strict160_sha256":a.sha(common),"overlap_holdout":0,"overlap_strict224":0,"overlap_strict160":0,
            "previous_fit100_overlap":len(set(ids)&fids),
            "fit_week_counts":dict(Counter(iso_week(r["kickoff_utc"]) for r in train)),
            "fit_league_counts":dict(Counter(r["league"] for r in train)),
            "rows_at_cutoff":sum(any(a.utc(r[k])==a.utc(CUTOFF) for k in CLOCKS) for r in train),
            "last_train_clock_utc":max((r[k] for r in train for k in CLOCKS),key=a.utc),
            "last_train_observed_utc":max((r["observed_utc"] for r in train),key=a.utc),
            "first_strict_capture_utc":min((by[f]["captured_at_utc"] for f in strict),key=a.utc),
            "outcome_labels_read":False,"strict160_scored":False}
    return report,ids,forbidden


def grid():
    for x in range(FLOOR, GRID-2*FLOOR+1):
        for y in range(FLOOR, GRID-x-FLOOR+1):
            yield (x,y,GRID-x-y)


def validate_units(units):
    a.need(type(units) in (tuple,list) and len(units)==3 and
           all(type(x) is int and FLOOR<=x<=GRID-2*FLOOR for x in units)
           and sum(units)==GRID,"INVALID_WEIGHT_GRID")


def predict(preds,units):
    validate_units(units)
    a.need(set(preds)==set(a.BASES),"EXACT_THREE_DISTINCT_BASES_REQUIRED")
    for p in preds.values(): prob(p)
    return a.ordered({k:math.fsum((u/GRID)*preds[e][k] for e,u in zip(a.BASES,units)) for k in LABELS})


def training_vectors(games):
    a.need(len(games)>=MIN_TRAIN and len({(g["league"],g["fixture_id"]) for g in games})==len(games),
           "TRAIN_SIZE_OR_DUPLICATE")
    counts=Counter(g["outcome_1x2"] for g in games)
    a.need(set(counts)==set(LABELS) and min(counts.values())>=MIN_CLASS,"INSUFFICIENT_CLASS_SUPPORT")
    a.need(len({iso_week(g["kickoff_utc"]) for g in games})>=MIN_WEEKS,"INSUFFICIENT_TRAIN_WEEKS")
    vec=[]
    for g in games:
        ps={e:g["predictions"][e]["p_1x2"] for e in a.BASES}
        for p in ps.values(): prob(p)
        vec.append(tuple(ps[e][g["outcome_1x2"]] for e in a.BASES))
    return vec,dict(counts)


def objective(vectors,units):
    validate_units(units)
    w=tuple(u/GRID for u in units)
    ll=-math.fsum(math.log(math.fsum(x*y for x,y in zip(w,v))) for v in vectors)/len(vectors)
    dist=math.fsum((x-1/3)**2 for x in w)
    return ll+LAMBDA/2*dist,dist,ll


def optimize(vectors):
    # Exhaustive finite grid, one objective and fixed tie-break; not validation tuning.
    best=None;n=0
    for units in grid():
        obj,dist,ll=objective(vectors,units)
        key=(obj,dist,units)
        if best is None or key<best[0]: best=(key,ll)
        n+=1
    key,ll=best
    equal=objective(vectors,(20,20,20))
    a.need(n==1378 and key[0]<=equal[0]+1e-14,"GRID_OR_OBJECTIVE")
    return key[2],{"grid_n":n,"objective":key[0],"penalty":LAMBDA/2*key[1],
                   "train_log_loss":ll,"equal_objective":equal[0],"equal_train_log_loss":equal[2]}


def fit_candidate(db,selection,selection_pin):
    actual,ids,forbidden=select(db)
    a.need(a.sha(selection)==selection_pin==a.sha(actual),"SELECTION_PIN_MISMATCH")
    a.need(len(ids)>=MIN_TRAIN and not set(ids)&forbidden,"TRAIN_SCOPE")
    # Existing T16.6 verifier rechecks exact forecast, parent/child proof, settlement hashes.
    # All actual data clocks are already verified at or below historical cutoff, strictly before first diagnostic capture.
    games,member_pin=a.read_common(db,ids,forbidden)
    a.need(len(games)==len(ids),"TRAIN_DATA_DRIFT")
    diversity=a.diversity(games)
    vectors,classes=training_vectors(games)
    units,opt=optimize(vectors)
    for g in games:
        g["predictions"][LEARNED]={"p_1x2":predict({e:g["predictions"][e]["p_1x2"] for e in a.BASES},units)}
    scores={e:metric(games,e) for e in a.METHODS+(LEARNED,)}
    a.need(abs(scores[LEARNED]["log_loss"]-opt["train_log_loss"])<1e-12,"METRIC_OBJECTIVE_DRIFT")
    candidate={"schema":"kb3-t16-7-research-candidate-v1","version":VERSION,
               "protocol_sha256":SPEC_PIN,"source_db_sha256":a.DB_SHA,"selection_sha256":selection_pin,
               "train_membership_sha256":selection["train_membership_sha256"],"train_proof_settlement_sha256":member_pin,
               "training_n":len(games),"training_class_counts":classes,"base_versions":a.VERSIONS,"base_pins":a.PINS,
               "m0_manifest_sha256":a.M0_MANIFEST,"base_order":list(a.BASES),
               "grid_denominator":GRID,"weight_units":list(units),
               "weights":{e:u/GRID for e,u in zip(a.BASES,units)},
               "training_data_cutoff_utc":CUTOFF,"latest_training_outcome_utc":selection["last_train_observed_utc"],
               "fit_execution_date":"2026-12-23","historical_reconstruction":True,
               "research_only":True,"p3_approved_manifest":False,"production_approved":False,
               "future_frozen":False,"future_test_performed":False}
    report={"protocol_sha256":SPEC_PIN,"selection_sha256":selection_pin,"candidate_sha256":a.sha(candidate),
            "train_count":len(games),"train_proof_settlement_sha256":member_pin,"class_counts":classes,
            "optimization":opt,"training_scores_in_sample":scores,"diversity":diversity,
            "delta_learned_minus_reference_in_sample":{e:{k:scores[LEARNED][k]-scores[e][k] for k in
                ("log_loss","brier_sum3","top1_accuracy","top1_ece_5_bins")} for e in a.METHODS},
            "train_week_counts":selection["fit_week_counts"],"train_league_counts":selection["fit_league_counts"],
            "formal_ci95":None,"diagnostic160_labels_read":False,"strict224_labels_read":False,
            "holdout50_labels_read":False,"eng_test_read":False,"new_future_eval_n":0,
            "weights_fit_executed":True,"production_approved":False,"sport_provider_calls":0,
            "status":"T16_7_TRAIN_ONLY_FIT_COMPLETE_CANDIDATE_NOT_APPROVED"}
    return candidate,report


def write_exclusive(path,obj):
    with path.open("x") as f: json.dump(obj,f,sort_keys=True,indent=2,allow_nan=False);f.write("\n")


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("stage",choices=["select","fit"])
    parser.add_argument("db",type=Path)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--selection",type=Path);parser.add_argument("--selection-sha")
    parser.add_argument("--candidate-output",type=Path)
    args=parser.parse_args()
    outputs=[args.output]+([args.candidate_output] if args.candidate_output else [])
    a.need(len({p.resolve() for p in outputs})==len(outputs) and
           all(not p.exists() and p.resolve()!=args.db.resolve() for p in outputs),"OUTPUT_EXISTS_OR_SOURCE_WRITE")
    a.need(a.hashfile(args.db)==a.DB_SHA,"SOURCE_DB_PIN")
    with sqlite3.connect(args.db.resolve().as_uri()+"?mode=ro&immutable=1",uri=True) as db:
        db.row_factory=sqlite3.Row;db.execute("PRAGMA query_only=ON")
        a.need(db.execute("PRAGMA integrity_check").fetchall()[0][0]=="ok","DB_INTEGRITY")
        a.need(not db.execute("PRAGMA foreign_key_check").fetchall(),"DB_FOREIGN_KEYS")
        if args.stage=="select":
            result,_,_=select(db);candidate=None
        else:
            a.need(args.selection and args.selection_sha and args.candidate_output,"SELECTION_AND_CANDIDATE_REQUIRED")
            result_input=json.loads(args.selection.read_text())
            candidate,result=fit_candidate(db,result_input,args.selection_sha)
    a.need(a.hashfile(args.db)==a.DB_SHA,"DB_MUTATED")
    if candidate is not None: write_exclusive(args.candidate_output,candidate)
    write_exclusive(args.output,result)
    print(args.stage,a.sha(result),"CANDIDATE",None if candidate is None else a.sha(candidate))


if __name__=="__main__":
    main()
