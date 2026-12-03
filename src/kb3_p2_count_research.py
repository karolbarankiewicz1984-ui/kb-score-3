"""Offline research for the five non-goal count markets. No default approvals or I/O."""
from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from datetime import timedelta
from decimal import Decimal
import math
import re
from statistics import fmean, variance
from types import MappingProxyType
from typing import Callable

from src.kb3_p2_source_contract import (
    CardRule, Count, Fixture, HostProof, PERIOD, SCOPES, SIDES, Source, StatRule,
    fixture_check, validate,
)
from src.kb3_pit_ledger import as_utc, canonical, hexdigest

TARGETS = ("yellow_cards", "corners_taken", "fouls_called", "total_shots", "shots_on_target")
MODELS = ("poisson", "negative_binomial")
MIN_LEAD = timedelta(minutes=90)
MATURITY = timedelta(hours=3)
MODEL_VERSION = "kb3-p2-count-mom-v1"
ORIGINS = ("SYNTHETIC_TEST", "AUTHORIZED_RESEARCH")
ProofResolver = Callable[[str], HostProof | None]


def digest(value):
    return hexdigest(canonical(value))


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def text_value(value):
    return isinstance(value, str) and bool(value.strip())


@dataclass(frozen=True)
class Definition:
    operator: str
    market_version: str
    target: str
    rule: StatRule | CardRule
    operator_definition_ref: str
    origin: str


@dataclass(frozen=True)
class Market:
    operator: str
    market_version: str
    market_id: str
    target: str
    side: str
    line: str
    selection: str
    period: str = PERIOD


@dataclass(frozen=True)
class Observation:
    fixture: Fixture
    source: Source | None


class Research:
    """Approvals and host proof lookup must come from independently reviewed sources.

    No target is approved by default. Synthetic evidence belongs to its own mode.
    The proof resolver is a trust boundary, e.g. a verified host artifact index.
    """

    def __init__(self, *, origin, definitions=(), resolve_proof: ProofResolver | None = None):
        require(origin in ORIGINS, "INVALID_EVIDENCE_ORIGIN")
        self.origin = origin
        approved = {}
        self.resolve_proof = resolve_proof
        for definition in definitions:
            rule = definition.rule
            target = definition.target
            require(isinstance(rule, (CardRule, StatRule)) and target in TARGETS and
                    definition.origin == origin and all(map(text_value, (
                definition.operator, definition.market_version, definition.operator_definition_ref,
                rule.revision, rule.definition_ref,
            ))), "INCOMPLETE_OPERATOR_PROVIDER_DEFINITION")
            require((target == "yellow_cards" and isinstance(rule, CardRule)) or
                    (target != "yellow_cards" and isinstance(rule, StatRule) and rule.target == target), "TARGET_RULE_MISMATCH")
            key = definition.operator, definition.market_version, target
            require(key not in approved, "DUPLICATE_OPERATOR_TARGET_DEFINITION")
            approved[key] = definition
        self.definitions = MappingProxyType(approved)

    def host(self, reference, payload_hash, *, earliest, latest=None):
        if not text_value(reference) or self.resolve_proof is None:
            return None
        proof = self.resolve_proof(reference)
        if not isinstance(proof, HostProof) or proof.reference != reference or proof.payload_sha256 != payload_hash:
            return None
        try:
            created = as_utc(proof.created_at_utc)
        except (ValueError, OverflowError):
            return None
        if created < earliest or (latest is not None and created >= latest):
            return None
        return proof

    def definition(self, market):
        require(market.target in TARGETS and market.side in (*SIDES, "total"), "INVALID_MARKET_TARGET_OR_SIDE")
        require(market.period == PERIOD and market.selection in ("OVER", "UNDER"), "INVALID_PERIOD_OR_SELECTION")
        require(all(map(text_value, (market.operator, market.market_version, market.market_id))), "MARKET_IDENTITY_MISSING")
        line_number(market.line)
        return self.definitions.get((market.operator, market.market_version, market.target))

    def observed_count(self, definition, market, observation, as_of):
        """Validate the exact count and source receipt using the existing source contract."""
        fixture, source = observation.fixture, observation.source
        if source is None or source.host is None:
            return Count("UNKNOWN", None, "COUNT_SOURCE_OR_HOST_MISSING")
        try:
            observed = as_utc(source.observed_at_utc)
        except (ValueError, OverflowError):
            return Count("QUARANTINE", None, "INVALID_SOURCE_OR_FIXTURE_CLOCK")
        if observed >= as_of:
            return Count("UNKNOWN", None, "COUNT_NOT_AVAILABLE_AS_OF")
        if observed < as_utc(fixture.kickoff_utc) + MATURITY:
            return Count("UNKNOWN", None, "COUNT_RESULT_NOT_MATURE")
        proof = self.host(source.host.reference, source.payload_sha256, earliest=observed, latest=as_of)
        if proof != source.host:
            return Count("UNKNOWN", None, "COUNT_HOST_NOT_VERIFIED_AS_OF")
        rule = definition.rule
        if isinstance(rule, CardRule):
            counts = validate(fixture, cards=source, card_rule=rule)
        else:
            # Validate both shot fields when both targets have a reviewed rule for this source.
            stat_rules = {rule.target: rule}
            for other in ("total_shots", "shots_on_target"):
                companion = self.definitions.get((market.operator, market.market_version, other))
                if market.target in ("total_shots", "shots_on_target") and companion is not None:
                    stat_rules[other] = companion.rule
            counts = validate(fixture, stats=source, stat_rules=stat_rules)
        count = counts[market.target][market.side]
        if count.status == "PASS" and count.value > 999_999_999:
            return Count("QUARANTINE", None, "COUNT_EXCEEDS_SOURCE_CONTRACT_BOUND")
        return count


