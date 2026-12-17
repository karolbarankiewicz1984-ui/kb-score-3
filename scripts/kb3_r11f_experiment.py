"""Freeze and evaluate the Soccer Data R11f benchmark on the private device."""
from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import random
import sqlite3
from statistics import fmean
import tempfile
import time

from scripts import kb3_r11e_experiment as prior
from scripts import kb3_r11e_soccer_data as source
from scripts import kb3_r11f_soccer_data as acquisition
from scripts.kb3_soccer_data_collector import DEFAULT_STORE, archive, private_file, verify_private_dir
from scripts.kb3_soccer_data_schema import BASE_SEASONS, SHARED_SEASON, Stop, decode, require
from src.kb3_step14_m1_math_calibration import fit_temperature
from src.kb3_step16_calibration_readiness import per_class_reliability

VERSION = "kb3-r11f-v1"
FREEZE_NAME = "r11f-freeze-v1.json"
REPORT_NAME = "r11f-report-v1.json"
FIT_FENCE = datetime(2024, 7, 1, tzinfo=timezone.utc)
CAL_FENCE = datetime(2025, 7, 1, tzinfo=timezone.utc)
TEMPERATURE_GRID = (0.7, 0.85, 1.0, 1.15, 1.4, 1.8, 2.2)
REPLICATES = 600
MIN_WEEKS = 8
BINS = 5
NOMINATED = {
    "fouls": "adjusted_negative_binomial", "corner_kicks": "poisson",
    "yellow_cards": "negative_binomial", "total_shots": "poisson",
    "shots_on_target": "adjusted_poisson",  # R11e tied; choose Poisson in advance.
}
PROTOCOL = {
    "source": source.SOURCE, "competition": "POL",
    "fit_season": BASE_SEASONS[0], "temperature_season": BASE_SEASONS[1],
    "evaluation_season": SHARED_SEASON, "evaluation_pilot_exclusions": 1,
    "fit_label_maturity_fence": FIT_FENCE.isoformat(),
    "temperature_label_maturity_fence": CAL_FENCE.isoformat(),
    "count_models": prior.VARIANTS, "nomination_from_r11e_calibrated_results": NOMINATED,
    "r11e_base_commit": "a430a6193dda2fdb799f21396ba00e5b73e21d68",
    "r11e_register_commit": "ed208479766bef29f03d2bcb32090ecbe39f63f3",
    "shared_rules": {key: prior.PROTOCOL[key] for key in (
        "fit_minimum_matches", "min_team_role_matches", "calibration_minimum_matches",
        "calibration_min_each_outcome", "holdout_minimum_matches_for_calibration",
        "cutoff_minutes_before_kickoff", "availability_hours_after_prior_kickoff",
        "availability_comparison", "windows", "venues", "synthetic_total_over_lines",
        "challenger_half_life_days", "challenger_ridge", "challenger_max_standardized_covariate", "elo",
    )},
    "frequency": "FIT-only Laplace-smoothed binary frequency with alpha=1",
    "temperature_grid": TEMPERATURE_GRID, "primary_metric": "log_loss",
    "reliability_equal_width_bins": BINS, "bootstrap_unit": "ISO kickoff week UTC",
    "bootstrap_replicates": REPLICATES, "bootstrap_minimum_weeks": MIN_WEEKS,
    "previous_evaluation_matches_update_features_only": True,
    "pilot_stats_excluded_from_evaluation_and_features": True,
}


def binary(over):
    return {"1": over, "X": 0.0, "2": 1.0 - over}


def frequency(fit, field):
    counts = [sum(prior.pair_for(row, field)) for row in fit]
    over = sum(count > float(prior.LINES[field]) for count in counts)
    return {"fit_matches": len(counts), "fit_over": over,
            "p_over": (over + 1) / (len(counts) + 2) if counts else None}


def adjusted_parameters(model):
    if model is None:
        return None
    return {"centers": model.centers, "scales": model.scales,
            "effects": sorted((role, team, index) for (role, team), index in model.effects.items()),
            "coefficients": model.coefficients, "shape": model.shape}


