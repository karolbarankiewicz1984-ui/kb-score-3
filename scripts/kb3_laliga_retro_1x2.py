"""Offline, matched 1X2 benchmark on historical PitchAPI La Liga reconstruction."""
from __future__ import annotations

import argparse
from bisect import bisect_right
from collections import defaultdict
from contextlib import closing
from datetime import timedelta
import gzip
from itertools import combinations, groupby
import json
from pathlib import Path
import random
import shutil
import sqlite3
from tempfile import TemporaryDirectory

from scripts.kb3_core5_matched_experiment import PARAMS, sha_file
from scripts.kb3_p1_historical_eligibility_split import (
    CUT_BEFORE_KICKOFF, RECHECK_DB, RESULT_MIN_LAG, ROOT, SOURCE_DB,
    hash_json, stamp, utc,
)
from scripts.kb3_v3r_walkforward import laplace_baseline
from src.kb3_features import EloParameters
from src.kb3_historical_feature_quality import CORE, WINDOWS, raw_stat, rolling_window
from src.kb3_step13_baseline import update_elo
from src.kb3_step14_m1_math_calibration import CLASSES, score_predictions
from src.kb3_step16_m0_720_eight_forward import trained_params
from src.kb3_step17_forward_challengers import (
    ELO, ELO_DRAW_COUNT, ELO_TRAIN_N, elo_only_probabilities,
)

SCHEMA = "kb3-esp-matched-retro-1x2-v1"
AUDIT_REV = "f6322109d2c0433e123509c09bcfbd8b08bb0e2e"
ARCHIVE = SOURCE_DB.with_suffix(".sqlite.gz")
SOURCE_SHA = "57e56e854adc16414ad1e01643619fa9357f11f78ab24b9e37f916b4a2ad5c1d"
RECHECK_SHA = "95e108cabe777aed4d5d4b113b24cf6431685349456317323fa626301651dfe7"
SEASONS = ("2023/2024", "2024/2025", "2025/2026")
PHASES = {
    "WARMUP": (SEASONS[0], "2023-08-01T00:00:00Z", "2024-06-01T00:00:00Z"),
    "TRAIN": (SEASONS[1], "2024-08-01T00:00:00Z", "2025-06-01T00:00:00Z"),
    "VALIDATION": (SEASONS[2], "2025-08-01T00:00:00Z", "2026-01-01T00:00:00Z"),
    "HOLDOUT": (SEASONS[2], "2026-01-01T00:00:00Z", "2026-06-01T00:00:00Z"),
}
VARIANTS = {"last5": (5,), "last5+last10": (5, 10), "last5+last10+last15": WINDOWS}
FIELDS = ("goals_for", "goals_against", "points") + CORE
MIN_ROWS = {"TRAIN": 80, "VALIDATION": 25, "HOLDOUT": 25}
METRICS = ("log_loss", "brier_sum3", "top1_ece_10bins", "top1_accuracy")
REPLICATES = 600
BOOTSTRAP_SEED = 20261218
CATBOOST_VERSION = "1.2.8"
REFERENCES = ("empirical_train", "elo_only")


class BenchmarkError(ValueError):
    pass


def require(condition, reason):
    if not condition:
        raise BenchmarkError(reason)


def open_snapshot(path):
    # Archived SQLite bytes are pinned. Open those bytes without applying any
    # external WAL or creating a journal beside the source.
    return closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True))


