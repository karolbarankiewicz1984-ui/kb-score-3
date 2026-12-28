"""T16.4: read-only audit of league support, not a fit or score replay.

Source is the exact T06/T16 archive; manifests from pinned operational branch.
Only aggregates and cohort hashes leave this audit. HOLDOUT50 labels are never
selected. Eligibility floors below are proposed research design checks, not
changes to the registry policy or formal Step17 criteria.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import sqlite3

from research.t16.run_platt import (
    AS_OF, DB_SHA, FIT_PIN, HOLDOUT_PIN, LEAGUES, MODEL, hashfile,
    load_meta, member_pin, need, read_members, sha, utc,
)

PROTOCOL = "T16_4_LEAGUE_SUPPORT_READ_ONLY_TRAIN80_V2"
OP_REF = "62a059409d7c474fe006ca2b040b3fca0ab37ffa"
MANIFESTS = {
    47: "5679952ddf2233ed0e6522e2d49967a68da85693abb8a7f4df3060bf3eea5ec1",
    207: "1b12c7d6201ebcdb32cde3cc0c46ef1a0ba0cf53dc1d3fced3a4a40ac4440be2",
    276: "9fe028f2740187b9894961a6da04490cccaf76146c1060bd3402c10b4b2af1f6",
}
DIAG_IDS_PIN = "fa1710dbc7136295630b55c40385274608893ed7f3dd08b2bfca39a95f1f360e"
DIAG_MEMBER_PIN = "ca083d2323de001cdc98baea10960eeac7e176c65b228b98e87aaeb5d7834979"
FIT_MEMBER_PIN = "a2ed0c3ff4c8d95935588058f003a9b46ca8cf3f0e973edadc340f1e42075d0e"
# Owner reduced only the TRAIN floor from 100 to 80 after V1 audit.
# Screening, not a power calculation or evidence of improvement.
TRAIN_MIN, CLASS_MIN, EVAL_MIN, WEEK_MIN = 80, 20, 100, 7
CLASSES = ("1", "X", "2")


def summarize(rows):
    counts = Counter(r["y"] for r in rows)
    need(set(counts) <= set(CLASSES), "UNEXPECTED_CLASS")
    weeks = sorted({f"{d.year}-W{d.week:02}"
                    for r in rows for d in [utc(r["kick"]).isocalendar()]})
    return {"n": len(rows), "classes": {c: counts[c] for c in CLASSES},
            "weeks": weeks,
            "first_kick": min((r["kick"] for r in rows), default=None),
            "last_kick": max((r["kick"] for r in rows), default=None),
            "last_observed": max((r["settled"] for r in rows), default=None)}


def support(train, evaluation, independent=False, *, candidate_frozen_at=None):
    """Screen verified single-league cohorts and require a candidate freeze for future EVAL."""
    for cohort in (train, evaluation):
        need(len(cohort) == len({r["fid"] for r in cohort}) ==
             len({(r["league"], r["native"]) for r in cohort}), "DUPLICATE_SUPPORT_FIXTURE")
    need(len({r["league"] for cohort in (train, evaluation) for r in cohort}) <= 1,
         "MIXED_LEAGUE_SUPPORT")
    a, b = summarize(train), summarize(evaluation)
    need(not {r["fid"] for r in train} & {r["fid"] for r in evaluation},
         "TRAIN_EVAL_ID_OVERLAP")
    need(not {(r["league"], r["native"]) for r in train} &
         {(r["league"], r["native"]) for r in evaluation}, "TRAIN_EVAL_FIXTURE_OVERLAP")
    if train and evaluation:
        need(max(utc(r["settled"]) for r in train) < min(utc(r["capture"]) for r in evaluation),
             "TRAIN_NOT_AVAILABLE_BEFORE_EVAL")
    blockers = []
    if a["n"] < TRAIN_MIN:
        blockers.append("TRAIN_N")
    if min(a["classes"].values()) < CLASS_MIN:
        blockers.append("TRAIN_CLASS")
    if b["n"] < EVAL_MIN:
        blockers.append("EVAL_N")
    if len(b["weeks"]) < WEEK_MIN:
        blockers.append("EVAL_WEEKS")
    if not independent:
        blockers.append("NO_INDEPENDENT_FUTURE_EVAL")
    elif candidate_frozen_at is None:
        blockers.append("CANDIDATE_FREEZE_PROOF_MISSING")
    else:
        freeze = utc(candidate_frozen_at)
        need(all(utc(r["settled"]) < freeze for r in train), "TRAIN_NOT_AVAILABLE_BEFORE_FREEZE")
        need(all(freeze < utc(r["capture"]) for r in evaluation), "EVAL_NOT_AFTER_CANDIDATE_FREEZE")
    return {"train": a, "evaluation": b, "blockers": blockers,
            "eligible_for_separate_fit": not blockers, "missing_train_n": max(0, TRAIN_MIN-a["n"]),
            "missing_train_by_class": {c: max(0, CLASS_MIN-a["classes"][c]) for c in CLASSES}}


def check_manifest(body, pin, size, rows, forbidden):
    need(sha(body) == pin and sha(body["members"]) == body["dataset_sha256"],
         "MANIFEST_PIN")
    need(body["base_model"] == MODEL and body["market"] == "1X2_90MIN"
         and body["horizon"] == "EARLY_90MIN_OR_MORE" and body["data_kind"] == "OBSERVED"
         and body["role"] == "RESEARCH_TRAIN_ONLY" and body["network_calls_fit"] == 0
         and body["fit"]["production_approved"] is False
         and body["fit"]["calibration_rows"] == size
         and body["fit"]["temperature"] == .7, "MANIFEST_SCOPE")
    need(len(rows) == size and not set(body["members"]) & forbidden and
         member_pin(rows) == body["dataset_sha256"], "MANIFEST_MEMBERS")
    need(all(utc(r["settled"]) <= utc(body["train_cutoff"]) for r in rows),
         "MANIFEST_SETTLEMENT_CUTOFF")


def audit(db, directory):
    fit, hold = load_meta(db)
    fit_ids, hold_ids = set(fit["training_forecast_ids"]), set(hold["holdout_forecast_ids"])
    forbidden = fit_ids | hold_ids
    # Metadata only for HOLDOUT50; all outcome queries use explicit allowed IDs.
    metadata = db.execute("""SELECT f.id,f.league,f.native_match_id,
        f.captured_at_utc,f.kickoff_utc,
        EXISTS(SELECT 1 FROM settlements s WHERE s.forecast_id=f.id) AS settled,
        EXISTS(SELECT 1 FROM m0720_github_push_proofs p WHERE p.forecast_id=f.id) AS proof
        FROM forecasts f WHERE f.model=?""", (MODEL,)).fetchall()
    need(len(metadata) == 503 and len({r["id"] for r in metadata}) == 503
         and len({(r["league"], r["native_match_id"]) for r in metadata}) == 503
         and {r["league"] for r in metadata} == LEAGUES, "SOURCE_SCOPE")
    by_id = {r["id"]: r for r in metadata}
    settled = {r["id"] for r in metadata if r["settled"] and r["proof"]}
    need(len(settled) == 489 and forbidden <= settled, "SOURCE_SETTLED_SCOPE")
    allowed = settled - hold_ids
    all_rows = read_members(db, sorted(allowed), utc(AS_OF))
    all_by_id = {r["fid"]: r for r in all_rows}
    need(set(all_by_id) == allowed and not allowed & hold_ids, "HOLDOUT_EXCLUSION")
    fit_rows = read_members(db, sorted(fit_ids), utc(fit["fitted_at_utc"]))
    need(member_pin(fit_rows) == FIT_MEMBER_PIN, "FIT_MEMBER_PIN")
    review_time = utc(hold["reviewed_at_utc"])
    diag_ids = {f for f in allowed-forbidden
                if utc(by_id[f]["captured_at_utc"]) > review_time
                and utc(by_id[f]["kickoff_utc"]) > review_time}
    diag = [all_by_id[f] for f in sorted(diag_ids)]
    need(len(diag) == 224 and sha(sorted(diag_ids)) == DIAG_IDS_PIN
         and member_pin(diag) == DIAG_MEMBER_PIN, "DIAGNOSTIC_PIN")
    residual = allowed - fit_ids - diag_ids
    need(len(residual) == 115, "RESIDUAL_N")
    op_rows, op_bodies, op_summaries = {}, {}, {}
    previous = set()
    for size, pin in MANIFESTS.items():
        body = json.loads((directory / (pin + ".json")).read_text())
        ids = set(body["members"])
        need(ids <= allowed - fit_ids and not ids & hold_ids
             and previous <= ids, "OP_MEMBERS_SCOPE_OR_NESTING")
        # Check observed/attestation clocks at actual embargo boundary,
        # not merely at time of latest source.
        rows = read_members(db, sorted(ids), utc(body["train_cutoff"]))
        check_manifest(body, pin, size, rows, forbidden)
        op_rows[size], op_bodies[size] = rows, body
        op_summaries[str(size)] = {"pin": pin, "train_cutoff_utc": body["train_cutoff"],
            "fitted_at_utc": body["fitted_at"], "summary": summarize(rows),
            "strict224_overlap": len(ids & diag_ids), "fit100_overlap": len(ids & fit_ids),
            "new_over_previous": len(ids-previous), "holdout50_overlap": len(ids & hold_ids)}
        previous = ids
    latest_ids = set(op_bodies[276]["members"])
    union_ids = fit_ids | latest_ids
    need(len(union_ids) == 376, "TRAIN_UNION_N")
    latest = utc(op_bodies[276]["fitted_at"])
    post_latest = {f for f in allowed-union_ids if
                   utc(by_id[f]["captured_at_utc"]) > latest and
                   utc(by_id[f]["kickoff_utc"]) > latest}
    # Not a future test for T16.4; even this upper bound was in older archive.
    future_rows = [all_by_id[f] for f in sorted(post_latest)]
    per_league = {}
    for league in sorted(LEAGUES):
        def group(rows):
            return [r for r in rows if r["league"] == league]
        lt, le = group(fit_rows), group(diag)
        largest = group(op_rows[276])
        pool = group([all_by_id[f] for f in sorted(union_ids)])
        upper = group(all_rows)
        per_league[league] = {
            "forecast_count": sum(r["league"] == league for r in metadata),
            "verified_settled_metadata_count": sum(by_id[f]["league"] == league for f in settled),
            "holdout50_metadata_count": sum(by_id[f]["league"] == league for f in hold_ids),
            "all_non_holdout_upper_bound": summarize(upper),
            "fit100_diagnostic224": support(lt, le),
            "other_non_holdout_non_fit_non_diag": summarize(group([all_by_id[f] for f in residual])),
            "registry_train47": summarize(group(op_rows[47])),
            "registry_train207": summarize(group(op_rows[207])),
            "registry_train276": summarize(largest),
            "diagnostic_overlap_with_train276": sum(r["fid"] in latest_ids for r in le),
            "union_fit100_registry276_not_new_train": summarize(pool),
            "union_missing_train_n": max(0, TRAIN_MIN-len(pool)),
            "after_latest_registry_fit_archive_upper_bound": support(largest, group(future_rows)),
        }
    need(all(not v["fit100_diagnostic224"]["eligible_for_separate_fit"]
             and not v["after_latest_registry_fit_archive_upper_bound"]["eligible_for_separate_fit"]
             for v in per_league.values()), "UNEXPECTED_SUPPORT_REQUIRE_NEW_PROTOCOL")
    return {"protocol": PROTOCOL, "archive_as_of_utc": AS_OF,
            "source_db_sha256": DB_SHA, "source_fit_pin": FIT_PIN,
            "excluded_holdout50_pin": HOLDOUT_PIN, "operational_state_commit": OP_REF,
            "screening": {"min_train_per_league": TRAIN_MIN, "min_examples_per_class": CLASS_MIN,
                          "min_eval_per_league": EVAL_MIN, "min_eval_iso_weeks": WEEK_MIN,
                          "independent_future_freeze_required": True, "formal_policy_changed": False},
            "cohorts": {"forecasts": len(metadata), "verified_settled": len(settled),
                        "holdout50_metadata_only": len(hold_ids), "non_holdout_verified": len(allowed),
                        "fit100": summarize(fit_rows), "strict224": summarize(diag),
                        "other_non_holdout": len(residual), "registry_train_union": len(latest_ids),
                        "fit100_plus_registry276_union": len(union_ids),
                        "strict224_overlap_union": len(diag_ids & union_ids),
                        "post_latest_registry_fit_archive_upper_bound": summarize(future_rows),
                        "new_candidate_future_eval": 0,
                        "fit100_member_pin": member_pin(fit_rows),
                        "strict224_ids_pin": sha(sorted(diag_ids)),
                        "strict224_member_pin": member_pin(diag),
                        "non_holdout_member_pin": member_pin(all_rows)},
            "registered_train_manifests": op_summaries, "per_league": per_league,
            "fit_executed": False, "new_scores_computed": False,
            "production_approved": False, "sports_provider_calls": 0,
            "status": "T16_4_LEAGUE_SUPPORT_AUDIT_COMPLETE_INSUFFICIENT_SEPARATE_SAMPLES",
            "fallback": "KEEP_ACTIVE_M0_POOLED_T_0_7_RESEARCH_BENCHMARK_ONLY",
            "protected_holdout50_labels_selected": False, "eng_test_read": False}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("db", type=Path)
    parser.add_argument("manifest_directory", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    need(args.output.resolve() != args.db.resolve(), "NO_SOURCE_WRITE")
    need(hashfile(args.db) == DB_SHA, "DB_SHA256")
    with sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro&immutable=1", uri=True) as db:
        db.row_factory = sqlite3.Row
        db.execute("pragma query_only=ON")
        need(db.execute("pragma integrity_check").fetchall()[0][0] == "ok", "DB_INTEGRITY")
        need(not db.execute("pragma foreign_key_check").fetchall(), "DB_FOREIGN_KEYS")
        result = audit(db, args.manifest_directory)
    need(hashfile(args.db) == DB_SHA, "DB_MUTATED")
    with args.output.open("x") as f:
        json.dump(result, f, sort_keys=True, indent=2, allow_nan=False)
        f.write("\n")
    print(result["status"], sha(result), args.output)


if __name__ == "__main__":
    main()
