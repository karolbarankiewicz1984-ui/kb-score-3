"""Owner-local, host-attested La Liga SHADOW. No collector, fitting or workflow."""
from collections import defaultdict
from contextlib import closing
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
import json
from random import Random
import re
from statistics import fmean

from src.kb3_p2_count_ledger import CountLedger
from src.kb3_p2_count_research import (
    MATURITY, MODEL_VERSION, Market, Observation, checked_fixture, digest,
    fixture_identity, iso_week, outcome, probabilities, require, scores, unavailable,
)
from src.kb3_p2_native_forward import NativeDefinition, NativeResearch, PERIOD
from src.kb3_p2_source_contract import Count, Fixture
from src.kb3_pit_ledger import as_utc

ORIGIN = "PITCHAPI_ESP_R13_SHADOW"
LINES = {"fouls": "24.5", "total_shots": "24.5", "ShotsOnTarget": "8.5"}
WINDOWS = (5, 10, 15)
VARIANTS = ("poisson_last15", "poisson_last10", "poisson_static", "empirical_train")
LEAD = timedelta(hours=2)
MIN_SETTLED = 50
MIN_WEEKS = 8
EVALUATION_DURATION = timedelta(weeks=16)
SETTLEMENT_GRACE = timedelta(days=7)
DECISION = as_utc("2026-12-18T09:43:15Z")


def poisson_parameters(mean):
    return {"mean": mean, "negative_binomial_shape": None,
            "negative_binomial_poisson_limit": True}


def rolling_rates(history, role_means):
    """Match #233's nested 5+10 and 5+10+15 with five prior matches."""
    prior = fmean(role_means)
    rates = []
    for size in WINDOWS:
        h_for, h_against, a_for, a_against = (
            fmean(pair[side] for pair in team[-size:])
            for team in history for side in range(2)
        )
        pooled = ((h_for + a_against) / 2, (a_for + h_against) / 2)
        rates.append(sum(role_mean / prior * (size * rate + 5 * prior) / (size + 5)
                         for role_mean, rate in zip(role_means, pooled)) if prior else 0.0)
    return fmean(rates), fmean(rates[:2])


def chronological_index(fixtures):
    rows = sorted(fixtures, key=lambda row: (as_utc(row.kickoff_utc), row.match_id))
    for row in rows:
        checked_fixture(row)
    require(all(row.scope == "ESP" for row in rows) and
            len({row.match_id for row in rows}) == len(rows), "R13_INDEX_IDENTITY")
    return rows


def history(research, fixture, market, rows, results, captured):
    """One latest unambiguous observation for each exact predecessor."""
    by_identity = defaultdict(list)
    for observation in results:
        source = observation.source
        if (source is not None and source.host is not None and
                as_utc(source.observed_at_utc) < captured and
                research.host(source.host.reference, source.payload_sha256,
                          earliest=as_utc(source.observed_at_utc), latest=captured) == source.host):
            by_identity[digest(fixture_identity(observation.fixture))].append(observation)

    histories = []
    for team in (fixture.home_id, fixture.away_id):
        previous = [row for row in rows if row.match_id != fixture.match_id
                    and team in (row.home_id, row.away_id)
                    and as_utc(row.kickoff_utc) + MATURITY < captured]
        previous = previous[-15:]
        if len(previous) != 15:
            return None, "R13_INCOMPLETE_FIXTURE_WINDOW"
        if len({as_utc(row.kickoff_utc) for row in previous}) != len(previous):
            return None, "R13_AMBIGUOUS_FIXTURE_WINDOW"
        history = []
        for row in previous:
            if row.status != "finished":
                return None, "R13_PREDECESSOR_NOT_FINISHED"
            observations = by_identity[digest(fixture_identity(row))]
            if not observations:
                return None, "R13_PREDECESSOR_STATS_MISSING"
            latest = max(as_utc(item.source.observed_at_utc) for item in observations)
            # Rechecks with disagreeing admitted values make the field ambiguous.
            checked = [(item, research.observed_pair(market, item, captured)) for item in observations]
            if any(count.status == "QUARANTINE" for _, count in checked):
                return None, "R13_PREDECESSOR_STATS_QUARANTINED"
            values = {count.value for _, count in checked if count.status == "PASS"}
            if len(values) != 1:
                return None, "R13_PREDECESSOR_STATS_UNAVAILABLE_OR_CONFLICTING"
            eligible = [item for item, count in checked if count.status == "PASS"
                        and as_utc(item.source.observed_at_utc) == latest]
            if not eligible:
                return None, "R13_LATEST_STATS_UNAVAILABLE"
            item = min(eligible, key=lambda item: (item.source.host.created_at_utc,
                                                   item.source.host.reference))
            home_away = next(iter(values))
            history.append({"fixture": fixture_identity(row), "source": asdict(item.source.host),
                            "observed_at_utc": item.source.observed_at_utc,
                            "for_against": list(home_away if team == row.home_id else home_away[::-1])})
        histories.append(history)
    return histories, None

