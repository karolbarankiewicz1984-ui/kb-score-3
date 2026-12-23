"""Re-use verified M0-720 90-min goal forecasts; no model fit, no provider.
Only aggregate output. Never select protected HOLDOUT50 outcome rows.
EVAL224 is already seen in 1X2 research and is diagnostic, not new TEST.
"""
import argparse
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
import sqlite3

from research.t16.run_platt import (
    AS_OF, DB_SHA, FIT_PIN, HOLDOUT_PIN, LEAGUES, MODEL, hashfile,
    load_meta, member_pin, need, read_members, sha, utc,
)
from research.t16.audit_league_support import DIAG_IDS_PIN, DIAG_MEMBER_PIN, FIT_MEMBER_PIN

MARKETS = ("over_1.5", "over_2.5", "over_3.5", "btts_yes")
PROTOCOL = "T16_5_NATIVE_GOAL_BINARY_DIAGNOSTIC_V1"


def market_pairs(payload, gh, ga):
    need(type(gh) is int and type(ga) is int and 0 <= gh <= 30 and 0 <= ga <= 30,
         "SCORE_90MIN")
    overs = payload.get("p_over")
    need(isinstance(overs, dict) and set(overs) == {"1.5", "2.5", "3.5"}, "EXACT_LINES")
    probs = [overs[k] for k in ("1.5", "2.5", "3.5")] + [payload.get("p_btts_yes")]
    need(all(type(p) in (float, int) and math.isfinite(p) and 0 < p < 1 for p in probs),
         "INVALID_PROBABILITY")
    need(probs[0] >= probs[1] >= probs[2], "OVER_MONOTONIC")
    # Both score implies >=2 goals. Do not silently repair predictions.
    need(probs[3] <= probs[0] + 1e-12, "BTTS_NOT_SUBSET_OF_OVER_1_5")
    labels = [int(gh + ga > line) for line in (1.5, 2.5, 3.5)] + [int(gh > 0 and ga > 0)]
    return dict(zip(MARKETS, zip(probs, labels)))


def binary_metrics(pairs):
    need(bool(pairs), "EMPTY_METRICS")
    need(all(type(y) is int and y in (0, 1) and type(p) in (int, float)
             and math.isfinite(p) and 0 < p < 1 for p, y in pairs), "BAD_BINARY_PAIR")
    n = len(pairs)
    bins = defaultdict(list)
    for p, y in pairs:
        bins[min(9, int(p * 10))].append((p, y))
    rel = [{"bin": k, "n": len(v), "mean_p": math.fsum(p for p, y in v)/len(v),
            "event_rate": sum(y for p, y in v)/len(v)} for k, v in sorted(bins.items())]
    return {"n": n, "positive": sum(y for p, y in pairs),
            "negative": sum(1-y for p, y in pairs),
            "mean_probability": math.fsum(p for p, y in pairs)/n,
            "event_rate": sum(y for p, y in pairs)/n,
            "brier_sum2": math.fsum(2*(p-y)**2 for p, y in pairs)/n,
            "log_loss": -math.fsum(math.log(p) if y else math.log1p(-p) for p, y in pairs)/n,
            "ece_event_10bins": math.fsum(b["n"]*abs(b["mean_p"]-b["event_rate"]) for b in rel)/n,
            "accuracy_event_threshold_0_5": sum(int((p >= .5) == bool(y)) for p, y in pairs)/n,
            "reliability": rel}


def earlier_frequency(pairs):
    need(bool(pairs), "EMPTY_FIT")
    return (sum(y for p, y in pairs) + 1)/(len(pairs)+2)


def verified_pairs(db, ids, excluded, cutoff):
    ids = sorted(ids)
    need(bool(ids) and len(ids) == len(set(ids)) and not set(ids) & excluded,
         "PROTECTED_OR_DUPLICATED_ID")
    # Prior checker binds forecast hash, model, proof, settlement identity,
    # clocks, class/outcome and fixture uniqueness before extracting new targets.
    base = read_members(db, ids, cutoff)
    by_id = {r["fid"]: r for r in base}
    q = """SELECT f.id,f.payload_json,s.* FROM forecasts f
        JOIN settlements s ON s.forecast_id=f.id WHERE f.model=? AND f.id IN ("""
    rs = db.execute(q + ",".join("?" for _ in ids) + ")", [MODEL] + ids).fetchall()
    need(len(rs) == len(ids), "MISSING_SETTLEMENT")
    output = {}
    for r in rs:
        fid = r["id"]
        b = by_id[fid]
        # Exact settlement commitment from src/kb3_step16_m0_720_eight_forward.py.
        rec = {k: r[k] for k in ("forecast_id", "league", "native_match_id",
               "score_home", "score_away", "outcome", "observed_utc", "log_loss", "brier_sum3")}
        rec["source_chain_sha256"] = r["provider_source_chain_sha256"]
        need(sha(rec) == r["settlement_sha256"] == b["settlement"], "SETTLEMENT_HASH")
        f = json.loads(r["payload_json"])
        output[fid] = {**b, "targets": market_pairs(f, r["score_home"], r["score_away"])}
    need(set(output) == set(ids), "TARGET_MEMBERS")
    return [output[f] for f in ids]