def load_source(path, rechecks):
    """Read only the three selected ESP seasons. Target eligibility uses the fixture ledger."""
    with open_snapshot(path) as db:
        require(db.execute("PRAGMA integrity_check").fetchone() == ("ok",),
                "HISTORICAL_DB_INTEGRITY_FAILURE")
        require(not db.execute("PRAGMA foreign_key_check").fetchone(),
                "HISTORICAL_DB_FOREIGN_KEY_FAILURE")
        keys = ("scope", "season", "match_id", "kickoff_utc", "home_team_id",
                "away_team_id", "goals_home_90", "goals_away_90")
        fixtures = []
        by_id = {}
        for record in db.execute("""
            SELECT scope,season,match_id,kickoff_utc,home_team_id,away_team_id,
                   goals_home_90,goals_away_90,original_provider_first_published_utc
            FROM finished_fixture_index WHERE scope='ESP' AND season IN (?,?,?)
        """, SEASONS):
            *values, first_published = record
            f = dict(zip(keys, values, strict=True))
            mid = f["match_id"]
            require(mid and mid not in by_id and first_published is None
                    and f["home_team_id"] and f["away_team_id"]
                    and f["home_team_id"] != f["away_team_id"]
                    and all(type(g) is int and 0 <= g < 50 for g in values[-2:]),
                    "INVALID_FINISHED_FIXTURE")
            by_id[mid] = f
            fixtures.append(f)

        observations = {}
        for season, mid, ko, home, away, items, published, research in db.execute("""
            SELECT season,match_id,kickoff_utc,home_team_id,away_team_id,
                   stat_items_json,provider_first_published_at_utc,research_only
            FROM observations WHERE scope='ESP' AND season IN (?,?,?)
        """, SEASONS):
            f = by_id.get(mid)
            require(f and (season, ko, home, away) == tuple(f[k] for k in
                    ("season", "kickoff_utc", "home_team_id", "away_team_id"))
                    and published is None and research == 1, "INVALID_OBSERVATION_IDENTITY")
            observations[("ESP", mid)] = {
                "items": [item for item in json.loads(items) if item["key"] in CORE],
                "xg_status": "EXCLUDED",
            }

    with open_snapshot(rechecks) as db:
        for mid, home, away, yh, ya in db.execute("""
            SELECT match_id,native_home_team_id,native_away_team_id,
                   yellow_events_home,yellow_events_away
            FROM issue_rechecks WHERE scope='ESP' AND issue_type='YELLOW_CARDS'
              AND status='EVENT_YELLOW_CONFIRMED'
        """):
            if mid not in by_id:
                continue
            f = by_id[mid]
            item = observations.get(("ESP", mid))
            require(item and (home, away) == (f["home_team_id"], f["away_team_id"])
                    and all(type(y) is int and 0 <= y <= 30 for y in (yh, ya)),
                    "INVALID_CARD_RECHECK")
            overrides = {side: float(value) for side, value in (("home", yh), ("away", ya))
                         if raw_stat(item, "yellow_cards", side) is None}
            require(item.get("research_overrides", {"yellow_cards": overrides})
                    == {"yellow_cards": overrides}, "CONFLICTING_CARD_RECHECKS")
            item["research_overrides"] = {"yellow_cards": overrides}

    return sorted(fixtures, key=lambda f: (utc(f["kickoff_utc"]), f["match_id"])), observations


def columns(windows):
    return [f"last{n}_{side}_{field}" for n in windows
            for side in ("home", "away") for field in FIELDS]


def prepare(fixtures, observed):
    """Features use strictly mature real predecessors, even when their stats are missing."""
    rows = {phase: [] for phase in PHASES}
    bounds = [(name, season, utc(start), utc(end))
              for name, (season, start, end) in PHASES.items()]
    times = [utc(f["kickoff_utc"]) for f in fixtures]
    require(times == sorted(times), "NON_CHRONOLOGICAL_FIXTURES")
    require(len({f["match_id"] for f in fixtures}) == len(fixtures), "DUPLICATE_FIXTURE")
    for ko, group in groupby(fixtures, key=lambda f: utc(f["kickoff_utc"])):
        teams = set()
        for f in group:
            participants = {f["home_team_id"], f["away_team_id"]}
            require(f["scope"] == "ESP" and len(participants) == 2
                    and not teams & participants, "INVALID_SCOPE_OR_KICKOFF_COLLISION")
            teams.update(participants)
            phases = [name for name, season, start, end in bounds
                      if season == f["season"] and start <= ko < end]
            require(len(phases) == 1, "MATCH_OUTSIDE_PRESPECIFIED_PARTITION")
            phase = phases[0]
            cutoff = ko - CUT_BEFORE_KICKOFF
            history = fixtures[:bisect_right(times, cutoff - RESULT_MIN_LAG)]
            features, histories = {}, {}
            if phase != "WARMUP":
                for n in WINDOWS:
                    sides = {side: rolling_window(history, observed, f[f"{side}_team_id"], n)
                             for side in ("home", "away")}
                    histories[n] = all(roll["history_complete"] for roll in sides.values())
                    for side, roll in sides.items():
                        for field in FIELDS:
                            metric = roll["metrics"][field]
                            features[f"last{n}_{side}_{field}"] = metric["mean"]
            rows[phase].append({
                "id": f["match_id"], "kickoff": stamp(ko), "cutoff": stamp(cutoff),
                "target_stats_present": ("ESP", f["match_id"]) in observed,
                "features": features, "history_complete": histories,
            })
    return rows