class R13Research(NativeResearch):
    def __init__(self, protocol, *, protocol_reference, resolve_proof):
        self.origin = ORIGIN
        self.resolve_proof = resolve_proof
        self.protocol = json.loads(json.dumps(protocol, allow_nan=False))
        self.model_pin = digest(self.protocol)
        self.protocol_reference = protocol_reference
        self.start = as_utc(protocol["start_utc"])
        require(protocol.get("schema") == "kb3-esp-r13-v1" and self.start > DECISION
                and re.fullmatch(r"[a-f0-9]{40}", protocol["code_sha"])
                and set(protocol["train"]) == set(LINES), "R13_PROTOCOL_INVALID")
        self.end = self.start + EVALUATION_DURATION
        self.review_at = self.end + SETTLEMENT_GRACE
        for fit in protocol["train"].values():
            require(re.fullmatch(r"[a-f0-9]{64}", fit["sha256"])
                    and type(fit["n"]) is int and fit["n"] >= 100
                    and type(fit["over"]) is int and 0 <= fit["over"] <= fit["n"]
                    and len(fit["role_means"]) == 2
                    and all(type(v) in (float, int) and 0 <= v <= 999_999_999 / 2
                            for v in fit["role_means"]), "R13_TRAIN_INVALID")

    def market(self, field):
        return Market(ORIGIN, self.model_pin, field, field, "total", LINES[field], "OVER", PERIOD)

    def definition(self, market):
        require(market.target in LINES and market == self.market(market.target), "R13_MARKET_INVALID")
        return NativeDefinition(self.model_pin, market.target)

    def model_at(self, at):
        require(digest(self.protocol) == self.model_pin, "R13_PROTOCOL_DRIFT")
        proof = self.host(self.protocol_reference, self.model_pin, earliest=DECISION,
                          latest=min(at, self.start))
        require(proof is not None, "R13_PROTOCOL_HOST_PROOF_REQUIRED")
        return proof

    def observed_count(self, definition, market, observation, as_of):
        if observation.source is None:
            return Count("UNKNOWN", None, "COUNT_SOURCE_OR_HOST_MISSING")
        return super().observed_count(definition, market, observation, as_of)

    def freeze(self, fixture, field, *, fixtures, index_reference, results, captured_at_utc,
               schedule_reference):
        captured = as_utc(captured_at_utc)
        kickoff = as_utc(fixture.kickoff_utc)
        require(fixture.scope == "ESP" and self.start <= captured < kickoff - LEAD
                and kickoff < self.end, "R13_FREEZE_OUTSIDE_WINDOW")
        model = self.model_at(captured)
        schedule = self.verify_schedule(fixture, schedule_reference, captured)
        rows = chronological_index(fixtures)
        require(fixture in rows, "R13_TARGET_MISSING_FROM_INDEX")
        index = self.host(index_reference, digest([asdict(row) for row in rows]),
                          earliest=captured - timedelta(days=2), latest=captured)
        require(index is not None, "R13_FIXTURE_INDEX_HOST_PROOF_REQUIRED")
        market = self.market(field)
        windows, reason = history(self, fixture, market, rows, results, captured)
        if windows is None:
            return unavailable(reason)

        fit = self.protocol["train"][field]
        definition = self.definition(market)
        body = {"schema": "kb3-p2-count-freeze-v1", "model_version": MODEL_VERSION,
                "mode": "SHADOW", "origin": ORIGIN, "research_only": True, "fixture": fixture_identity(fixture),
                "market": asdict(market), "code_sha": self.protocol["code_sha"],
                "captured_at_utc": captured_at_utc, "definition_sha256": digest(asdict(definition)),
                "training_input_sha256": fit["sha256"], "training_unique_matches": fit["n"],
                "parameters": poisson_parameters(sum(fit["role_means"])),
                "protocol_host": asdict(model), "schedule_host": asdict(schedule),
                "index_host": asdict(index), "history": windows,
                "bookmaker_compatibility_proven": False, "odds": None}
        body["probabilities"] = self.forecasts(market, body)
        return {"value": {**body, "freeze_sha256": digest(body)}, "reason": None, "research_only": True}

    def forecasts(self, market, snapshot):
        fit = self.protocol["train"][market.target]
        p15, p10 = rolling_rates([[row["for_against"] for row in team]
                                  for team in snapshot["history"]], fit["role_means"])
        result = {variant: probabilities(market, poisson_parameters(mean), "poisson")
                  for variant, mean in zip(VARIANTS[:3], (p15, p10, sum(fit["role_means"])))}
        p = (fit["over"] + 1) / (fit["n"] + 2)
        return {**result, "empirical_train": {"p_win": p, "p_loss": 1 - p, "p_push": 0.0}}


