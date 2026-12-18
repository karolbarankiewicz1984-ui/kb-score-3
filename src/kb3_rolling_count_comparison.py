"""Fixed retrospective comparisons on admitted single-league rows (from PRs #233 and #235)."""
from collections import defaultdict
from itertools import product
from random import Random
from statistics import fmean

from src.kb3_historical_feature_quality import WINDOWS
from src.kb3_p2_count_research import Market, fit_count_values, probabilities, scores

FAMILIES = ("poisson", "negative_binomial")
BASELINE = "empirical_train"
VARIANTS = ((BASELINE, None, 0),) + tuple(
    (family if not window else f"{family}_last{window}", family, window)
    for family, window in product(FAMILIES, (0, *WINDOWS))
)
PRIOR_MATCHES = 5
BOOTSTRAP_REPLICATES = 600
CALIBRATION_BINS = 5
MIN_COHORT = {"TRAIN": 100, "VALIDATION": 50, "HOLDOUT": 50}
MIN_EVALUATION_WEEKS = 8


def rolling_mean(features, window, role_means):
    # Four features per window: home for/against, away for/against.
    # A nested variant averages the rates from its included windows.
    overall_side = fmean(role_means)
    if overall_side == 0:
        return 0.0
    rates = []
    for size in WINDOWS:
        h_for, h_against, a_for, a_against = features[size]
        pooled = ((h_for + a_against) / 2, (a_for + h_against) / 2)
        rates.append(sum(
            role_mean / overall_side * (size * rate + PRIOR_MATCHES * overall_side)
            / (size + PRIOR_MATCHES)
            for role_mean, rate in zip(role_means, pooled)
        ))
        if size == window:
            return fmean(rates)
    raise ValueError("INVALID_VARIANT_WINDOW")


def reliability(predictions):
    buckets = [[] for _ in range(CALIBRATION_BINS)]
    for p_over, over in predictions:
        buckets[min(int(p_over * CALIBRATION_BINS), CALIBRATION_BINS - 1)].append((p_over, over))
    table = [
        {"n": len(bucket), "mean_over_probability": fmean(p for p, _ in bucket) if bucket else None,
         "observed_over_frequency": fmean(over for _, over in bucket) if bucket else None}
        for bucket in buckets
    ]
    error = sum(row["n"] * abs(row["mean_over_probability"] - row["observed_over_frequency"])
                for row in table if row["n"])
    return {"ece_over": error / len(predictions), "reliability": table}


def paired_intervals(rows, candidate, reference):
    """Match-weighted paired deltas, resampling whole UTC kickoff weeks."""
    blocks = defaultdict(lambda: [0, 0.0, 0.0])
    for row, left, right in zip(rows, candidate, reference, strict=True):
        block = blocks[row.week]
        block[0] += 1
        block[1] += left["log_loss"] - right["log_loss"]
        block[2] += left["brier"] - right["brier"]
    weeks = [blocks[key] for key in sorted(blocks)]
    rng = Random(20261218)
    losses, briers = [], []
    for _ in range(BOOTSTRAP_REPLICATES):
        sampled = rng.choices(weeks, k=len(weeks))
        count = sum(block[0] for block in sampled)
        losses.append(sum(block[1] for block in sampled) / count)
        briers.append(sum(block[2] for block in sampled) / count)
    low = int(0.025 * BOOTSTRAP_REPLICATES)
    high = int(0.975 * BOOTSTRAP_REPLICATES) - 1
    return {
        label: [ordered[low], ordered[high]]
        for label, ordered in (("log_loss", sorted(losses)), ("brier_sum3", sorted(briers)))
    }


def compare(field, line, cohort):
    """TRAIN alone supplies all fitted parameters, on the same ids per model."""
    # Also called by A7. The import is delayed so count preflight needs only stdlib.
    from scripts.kb3_p2_native_retro_train import count_nll

    train = cohort["TRAIN"]
    threshold = float(line)
    train_values = [sum(row.counts) for row in train]
    params = fit_count_values(train_values)
    role_means = tuple(fmean(row.counts[side] for row in train) for side in range(2))
    empirical = (1 + sum(value > threshold for value in train_values)) / (len(train) + 2)
    market = Market("PitchAPI research", "R05-R11-v1", field, field, "total", line, "OVER")
    phases = {}
    nomination = None
    for phase in ("VALIDATION", "HOLDOUT"):
        rows = cohort[phase]
        result, paired = {}, {}
        for name, family, window in VARIANTS:
            predictions, individual, errors, nll = [], [], [], []
            for row in rows:
                value = sum(row.counts)
                over = value > threshold
                if family is None:
                    p = {"p_win": empirical, "p_loss": 1 - empirical, "p_push": 0.0}
                else:
                    mean = rolling_mean(row.features, window, role_means) if window else params["mean"]
                    local = {**params, "mean": mean}
                    p = probabilities(market, local, family)
                    errors.append(abs(value - mean))
                    nll.append(count_nll(value, local, family))
                predictions.append((p["p_win"], over))
                individual.append(scores(p, "WIN" if over else "LOSS"))
            paired[name] = individual
            result[name] = {
                "log_loss": fmean(item["log_loss"] for item in individual),
                "brier_sum3": fmean(item["brier"] for item in individual),
                "count_mae": fmean(errors) if errors else None,
                "count_nll": fmean(nll) if nll else None,
                **reliability(predictions),
            }
        contrasts = [(name, BASELINE) for name, family, _ in VARIANTS if family]
        for family in FAMILIES:
            contrasts.extend((f"{family}_last{window}", family) for window in WINDOWS)
            contrasts.extend((f"{family}_last{later}", f"{family}_last{earlier}")
                             for earlier, later in zip(WINDOWS, WINDOWS[1:]))
        contrasts.extend(
            (nb, p) for (p, _, _), (nb, _, _) in zip(VARIANTS[1:5], VARIANTS[5:], strict=True)
        )
        phases[phase] = {
            "n": len(rows), "weeks": len({row.week for row in rows}), "variants": result,
            "paired_week_ci95": {
                f"{left} minus {right}": paired_intervals(rows, paired[left], paired[right])
                for left, right in contrasts
            },
        }
        if phase == "VALIDATION":
            # Use named order for exact ties and do not revisit after reading HOLDOUT.
            nomination = min((name for name, _, window in VARIANTS if window),
                             key=lambda name: (result[name]["log_loss"], name))
    return {"line": line, "train_n": len(train), "empirical_over": empirical,
            "train_parameters": {**params, "mean_home": role_means[0], "mean_away": role_means[1]},
            "rolling_nomination_from_validation": nomination, "phases": phases}