def eligible(row, windows):
    return all(row["features"][key] is not None for key in columns(windows))


def inventory(rows):
    coverage, shared, selection = {}, {}, {}
    for phase, group in rows.items():
        stats = {"indexed_n": len(group),
                 "target_stats_present_n": sum(r["target_stats_present"] for r in group),
                 "dates_utc": list(PHASES[phase][1:]),
                 "first_indexed_kickoff_utc": group[0]["kickoff"] if group else None,
                 "last_indexed_kickoff_utc": group[-1]["kickoff"] if group else None}
        coverage[phase] = stats
        if phase == "WARMUP":
            continue

        def count(n):
            return {"n": n, "coverage": n / len(group) if group else None}

        sets = {variant: {r["id"] for r in group if eligible(r, windows)}
                for variant, windows in VARIANTS.items()}
        common = set.intersection(*sets.values())
        matched = [r for r in group if r["id"] in common]
        shared[phase] = matched
        selection[phase] = [(r["id"], r["kickoff"], r["cutoff"]) for r in matched]
        stats.update({
            "windows": {f"last{n}": {
                "both_histories": count(sum(r["history_complete"][n] for r in group)),
                "both_complete_features": count(sum(eligible(r, (n,)) for r in group)),
                "both_complete_by_field": {
                    field: sum(all(r["features"][f"last{n}_{side}_{field}"] is not None
                                   for side in ("home", "away")) for r in group)
                    for field in FIELDS},
            } for n in WINDOWS},
            "variants": {variant: count(len(ids)) for variant, ids in sets.items()},
            "common": count(len(common)),
            "common_first_kickoff_utc": matched[0]["kickoff"] if matched else None,
            "common_last_kickoff_utc": matched[-1]["kickoff"] if matched else None,
            "common_kickoff_weeks": len({utc(r["kickoff"]).isocalendar()[:2] for r in matched}),
            "common_fixture_sha256": hash_json(selection[phase]),
            "common_features_sha256": hash_json([r["features"] for r in matched]),
        })
    reasons = [f"{phase}_BELOW_{minimum}" for phase, minimum in MIN_ROWS.items()
               if len(shared[phase]) < minimum]
    reasons.extend(f"{phase}_TOO_FEW_WEEKS" for phase in ("VALIDATION", "HOLDOUT")
                   if coverage[phase]["common_kickoff_weeks"] < 2)
    return shared, {
        "coverage": coverage, "common_split_sha256": hash_json(selection),
        "status": "NO_GO" if reasons else "READY_FOR_REVIEW",
        "reasons": reasons,
    }


def label(f):
    home, away = f["goals_home_90"], f["goals_away_90"]
    return "1" if home > away else "2" if home < away else "X"


def replay_elo(fixtures, scored_rows, params):
    """Apply the existing Elo update and Step17 1X2 conversion to mature ESP results."""
    retention = EloParameters().season_retention
    states = {}
    pending = iter(fixtures)
    previous = next(pending, None)
    predictions = {}

    def rating(team, year):
        value, previous_year = states.get(team, (params.initial_elo, year))
        require(previous_year <= year, "NON_MONOTONIC_ELO_SEASON")
        return params.initial_elo + (value - params.initial_elo) * retention ** (year - previous_year)

    for target, row in scored_rows:
        cutoff = utc(row["cutoff"])
        while previous is not None and utc(previous["kickoff_utc"]) + RESULT_MIN_LAG <= cutoff:
            h, a = previous["home_team_id"], previous["away_team_id"]
            year = int(previous["season"][:4])
            result = dict(zip(CLASSES, ("H", "D", "A")))[label(previous)]
            new_h, new_a = update_elo(rating(h, year), rating(a, year), result, params)
            states[h], states[a] = (new_h, year), (new_a, year)
            previous = next(pending, None)
        year = int(target["season"][:4])
        home = round(rating(target["home_team_id"], year), 5)
        away = round(rating(target["away_team_id"], year), 5)
        predictions[row["id"]] = elo_only_probabilities(home, away, params)
    return predictions


