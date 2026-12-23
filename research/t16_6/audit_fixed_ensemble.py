"""One fixed equal-weight 1X2 mixture on already-viewed T05 fixtures.
Read-only audit, never calls freeze_ensemble or marks a retrospective mixture
as prospectively frozen. No HOLDOUT50 labels, ENG TEST, fit, or network.
"""
import argparse
from collections import Counter, defaultdict
from itertools import combinations
from datetime import timedelta
import json
import math
from pathlib import Path
import sqlite3

from research.t16.run_platt import (
    AS_OF, DB_SHA, FIT_PIN, HOLDOUT_PIN, LEAGUES, MODEL, hashfile,
    load_meta, need, sha, utc,
)
from research.t16.audit_league_support import DIAG_IDS_PIN
from research.t16_5.audit_goal_markets import verified_pairs
from src.kb3_step17_engine_comparison import LABELS, prob, metric, paired_ci, iso_week

PROTOCOL = "T16_6_EQUAL_THREE_FIXED_DIAGNOSTIC_V1"
M0 = "M0_ELO_POISSON_720TRAIN"
ELO = "ELO_ONLY"
CAT = "CATBOOST_NO_XG"
BASES = (M0, ELO, CAT)
MIX = "EQUAL_THREE_DIAGNOSTIC"
PRIOR = "TRAIN720_CLASS_PRIOR"
METHODS = BASES + (MIX, PRIOR)
VERSIONS = {M0: MODEL, ELO: "KB3_STEP17_ELO_ONLY_TRAIN720_DRAW_V1",
            CAT: "KB3_STEP17_CATBOOST_M1R_BASE_TRAIN720_NOXG_V1"}
PINS = {M0: "55310f0e1dd3842e6d876069ef21b1380901b3a6cc6884cf6ec6ea351a5812d1",
        ELO: "55310f0e1dd3842e6d876069ef21b1380901b3a6cc6884cf6ec6ea351a5812d1",
        CAT: "07af285ff9dd45fa13dd54fd5e805270aff469434955cce998b601875f8fdab8"}
# From frozen original TRAIN720 report, not this evaluation.
TRAIN_COUNTS = {"1": 314, "X": 168, "2": 238}
PRIOR_P = {k: TRAIN_COUNTS[k]/720 for k in LABELS}
WEIGHTS = {e: 1/3 for e in BASES}
M0_MANIFEST = "add298d85ec2957f657bf6a6765cc093b284119bb2f45e001278bfd0c90da8bb"
CHILD_SOURCE = "GITHUB_HOST_ARTIFACT_ARCHIVED_EXACT_ORIGINAL_CHALLENGER_SQLITE"
PARENT_SOURCE = "GITHUB_SERVER_ACTIONS_ARTIFACT_PLUS_EXACT_DB_BYTES"


def ordered(p):
    prob(p)
    return {k: p[k] for k in LABELS}


def mix(preds):
    need(set(preds) == set(BASES), "EXACT_THREE_DISTINCT_BASES_REQUIRED")
    for p in preds.values():
        prob(p)
    # #198's weighted linear pool, with one predeclared rule, not fitted.
    return ordered({k: math.fsum(WEIGHTS[e]*preds[e][k] for e in sorted(BASES))
                    for k in LABELS})


def strict_ids(rows, fit, hold, review):
    return sorted(r["id"] for r in rows if r["settled"] and r["proof"] and
                  r["id"] not in fit | hold and
                  utc(r["captured_at_utc"]) > review and utc(r["kickoff_utc"]) > review)


def select_metadata(db, fit, hold):
    rs = db.execute("""SELECT f.id,f.league,f.captured_at_utc,f.kickoff_utc,
      EXISTS(SELECT 1 FROM settlements s WHERE s.forecast_id=f.id) AS settled,
      EXISTS(SELECT 1 FROM m0720_github_push_proofs p WHERE p.forecast_id=f.id) AS proof,
      (SELECT count(*) FROM step17_frozen_challengers c
       JOIN step17_challenger_host_proofs p ON p.challenger_sha256=c.challenger_sha256
       WHERE c.source_m0_forecast_sha256=f.id) AS children
      FROM forecasts f WHERE f.model=?""", (MODEL,)).fetchall()
    fids, hids = set(fit["training_forecast_ids"]), set(hold["holdout_forecast_ids"])
    need(len(rs) == 503 and len({r["id"] for r in rs}) == 503 and
         {r["league"] for r in rs} == LEAGUES, "SOURCE_SCOPE")
    settled = [r for r in rs if r["settled"] and r["proof"]]
    need(len(settled) == 489 and all(r["children"] in (0, 1, 2) for r in rs),
         "SETTLED_METADATA")
    strict = strict_ids(rs, fids, hids, utc(hold["reviewed_at_utc"]))
    need(len(strict) == 224 and sha(strict) == DIAG_IDS_PIN, "STRICT224_PIN")
    by = {r["id"]: r for r in rs}
    common = [fid for fid in strict if by[fid]["children"] == 2]
    need(len(common) == 160 and not set(common) & (fids | hids), "EXACT_DIAGNOSTIC_SCOPE")
    earlier = [r for r in settled if r["id"] not in hids | set(strict) and r["children"] == 2]
    # Only counts here, not labels or probabilities for earlier or protected fixtures.
    need(sum(r["children"] == 2 for r in settled) == 307 and len(earlier) == 97,
         "T06_METADATA_PARITY")
    return common, {"settled_m0":489, "t06_common":307, "strict224":224,
                    "strict_common":160, "strict_missing":64, "strict_coverage":160/224,
                    "protected_holdout_metadata_only":50, "earlier_nonhold_common_metadata":97,
                    "earlier_fit100_common_metadata":sum(r["id"] in fids for r in earlier),
                    "by_league": {l: {"strict":sum(by[f]["league"]==l for f in strict),
                                      "common":sum(by[f]["league"]==l for f in common)}
                                  for l in sorted(LEAGUES)}}