def split_summary(fit, diag):
    need(not {r["fid"] for r in fit} & {r["fid"] for r in diag}, "FIT_EVAL_OVERLAP")
    need(not {(r["league"], r["native"]) for r in fit} &
         {(r["league"], r["native"]) for r in diag}, "FIXTURE_OVERLAP")
    need(max(utc(r["settled"]) for r in fit) < min(utc(r["capture"]) for r in diag), "CHRONOLOGY")
    out = {}
    for m in MARKETS:
        tr = [r["targets"][m] for r in fit]
        ev = [r["targets"][m] for r in diag]
        p0 = earlier_frequency(tr)
        raw = binary_metrics(ev)
        emp = binary_metrics([(p0, y) for p, y in ev])
        out[m] = {"fit_raw": binary_metrics(tr), "fit_only_laplace_probability": p0,
                  "diagnostic_raw": raw, "diagnostic_empirical_fit": emp,
                  "diagnostic_delta_raw_minus_empirical": {
                    k: raw[k]-emp[k] for k in ("brier_sum2","log_loss","ece_event_10bins")},
                  "per_league_sample_counts": {
                    l: {role: {"n": len(x), "positive": sum(y for p, y in x),
                               "negative": sum(1-y for p, y in x)}
                        for role, x in (("FIT100", [r["targets"][m] for r in fit if r["league"] == l]),
                                        ("DIAGNOSTIC224", [r["targets"][m] for r in diag if r["league"] == l]))}
                    for l in sorted(LEAGUES)}}
    return out


def audit(db):
    fit, hold = load_meta(db)
    fit_ids = set(fit["training_forecast_ids"])
    hold_ids = set(hold["holdout_forecast_ids"])
    # Metadata only for excluded forecasts, even if they have settlements.
    rows = db.execute("""SELECT f.id,f.league,f.captured_at_utc,f.kickoff_utc,
      EXISTS(SELECT 1 FROM settlements s WHERE s.forecast_id=f.id) AS settled,
      EXISTS(SELECT 1 FROM m0720_github_push_proofs p WHERE p.forecast_id=f.id) AS proof
      FROM forecasts f WHERE f.model=?""", (MODEL,)).fetchall()
    need(len(rows) == 503 and {r["league"] for r in rows} == LEAGUES, "SOURCE_SCOPE")
    settled = {r["id"] for r in rows if r["settled"] and r["proof"]}
    need(len(settled) == 489 and fit_ids | hold_ids <= settled, "SOURCE_SETTLED_SCOPE")
    allowed = settled - hold_ids
    review_time = utc(hold["reviewed_at_utc"])
    diag_ids = {r["id"] for r in rows if r["id"] in allowed-fit_ids
                and utc(r["captured_at_utc"]) > review_time and utc(r["kickoff_utc"]) > review_time}
    need(len(diag_ids) == 224 and sha(sorted(diag_ids)) == DIAG_IDS_PIN, "DIAGNOSTIC_IDS")
    all_rows = verified_pairs(db, allowed, hold_ids, utc(AS_OF))
    fit_rows = verified_pairs(db, fit_ids, hold_ids, utc(fit["fitted_at_utc"]))
    diag = [r for r in all_rows if r["fid"] in diag_ids]
    need(len(all_rows) == 439 and member_pin(fit_rows) == FIT_MEMBER_PIN
         and member_pin(diag) == DIAG_MEMBER_PIN, "MEMBERSHIP_PIN")
    need(member_pin(all_rows) == "12c3b4ce01430cc582a2d85da757d0c96f0a55c785dcedf29395575a3b296ab0",
         "ALL_MEMBERSHIP_PIN")
    weeks = sorted({f"{d.year}-W{d.week:02}" for r in diag for d in [utc(r["kick"]).isocalendar()]})
    coverage = {m: {"defined_and_verified": len(all_rows),
                    "positive": sum(r["targets"][m][1] for r in all_rows),
                    "negative": sum(1-r["targets"][m][1] for r in all_rows)}
                for m in MARKETS}
    return {"protocol": PROTOCOL,"source_db_sha256":DB_SHA,"source_calibrator_sha256":FIT_PIN,
            "excluded_holdout50_sha256":HOLDOUT_PIN,"archive_as_of_utc":AS_OF,
            "source_forecasts":503,"source_verified_settled_metadata":489,
            "holdout50_metadata_only":50,"non_holdout_verified":439,
            "fit_n":100,"diagnostic_n":224,"diagnostic_weeks":weeks,
            "fit_overlap":0,"holdout_overlap":0,"period":"NATIVE_90_MINUTES",
            "coverage_scope":"LOCKED_NON_HOLDOUT_SOURCE_ONLY",
            "coverage":coverage,"diagnostic":split_summary(fit_rows,diag),
            "other_non_holdout_not_scored":115,"formal_ci95":None,
            "new_independent_eval_n":0,"calibrator_fit_executed":False,
            "baseline":"FIT100 Laplace prior, not a probability calibrator",
            "production_approved":False,"sports_provider_calls":0,"eng_test_read":False,
            "status":"T16_5_GOAL_MARKETS_DIAGNOSTIC_COMPLETE_NO_NEW_CALIBRATOR"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("db", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    need(args.db.resolve() != args.output.resolve(), "NO_SOURCE_WRITE")
    need(hashfile(args.db) == DB_SHA, "SOURCE_DB_PIN")
    with sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro&immutable=1", uri=True) as db:
        db.row_factory = sqlite3.Row
        db.execute("pragma query_only=ON")
        need(db.execute("pragma integrity_check").fetchall()[0][0] == "ok", "DB_INTEGRITY")
        need(not db.execute("pragma foreign_key_check").fetchall(), "DB_FOREIGN_KEYS")
        result = audit(db)
    need(hashfile(args.db) == DB_SHA, "DB_MUTATED")
    with args.output.open("x") as f:
        json.dump(result, f, sort_keys=True, indent=2, allow_nan=False)
        f.write("\n")
    print(result["status"], sha(result))


if __name__ == "__main__":
    main()