def score_partition(rows, predictions, labels):
    ordered_labels = [labels[row["id"]] for row in rows]
    metrics = {name: score_predictions(probs, ordered_labels) for name, probs in predictions.items()}
    blocks = defaultdict(list)
    for i, row in enumerate(rows):
        blocks[utc(row["kickoff"]).isocalendar()[:2]].append(i)
    weeks = list(blocks.values())
    require(len(weeks) >= 2, "BOOTSTRAP_REQUIRES_TWO_WEEKS")
    pairs = list(combinations(VARIANTS, 2))
    pairs.extend((base, candidate) for base in REFERENCES for candidate in VARIANTS)
    samples = {(base, candidate): {metric: [] for metric in METRICS}
               for base, candidate in pairs}
    rng = random.Random(BOOTSTRAP_SEED)
    for _ in range(REPLICATES):
        draw = [i for block in (rng.choice(weeks) for _ in weeks) for i in block]
        outcomes = [ordered_labels[i] for i in draw]
        replicate = {name: score_predictions([probs[i] for i in draw], outcomes)
                     for name, probs in predictions.items()}
        for (base, candidate), vals in samples.items():
            for metric in METRICS:
                vals[metric].append(replicate[candidate][metric] - replicate[base][metric])
    comparisons = {}
    for (base, candidate), vals in samples.items():
        deltas = {}
        for metric, values in vals.items():
            ordered = sorted(values)
            deltas[metric] = {
                "delta_candidate_minus_reference": metrics[candidate][metric] - metrics[base][metric],
                "ci95": [ordered[int(.025 * REPLICATES)], ordered[int(.975 * REPLICATES) - 1]],
            }
        comparisons[f"{candidate}_vs_{base}"] = deltas
    return {"metrics": metrics, "paired_iso_week_blocks": len(weeks),
            "bootstrap_replicates": REPLICATES, "comparisons": comparisons}


def load_classifier():
    try:
        import catboost
    except ImportError as exc:
        raise BenchmarkError(f"CATBOOST_{CATBOOST_VERSION}_REQUIRED") from exc
    require(catboost.__version__ == CATBOOST_VERSION, "PINNED_CATBOOST_REQUIRED")
    return catboost.CatBoostClassifier


def benchmark(shared, fixtures, params, classifier):
    by_id = {f["match_id"]: f for f in fixtures}
    train = shared["TRAIN"]
    train_labels = [label(by_id[r["id"]]) for r in train]
    require(set(train_labels) == set(CLASSES), "MISSING_TRAIN_CLASS")
    models = {}

    def matrix(rows, names):
        return [[r["features"][name] for name in names] for r in rows]

    # Fit all models before opening either evaluation's labels. No eval_set,
    # early stopping, calibration, refit on VALIDATION, or model selection.
    for variant, windows in VARIANTS.items():
        names = columns(windows)
        model = classifier(**PARAMS)
        model.fit(matrix(train, names), train_labels)
        classes = list(model.classes_)
        require(len(classes) == len(CLASSES) and set(classes) == set(CLASSES), "WRONG_MODEL_CLASSES")
        models[variant] = (model, classes, names)

    targets = shared["VALIDATION"] + shared["HOLDOUT"]
    elo = replay_elo(fixtures, [(by_id[r["id"]], r) for r in targets], params)
    reports = {}
    for phase in ("VALIDATION", "HOLDOUT"):
        rows = shared[phase]
        predictions = {
            "empirical_train": laplace_baseline([{"label": y} for y in train_labels], rows),
            "elo_only": [elo[r["id"]] for r in rows],
        }
        for variant, (model, classes, names) in models.items():
            predictions[variant] = [{y: float(raw[classes.index(y)]) for y in CLASSES}
                                    for raw in model.predict_proba(matrix(rows, names))]
        labels = {r["id"]: label(by_id[r["id"]]) for r in rows}
        reports[phase] = score_partition(rows, predictions, labels)
    return reports


def write_json(path, report):
    with path.open("x", encoding="utf-8") as handle:
        json.dump(report, handle, sort_keys=True, indent=2, allow_nan=False)
        handle.write("\n")


def frozen_source(archive, recheck, scratch_dir):
    meta = json.loads(archive.with_name(archive.name + ".manifest.json").read_text())
    require(meta["schema"] == "kb3-history-compressed-sqlite-v1"
            and meta["raw_sha256"] == SOURCE_SHA
            and sha_file(archive) == meta["compressed_sha256"]
            and sha_file(recheck) == RECHECK_SHA, "SOURCE_SNAPSHOT_CHANGED")
    with TemporaryDirectory(prefix="esp-source-", dir=scratch_dir) as tmp:
        path = Path(tmp) / "observations.sqlite"
        with gzip.open(archive, "rb") as source, path.open("xb") as target:
            shutil.copyfileobj(source, target, 1024 * 1024)
        require(path.stat().st_size == meta["raw_bytes"] and sha_file(path) == SOURCE_SHA,
                "RESTORED_SNAPSHOT_CHANGED")
        fixtures, observed = load_source(path, recheck)
    require(sha_file(recheck) == RECHECK_SHA, "CARD_RECHECK_CHANGED_DURING_READ")
    return fixtures, observed, meta["compressed_sha256"]