def check_boundary(previous, following, fence):
    require(previous[-1].kickoff < fence <= following[0].kickoff - prior.MIN_LEAD,
            "R11F_SEASON_BOUNDARY_MISMATCH")
    require(previous[-1].kickoff + prior.MATURITY < following[0].kickoff - prior.MIN_LEAD,
            "R11F_SEASONS_NOT_CHRONOLOGICALLY_SEPARATE")


def fit_models(db, catalog):
    """Learn before opening any 2025/26 fixture or stats payload."""
    train_season, cal_season = BASE_SEASONS
    train = source.load_season(db, catalog, train_season)
    calibration = source.load_season(db, catalog, cal_season)
    check_boundary(train, calibration, FIT_FENCE)
    history = train + calibration
    rows = list(prior.features(history))
    fit = [row for row in rows if row.match.season == train_season
           and row.match.kickoff + prior.MATURITY < FIT_FENCE]
    cal = [row for row in rows if row.match.season == cal_season
           and row.match.kickoff + prior.MATURITY < CAL_FENCE]
    models, counts, parameters = {}, {}, {}
    for field in prior.LINES:
        fitting, calibrating = prior.usable(fit, field), prior.usable(cal, field)
        baseline = frequency(fitting, field)
        base, adjusted, temperatures = None, None, {}
        if len(fitting) >= prior.MIN_FIT:
            base = prior.fit_count_values(sum(prior.pair_for(row, field)) for row in fitting)
            adjusted = prior.fit_adjusted(fitting, field, FIT_FENCE)
            if len(calibrating) >= prior.FIT_MIN:
                for variant in prior.VARIANTS if adjusted else prior.MODELS:
                    predictions, labels, _ = prior.forecast(calibrating, field, variant, base, adjusted)
                    if min(labels.count("1"), labels.count("2")) >= prior.MIN_CLASS:
                        temperatures[variant] = fit_temperature(
                            predictions, labels, min_rows=prior.FIT_MIN, temperatures=TEMPERATURE_GRID,
                        )["temperature"]
        models[field] = (baseline, base, adjusted, temperatures)
        counts[field] = {**baseline, "calibration_matches": len(calibrating),
                         "count_fit": base is not None, "adjusted_fit": adjusted is not None,
                         "frozen_temperatures": temperatures}
        parameters[field] = {"frequency": baseline, "base": base,
                             "adjusted": adjusted_parameters(adjusted), "temperatures": temperatures}
    require(any(item["count_fit"] for item in counts.values()), "R11F_NO_FITTABLE_MARKETS")
    sha = prior.digest(parameters)
    # Pin the chronological state too, even if a changed input leaves fitted parameters unchanged.
    history_sha = prior.digest([
        (m.id, m.season, m.kickoff.isoformat(), m.teams, m.goals, m.stats) for m in history
    ])
    freeze = {"schema": VERSION, "artifact": "FROZEN_RESEARCH_FIT",
              "mode": "RETROSPECTIVE_RESEARCH", "formal_pit": False,
              "provider_api_calls": 0, "protocol": PROTOCOL,
              "protocol_sha256": prior.digest(PROTOCOL), "fit_sha256": sha,
              "development_history_sha256": history_sha, "development": counts,
              "fit_fixture_count": len(fit), "calibration_fixture_count": len(cal)}
    return freeze, history, models


def interval(samples):
    ordered = sorted(samples)
    return [ordered[int(.025 * len(ordered))], ordered[int(.975 * len(ordered)) - 1]]