class R13Ledger(CountLedger):
    """Dedicated SQLite origin, using the existing immutable freeze/settlement path."""
    def __init__(self, path, research, *, clock=lambda: datetime.now(timezone.utc)):
        require(isinstance(research, R13Research), "R13_RESEARCH_REQUIRED")
        self.clock = clock
        super().__init__(path, research)

    def expected_probabilities(self, market, snapshot):
        return self.research.forecasts(market, snapshot)

    def verify_freeze(self, snapshot, reference):
        fixture, market, definition, proof = super().verify_freeze(snapshot, reference)
        research = self.research
        captured = as_utc(snapshot["captured_at_utc"])
        kickoff = as_utc(fixture.kickoff_utc)
        require(fixture.scope == "ESP" and research.start <= captured < kickoff - LEAD
                and kickoff < research.end and as_utc(proof.created_at_utc) < kickoff - LEAD,
                "R13_FREEZE_OUTSIDE_WINDOW")
        fit = research.protocol["train"][market.target]
        require(snapshot["mode"] == "SHADOW" and snapshot["code_sha"] == research.protocol["code_sha"]
                and snapshot["training_input_sha256"] == fit["sha256"]
                and snapshot["training_unique_matches"] == fit["n"]
                and snapshot["parameters"] == poisson_parameters(sum(fit["role_means"]))
                and snapshot["odds"] is None and snapshot["bookmaker_compatibility_proven"] is False
                and snapshot["protocol_host"] == asdict(research.model_at(captured))
                and snapshot["schedule_host"] == asdict(research.verify_schedule(
                    fixture, snapshot["schedule_host"]["reference"], captured)), "R13_FREEZE_INPUT_DRIFT")
        index = snapshot["index_host"]
        receipt = research.host(index["reference"], index["payload_sha256"],
                                earliest=captured - timedelta(days=2), latest=captured)
        require(receipt is not None and asdict(receipt) == index, "R13_INDEX_PROOF_DRIFT")
        require(len(snapshot["history"]) == 2, "R13_HISTORY_INVALID")
        for team, history in zip((fixture.home_id, fixture.away_id), snapshot["history"]):
            require(len(history) == 15 and len({row["fixture"]["match_id"] for row in history}) == 15,
                    "R13_HISTORY_INVALID")
            times = []
            for item in history:
                row = Fixture(**item["fixture"], status="finished")
                checked_fixture(row)
                observed = as_utc(item["observed_at_utc"])
                past = as_utc(row.kickoff_utc)
                counts = item["for_against"]
                source = item["source"]
                receipt = research.host(source["reference"], source["payload_sha256"],
                                        earliest=observed, latest=captured)
                require(row.scope == "ESP" and row.match_id != fixture.match_id
                        and team in (row.home_id, row.away_id) and past + MATURITY <= observed < captured
                        and receipt is not None and asdict(receipt) == source
                        and len(counts) == 2 and all(type(v) is int and v >= 0 for v in counts),
                        "R13_HISTORY_INVALID")
                times.append(past)
            require(all(left < right for left, right in zip(times, times[1:])), "R13_HISTORY_ORDER")
        return fixture, market, definition, proof

    def append_settlement(self, freeze_sha256, *, result, evaluated_at_utc):
        require(result is None or isinstance(result, Observation), "NATIVE_ONLY_NO_OPERATOR_VOID")
        return super().append_settlement(freeze_sha256, result=result, evaluated_at_utc=evaluated_at_utc)

    def report(self, *, as_of_utc, fixtures, index_reference):
        research = self.research
        at = as_utc(as_of_utc)
        require(at <= self.clock(), "R13_REPORT_IN_FUTURE")
        rows = chronological_index(fixtures)
        index = research.host(index_reference, digest([asdict(row) for row in rows]),
                              earliest=research.start, latest=at)
        require(index is not None, "R13_REPORT_INDEX_HOST_PROOF_REQUIRED")
        require(at < research.review_at or research.end <= as_utc(index.created_at_utc) < research.review_at,
                "R13_FINAL_INDEX_OUTSIDE_REVIEW_WINDOW")
        eligible = {row.match_id for row in rows if research.start <= as_utc(row.kickoff_utc) < research.end
                    and row.status != "cancelled"}
        indexed = {row.match_id: row for row in rows}
        fields = {field: {"frozen": 0, "rows": []} for field in LINES}
        with closing(self.connect()) as db:
            records = db.execute("""SELECT f.body, f.host, s.body FROM freezes f
                LEFT JOIN settlements s ON f.sha256=s.freeze_sha256 ORDER BY f.sha256""")
            for raw, host_raw, settled_raw in records:
                f, host = json.loads(raw), json.loads(host_raw)
                if f["market"]["market_version"] != research.model_pin or as_utc(host["created_at_utc"]) >= at:
                    continue
                fixture, market, _, proof = self.verify_freeze(f, host["reference"])
                require(fixture.match_id in indexed and asdict(proof) == host, "R13_REPORT_INDEX_OR_HOST_DRIFT")
                eligible.add(fixture.match_id)
                group = fields[market.target]
                group["frozen"] += 1
                if settled_raw is None:
                    continue
                s = json.loads(settled_raw)
                if as_utc(s["settled_at_utc"]) >= min(at, research.review_at):
                    continue
                require(s["settlement_sha256"] == digest({k: v for k, v in s.items() if k != "settlement_sha256"})
                        and s["fixture"] == f["fixture"] and s["market"] == f["market"]
                        and s["freeze_sha256"] == f["freeze_sha256"]
                        and s["origin"] == ORIGIN and s["outcome"] == outcome(market, s["count"]),
                        "R13_SETTLEMENT_DRIFT")
                result_host = s["result_host"]
                observed = as_utc(s["result_observed_at_utc"])
                result_proof = research.host(result_host["reference"], s["source_sha256"], earliest=observed,
                                             latest=as_utc(s["settled_at_utc"]))
                require(result_proof is not None and asdict(result_proof) == result_host
                        and observed >= as_utc(fixture.kickoff_utc) + MATURITY, "R13_RESULT_PROOF_DRIFT")
                group["rows"].append((iso_week(fixture.kickoff_utc), f["probabilities"], s["outcome"]))
        result = {}
        for field, group in fields.items():
            n = len(group["rows"])
            weeks = len({row[0] for row in group["rows"]})
            status = ("COLLECTING_SHADOW" if at < research.review_at else
                      "READY_FOR_REVIEW" if n >= MIN_SETTLED and weeks >= MIN_WEEKS else "INSUFFICIENT_COVERAGE")
            result[field] = {"eligible": len(eligible), "frozen": group["frozen"],
                             "missed": len(eligible) - group["frozen"], "settled": n,
                             "pending": group["frozen"] - n, "weeks": weeks, "status": status,
                             "metrics": metrics(group["rows"]) if status == "READY_FOR_REVIEW" else None}
        return {"mode": "SHADOW", "research_only": True, "auto_activation": False,
                "model_pin": research.model_pin, "roi": None, "markets": result}