def run(stage, outdir, archive=ARCHIVE, recheck=RECHECK_DB, *, root=ROOT):
    manifest_path = outdir / "preflight.json"
    started_path = outdir / "benchmark.started"
    report_path = outdir / "benchmark.json"
    if stage == "benchmark":
        require(manifest_path.is_file(), "PREFLIGHT_REQUIRED")
        require(not started_path.exists() and not report_path.exists(), "BENCHMARK_ALREADY_STARTED")
    else:
        require(not outdir.exists(), "OUTPUT_DIRECTORY_MUST_BE_NEW")
    fixtures, observed, archive_sha = frozen_source(archive, recheck, outdir.parent)
    shared, detail = inventory(prepare(fixtures, observed))
    params, elo_params_sha, elo_manifest_sha = trained_params(root)
    manifest = {
        "schema": SCHEMA, "audit_revision": AUDIT_REV,
        "source_sha256": {"archive": archive_sha, "sqlite": SOURCE_SHA, "rechecks": RECHECK_SHA},
        "implementation_sha256": sha_file(Path(__file__)),
        "model": {"version": CATBOOST_VERSION, "params": PARAMS, "calibration": None,
                  "features": {variant: columns(windows) for variant, windows in VARIANTS.items()}},
        "hypothesis": "additional_complete_windows_change_out_of_sample_1x2_scores",
        "scope": "ESP", "market": "1X2_90_MINUTES", "source_class": "HISTORICAL_RECONSTRUCTED",
        "cutoff_seconds_before_kickoff": CUT_BEFORE_KICKOFF.total_seconds(),
        "result_lag_seconds": RESULT_MIN_LAG.total_seconds(), "minimum_common_n": MIN_ROWS,
        "bootstrap": {"seed": BOOTSTRAP_SEED, "replicates": REPLICATES, "block": "UTC_ISO_WEEK"},
        "elo_reference": {"id": ELO, "params_sha256": elo_params_sha,
                          "manifest_sha256": elo_manifest_sha,
                          "season_retention": EloParameters().season_retention,
                          "frozen_draw_count": ELO_DRAW_COUNT, "frozen_train_n": ELO_TRAIN_N},
        "holdout_independent_of_prior_kb3": False, "original_pit_certified": False,
        "production_approved": False, "official_fit_increment": 0,
        **detail,
    }
    manifest["manifest_sha256"] = hash_json(manifest)
    if stage == "preflight":
        outdir.mkdir(mode=0o700)
        write_json(manifest_path, manifest)
        return manifest["status"]

    require(json.loads(manifest_path.read_text()) == manifest, "PREFLIGHT_OR_IMPLEMENTATION_CHANGED")
    require(manifest["status"] == "READY_FOR_REVIEW", "NO_GO_INSUFFICIENT_COMMON_SAMPLE")
    classifier = load_classifier()
    # Claim the reviewed manifest before fitting. A partial failure retains the
    # marker, so a concurrent process or routine retry cannot re-open holdout.
    write_json(started_path, {"manifest_sha256": manifest["manifest_sha256"]})
    results = benchmark(shared, fixtures, params, classifier)
    pending = report_path.with_suffix(".json.pending")
    write_json(pending, {"manifest": manifest, "results": results})
    pending.rename(report_path)
    return "COMPLETE_RESEARCH_ONLY"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("preflight", "benchmark"))
    parser.add_argument("--outdir", type=Path, required=True, help="Local private run directory")
    parser.add_argument("--archive", type=Path, default=ARCHIVE)
    parser.add_argument("--rechecks", type=Path, default=RECHECK_DB)
    args = parser.parse_args()
    try:
        status = run(args.stage, args.outdir, args.archive, args.rechecks)
    except (ValueError, OSError) as exc:
        parser.exit(2, f"{SCHEMA}: {exc}\n")
    print(status, args.outdir)
    return 2 if status == "NO_GO" else 0


if __name__ == "__main__":
    raise SystemExit(main())