def calibration_gap(predictions, labels, weeks):
    """Signed OVER bias and a weekly cluster-bootstrap interval under fixed probabilities."""
    blocks = defaultdict(lambda: [0.0, 0])
    for prediction, label, week in zip(predictions, labels, weeks):
        block = blocks[week]
        block[0] += prediction["1"] - int(label == "1")
        block[1] += 1
    gap = sum(error for error, _ in blocks.values()) / len(labels)
    ci = None
    if len(blocks) >= MIN_WEEKS:
        rng = random.Random(20261105)
        population = [blocks[week] for week in sorted(blocks)]
        samples = []
        for _ in range(REPLICATES):
            draw = rng.choices(population, k=len(population))
            samples.append(sum(error for error, _ in draw) / sum(n for _, n in draw))
        ci = interval(samples)
    return {"mean_predicted_minus_observed": gap, "ci95": ci,
            "zero_outside_ci95": None if ci is None else not ci[0] <= 0 <= ci[1]}


def summarize(predictions, labels, weeks):
    report = per_class_reliability(predictions, labels, bins=BINS)
    return {"log_loss": report["multiclass_log_loss"],
            "brier_sum3": report["multiclass_brier_sum3"],
            "reliability": {"over": report["classes"]["1"], "under": report["classes"]["2"]},
            "calibration_in_the_large_over": calibration_gap(predictions, labels, weeks)}


def paired(pairs, weeks, reference, candidate, metrics, predictions):
    delta = {key: metrics[candidate][key] - metrics[reference][key]
             for key in ("log_loss", "brier_sum3")}
    n_weeks = len(set(weeks))
    ci = (prior.week_bootstrap(pairs, predictions[reference], predictions[candidate],
                               replicates=REPLICATES) if n_weeks >= MIN_WEEKS else
          {"weeks": n_weeks, "status": "TOO_FEW_WEEKS_FOR_CI"})
    return {"delta_candidate_minus_reference": delta, "week_bootstrap": ci}


def evaluate(rows, field, model):
    baseline, base, adjusted, temperatures = model
    if not rows:
        return {"scored_matches": 0, "status": "NO_PAIRED_MATCHES"}
    threshold = float(prior.LINES[field])
    labels = ["1" if sum(prior.pair_for(row, field)) > threshold else "2" for row in rows]
    pairs = [{"kickoff": row.match.kickoff.isoformat(), "label": label}
             for row, label in zip(rows, labels)]
    weeks = [row.match.kickoff.isocalendar()[:2] for row in rows]
    predictions = {"constant_50_50": [binary(0.5)] * len(rows)}
    if baseline["p_over"] is not None:
        predictions["empirical_fit_frequency"] = [binary(baseline["p_over"])] * len(rows)
    count_scores, calibration_status = {}, {}
    if base is not None:
        for variant in prior.VARIANTS if adjusted else prior.MODELS:
            p, model_labels, errors = prior.forecast(rows, field, variant, base, adjusted)
            require(model_labels == labels, "R11F_PAIRED_LABEL_MISMATCH")
            predictions[variant + "_raw"] = p
            count_scores[variant] = {key: fmean(error[key] for error in errors)
                                     for key in ("mae", "count_nll")}
            calibration_status[variant] = "INSUFFICIENT_CALIBRATION_SAMPLE"
            if variant in temperatures:
                if len(rows) >= prior.HOLDOUT_MIN:
                    predictions[variant + "_calibrated"] = prior.apply_temperature(p, temperatures[variant])
                    calibration_status[variant] = "SCORED"
                else:
                    calibration_status[variant] = "INSUFFICIENT_EVALUATION_SAMPLE"
    metrics = {name: summarize(p, labels, weeks) for name, p in predictions.items()}
    references = [name for name in ("constant_50_50", "empirical_fit_frequency") if name in predictions]
    comparisons = {
        f"{candidate}_minus_{reference}": paired(pairs, weeks, reference, candidate, metrics, predictions)
        for reference in references for candidate in predictions
        if candidate != reference and candidate != "constant_50_50"
    }
    for variant, status in calibration_status.items():
        if status == "SCORED":
            raw, calibrated = variant + "_raw", variant + "_calibrated"
            comparisons[f"{calibrated}_minus_{raw}"] = paired(
                pairs, weeks, raw, calibrated, metrics, predictions,
            )
    nominated = NOMINATED[field] + "_calibrated"
    primary_key = f"{nominated}_minus_empirical_fit_frequency"
    return {"scored_matches": len(rows), "evaluation_weeks": len(set(weeks)),
            "over_events": labels.count("1"), "under_events": labels.count("2"),
            "probability_metrics": metrics, "count_metrics": count_scores,
            "calibration_status": calibration_status,
            "primary_comparison": primary_key if primary_key in comparisons else None,
            "paired_comparisons": comparisons}