def metrics(rows):
    by_variant = {}
    deltas = {}
    for variant in VARIANTS:
        predictions = [(p[variant]["p_win"], label == "WIN") for _, p, label in rows]
        buckets = [[] for _ in range(5)]
        for p, actual in predictions:
            buckets[min(int(p * 5), 4)].append((p, actual))
        reliability = [{"n": len(bucket), "mean_over": fmean(p for p, _ in bucket),
                        "actual_over": fmean(actual for _, actual in bucket)} if bucket
                       else {"n": 0, "mean_over": None, "actual_over": None} for bucket in buckets]
        loss = [scores(p[variant], label) for _, p, label in rows]
        by_variant[variant] = {
            "log_loss": fmean(s["log_loss"] for s in loss), "brier_sum3": fmean(s["brier"] for s in loss),
            "accuracy": fmean((p >= .5) == actual for p, actual in predictions),
            "reliability": reliability,
            "ece_over": sum(b["n"] * abs(b["mean_over"] - b["actual_over"])
                            for b in reliability if b["n"]) / len(rows),
        }
        if variant != VARIANTS[0]:
            deltas[variant] = paired_intervals(rows, loss)
    return {"variants": by_variant, "last15_minus_reference_ci95": deltas}


def paired_intervals(rows, reference):
    by_week = defaultdict(list)
    for (week, probabilities_by_model, label), right in zip(rows, reference, strict=True):
        left = scores(probabilities_by_model[VARIANTS[0]], label)
        by_week[week].append((left["log_loss"] - right["log_loss"], left["brier"] - right["brier"]))
    blocks = [(len(block), sum(x for x, _ in block), sum(y for _, y in block))
              for _, block in sorted(by_week.items())]
    rng = Random(20261218)
    losses, briers = [], []
    for _ in range(600):
        sample = rng.choices(blocks, k=len(blocks))
        n = sum(block[0] for block in sample)
        losses.append(sum(block[1] for block in sample) / n)
        briers.append(sum(block[2] for block in sample) / n)
    return {key: [sorted(values)[15], sorted(values)[584]]
            for key, values in (("log_loss", losses), ("brier_sum3", briers))}