def verify_parent(b, f, parent):
    fid = b["fid"]
    need(f["forecast_sha256"] == fid and sha({k:v for k,v in f.items() if k != "forecast_sha256"}) == fid,
         "PARENT_FORECAST_SHA")
    need(f["model_version"] == MODEL and f["params_sha256"] == PINS[M0] and
         f["manifest_sha256"] == M0_MANIFEST, "PARENT_VERSION_PIN")
    need(parent["proof_id"] == b["proof"] and sha({k:v for k,v in parent.items() if k != "proof_id"}) == b["proof"]
         and parent["source"] == PARENT_SOURCE and parent["model"] == MODEL and
         parent["forecast_id"] == parent["original_forecast_sha256"] == fid, "PARENT_PROOF_HASH")
    return ordered(f["p_1x2"])


def verify_child(b, f, parent, c, cp, payload, cutoff):
    engine = c["engine"]
    need(engine in (ELO, CAT) and c["model_version"] == VERSIONS[engine] and
         c["model_bytes_sha256"] == PINS[engine], "CHILD_REGISTRY_PIN")
    cid = c["challenger_sha256"]
    need(payload["challenger_sha256"] == cid and
         sha({k:v for k,v in payload.items() if k != "challenger_sha256"}) == cid,
         "CHILD_FORECAST_SHA")
    need((payload["league_country"],payload["provider_match_id"],payload["kickoff_utc"],
          payload["frozen_at_utc"],payload["phase"],payload["horizon"]) ==
         (b["league"],b["native"],b["kick"],b["capture"],"EARLY","EARLY_90MIN_OR_MORE")
         and (c["league"],c["provider_match_id"],c["kickoff_utc"],c["frozen_at_utc"]) ==
         (b["league"],b["native"],b["kick"],b["capture"]), "CHILD_IDENTITY_CLOCK")
    need(payload["source_m0_forecast_sha256"] == c["source_m0_forecast_sha256"] == b["fid"] and
         payload["engine"] == engine and payload["model_version"] == VERSIONS[engine] and
         payload["model_bytes_sha256"] == PINS[engine] and
         payload["feature_sha256"] == c["feature_sha256"] == f["feature_sha256"] and
         payload["source_chain_sha256"] == c["source_sha256"] == f["source_chain_sha256"] and
         payload["target_result_used"] is payload["production_approved"] is False,
         "CHILD_PARENT_FEATURE_OR_DOMAIN")
    need(cp["challenger_sha256"] == cid and cp["source_m0_forecast_sha256"] == b["fid"]
         and cp["model_version"] == VERSIONS[engine] and cp["attestation_source"] == CHILD_SOURCE
         and sha({k:v for k,v in cp.items() if k != "proof_sha256"}) == cp["proof_sha256"],
         "CHILD_PROOF_HASH")
    need(parent["github_event_id"] == "actions-artifact:"+cp["github_artifact_id"] and
         utc(b["capture"]) <= utc(cp["github_server_artifact_created_utc"]) == utc(parent["github_server_event_utc"])
         <= utc(b["kick"]) - timedelta(minutes=90)
         and utc(cp["github_server_artifact_created_utc"]) <= utc(cp["audited_at_utc"]) <= cutoff,
         "CHILD_HOST_CLOCK")
    return ordered(payload["p_1x2"])