def line_number(raw):
    require(isinstance(raw, str) and re.fullmatch(r"(?:0|[1-9]\d{0,3})\.(?:0|5)", raw), "LINE_MUST_BE_CANONICAL_INTEGER_OR_HALF")
    return Decimal(raw)


def fixture_identity(fixture):
    result = asdict(fixture)
    del result["status"]
    return result


def checked_fixture(fixture):
    check = fixture_check(replace(fixture, status="finished"))
    require(check is None, check.reason if check else "INVALID_FIXTURE")
    as_utc(fixture.kickoff_utc)


def unique_observations(observations):
    seen = set()
    for row in observations:
        checked_fixture(row.fixture)
        key = row.fixture.match_id
        require(key not in seen, "DUPLICATE_COUNT_FIXTURE")
        seen.add(key)
    return sorted(observations, key=lambda row: (as_utc(row.fixture.kickoff_utc), row.fixture.match_id))


def unavailable(reason, **details):
    return {"value": None, "reason": reason, "research_only": True, **details}


def fitted(research, market, definition, observations, league, as_of):
    rows = []
    for observation in observations:
        fixture = observation.fixture
        if fixture.scope != league or as_utc(fixture.kickoff_utc) + MATURITY >= as_of:
            continue
        count = research.observed_count(definition, market, observation, as_of)
        if count.status == "PASS":
            rows.append({"fixture": fixture_identity(fixture), "count": count.value,
                         "source_sha256": observation.source.payload_sha256,
                         "host": asdict(observation.source.host)})
    if len(rows) < 2:
        return unavailable("INSUFFICIENT_APPROVED_TRAINING_FIXTURES", training_unique_matches=len(rows))
    return {"value": fit_count_values([row["count"] for row in rows]),
            "reason": None, "training_unique_matches": len(rows), "training_input_sha256": digest(rows)}


def fit_count_values(values):
    """Shared moments estimator; callers enforce their own evidence boundary."""
    values = tuple(values)
    require(len(values) >= 2 and all(type(v) is int and 0 <= v <= 999_999_999 for v in values),
            "INVALID_COUNT_TRAINING_VALUES")
    mean, spread = fmean(values), variance(values)
    shape = mean**2 / (spread - mean) if spread > mean and mean > 0 else None
    return {"mean": mean, "negative_binomial_shape": shape,
            "negative_binomial_poisson_limit": shape is None}


def probabilities(market, params, model):
    mean = params["mean"]
    shape = params["negative_binomial_shape"] if model == "negative_binomial" else None
    line = line_number(market.line)
    maximum = int(line)

    def mass(k):
        if mean == 0:
            return float(k == 0)
        if shape is None:
            return math.exp(k * math.log(mean) - mean - math.lgamma(k + 1))
        # Logarithms of both masses stay precise near the boundary.
        return math.exp(log_rising[k] - math.lgamma(k + 1)
                        - shape * math.log1p(mean / shape) - k * math.log1p(shape / mean))

    log_rising = [0.0]
    if shape is not None:
        for k in range(maximum):
            log_rising.append(log_rising[-1] + math.log(shape + k))
    below_or_equal = min(1.0, math.fsum(mass(k) for k in range(maximum + 1)))
    push = min(below_or_equal, mass(maximum)) if line == maximum else 0.0
    under, over = below_or_equal - push, 1.0 - below_or_equal
    return {"p_win": over if market.selection == "OVER" else under, "p_push": push,
            "p_loss": under if market.selection == "OVER" else over}


def outcome(market, count):
    line = line_number(market.line)
    if count == line:
        return "PUSH"
    return "WIN" if (count > line) == (market.selection == "OVER") else "LOSS"


def scores(probability, settled):
    """Proper three-class Brier sum and log loss, with VOID excluded."""
    if settled == "VOID":
        return {"brier": None, "log_loss": None}
    labels = {"WIN": "p_win", "LOSS": "p_loss", "PUSH": "p_push"}
    observed_p = probability[labels[settled]]
    return {"brier": sum((probability[key] - int(label == settled))**2 for label, key in labels.items()),
            "log_loss": -math.log(max(1e-15, observed_p))}