def benchmark(db, catalog, freeze, history, models, now):
    excluded = acquisition.pilot_id(db, catalog)
    plan = acquisition.acquisition_plan(db, catalog, excluded, now)
    require(plan["status"] == "READY_FOR_OFFLINE_BENCHMARK", "R11F_ACQUISITION_INCOMPLETE")
    test = source.load_season(db, catalog, SHARED_SEASON, exclude_stats={excluded})
    check_boundary(history, test, CAL_FENCE)
    evaluation = [row for row in prior.features(history + test)
                  if row.match.season == SHARED_SEASON and row.match.id != excluded]
    counts = prior.coverage(evaluation)
    results = {field: evaluate(prior.usable(evaluation, field), field, models[field])
               for field in prior.LINES}
    require(any(item["scored_matches"] >= prior.HOLDOUT_MIN for item in results.values()),
            "R11F_NO_MARKET_WITH_ENOUGH_EVALUATION_ROWS")
    return {**freeze, "artifact": "SOCCER_DATA_RETROSPECTIVE_BENCHMARK",
            "whole_kb3_independent_holdout": False,
            "inference": "Exploratory, fixed fits, one league, multiple comparisons; no ROI.",
            "eligible_coverage": counts, "acquisition": plan, "evaluation": results}


def write_json(store, path, report):
    with tempfile.NamedTemporaryFile(mode="w", dir=store, encoding="utf-8",
                                     delete=False, prefix=".r11f-") as stream:
        temporary = Path(stream.name)
        try:
            json.dump(report, stream, indent=2, allow_nan=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)


def run(store, command):
    verify_private_dir(store)
    if command == "plan":
        with archive(store) as db:
            require(db is not None, "R11F_ARCHIVE_NOT_FOUND")
            catalog = source.load_catalog(db)
            return acquisition.acquisition_plan(db, catalog, acquisition.pilot_id(db, catalog), time.time())

    target = store / (FREEZE_NAME if command == "freeze" else REPORT_NAME)
    lock = os.open(store / "r11f.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Stop("R11F_ALREADY_RUNNING") from None
        require(not target.exists() and not target.is_symlink(),
                "R11F_FREEZE_ALREADY_EXISTS" if command == "freeze" else "R11F_REPORT_ALREADY_EXISTS")
        saved = None
        if command == "benchmark":
            freeze_path = store / FREEZE_NAME
            require(freeze_path.exists(), "R11F_FREEZE_REQUIRED")
            saved = decode(private_file(freeze_path)[0])
        with archive(store) as db:
            require(db is not None, "R11F_ARCHIVE_NOT_FOUND")
            db.execute("PRAGMA query_only=ON")
            catalog = source.load_catalog(db)
            freeze, history, models = fit_models(db, catalog)
            report = freeze
            if command == "benchmark":
                require(prior.digest(saved) == prior.digest(freeze), "R11F_FREEZE_MISMATCH")
                report = benchmark(db, catalog, freeze, history, models, time.time())
        write_json(store, target, report)
        return target
    finally:
        os.close(lock)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("plan", "freeze", "benchmark"))
    parser.add_argument("--store", type=Path, default=DEFAULT_STORE)
    args = parser.parse_args(argv)
    try:
        result = run(args.store, args.command)
    except Stop as exc:
        print(exc)
        return 2
    except (OSError, sqlite3.Error):
        print("R11F_LOCAL_ARCHIVE_OR_IO_ERROR")
        return 2
    if args.command == "plan":
        print(json.dumps(result, indent=2, allow_nan=False))
    else:
        status = "FROZEN_OFFLINE" if args.command == "freeze" else "COMPLETE_OFFLINE"
        print(f"R11F_{status} {result}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