def read_common(db, ids, excluded):
    # Reuse T16.5's exact settlement and original M0 commitment verification.
    bases = verified_pairs(db, ids, excluded, utc(AS_OF))
    games, pins = [], {}
    for b in bases:
        fid = b["fid"]
        f = json.loads(db.execute("SELECT payload_json FROM forecasts WHERE id=?", (fid,)).fetchone()[0])
        parent = dict(db.execute("SELECT * FROM m0720_github_push_proofs WHERE forecast_id=?", (fid,)).fetchone())
        preds = {M0: verify_parent(b,f,parent)}
        children = db.execute("SELECT * FROM step17_frozen_challengers WHERE source_m0_forecast_sha256=? ORDER BY engine", (fid,)).fetchall()
        need(len(children) == 2, "CHILD_PAIR_MISSING")
        pins[fid] = {"m0":b["proof"], "settlement":b["settlement"]}
        for c in children:
            p = dict(db.execute("SELECT * FROM step17_challenger_host_proofs WHERE challenger_sha256=?", (c["challenger_sha256"],)).fetchone())
            e = c["engine"]
            need(e not in preds, "DUPLICATE_CHILD")
            preds[e] = verify_child(b,f,parent,c,p,json.loads(c["payload_json"]),utc(AS_OF))
            pins[fid][e] = [c["challenger_sha256"], p["proof_sha256"]]
        preds[MIX] = mix(preds)
        preds[PRIOR] = ordered(PRIOR_P)
        games.append({"league":b["league"],"fixture_id":b["native"],"kickoff_utc":b["kick"],
                      "outcome_1x2":b["y"],"predictions":{e:{"p_1x2":p} for e,p in preds.items()}})
    need(len({(g["league"],g["fixture_id"]) for g in games}) == len(ids), "FIXTURE_DUPLICATE")
    return games, sha(pins)


def summary(games):
    need(bool(games), "EMPTY_DIAGNOSTIC")
    return {e:metric(games,e) for e in METHODS}


def diversity(games):
    out = {}
    for a,b in combinations(BASES,2):
        ps=[(g["predictions"][a]["p_1x2"],g["predictions"][b]["p_1x2"]) for g in games]
        out[a+"__vs__"+b]={"distinct_p_vectors":sum(p!=q for p,q in ps),
                           "top1_disagreements":sum(max(LABELS,key=p.get)!=max(LABELS,key=q.get) for p,q in ps),
                           "mean_total_variation":math.fsum(.5*math.fsum(abs(p[k]-q[k]) for k in LABELS) for p,q in ps)/len(ps)}
        need(out[a+"__vs__"+b]["distinct_p_vectors"]>0, "DUPLICATE_BASE_PREDICTIONS")
    return out


def audit(db):
    fit,hold = load_meta(db)
    ids,coverage = select_metadata(db,fit,hold)
    excluded = set(fit["training_forecast_ids"]) | set(hold["holdout_forecast_ids"])
    games,pin = read_common(db,ids,excluded)
    league,week = defaultdict(list),defaultdict(list)
    for g in games:
        league[g["league"]].append(g); week[iso_week(g["kickoff_utc"])].append(g)
    scores = summary(games)
    return {"protocol":PROTOCOL,"source_db_sha256":DB_SHA,"archive_as_of_utc":AS_OF,
            "source_calibrator_sha256":FIT_PIN,"excluded_holdout50_sha256":HOLDOUT_PIN,
            "weights":WEIGHTS,"base_versions":VERSIONS,"base_pins":PINS,"m0_manifest_sha256":M0_MANIFEST,
            "train720_class_prior":PRIOR_P,"coverage":coverage,
            "common_membership_sha256":sha(ids),"common_proof_settlement_sha256":pin,
            "diagnostic_n":len(games),"week_blocks":len(week),"outcome_counts":dict(Counter(g["outcome_1x2"] for g in games)),
            "per_league":{k:summary(v) for k,v in sorted(league.items())},
            "per_week":{k:summary(v) for k,v in sorted(week.items())},
            "scores":scores,"diversity":diversity(games),
            "delta_mix_minus_reference":{e:{k:scores[MIX][k]-scores[e][k] for k in ("log_loss","brier_sum3","top1_accuracy","top1_ece_5_bins")} for e in BASES+(PRIOR,)},
            "paired_ci_diagnostic":{e:{k:paired_ci(games,MIX,e,k) for k in ("log_loss","brier_sum3")} for e in BASES},
            "comparison_scope":"ALREADY_VIEWED_STRICT224_EXACT_COMMON_160_NO_RETRO_FREEZE",
            "fit_overlap":0,"holdout50_overlap":0,"fresh_independent_eval_n":0,
            "weights_fitted":False,"ensemble_original_forecast_or_host_proof":False,
            "formal_gate_pass":False,"automatic_selection":False,"production_approved":False,
            "sport_provider_calls":0,"eng_test_read":False,
            "status":"T16_6_FIXED_WEIGHT_DIAGNOSTIC_COMPLETE_NO_PROMOTION"}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("db",type=Path);parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    need(args.db.resolve()!=args.output.resolve(),"NO_SOURCE_WRITE")
    need(hashfile(args.db)==DB_SHA,"SOURCE_DB_PIN")
    with sqlite3.connect(args.db.resolve().as_uri()+"?mode=ro&immutable=1",uri=True) as db:
        db.row_factory=sqlite3.Row;db.execute("PRAGMA query_only=ON")
        need(db.execute("PRAGMA integrity_check").fetchall()[0][0]=="ok","DB_INTEGRITY")
        need(not db.execute("PRAGMA foreign_key_check").fetchall(),"DB_FOREIGN_KEYS")
        result=audit(db)
    need(hashfile(args.db)==DB_SHA,"DB_MUTATED")
    with args.output.open("x") as f:
        json.dump(result,f,sort_keys=True,indent=2,allow_nan=False);f.write("\n")
    print(result["status"],sha(result))


if __name__=="__main__":
    main()
