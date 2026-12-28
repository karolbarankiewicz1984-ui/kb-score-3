"""KB3 read-only post-FIT HOLDOUT50 and three-engine forward review.

No provider requests, writes to source DB, retraining, TEST, production or Champion.
The 50 post-FIT games are never reused to fit temperature or select a winner.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
import hashlib
from itertools import combinations
import json
import math
from pathlib import Path
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0, str(ROOT))

from scripts.kb3_settle_snapshot import equal_ids, settle_snapshot
from src.kb3_step17_challenger_provenance import paired_settled_report_from_connection
from src.kb3_step17_engine_comparison import (
    FORWARD_TRIO, LEGACY_MIN_BLOCKS, MIN_BLOCKS, MIN_FUTURE_PAIRED, iso_week)

MODEL = "M0_ELO_POISSON_RESEARCH_720TRAIN_V1"
LABELS = ("1", "X", "2")
LEAGUES = frozenset(("BEL", "ESP", "FRA", "GER", "ITA", "NED", "POL", "TUR"))
FIRST_HOLDOUT_REVIEW_UTC = "2026-11-23T02:47:33.184434Z"
FROZEN_TEMPERATURE = 0.7
EPS = 1e-15


def need(ok, why):
    if not ok:
        raise ValueError(why)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode("utf-8")


def sha(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def utc(stamp):
    d = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    need(d.tzinfo is not None and d.utcoffset() == timedelta(0), "UTC_REQUIRED")
    return d


def checked(p):
    need(isinstance(p, dict) and set(p) == set(LABELS), "CLASS_KEYS_CHANGED")
    need(all(type(p[k]) in (int, float) and math.isfinite(p[k]) and
             0 <= p[k] <= 1 for k in LABELS), "INVALID_PROBABILITY")
    need(abs(sum(p.values()) - 1) <= 1e-8, "PROBABILITY_SUM")
    return p


def rescale(p, temperature):
    need(type(temperature) in (int, float) and 0.1 <= temperature <= 10,
         "BAD_TEMPERATURE")
    weights = [math.log(max(p[k], EPS)) / temperature for k in LABELS]
    hi = max(weights)
    q = [math.exp(x-hi) for x in weights]
    return dict(zip(LABELS, (x / sum(q) for x in q)))


def metrics(rows):
    if not rows:
        return None
    n = len(rows)
    hit = 0
    brier = 0.0
    logloss = 0.0
    bins = [[0, 0.0, 0] for _ in range(10)]
    for p, y in rows:
        checked(p)
        need(y in LABELS, "RESULT_LABEL_INVALID")
        winner = max(LABELS, key=p.get)
        won = int(winner == y)
        hit += won
        brier += sum((p[k] - int(k == y))**2 for k in LABELS)
        logloss -= math.log(max(p[y], EPS))
        b = bins[min(9, int(p[winner] * 10))]
        b[0] += 1
        b[1] += p[winner]
        b[2] += won
    reliability = [
        {"bin": i, "lower": i/10, "upper": (i+1)/10, "count": n_bin,
         "mean_confidence": confidence/n_bin if n_bin else None,
         "observed_top1_accuracy": correct/n_bin if n_bin else None}
        for i, (n_bin, confidence, correct) in enumerate(bins)
    ]
    return {"n": n, "top1_correct": hit, "top1_accuracy": hit/n,
            "brier_sum3": brier/n, "log_loss": logloss/n,
            "top1_reliability_bins": reliability,
            "top1_ece_10bins": sum(t["count"]/n *
                abs(t["mean_confidence"] - t["observed_top1_accuracy"])
                for t in reliability if t["count"])}


def bands(rows):
    limits = [("under40", 0, 0.4), ("40-50", 0.4, 0.5),
              ("50-60", 0.5, 0.6), ("60-70", 0.6, 0.7),
              ("70-100", 0.7, 1.00000001)]
    output = {}
    for title, low, high in limits:
        part = [(p, y) for p, y in rows
                if low <= max(checked(p).values()) < high]
        if not part:
            output[title] = {"n": 0}
            continue
        output[title] = {"n": len(part), "observed_accuracy": metrics(part)["top1_accuracy"],
                         "mean_top1_probability":
                             sum(max(p.values()) for p, _ in part)/len(part)}
    return output


def source_rows(db, *, as_of):
    rows = db.execute("""SELECT f.id, f.league, f.native_match_id, f.payload_json,
      f.kickoff_utc, f.captured_at_utc, s.outcome, s.observed_utc,
      p.github_server_event_utc, p.original_forecast_sha256,
      f.params_sha256, m.parameters_sha256
      FROM forecasts f
      JOIN model_meta m ON m.model=f.model
      JOIN settlements s ON s.forecast_id=f.id
      JOIN m0720_github_push_proofs p ON p.forecast_id=f.id
      WHERE f.model=? ORDER BY f.kickoff_utc, f.id""", (MODEL,)).fetchall()
    output = {}
    fixtures = set()
    for r in rows:
        fid, league, native, raw, kick, capture, result, settled, host, proof_sha, params_sha, model_sha = r
        need(league in LEAGUES and (league, native) not in fixtures, "FIXTURE_DRIFT")
        fixtures.add((league, native))
        f = json.loads(raw)
        need(f.get("model_version") == MODEL and f.get("league_country") == league
             and f.get("provider_match_id") == native and f.get("phase") == "EARLY"
             and f.get("kickoff_utc") == kick and f.get("generated_at_utc") == capture
             and f.get("params_sha256") == params_sha == model_sha
             and f.get("forecast_sha256") == proof_sha == fid and
             sha({k: v for k, v in f.items() if k != "forecast_sha256"}) == fid,
             "FORECAST_HASH_OR_SCOPE_DRIFT")
        need(utc(capture) <= utc(host) <= utc(kick)-timedelta(minutes=90)
             and utc(kick)+timedelta(hours=3) <= utc(settled) <= as_of,
             "FREEZE_OR_SETTLEMENT_CLOCK_NOT_VERIFIED")
        output[fid] = {"league": league, "kick": kick, "captured": capture,
                       "settled": settled, "p": checked(f["p_1x2"]), "y": result}
    return output


def score_cohort(rows, temperature, *, empty_reason):
    pairs = [(row["p"], row["y"]) for row in rows]
    return {
        "unique_matches": len(rows),
        "raw": metrics(pairs),
        "fixed_T_calibrated": metrics([(rescale(p, temperature), y) for p, y in pairs]),
        "empty_reason": None if rows else empty_reason,
    }


def summarize_cohort(rows, temperature, *, empty_reason, include_empty_leagues=False):
    by_league = defaultdict(list)
    by_week = defaultdict(list)
    for row in rows:
        by_league[row["league"]].append(row)
        by_week[iso_week(row["kick"])].append(row)
    leagues = LEAGUES if include_empty_leagues else by_league
    return {
        **score_cohort(rows, temperature, empty_reason=empty_reason),
        "per_league": {
            league: score_cohort(by_league[league], temperature,
                                 empty_reason="NO_QUALIFIED_MATCHES_IN_LEAGUE")
            for league in sorted(leagues)
        },
        "per_iso_week": {
            week: score_cohort(group, temperature, empty_reason=empty_reason)
            for week, group in sorted(by_week.items())
        },
    }


def post_holdout_followup(rows, fit_ids, holdout_ids, *,
                          fitted_at_utc, reviewed_at_utc, temperature):
    """Score strictly new untouched 1X2 forecasts after locked HOLDOUT50 review.

    Never train, re-fit T, or make a formal GATE16 promotion decision.
    """
    fit_time, review_time = utc(fitted_at_utc), utc(reviewed_at_utc)
    need(review_time > fit_time, "HOLDOUT_REVIEW_NOT_AFTER_FIT")
    forbidden = set(fit_ids) | set(holdout_ids)
    later = []
    before_or_at_review = []
    for fid, row in rows.items():
        if fid in forbidden:
            continue
        captured, kickoff = utc(row["captured"]), utc(row["kick"])
        if captured <= fit_time or kickoff <= fit_time:
            continue
        if captured > review_time and kickoff > review_time:
            later.append(row)
        else:
            before_or_at_review.append(row)

    locked_holdout = [rows[fid] for fid in holdout_ids]
    postfit = before_or_at_review + later + locked_holdout
    return {
        "scope": "STRICT_NEW_FORECASTS_CREATED_AFTER_FIRST_HOLDOUT_REVIEW",
        "first_holdout_reviewed_at_utc": reviewed_at_utc,
        "other_postfit_settlements_not_used_in_original_holdout50": len(before_or_at_review) + len(later),
        "strictly_new_after_review_n": len(later),
        **summarize_cohort(later, temperature, empty_reason="NO_QUALIFIED_STRICT_POST_REVIEW_MATCHES",
                           include_empty_leagues=True),
        "post_fit_all": {
            "includes_locked_holdout_and_strict_post_review": True,
            **summarize_cohort(postfit, temperature, empty_reason="NO_QUALIFIED_POST_FIT_MATCHES"),
        },
        "post_fit_at_or_before_review_excluding_holdout": summarize_cohort(
            before_or_at_review, temperature, empty_reason="NO_QUALIFIED_POST_FIT_MATCHES_OUTSIDE_HOLDOUT"),
        "temperature_reused_without_refit": temperature,
        "new_calibrator_trained": False,
        "holdout50_reused_as_training": False,
        "insufficient_or_small_followup_sample_is_not_gate16_pass": True,
        "production_approved": False,
    }


def valid_paired_ci_evidence(paired):
    """All three 1X2 engines require actual ISO-week block-bootstrap CI data."""
    if not isinstance(paired, dict) or paired.get("common_n", 0) < MIN_FUTURE_PAIRED:
        return False
    comparisons = paired.get("paired_deltas", {})
    weeks = len(paired.get("per_iso_week", {}))
    if (weeks < MIN_BLOCKS or
            set(comparisons) != {f"{a}__vs__{b}" for a, b in combinations(FORWARD_TRIO, 2)}):
        return False
    for pair in comparisons.values():
        if pair.get("common_n") != paired["common_n"]:
            return False
        for metric in ("brier_sum3", "log_loss", "top1_accuracy"):
            block = pair.get("deltas", {}).get(metric, {})
            ci = block.get("ci95")
            if (block.get("week_blocks") != weeks or block.get("n") != paired["common_n"]
                    or block.get("status") != "PAIRED_ISO_WEEK_BOOTSTRAP"
                    or not isinstance(ci, list) or len(ci) != 2
                    or not all(type(v) in (int, float) and math.isfinite(v)
                               for v in ci)
                    or ci[0] > ci[1]):
                return False
    return True


def preliminary_step17(paired, *, evaluation_domain):
    """Owner-approved descriptive acceptance, separate from formal inference.

    Call only after recomputation and immutable receipt equality checks.
    Never changes the model, training eligibility, or formal gates.
    """
    n = paired["common_n"]
    weeks = len(paired["per_iso_week"])
    ready = evaluation_domain == "FORWARD_GITHUB_HOST_ATTESTED" and n >= 150 and weeks >= 3
    return {
        "policy": "OWNER_PRELIMINARY_150_MATCHES_3_ISO_WEEKS_V1",
        "status": "CONDITIONAL_ACCEPTANCE" if ready else "INSUFFICIENT_PRELIMINARY_EVIDENCE",
        "minimum_common_matches": 150,
        "minimum_iso_week_blocks": 3,
        "common_n": n,
        "observed_iso_week_blocks": weeks,
        "formal_ci95_ready": valid_paired_ci_evidence(paired),
        "additional_weeks_block_existing_forecasts": False,
        "formal_gate_pass": False,
        "winner_auto_selected": False,
        "production_model_changed": False,
        "automatic_refit_authorized": False,
    }


def same_report_values(recomputed, saved):
    """Counts and structure are exact. Scores can round differently across Python versions."""
    if type(recomputed) is not type(saved):
        return False
    if isinstance(recomputed, dict):
        return recomputed.keys() == saved.keys() and all(
            same_report_values(value, saved[key]) for key, value in recomputed.items())
    if isinstance(recomputed, list):
        return len(recomputed) == len(saved) and all(
            same_report_values(left, right) for left, right in zip(recomputed, saved))
    if isinstance(recomputed, float):
        return math.isfinite(recomputed) and math.isfinite(saved) and math.isclose(
            recomputed, saved, rel_tol=0, abs_tol=1e-12)
    return recomputed == saved


def revised_maturity_diagnostic(original_kickoff, revised_kickoff, as_of, *, source_checks_pass):
    """Classify clocks only; never authorize a reschedule or settlement."""
    original_maturity = utc(original_kickoff) + timedelta(hours=3)
    observed = utc(as_of)
    original_mature = original_maturity <= observed
    revised_maturity = (utc(revised_kickoff) + timedelta(hours=3)
                        if revised_kickoff is not None else None)
    revised_mature = (revised_maturity <= observed
                      if revised_maturity is not None and source_checks_pass else None)
    return {"earliest_original_maturity_utc": original_maturity.isoformat(),
            "earliest_provider_reported_maturity_utc": (revised_maturity.isoformat()
                                                       if revised_maturity is not None else None),
            "original_clock_mature_at_receipt": original_mature,
            "provider_reported_clock_mature_at_receipt": revised_mature,
            "provider_reported_clock_status": ("UNKNOWN_SOURCE_REVIEW_REQUIRED"
                if revised_mature is None else "MATURITY_REACHED_RESULT_NOT_VERIFIED"
                if revised_mature else "MATURITY_NOT_REACHED"),
            "original_clock_mature_but_revised_not_mature": original_mature and revised_mature is False,
            "diagnostic_only_not_official_kickoff": True}


def pending_settlement_review(db, receipt):
    """Reconcile *all* unclosed frozen matches with the last genuine receipt.

    Read-only: source update timestamps for postponed games are NOT in the
    receipt, so these rows are REVIEW_REQUIRED, never falsely settled.
    """
    decisions = receipt.get("settlement_decisions")
    need(isinstance(decisions, list), "SETTLEMENT_DECISIONS_MISSING")
    reason_counts = Counter(d["reason"] for d in decisions)
    need(dict(reason_counts) == receipt.get("settlement_reason_counts"),
         "SETTLEMENT_REASON_COUNTS_DRIFT")
    need(reason_counts["SETTLED_NEW"] == receipt.get("new_settlements"),
         "NEW_SETTLEMENT_COUNT_DRIFT")
    open_decisions = [d for d in decisions if d["reason"] != "SETTLED_NEW"]
    need(len(open_decisions) == receipt.get("not_yet_settled"),
         "OPEN_DECISIONS_COUNT_DRIFT")
    decision_index = {d["forecast_id"]: d for d in open_decisions}
    need(len(decision_index) == len(open_decisions), "DUPLICATE_PENDING_FORECAST")
    pending = db.execute("""SELECT f.id, f.league, f.native_match_id,
                    f.kickoff_utc, f.captured_at_utc, f.payload_json,
                    p.github_server_event_utc, p.original_forecast_sha256,
                    f.home_team_id, f.away_team_id, f.source_chain_sha256
          FROM forecasts f
          LEFT JOIN settlements s ON s.forecast_id=f.id
          LEFT JOIN m0720_github_push_proofs p ON p.forecast_id=f.id
          WHERE s.forecast_id IS NULL ORDER BY f.kickoff_utc, f.id""").fetchall()
    pending_ids = {r[0] for r in pending}
    need(len(pending_ids) == len(pending), "DUPLICATE_DB_PENDING_FORECAST")
    equal_ids(pending_ids, decision_index.keys(), "PENDING_IDS_VS_RECEIPT_DRIFT")
    need(len(pending) == len(open_decisions), "PENDING_DB_VS_RECEIPT_DRIFT")
    by_reason = defaultdict(Counter)
    needs_kickoff_check = []
    missing_results = []
    immature = []
    unverified_host = []
    for (fid, league, native, kick, captured, raw, host_published, proof_sha, home, away,
         source_chain) in pending:
        d = decision_index[fid]
        frozen = json.loads(raw)
        need(d["league"] == league and d["native_match_id"] == native
             and league in LEAGUES, "PENDING_NATIVE_ID_OR_LEAGUE_DRIFT")
        need(frozen.get("forecast_sha256") == fid
             and sha({k: v for k, v in frozen.items()
                      if k != "forecast_sha256"}) == fid
             and frozen.get("league_country") == league
             and frozen.get("provider_match_id") == native
             and frozen.get("kickoff_utc") == kick
             and frozen.get("generated_at_utc") == captured
             and frozen.get("home_team_id") == home
             and frozen.get("away_team_id") == away
             and frozen.get("source_chain_sha256") == source_chain
             and frozen.get("model_version") == MODEL,
             "PENDING_FROZEN_SOURCE_INTEGRITY_FAIL")
        lead = (utc(kick) - utc(captured)).total_seconds() / 60
        need(lead > 90, "PENDING_FORECAST_FROZEN_TOO_LATE")
        # Missing proof is a distinct pending state, never a valid forecast.
        # An existing but contradictory proof remains a hard integrity error.
        missing_host = host_published is None and proof_sha is None
        if not missing_host:
            need(proof_sha == fid and host_published is not None and
                 utc(captured) <= utc(host_published) <=
                 utc(kick) - timedelta(minutes=90),
                 "PENDING_HOST_PUBLICATION_NOT_BEFORE_CUTOFF")
        reason = d["reason"]
        by_reason[reason][league] += 1
        case = {"forecast_id": fid, "league": league,
                "native_match_id": native, "original_frozen_kickoff_utc": kick,
                "frozen_capture_utc": captured,
                "host_publication_utc": host_published,
                "original_capture_lead_minutes": round(lead, 2)}
        if missing_host:
            unverified_host.append({**case, "original_pending_reason": reason,
                "state": "MISSING_HOST_PUBLICATION_PROOF_QUARANTINE",
                "calibration_eligible": False, "automatic_settlement_allowed": False})
            continue
        if reason == "KICKOFF_CHANGED_REVIEW_REQUIRED":
            revised = d.get("provider_reported_kickoff_utc")
            if revised is not None:
                need(d.get("original_kickoff_utc") == kick
                     and d.get("original_forecast_capture_utc") == captured
                     and utc(revised) != utc(kick)
                     and abs((utc(revised)-utc(kick)).total_seconds()/60
                             - d["kickoff_delta_minutes"]) < 0.001
                     and d.get("manual_review_required") is True
                     and d.get("automatic_settlement_permitted") is False,
                     "PROVIDER_KICKOFF_REVIEW_RECEIPT_MISMATCH")
            source_review_pass = (
                revised is not None
                and d.get("provider_home_id_matches_original") is True
                and d.get("provider_away_id_matches_original") is True
                and d.get("original_capture_before_earliest_90m_cutoff") is True
                and utc(host_published) <= min(utc(kick), utc(revised))
                - timedelta(minutes=90))
            needs_kickoff_check.append({**case,
                "state": "EXTERNAL_OFFICIAL_TIME_AND_FINAL_RESULT_REVIEW_REQUIRED",
                "provider_source_identity_and_cutoff_checks_pass": source_review_pass,
                **revised_maturity_diagnostic(kick, revised, receipt["run_utc"],
                                               source_checks_pass=source_review_pass),
                "frozen_home_team_id": home,
                "frozen_away_team_id": away,
                "frozen_source_chain_sha256": source_chain,
                "native_id_team_name_mapping_verified": False,
                "independent_official_fixture_change_verified": False,
                "independent_final_90min_score_verified": False,
                "provider_revised_kickoff_utc": revised,
                "provider_time_delta_minutes": (d.get("kickoff_delta_minutes")
                                                if revised is not None else None),
                "provider_home_id_matches_original": (
                    d.get("provider_home_id_matches_original")),
                "provider_away_id_matches_original": (
                    d.get("provider_away_id_matches_original")),
                "original_capture_before_earliest_90m_cutoff": (
                    d.get("original_capture_before_earliest_90m_cutoff")),
                "retrospective_result_injected": False,
                "automatic_settlement_allowed": False})
        elif reason == "PROVIDER_RESULT_MISSING":
            missing_results.append(case)
        elif reason == "RESULT_MATURITY_3H_NOT_REACHED":
            immature.append({**case, "earliest_original_maturity_utc":
                 (utc(kick) + timedelta(hours=3)).isoformat()})
        # Unknown reasons remain visible in the per-league counts, not waived.
    return {
        "source_receipt_run_utc": receipt["run_utc"],
        "frozen_not_yet_settled": len(pending),
        "pending_reason_counts": dict(sorted((k, v) for k, v in
                                             reason_counts.items()
                                             if k != "SETTLED_NEW")),
        "by_reason_and_league": {k: dict(sorted(v.items()))
                                for k, v in sorted(by_reason.items())},
        "unverified_host_publication_cases": unverified_host,
        "unverified_host_publication_count": len(unverified_host),
        "kickoff_changed_review_cases": needs_kickoff_check,
        "kickoff_changed_provider_clock_diagnostic_counts": dict(sorted(Counter(
            c["provider_reported_clock_status"] for c in needs_kickoff_check).items())),
        "original_clock_mature_but_revised_not_mature_by_league": dict(sorted(Counter(
            c["league"] for c in needs_kickoff_check
            if c["original_clock_mature_but_revised_not_mature"]).items())),
        "provider_result_missing_cases": missing_results,
        "result_maturity_pending_cases": immature,
        "provider_reported_kickoff_is_source_only_not_official_verification": True,
        "all_changed_kickoffs_remain_in_manual_quarantine": True,
        "read_only": True, "existing_forecasts_and_settlements_modified": False,
        "automatic_kickoff_override": False,
    }


def replay_step17_comparison(db, *, as_of, saved_benchmark):
    """Verify immutable receipt under its original policy, then score under current policy."""
    saved_min = saved_benchmark.get("minimum_independent_week_blocks_for_ci", LEGACY_MIN_BLOCKS)
    need(type(saved_min) is int and saved_min in (LEGACY_MIN_BLOCKS, MIN_BLOCKS),
         "UNKNOWN_STEP17_RECEIPT_CI_POLICY")
    replayed = paired_settled_report_from_connection(db, as_of=as_of, min_blocks=saved_min)
    old = replayed["exact_three_engine_comparison"]
    saved = saved_benchmark["exact_three_engine_comparison"]
    fields = ["common_n", "scores", "per_league", "paired_deltas"]
    if "per_iso_week" in saved:
        fields.append("per_iso_week")
    need(replayed["input_sha256"] == saved_benchmark["input_sha256"]
         and all(same_report_values(old[k], saved[k]) for k in fields),
         "STEP17_SAME_GAME_COMPARISON_DRIFT")
    if saved_min == MIN_BLOCKS:
        return replayed, saved_min
    current = paired_settled_report_from_connection(db, as_of=as_of, min_blocks=MIN_BLOCKS)
    paired = current["exact_three_engine_comparison"]
    need(current["input_sha256"] == replayed["input_sha256"] and
         all(same_report_values(paired[k], old[k])
             for k in ("common_n", "scores", "per_league", "per_iso_week")),
         "STEP17_COHORT_CHANGED_DURING_POLICY_REPLAY")
    return current, saved_min


def review(root=ROOT, *, main_revision=None):
    root = Path(root).resolve()
    with settle_snapshot(root, main_revision=main_revision) as (db, receipt, provenance):
        run_at = utc(receipt["run_utc"])
        fits = db.execute("""SELECT candidate_sha256, fitted_at_utc, temperature, payload_json,
                             production_approved FROM m0720_calibrators""").fetchall()
        reviews = db.execute("""SELECT review_sha256, candidate_sha256,
              holdout_n, raw_log_loss, calibrated_log_loss, raw_brier_sum3,
              calibrated_brier_sum3, payload_json, production_approved, reviewed_at_utc
              FROM m0720_holdout_reviews""").fetchall()
        need(len(fits) == len(reviews) == 1, "EXPECTED_EXACTLY_ONE_FIT_AND_REVIEW")
        fit = fits[0]
        h = reviews[0]
        fit_body = json.loads(fit[3])
        h_body = json.loads(h[7])
        need(fit[4] == h[8] == 0, "PRODUCTION_REMAINS_OFF")
        need(sha(fit_body) == fit[0] == h[1]
             and sha(h_body) == h[0] and
             h_body["candidate_sha256"] == fit[0], "IMMUTABLE_HASH_CHANGED")
        need(fit_body["fitted_at_utc"] == fit[1]
             and fit_body["fitted_temperature"] == fit[2] == FROZEN_TEMPERATURE
             and h_body["reviewed_at_utc"] == h[9] == FIRST_HOLDOUT_REVIEW_UTC
             and fit_body["model"] == h_body["model"] == MODEL
             and fit_body["phase"] == h_body["phase"] == "EARLY"
             and fit_body["scope"] == h_body["scope"]
             and fit_body["production_approved"] is h_body["production_approved"] is False
             and utc(fit[1]) < utc(h[9]) <= run_at, "CALIBRATION_METADATA_OR_CLOCK_DRIFT")
        fit_ids = fit_body["training_forecast_ids"]
        holdout_ids = h_body["holdout_forecast_ids"]
        need(len(fit_ids) == len(set(fit_ids)) == 100 and
             len(holdout_ids) == len(set(holdout_ids)) == h[2] == 50 and
             not set(fit_ids).intersection(holdout_ids) and
             sha(fit_ids) == fit_body["training_ids_sha256"] and
             sha(holdout_ids) == h_body["holdout_ids_sha256"], "COHORT_OR_FIT_LEAKAGE")
        rows = source_rows(db, as_of=run_at)
        need(all(fid in rows and utc(rows[fid]["settled"]) <= utc(fit[1]) for fid in fit_ids),
             "FIT_ROW_NOT_VERIFIED_BEFORE_FIT")
        need(all(x in rows for x in holdout_ids), "HOLDOUT_ROW_OR_HOST_PROOF_MISSING")
        for fid in holdout_ids:
            row = rows[fid]
            need(utc(row["captured"]) > utc(fit[1]) and
                 utc(row["kick"]) > utc(fit[1]), "HOLDOUT_CREATED_BEFORE_FIT")
            need(utc(row["settled"]) <= utc(h[9]), "HOLDOUT_RESULT_AFTER_REVIEW")
        locked_holdout = summarize_cohort(
            [rows[fid] for fid in holdout_ids], fit[2], empty_reason="LOCKED_HOLDOUT_EMPTY")
        raw, calibrated = locked_holdout["raw"], locked_holdout["fixed_T_calibrated"]
        followup = post_holdout_followup(
            rows, fit_ids, holdout_ids, fitted_at_utc=fit[1],
            reviewed_at_utc=h_body["reviewed_at_utc"], temperature=fit[2])
        for name, calc, db_value, saved in [
            ("raw_ll", raw["log_loss"], h[3], h_body["holdout_raw"]["log_loss"]),
            ("post_ll", calibrated["log_loss"], h[4], h_body["holdout_calibrated"]["log_loss"]),
            ("raw_brier", raw["brier_sum3"], h[5], h_body["holdout_raw"]["brier_sum3"]),
            ("post_brier", calibrated["brier_sum3"], h[6], h_body["holdout_calibrated"]["brier_sum3"])]:
            need(abs(calc-db_value) < 1e-10 and abs(calc-saved) < 1e-10,
                 "HOLDOUT_METRIC_DRIFT_" + name)
        all_rows = list(rows.values())
        all_scores = summarize_cohort(all_rows, fit[2], empty_reason="NO_ELIGIBLE_SETTLED_MATCHES")
        settlement_queue = pending_settlement_review(db, receipt)
        need(len(all_rows) == receipt["calibration_readiness"]["eligible_settled_unique"],
             "RECEIPT_VS_DB_COHORT_DRIFT")
        need(followup["post_fit_all"]["unique_matches"] ==
             receipt["calibration_readiness"]["post_fit_newly_created_settled_verified"],
             "POSTFIT_COHORT_VS_RECEIPT_DRIFT")
        paired_review, receipt_ci_min_blocks = replay_step17_comparison(
            db, as_of=run_at, saved_benchmark=receipt["step17_paired_same_fixture_readiness"])
        paired = paired_review["exact_three_engine_comparison"]
        weeks = len(paired["per_iso_week"])
        latest_pit = sorted((root / "data/audits").glob("STEP14_INDEPENDENT_RECHECK_*.json"))[-1]
        pit = json.loads(latest_pit.read_text(encoding="utf-8"))
        result = {
            "schema": "kb3-readonly-holdout-weekly-research-v1",
            "source_receipt": provenance["receipt_path"],
            "source_snapshot": provenance,
            "source_holdout_review_sha256": h[0],
            "source_calibrator_sha256": fit[0],
            "source_pit_audit": str(latest_pit.relative_to(root)),
            "research_only": True,
            "production_approved": False,
            "protected_eng_test_read": False,
            "evaluation_scopes": {
                "m0_eight_league": {"model": MODEL, "leagues": sorted(LEAGUES), "market": "1X2_90MIN"},
                "legacy_three_league": {"metrics": None, "reason": "SEPARATE_LEDGER_EXCLUDED_FROM_THIS_AUDIT"},
                "research_challengers": {"engines": FORWARD_TRIO, "scope": paired["scope"],
                                         "ledger_counts_added_to_m0": False},
            },
            "fit": {
                "fitted_at_utc": fit[1],
                "interpretation": "IN_SAMPLE_DIAGNOSTICS",
                **summarize_cohort([rows[fid] for fid in fit_ids], fit[2], empty_reason="LOCKED_FIT_EMPTY"),
            },
            "holdout": {
                "fit_n": 100, "holdout_n": 50,
                "additional_post_fit_settled": receipt["calibration_readiness"][
                    "post_fit_newly_created_settled_verified"],
                "fit_temperature": fit[2], "raw": raw, "calibrated": calibrated,
                "unique_matches": locked_holdout["unique_matches"],
                "per_league": locked_holdout["per_league"],
                "per_iso_week": locked_holdout["per_iso_week"],
                "calibrated_minus_raw_log_loss": calibrated["log_loss"]-raw["log_loss"],
                "calibrated_minus_raw_brier_sum3": calibrated["brier_sum3"]-raw["brier_sum3"],
                "leakage_checks": "PASS",
                "report_saved_immutably": True
            },
            "post_holdout_forward_followup": followup,
            "m0_overall": all_scores["raw"],
            "m0_per_league": {k: v["raw"] for k, v in all_scores["per_league"].items()},
            "m0_per_iso_week": {k: v["raw"] for k, v in all_scores["per_iso_week"].items()},
            "m0_top1_confidence_bands": bands([(x["p"], x["y"]) for x in all_rows]),
            "pending_settlement_review": settlement_queue,
            "step17_exact_three_engine_paired": {
                "common_n": paired["common_n"], "independent_week_blocks": weeks,
                "benchmark_input_sha256": paired_review["input_sha256"],
                "scores": paired["scores"],
                "per_league": paired["per_league"],
                "per_iso_week": paired["per_iso_week"],
                "paired_deltas": paired["paired_deltas"],
                "eligible_m0_settled_n": len(all_rows),
                "eligible_m0_outside_trio_n": len(all_rows)-paired["common_n"],
                "engines_without_frozen_predictions_in_comparison": [
                    engine for engine, version in paired_review["candidate_versions"].items() if version is None],
                "minimum_independent_week_blocks_for_ci": MIN_BLOCKS,
                "source_receipt_minimum_independent_week_blocks_for_ci": receipt_ci_min_blocks,
                "source_receipt_verified_under_original_ci_policy": True,
                "minimum_common_matches_for_ci_acceptance": MIN_FUTURE_PAIRED,
                "missing_independent_week_blocks_for_ci": max(
                    0, MIN_BLOCKS-weeks),
                "ci95_resampling_unit": "ISO_WEEK_CLUSTER_WITH_REPLACEMENT",
                "confidence_intervals_ready": valid_paired_ci_evidence(paired),
                "preliminary_acceptance": preliminary_step17(
                    paired, evaluation_domain=paired_review["evaluation_domain"]),
                "winner_selected": False
            },
            "history_pit": {
                "original_train_certified": pit["original_historical_pit_train_certified"],
                "original_validation_certified": pit["original_historical_pit_validation_certified"],
                "original_pitchapi_first_xg_publication_proven":
                    pit["original_pitchapi_team_xg_first_publication_proven"],
                "formal_159_field_no_leakage_pass": pit["independent_159_field_no_leakage_pass"],
                "gate14": pit["gate14"]
            },
            "formal_gates": {"gate14": pit["gate14"],
                             "gate16": receipt["gate16"],
                             "gate17": receipt["step17_paired_same_fixture_readiness"]["gate17"]},
            "no_auto_champion": True,
            "recommendation": "RESEARCH_CONTINUE_NO_PROMOTION"
        }
    return result


def self_test():
    p = {"1": .6, "X": .3, "2": .1}
    need(abs(sum(rescale(p, 0.7).values())-1) < 1e-12, "SELFTEST_NORMALIZATION")
    need(rescale(p, 1.0)["1"] > .599999, "SELFTEST_NEUTRAL")
    need(metrics([(p, "1")])["top1_accuracy"] == 1, "SELFTEST_SCORE")
    need(bands([(p, "1")])["60-70"]["n"] == 1, "SELFTEST_BAND")
    need(sha(["a"]) == hashlib.sha256(b'["a"]').hexdigest(), "SELFTEST_HASH")
    p0 = {"1": 0.6, "X": 0.3, "2": 0.1}
    follow_rows = {
        "fit": {"captured": "2026-11-01T12:00:00Z",
                "kick": "2026-11-01T18:00:00Z", "p": p0, "y": "1"},
        "holdout": {"captured": "2026-11-04T12:00:00Z",
                    "kick": "2026-11-05T18:00:00Z", "p": p0, "y": "X", "league": "TUR"},
        "new": {"captured": "2026-11-12T12:00:00Z",
                "kick": "2026-11-13T18:00:00Z", "p": p0, "y": "1", "league": "POL"},
        "frozen_at_review": {"captured": "2026-11-10T00:00:00Z",
                             "kick": "2026-11-11T18:00:00Z", "p": p0, "y": "2", "league": "BEL"}}
    future = post_holdout_followup(
        follow_rows, ["fit"], ["holdout"],
        fitted_at_utc="2026-11-03T12:00:00Z",
        reviewed_at_utc="2026-11-10T00:00:00Z", temperature=0.7)
    need(future["strictly_new_after_review_n"] == 1
         and future["other_postfit_settlements_not_used_in_original_holdout50"] == 2
         and future["raw"]["top1_correct"] == 1
         and future["per_league"]["POL"]["raw"]["n"] == 1
         and future["per_iso_week"]["2026-W46"]["fixed_T_calibrated"]["n"] == 1
         and future["new_calibrator_trained"] is False,
         "SELFTEST_STRICT_POSTHOLDOUT_COHORT")
    need(post_holdout_followup(
        follow_rows, ["fit"], ["holdout"],
        fitted_at_utc="2026-11-03T12:00:00Z",
        reviewed_at_utc="2026-11-20T00:00:00Z",
        temperature=0.7)["strictly_new_after_review_n"] == 0,
         "SELFTEST_REVIEW_TIME_CUTOFF")

    metric_block = lambda n, ci: {
        "week_blocks": n, "ci95": ci, "n": 135,
        "status": ("PAIRED_ISO_WEEK_BOOTSTRAP" if ci is not None
                   else "INSUFFICIENT_INDEPENDENT_WEEKS")}
    def paired_sample(n, ci):
        return {"common_n": 135, "per_iso_week": {f"2026-W{i:02d}": {} for i in range(1, n+1)},
                "paired_deltas": {
            p: {"common_n": 135, "deltas": {
                 m: metric_block(n, ci)
                 for m in ("brier_sum3", "log_loss", "top1_accuracy")}}
            for p in ("ELO_ONLY__vs__CATBOOST_NO_XG",
                      "ELO_ONLY__vs__M0_ELO_POISSON_720TRAIN",
                      "M0_ELO_POISSON_720TRAIN__vs__CATBOOST_NO_XG")}}
    need(MIN_BLOCKS == 7 and LEGACY_MIN_BLOCKS == 8,
         "SELFTEST_OWNER_SEVEN_WEEK_POLICY")
    need(not valid_paired_ci_evidence(paired_sample(6, [-.01, .01])),
         "SELFTEST_SIX_WEEKS_PREMATURE_CI")
    need(not valid_paired_ci_evidence(paired_sample(7, None)),
         "SELFTEST_NO_FAKE_CI_WITH_SEVEN_WEEKS")
    need(valid_paired_ci_evidence(paired_sample(7, [-.01, .01])),
         "SELFTEST_SEVEN_WEEKS_VALID_CI_NOT_RECOGNIZED")
    # Verify an unversioned, immutable eight-week receipt before applying the new rule.
    from unittest.mock import patch
    old_report = {"input_sha256": "a"*64, "exact_three_engine_comparison": paired_sample(7, None)}
    new_report = {"input_sha256": "a"*64, "exact_three_engine_comparison": paired_sample(7, [-.01, .01])}
    for report in (old_report, new_report):
        report["exact_three_engine_comparison"].update(scores={}, per_league={})
    with patch(__name__ + ".paired_settled_report_from_connection", side_effect=[old_report, new_report]) as mocked:
        computed, original_min = replay_step17_comparison(None, as_of=None, saved_benchmark=old_report)
        need(original_min == 8 and computed == new_report
             and [c.kwargs["min_blocks"] for c in mocked.call_args_list] == [8, 7],
             "SELFTEST_LEGACY_RECEIPT_REPLAY")
    with patch(__name__ + ".paired_settled_report_from_connection", return_value=new_report):
        try:
            replay_step17_comparison(None, as_of=None, saved_benchmark=old_report)
        except ValueError as exc:
            need(str(exc) == "STEP17_SAME_GAME_COMPARISON_DRIFT", "SELFTEST_WRONG_LEGACY_REPLAY_ERROR")
        else:
            need(False, "SELFTEST_LEGACY_RECEIPT_NOT_VERIFIED")
    for n, weeks, domain, expected in (
        (149, 3, "FORWARD_GITHUB_HOST_ATTESTED", False),
        (150, 2, "FORWARD_GITHUB_HOST_ATTESTED", False),
        (150, 3, "HISTORICAL_RECONSTRUCTED_RESEARCH", False),
        (150, 3, "FORWARD_GITHUB_HOST_ATTESTED", True),
        (167, 3, "FORWARD_GITHUB_HOST_ATTESTED", True),
    ):
        sample = paired_sample(weeks, None)
        sample["common_n"] = n
        decision = preliminary_step17(sample, evaluation_domain=domain)
        need((decision["status"] == "CONDITIONAL_ACCEPTANCE") == expected
             and not decision["formal_ci95_ready"] and not decision["formal_gate_pass"]
             and not decision["winner_auto_selected"] and not decision["automatic_refit_authorized"],
             "SELFTEST_PRELIMINARY_POLICY")
    wrong_pair = paired_sample(8, [-.01, .01])
    comparisons = wrong_pair["paired_deltas"]
    comparisons["UNRELATED_ENGINES"] = comparisons.pop(next(iter(comparisons)))
    need(not valid_paired_ci_evidence(wrong_pair), "SELFTEST_WRONG_ENGINE_PAIR_ACCEPTED")
    need(same_report_values({"loss": [0.25, 0.5], "n": 135},
                            {"loss": [0.25, 0.5 + 1e-15], "n": 135})
         and not same_report_values({"loss": 0.5}, {"loss": 0.51})
         and not same_report_values({"n": 135}, {"n": 134}),
         "SELFTEST_RECEIPT_ROUNDING_OR_VALUE_DRIFT")
    with sqlite3.connect(":memory:") as fake:
        fake.executescript("""CREATE TABLE forecasts(
              id TEXT, league TEXT, native_match_id TEXT, kickoff_utc TEXT,
              captured_at_utc TEXT, payload_json TEXT, home_team_id TEXT, away_team_id TEXT,
              source_chain_sha256 TEXT);
              CREATE TABLE settlements(forecast_id TEXT);
              CREATE TABLE m0720_github_push_proofs(
                  forecast_id TEXT, github_server_event_utc TEXT, original_forecast_sha256 TEXT);""")
        need(bool(fake.execute("SELECT COUNT(*) FROM forecasts").fetchone()),
             "SELFTEST_PENDING_TABLE")
        test_receipt = {"settlement_decisions": [],
                        "settlement_reason_counts": {}, "new_settlements": 0,
                        "not_yet_settled": 0, "run_utc": "2026-11-23T00:00:00Z"}
        need(pending_settlement_review(fake, test_receipt)[
             "frozen_not_yet_settled"] == 0, "SELFTEST_EMPTY_PENDING")
        altered = dict(test_receipt, not_yet_settled=1)
        try:
            pending_settlement_review(fake, altered)
        except ValueError as exc:
            need(str(exc) == "OPEN_DECISIONS_COUNT_DRIFT",
                 "SELFTEST_FAIL_CLOSED_WRONG_REASON")
        else:
            need(False, "SELFTEST_OPEN_COUNT_MUST_FAIL_CLOSED")
        frozen = {"model_version": MODEL, "league_country": "POL",
                  "provider_match_id": "m_fixture",
                  "generated_at_utc": "2026-11-19T10:00:00Z",
                  "home_team_id": "t_home", "away_team_id": "t_away",
                  "source_chain_sha256": "a"*64,
                  "kickoff_utc": "2026-11-21T20:00:00Z"}
        fid = sha(frozen)
        frozen["forecast_sha256"] = fid
        fake.execute("INSERT INTO forecasts VALUES(?,?,?,?,?,?,?,?,?)",
                     (fid, "POL", "m_fixture", frozen["kickoff_utc"],
                      frozen["generated_at_utc"], json.dumps(frozen), "t_home", "t_away", "a"*64))
        fake.execute("INSERT INTO m0720_github_push_proofs VALUES(?,?,?)",
                     (fid, "2026-11-19T10:02:00Z", fid))
        reason = "KICKOFF_CHANGED_REVIEW_REQUIRED"
        drift = {"forecast_id": fid, "league": "POL",
                 "native_match_id": "m_fixture", "reason": reason,
                 "original_kickoff_utc": frozen["kickoff_utc"],
                 "provider_reported_kickoff_utc": "2026-11-21T21:00:00Z",
                 "kickoff_delta_minutes": 60.0,
                 "original_forecast_capture_utc": "2026-11-19T10:00:00Z",
                 "provider_home_id_matches_original": True,
                 "provider_away_id_matches_original": True,
                 "original_capture_before_earliest_90m_cutoff": True,
                 "manual_review_required": True,
                 "automatic_settlement_permitted": False}
        with_one = dict(test_receipt,
                        settlement_decisions=[drift],
                        settlement_reason_counts={reason: 1},
                        not_yet_settled=1)
        report = pending_settlement_review(fake, with_one)
        case = report["kickoff_changed_review_cases"][0]
        need(report["frozen_not_yet_settled"] == 1
             and case["provider_time_delta_minutes"] == 60
             and case["provider_source_identity_and_cutoff_checks_pass"] is True
             and case["frozen_home_team_id"] == "t_home" and case["frozen_away_team_id"] == "t_away"
             and case["native_id_team_name_mapping_verified"] is False
             and case["independent_final_90min_score_verified"] is False
             and report["automatic_kickoff_override"] is False,
             "SELFTEST_DRIFT_READONLY_QUEUE")
        need(fake.execute("SELECT COUNT(*) FROM settlements").fetchone()[0] == 0,
             "SELFTEST_MUST_NOT_SETTLE")
        drift_bad = dict(drift, kickoff_delta_minutes=0)
        invalid = dict(with_one, settlement_decisions=[drift_bad])
        try:
            pending_settlement_review(fake, invalid)
        except ValueError as exc:
            need(str(exc) == "PROVIDER_KICKOFF_REVIEW_RECEIPT_MISMATCH",
                 "SELFTEST_BAD_DELTA_WRONG_FAILURE")
        else:
            need(False, "SELFTEST_FABRICATED_DELTA_ACCEPTED")
        # A genuinely absent LEFT JOIN proof is reported, never accepted.
        fake.execute("DELETE FROM m0720_github_push_proofs")
        quarantined = pending_settlement_review(fake, with_one)
        need(quarantined["unverified_host_publication_count"] == 1
             and not quarantined["kickoff_changed_review_cases"]
             and quarantined["unverified_host_publication_cases"][0]["calibration_eligible"] is False
             and quarantined["unverified_host_publication_cases"][0]["automatic_settlement_allowed"] is False
             and quarantined["pending_reason_counts"] == {reason: 1}
             and fake.execute("SELECT COUNT(*) FROM settlements").fetchone()[0] == 0,
             "SELFTEST_MISSING_HOST_QUARANTINE")
        fake.execute("INSERT INTO m0720_github_push_proofs VALUES(?,?,?)",
                     (fid, "2026-11-19T10:02:00Z", fid))
        # Even a valid provider-reported kickoff is not independently verified.
        # A late Github host event or missing attestation must fail closed.
        for host_time, proof_sha in (("2026-11-22T22:00:00Z", fid),
                                    (None, fid), ("2026-11-19T10:02:00Z", "other")):
            fake.execute("UPDATE m0720_github_push_proofs SET github_server_event_utc=?, original_forecast_sha256=?",
                         (host_time, proof_sha))
            try:
                pending_settlement_review(fake, with_one)
            except ValueError as exc:
                need(str(exc) == "PENDING_HOST_PUBLICATION_NOT_BEFORE_CUTOFF",
                     "SELFTEST_HOST_PROOF_WRONG_FAILURE")
            else:
                need(False, "SELFTEST_INVALID_HOST_PROOF_ACCEPTED")
    print("KB3_HOLDOUT_READONLY_SELFTEST_PASS")


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--self-test", action="store_true")
    a.add_argument("--output", type=Path)
    a.add_argument("--main-revision", help="Replay an earlier commit contained in local origin/main")
    x = a.parse_args()
    if x.self_test:
        self_test()
        return
    need(x.output is not None, "OUTPUT_REQUIRED")
    report = review(main_revision=x.main_revision)
    x.output.parent.mkdir(parents=True, exist_ok=True)
    with x.output.open("x", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
        f.write("\n")
    print("KB3_HOLDOUT_SETTLE_SNAPSHOT", json.dumps(report["source_snapshot"], sort_keys=True))
    holdout = report["holdout"]
    followup = report["post_holdout_forward_followup"]
    comparison = report["step17_exact_three_engine_paired"]
    pending = report["pending_settlement_review"]
    summary = {
        "holdout": {key: holdout[key] for key in (
            "fit_n", "holdout_n", "fit_temperature", "additional_post_fit_settled",
            "calibrated_minus_raw_log_loss", "calibrated_minus_raw_brier_sum3", "leakage_checks")},
        "m0_overall": {key: value for key, value in report["m0_overall"].items()
                       if key != "top1_reliability_bins"},
        "post_holdout_forward_followup": {
            key: followup[key] for key in ("first_holdout_reviewed_at_utc", "strictly_new_after_review_n",
                                         "other_postfit_settlements_not_used_in_original_holdout50",
                                         "empty_reason")},
        "three_engine": {key: comparison[key] for key in (
            "common_n", "independent_week_blocks", "confidence_intervals_ready", "winner_selected",
            "preliminary_acceptance")},
        "pending_settlement_review": {key: pending[key] for key in (
            "frozen_not_yet_settled", "unverified_host_publication_count", "pending_reason_counts",
            "kickoff_changed_provider_clock_diagnostic_counts",
            "original_clock_mature_but_revised_not_mature_by_league")},
        "formal_gates": report["formal_gates"],
    }
    print("KB3_HOLDOUT_REAL_READONLY_AUDIT", json.dumps(
        summary, sort_keys=True, ensure_ascii=False))


if __name__ == "__main__":
    main()