def freeze_candidate(research, market, fixture, observations, *, captured_at_utc, code_sha):
    """Produce candidate bytes. An immutable freeze additionally needs its own host receipt."""
    definition = research.definition(market)
    if definition is None:
        return unavailable("OPERATOR_TARGET_DEFINITION_UNAPPROVED")
    checked_fixture(fixture)
    require(fixture.status == "scheduled", "SCHEDULED_FORECAST_FIXTURE_REQUIRED")
    captured, deadline = as_utc(captured_at_utc), as_utc(fixture.kickoff_utc) - MIN_LEAD
    require(captured < deadline, "COUNT_FREEZE_AT_OR_AFTER_CUTOFF")
    require(isinstance(code_sha, str) and re.fullmatch("[0-9a-f]{40}", code_sha), "PINNED_CODE_SHA_REQUIRED")
    observations = unique_observations(tuple(observations))
    require(all(row.fixture.match_id != fixture.match_id for row in observations), "FORECAST_FIXTURE_IN_TRAINING")
    fit = fitted(research, market, definition, observations, fixture.scope, captured)
    if fit["value"] is None:
        return fit
    candidate = {
        "schema": "kb3-p2-count-freeze-v1", "research_only": True, "origin": research.origin,
        "fixture": fixture_identity(fixture), "market": asdict(market), "model_version": MODEL_VERSION,
        "captured_at_utc": captured_at_utc, "code_sha": code_sha,
        "definition_sha256": digest(asdict(definition)), "training_input_sha256": fit["training_input_sha256"],
        "training_unique_matches": fit["training_unique_matches"], "parameters": fit["value"],
        "probabilities": {model: probabilities(market, fit["value"], model) for model in MODELS},
    }
    return {"value": {**candidate, "freeze_sha256": digest(candidate)}, "reason": None, "research_only": True}


def summarize(rows):
    n = len({row["match_id"] for row in rows})
    result = {"unique_matches": n, "outcomes": {key: sum(row["outcome"] == key for row in rows)
                                                   for key in ("WIN", "LOSS", "PUSH", "VOID")}}
    result["models"] = {}
    for model in MODELS:
        paired = [row["scores"][model] for row in rows if all(
            row["scores"][item]["brier"] is not None for item in MODELS)]
        result["models"][model] = {"scored_rows": len(paired),
            "brier": fmean(x["brier"] for x in paired) if paired else None,
            "log_loss": fmean(x["log_loss"] for x in paired) if paired else None,
            "reason": None if paired else "NO_PAIRED_NONVOID_SCORES"}
    return result


def iso_week(kickoff):
    year, week, _ = as_utc(kickoff).isocalendar()
    return f"{year}-W{week:02d}"


def compare_chronologically(research, market, observations, *, league, holdout_start_utc, evaluated_at_utc):
    """Fixed split. Fit both variants once, before the first eligible holdout cutoff."""
    definition = research.definition(market)
    if definition is None:
        return unavailable("OPERATOR_TARGET_DEFINITION_UNAPPROVED")
    require(league in SCOPES, "FIXTURE_SCOPE_EXCLUDED")
    start, evaluated = as_utc(holdout_start_utc), as_utc(evaluated_at_utc)
    require(start < evaluated, "INVALID_EVALUATION_WINDOW")
    observations = unique_observations(tuple(observations))
    fit = fitted(research, market, definition, observations, league, start - MIN_LEAD)
    if fit["value"] is None:
        return fit
    forecasts = {model: probabilities(market, fit["value"], model) for model in MODELS}
    rows, skipped = [], {}
    for observation in observations:
        fixture = observation.fixture
        kickoff = as_utc(fixture.kickoff_utc)
        if fixture.scope != league or not start <= kickoff < evaluated:
            continue
        count = research.observed_count(definition, market, observation, evaluated)
        if count.status != "PASS":
            skipped[count.reason] = skipped.get(count.reason, 0) + 1
            continue
        settled = outcome(market, count.value)
        rows.append({"match_id": fixture.match_id, "iso_week": iso_week(fixture.kickoff_utc), "outcome": settled,
                     "scores": {model: scores(forecasts[model], settled) for model in MODELS}})
    if not rows:
        return unavailable("NO_APPROVED_MATURE_HOLDOUT_FIXTURES", skipped=skipped,
                           training_unique_matches=fit["training_unique_matches"])
    return {"value": {"market": asdict(market), "league": league, "summary": summarize(rows),
                      "per_iso_week": {week: summarize([row for row in rows if row["iso_week"] == week])
                                       for week in sorted({row["iso_week"] for row in rows})},
                      "skipped": skipped, "training_unique_matches": fit["training_unique_matches"],
                      "training_input_sha256": fit["training_input_sha256"], "parameters": fit["value"],
                      "matched_fixture_ids": [row["match_id"] for row in rows]},
            "reason": None, "research_only": True, "origin": research.origin, "forward_proof": False,
            "roi": None, "roi_reason": "NO_ATTESTED_PRICES"}
