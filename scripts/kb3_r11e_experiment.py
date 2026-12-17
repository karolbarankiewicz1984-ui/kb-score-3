"""Offline R11e experiment on Soccer Data Pro, with an aggregate-only local report."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime
import fcntl
import json
import math
import os
from pathlib import Path
import sqlite3
from statistics import fmean, quantiles
import tempfile

from scripts import kb3_r11e_soccer_data as source
from scripts.kb3_core5_matched_experiment import week_bootstrap
from scripts.kb3_p2_native_retro_train import count_nll
from scripts.kb3_soccer_data_collector import DEFAULT_STORE, archive, verify_private_dir
from scripts.kb3_soccer_data_schema import BASE_SEASONS, FIELDS, SIDES, Stop, require
from src.kb3_features import EloParameters, elo_probability
from src.kb3_historical_feature_quality import WINDOWS, rolling_window
from src.kb3_p2_count_research import (
    MATURITY, MIN_LEAD, MODELS, Market, digest, fit_count_values, outcome, probabilities, scores,
)
from src.kb3_step14_m1_math_calibration import fit_temperature, temperature_probabilities
from src.kb3_step16_calibration_readiness import FIT_MIN, HOLDOUT_MIN, per_class_reliability

VERSION = "kb3-r11e-v1"
REPORT_NAME = "r11e-report-v1.json"
# The four A8/A9 native thresholds, frozen here independently of writer config.
LINES = {"fouls": "24.5", "corner_kicks": "9.5", "yellow_cards": "4.5",
         "total_shots": "24.5", "shots_on_target": "8.5"}
FIT_BOUNDARY_INDEX = 144
CALIBRATION_BOUNDARY_INDEX = 251
HALF_LIFE_DAYS = 120
RIDGE = 12.0
MAX_STANDARDIZED = 5.0
MIN_FIT = 100
MIN_TEAM_GAMES = 5
MIN_CLASS = 10
ELO = EloParameters()
VARIANTS = (*MODELS, *("adjusted_" + model for model in MODELS))
VENUES = ("all", *SIDES)
PROTOCOL = {
    "development": BASE_SEASONS[0], "holdout": BASE_SEASONS[1],
    "development_boundary_indices_zero_based": [FIT_BOUNDARY_INDEX, CALIBRATION_BOUNDARY_INDEX],
    "boundary_rule": "equal kickoff times stay together; labels must mature before next partition cutoff",
    "fit_minimum_matches": MIN_FIT, "min_team_role_matches": MIN_TEAM_GAMES,
    "calibration_minimum_matches": FIT_MIN, "calibration_min_each_outcome": MIN_CLASS,
    "holdout_minimum_matches_for_calibration": HOLDOUT_MIN,
    "cutoff_minutes_before_kickoff": int(MIN_LEAD.total_seconds() / 60),
    "availability_hours_after_prior_kickoff": MATURITY.total_seconds() / 3600,
    "availability_comparison": "strictly_before_cutoff",
    "windows": WINDOWS, "venues": VENUES, "synthetic_total_over_lines": LINES,
    "challenger_half_life_days": HALF_LIFE_DAYS, "challenger_ridge": RIDGE,
    "challenger_max_standardized_covariate": MAX_STANDARDIZED,
    "elo": vars(ELO), "bootstrap_replicates": 600,
    "holdout_previous_results_update_features_only": True,
}


@dataclass(frozen=True)
class FeatureRow:
    match: source.Match
    cutoff: datetime
    elo: tuple[float, float]
    windows: tuple[dict, dict]


def features(matches):
    """Update results only after assumed maturity, then create the target row."""
    matured = 0
    history = defaultdict(list)
    observations = {}
    ratings = {}

    def rating(team, season):
        year = int(season[:4])
        last_rating, last_year = ratings.get(team, (ELO.initial, year))
        require(last_year <= year, "R11E_NONMONOTONIC_TEAM_SEASON")
        return ELO.initial + (last_rating - ELO.initial) * ELO.season_retention ** (year - last_year)

    for index, match in enumerate(matches):
        cutoff = match.kickoff - MIN_LEAD
        while matured < index and matches[matured].kickoff + MATURITY < cutoff:
            prior = matches[matured]
            home, away = prior.teams
            gh, ga = prior.goals
            pre_h, pre_a = (rating(team, prior.season) for team in prior.teams)
            result = 1 if gh > ga else 0 if gh < ga else 0.5
            change = ELO.k * (result - elo_probability(pre_h, pre_a, ELO))
            year = int(prior.season[:4])
            ratings[home], ratings[away] = (pre_h + change, year), (pre_a - change, year)
            fixture = {"scope": source.SOURCE, "match_id": prior.id, "home_team_id": home,
                       "away_team_id": away, "goals_home_90": gh, "goals_away_90": ga}
            history[home].append(fixture)
            history[away].append(fixture)
            if prior.stats is not None:
                items = []
                for field, key in source.ROLLING_KEYS.items():
                    pair = prior.count_pair(field)
                    items.append({"key": key, **dict(zip(SIDES, pair))})
                observations[(source.SOURCE, prior.id)] = {"items": items, "xg_status": "EXCLUDED"}
            matured += 1
        windows = tuple({
            venue: {n: rolling_window(history[team], observations, team, n,
                                      None if venue == "all" else venue) for n in WINDOWS}
            for venue in VENUES
        } for team in match.teams)
        yield FeatureRow(match, cutoff, tuple(rating(t, match.season) for t in match.teams), windows)


def pair_for(row, field):
    return row.match.count_pair(field)


def usable(rows, field):
    return [row for row in rows if None not in pair_for(row, field)]


def covariates(row, field, side):
    other = 1 - side
    key = source.ROLLING_KEYS[field]

    def form(index, venue):
        means = [row.windows[index][venue][n]["metrics"][key]["mean"] for n in WINDOWS]
        complete = [mean for mean in means if mean is not None]
        return fmean(complete) if complete else None

    return (side == 0, row.elo[side], row.elo[other],
            form(side, "all"), form(other, "all"),
            form(side, SIDES[side]), form(other, SIDES[other]))


@dataclass(frozen=True)
class AdjustedFit:
    field: str
    centers: tuple
    scales: tuple
    effects: dict
    coefficients: tuple
    shape: float | None

    def design(self, row, side):
        values = covariates(row, self.field, side)
        design = [(0, 1.0)]
        design.extend((index, max(-MAX_STANDARDIZED, min(MAX_STANDARDIZED, (value - center) / scale)))
                      for index, (value, center, scale)
                      in enumerate(zip(values, self.centers, self.scales), 1) if value is not None)
        for role, team in enumerate((row.match.teams[side], row.match.teams[1 - side])):
            index = self.effects.get((role, team))
            if index is not None:
                design.append((index, 1.0))
        return design

    def mean(self, row):
        return sum(math.exp(math.fsum(self.coefficients[i] * x for i, x in self.design(row, side)))
                   for side in range(2))


def ridge_poisson(design, counts, weights, coefficients):
    """Coordinate Newton updates for penalized Poisson NLL with backtracking."""
    columns = [[] for _ in coefficients]
    for row_index, row in enumerate(design):
        for index, value in row:
            if value:
                columns[index].append((row_index, value))
    rates = [weights[i] * math.exp(math.fsum(coefficients[j] * x for j, x in row))
             for i, row in enumerate(design)]
    for _ in range(400):
        largest = 0.0
        for index, entries in enumerate(columns):
            penalty = RIDGE if index else 0
            beta = coefficients[index]
            gradient = penalty * beta + sum(x * (rates[i] - weights[i] * counts[i])
                                            for i, x in entries)
            curvature = penalty + sum(x * x * rates[i] for i, x in entries)
            step = max(-0.5, min(0.5, -gradient / curvature))
            while abs(step) > 1e-8:
                change = penalty * step * (beta + step / 2) + math.fsum(
                    rates[i] * math.expm1(step * x) - step * x * weights[i] * counts[i]
                    for i, x in entries)
                if change <= 0:
                    coefficients[index] += step
                    for i, x in entries:
                        rates[i] *= math.exp(step * x)
                    largest = max(largest, abs(step))
                    break
                step /= 2
        if largest < 1e-6:
            return tuple(coefficients)
    return None


def fit_adjusted(rows, field, fit_as_of):
    if len(rows) < MIN_FIT or not any(sum(pair_for(row, field)) for row in rows):
        return None
    all_values = [covariates(row, field, side) for row in rows for side in range(2)]
    centers, scales = [], []
    for column in zip(*all_values):
        available = [value for value in column if value is not None]
        center = fmean(available) if available else 0.0
        # A scale floor bounds the effect of small developmental samples.
        scale = max(0.5, math.sqrt(fmean((v - center)**2 for v in available))) if available else 1.0
        centers.append(center)
        scales.append(scale)
    appearances = Counter(team for row in rows for team in row.match.teams)
    roles = [(role, team) for role in range(2) for team, count in sorted(appearances.items())
             if count >= MIN_TEAM_GAMES]
    effects = {key: i for i, key in enumerate(roles, 1 + len(centers))}
    blank = AdjustedFit(field, tuple(centers), tuple(scales), effects, (), None)
    vectors = [blank.design(row, side) for row in rows for side in range(2)]
    counts = [count for row in rows for count in pair_for(row, field)]
    weights = [0.5 ** ((fit_as_of - row.match.kickoff).total_seconds() / (86400 * HALF_LIFE_DAYS))
               for row in rows for _ in SIDES]
    intercept = math.log(fmean(counts))
    fitted = ridge_poisson(vectors, counts, weights, [intercept] + [0.0] * (len(centers) + len(effects)))
    if fitted is None:
        return None
    model = AdjustedFit(field, blank.centers, blank.scales, effects, fitted, None)
    means = [model.mean(row) for row in rows]
    # NB2 extra-Poisson variance on match totals, estimated from FIT residuals.
    excess = math.fsum((sum(pair_for(row, field)) - mean)**2 - mean
                       for row, mean in zip(rows, means))
    shape = math.fsum(mean**2 for mean in means) / excess if excess > 0 else None
    return AdjustedFit(field, blank.centers, blank.scales, effects, fitted, shape)


def summary_distribution(values):
    if not values:
        return None
    q1, median, q3 = quantiles(values, n=4, method="inclusive") if len(values) > 1 else values * 3
    fence = 3 * (q3 - q1)
    return {"min": min(values), "q1": q1, "median": median, "q3": q3, "max": max(values),
            "mean": fmean(values),
            "outside_3iqr_count": sum(v < q1 - fence or v > q3 + fence for v in values)}


def coverage(rows):
    matches = [row.match for row in rows]
    fields = {}
    for field in FIELDS:
        pairs = [tuple(match.stats[side][field] for side in SIDES)
                 for match in matches if match.stats is not None]
        home, away = ([pair[i] for pair in pairs if pair[i] is not None] for i in range(2))
        totals = [h + a for h, a in pairs if h is not None and a is not None]
        fields[field] = {"home_non_null": len(home), "away_non_null": len(away),
                         "both_non_null": len(totals), "total_distribution": summary_distribution(totals)}
        if field in LINES:
            key = source.ROLLING_KEYS[field]
            fields[field]["eligible_target_matches"] = len(usable(rows, field))
            fields[field]["full_window_both_teams"] = {
                venue: {str(n): sum(all(team[venue][n]["metrics"][key]["complete"]
                                       for team in row.windows) for row in rows) for n in WINDOWS}
                for venue in VENUES
            }
            fields[field]["full_window_both_teams"]["same_as_target"] = {
                str(n): sum(all(team[side][n]["metrics"][key]["complete"]
                                for side, team in zip(SIDES, row.windows)) for row in rows)
                for n in WINDOWS
            }
    n_stats = sum(match.stats is not None for match in matches)
    return {"finished_fixtures": len(rows), "stats_checkpoints": n_stats,
            "missing_stats": len(rows) - n_stats, "fields": fields,
            "shots_on_target_above_total_shots": sum(match.shots_conflict for match in matches)}


def development_split(rows):
    require(len(rows) > CALIBRATION_BOUNDARY_INDEX, "R11E_DEVELOPMENT_CALENDAR_INCOMPLETE")
    fit_close = rows[FIT_BOUNDARY_INDEX].match.kickoff
    calibration_close = rows[CALIBRATION_BOUNDARY_INDEX].match.kickoff
    fit_as_of = fit_close - MIN_LEAD
    calibration_as_of = calibration_close - MIN_LEAD
    require(fit_close < calibration_close, "R11E_DEVELOPMENT_BOUNDARIES_COLLIDE")
    fit = [row for row in rows if row.match.kickoff + MATURITY < fit_as_of]
    calibration = [row for row in rows if fit_close <= row.match.kickoff and
                   row.match.kickoff + MATURITY < calibration_as_of]
    validation = [row for row in rows if row.match.kickoff >= calibration_close]
    return fit, calibration, validation, fit_as_of, calibration_as_of


def market_for(field):
    return Market(source.SOURCE, VERSION, field, field, "total", LINES[field], "OVER")


def forecast(rows, field, model, base, adjusted):
    family = model.removeprefix("adjusted_")
    market = market_for(field)
    predictions, labels, errors = [], [], []
    for row in rows:
        count = sum(pair_for(row, field))
        params = base if not model.startswith("adjusted_") else {
            "mean": adjusted.mean(row), "negative_binomial_shape": adjusted.shape,
        }
        p = probabilities(market, params, family)
        settled = outcome(market, count)
        require(settled in ("WIN", "LOSS"), "R11E_RESEARCH_LINE_NOT_HALF_INTEGER")
        predictions.append({"1": p["p_win"], "X": 0.0, "2": p["p_loss"]})
        labels.append("1" if settled == "WIN" else "2")
        errors.append({**scores(p, settled),
                       "mae": abs(count - params["mean"]),
                       "count_nll": count_nll(count, params, family)})
    return predictions, labels, errors


def apply_temperature(predictions, value):
    # The existing temperature helper floors zero for log safety. Keep a
    # structural zero for push on half lines, then renormalize OVER/UNDER.
    scaled = [temperature_probabilities(p, value) for p in predictions]
    return [{"1": p["1"] / (p["1"] + p["2"]), "X": 0.0,
             "2": p["2"] / (p["1"] + p["2"])} for p in scaled]


def evaluate(rows, field, base, adjusted, temperatures):
    if not rows:
        return {"scored_matches": 0, "status": "NO_PAIRED_MATCHES"}
    variants = VARIANTS if adjusted is not None else MODELS
    reports, forecasts = {}, {}
    for model in variants:
        p, labels, errors = forecast(rows, field, model, base, adjusted)
        forecasts[model] = p
        reports[model] = {key: fmean(item[key] for item in errors) for key in errors[0]}
        reports[model]["reliability_over"] = per_class_reliability(p, labels)["classes"]["1"]
        if model in temperatures and len(rows) >= HOLDOUT_MIN:
            scaled = apply_temperature(p, temperatures[model]["temperature"])
            calibration = per_class_reliability(scaled, labels)
            reports[model]["temperature_candidate"] = {
                "brier": calibration["multiclass_brier_sum3"],
                "log_loss": calibration["multiclass_log_loss"],
                "reliability_over": calibration["classes"]["1"],
            }
    paired = [{"kickoff": row.match.kickoff.isoformat(), "label": label}
              for row, label in zip(rows, labels)]
    comparisons = [("poisson", "negative_binomial")]
    if adjusted is not None:
        comparisons += [(model, "adjusted_" + model) for model in MODELS]
        comparisons.append(("adjusted_poisson", "adjusted_negative_binomial"))
    return {"scored_matches": len(rows),
            "over_events": labels.count("1"), "under_events": labels.count("2"),
            "models": reports,
            "paired_week_bootstrap": {
                f"{candidate}_minus_{reference}": week_bootstrap(
                    paired, forecasts[reference], forecasts[candidate],
                    replicates=PROTOCOL["bootstrap_replicates"])
                for reference, candidate in comparisons
            }}


def develop(development):
    fit, calibration, validation, fit_as_of, calibration_as_of = development_split(development)
    models, results = {}, {}
    for field in LINES:
        fitting = usable(fit, field)
        calibrating = usable(calibration, field)
        validating = usable(validation, field)
        out = {"fit_matches": len(fitting), "calibration_matches": len(calibrating),
               "validation_matches": len(validating)}
        results[field] = out
        if len(fitting) < MIN_FIT:
            out["status"] = "INSUFFICIENT_FIT_MATCHES"
            continue
        base = fit_count_values(sum(pair_for(row, field)) for row in fitting)
        adjusted = fit_adjusted(fitting, field, fit_as_of)
        temperatures = {}
        for variant in VARIANTS if adjusted is not None else MODELS:
            p, labels, _ = forecast(calibrating, field, variant, base, adjusted)
            if len(labels) >= FIT_MIN and min(labels.count("1"), labels.count("2")) >= MIN_CLASS:
                temperatures[variant] = fit_temperature(p, labels, min_rows=FIT_MIN)
        out.update({"base_parameters": base,
                    "adjusted_status": "FITTED" if adjusted else "UNAVAILABLE",
                    "adjusted_nb_shape": adjusted.shape if adjusted else None,
                    "calibration_status": "FITTED" if temperatures else "INSUFFICIENT_PAST_SAMPLE",
                    "temperature_candidates": temperatures,
                    "validation": evaluate(validating, field, base, adjusted, temperatures)})
        models[field] = base, adjusted, temperatures
    split = {"fit_fixtures": len(fit), "calibration_fixtures": len(calibration),
             "validation_fixtures": len(validation), "fit_as_of_utc": fit_as_of.isoformat(),
             "calibration_as_of_utc": calibration_as_of.isoformat(),
             "embargoed_fixtures": len(development) - len(fit) - len(calibration) - len(validation)}
    return models, results, split


def run(db):
    catalog = source.load_catalog(db)
    train = source.load_season(db, catalog, BASE_SEASONS[0])
    require(sum(match.stats is not None for match in train) == 305,
            "R11E_DEVELOPMENT_STATS_COUNT_DIFFERS_FROM_REGISTER")
    development = list(features(train))
    models, development_results, split = develop(development)
    require(bool(models), "R11E_NO_FITTABLE_MARKETS")
    # Freeze all fitted components before reading the holdout fixture/stats payloads.
    fit_pin = digest({field: {"baseline": base, "adjusted": None if adjusted is None else {
        "centers": adjusted.centers, "scales": adjusted.scales,
        "effects": sorted((role, team, index) for (role, team), index in adjusted.effects.items()),
        "coefficients": adjusted.coefficients, "shape": adjusted.shape},
        "temperature": temperatures} for field, (base, adjusted, temperatures) in models.items()})
    test = source.load_season(db, catalog, BASE_SEASONS[1])
    require(sum(match.stats is not None for match in test) == 306,
            "R11E_HOLDOUT_STATS_COUNT_DIFFERS_FROM_REGISTER")
    require(train[-1].kickoff + MATURITY < test[0].kickoff - MIN_LEAD,
            "R11E_SEASONS_NOT_CHRONOLOGICALLY_SEPARATE")
    # Compute only chronological prefixes. Older holdout results can update
    # rolling/Elo state after maturity; fitted parameters stay fixed.
    holdout = [row for row in features(train + test) if row.match.season == BASE_SEASONS[1]]
    return {"schema": VERSION, "source": source.SOURCE, "competition": "POL",
            "mode": "RETROSPECTIVE_RESEARCH", "formal_pit": False, "research_only": True,
            "provider_api_calls": 0, "protocol": PROTOCOL, "protocol_sha256": digest(PROTOCOL),
            "fit_sha256": fit_pin, "development_split": split,
            "coverage": {BASE_SEASONS[0]: coverage(development), BASE_SEASONS[1]: coverage(holdout)},
            "development": development_results,
            "holdout": {field: evaluate(usable(holdout, field), field, *models[field])
                        if field in models else {"status": "INSUFFICIENT_FIT_MATCHES"} for field in LINES}}


def write_report(store):
    verify_private_dir(store)
    destination = store / REPORT_NAME
    lock = os.open(store / "r11e.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Stop("R11E_REPORT_RUNNING") from None
        require(not destination.exists() and not destination.is_symlink(),
                "R11E_REPORT_ALREADY_EXISTS")
        with archive(store) as db:
            require(db is not None, "R11E_ARCHIVE_NOT_FOUND")
            db.execute("PRAGMA query_only=ON")
            report = run(db)
        with tempfile.NamedTemporaryFile(mode="w", dir=store, encoding="utf-8",
                                         delete=False, prefix=".r11e-") as stream:
            temporary = Path(stream.name)
            try:
                json.dump(report, stream, indent=2, allow_nan=False)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
                os.replace(temporary, destination)
            finally:
                temporary.unlink(missing_ok=True)
        return destination
    finally:
        os.close(lock)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store", type=Path, default=DEFAULT_STORE)
    args = parser.parse_args(argv)
    try:
        destination = write_report(args.store)
    except Stop as exc:
        print(exc)
        return 2
    except (OSError, sqlite3.Error):
        print("R11E_LOCAL_ARCHIVE_OR_IO_ERROR")
        return 2
    print(f"R11E_COMPLETE_OFFLINE {destination}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
