import copy
from dataclasses import replace
from datetime import timedelta
import math
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from src.kb3_p2_count_ledger import CountLedger, OperatorVoid
from src.kb3_p2_count_research import (
    Definition, Market, MODELS, Observation, Research, TARGETS, compare_chronologically,
    digest, freeze_candidate, outcome, probabilities,
)
from src.kb3_p2_source_contract import CardRule, Fixture, HostProof, PERIOD, STAT_FIELDS, Source, StatRule
from src.kb3_pit_ledger import as_utc

ORIGIN = "SYNTHETIC_TEST"
REVISION = "synthetic-provider-rev-1"
OPERATOR = "synthetic-operator"
VERSION = "synthetic-rule-1"
PERIOD_LABEL = "Synthetic90"
CODE = "1" * 40


def stamp(instant):
    return instant.isoformat().replace("+00:00", "Z")


def fixture(index, day, *, scope="POL", status="finished"):
    return Fixture(scope, f"m_{index:06d}", "t_000001", "t_000002", f"2026-11-{day:02d}T16:00:00Z", status)


def market(**values):
    base = Market(OPERATOR, VERSION, "synthetic-market", "corners_taken", "home", "2.5", "OVER")
    return replace(base, **values)


def identity(match):
    return {"match_id": match.match_id, "home_team": {"id": match.home_id}, "away_team": {"id": match.away_id}}


class CountFixtures:
    def setUp(self):
        self.proofs = {}
        self.rules = {target: StatRule(target, REVISION, PERIOD_LABEL, field, "integer", f"synthetic:{target}")
                      for target, field in STAT_FIELDS.items()}
        self.rules["yellow_cards"] = CardRule(REVISION, "synthetic:cards", False)
        self.approvals = [Definition(OPERATOR, VERSION, target, self.rules[target], "synthetic:operator-rules", ORIGIN)
                          for target in TARGETS]
        self.research = Research(origin=ORIGIN, definitions=self.approvals, resolve_proof=self.proofs.get)
        self.first = self.observation(fixture(1, 1), 0)
        self.second = self.observation(fixture(2, 2), 5)
        self.training = (self.first, self.second)
        self.next = fixture(3, 7, status="scheduled")
        self.captured = "2026-11-07T13:30:00Z"

    def attest(self, payload, reference, created):
        proof = HostProof(reference, created, digest(payload))
        self.proofs[reference] = proof
        return proof

    def observation(self, match, count, *, payload=None, hours=3, minutes=1, register=True):
        if payload is None:
            items = [{"key": field, "home": count, "away": 0, "format_type": "integer"}
                     for field in STAT_FIELDS.values()]
            payload = {"data": {**identity(match), "periods": [{"period": PERIOD_LABEL, "groups": [{"items": items}]}]}}
        start = as_utc(match.kickoff_utc)
        observed = stamp(start + timedelta(hours=hours))
        created = stamp(start + timedelta(hours=hours, minutes=minutes))
        reference = f"synthetic-event:{match.match_id}:{digest(payload)}:{created}"
        proof = HostProof(reference, created, digest(payload))
        if register:
            self.proofs[reference] = proof
        return Observation(match, Source(payload, observed, proof.payload_sha256, REVISION, proof))

    def candidate(self, *, selection=None, match=None, training=None, captured=None, research=None):
        return freeze_candidate(research or self.research, selection or market(), match or self.next,
                                self.training if training is None else training,
                                captured_at_utc=captured or self.captured, code_sha=CODE)


class CountResearchTests(CountFixtures, unittest.TestCase):
    def test_default_definitions_are_unapproved_for_all_five_targets(self):
        empty = Research(origin="AUTHORIZED_RESEARCH")
        for target in TARGETS:
            with self.subTest(target=target):
                result = self.candidate(selection=market(target=target), research=empty)
                self.assertEqual((result["value"], result["reason"]), (None, "OPERATOR_TARGET_DEFINITION_UNAPPROVED"))
        self.assertIsNone(self.candidate(selection=market(operator="other"))["value"])
        self.assertIsNone(self.candidate(selection=market(market_version="other"))["value"])

    def test_approvals_separate_yellow_cards_from_points_and_synthetic_from_research(self):
        with self.assertRaisesRegex(ValueError, "INCOMPLETE_OPERATOR_PROVIDER_DEFINITION"):
            Research(origin="AUTHORIZED_RESEARCH", definitions=self.approvals)
        with self.assertRaisesRegex(ValueError, "INVALID_MARKET_TARGET_OR_SIDE"):
            self.candidate(selection=market(target="card_units"))
        wrong = replace(self.approvals[0], rule=replace(self.rules["total_shots"], target="yellow_cards"))
        with self.assertRaisesRegex(ValueError, "TARGET_RULE_MISMATCH"):
            Research(origin=ORIGIN, definitions=[wrong])

    def test_both_models_and_training_hash_are_deterministic(self):
        candidate = self.candidate()["value"]
        self.assertEqual(self.candidate(training=reversed(self.training))["value"], candidate)
        self.assertEqual(candidate["parameters"], {"mean": 2.5, "negative_binomial_shape": .625,
                                                   "negative_binomial_poisson_limit": False})
        self.assertEqual(candidate["training_unique_matches"], 2)
        self.assertEqual(set(candidate["probabilities"]), set(MODELS))
        self.assertNotEqual(*candidate["probabilities"].values())
        self.assertTrue(candidate["research_only"])
        self.assertEqual(candidate["origin"], ORIGIN)
        self.assertEqual(candidate["code_sha"], CODE)
        for model, expected in zip(MODELS, (math.exp(-2.5), (.625 / (2.5 + .625))**.625)):
            at_zero = probabilities(market(line="0.0"), candidate["parameters"], model)
            self.assertAlmostEqual(at_zero["p_push"], expected)
            self.assertAlmostEqual(sum(at_zero.values()), 1.0)

    def test_underdispersion_and_explicit_zero_use_poisson_limit(self):
        zeros = (self.first, self.observation(self.second.fixture, 0))
        candidate = self.candidate(training=zeros, selection=market(line="0.0"))["value"]
        self.assertTrue(candidate["parameters"]["negative_binomial_poisson_limit"])
        self.assertEqual(candidate["probabilities"]["negative_binomial"], {"p_win": 0, "p_push": 1, "p_loss": 0})
        missing = (self.first, self.observation(self.second.fixture, None))
        self.assertEqual(self.candidate(training=missing)["training_unique_matches"], 1)

    def test_definition_side_period_line_and_knockout_extra_time(self):
        for edits, error in (({"side": "neutral"}, "INVALID_MARKET_TARGET_OR_SIDE"),
                             ({"period": "EXTRA_TIME"}, "INVALID_PERIOD_OR_SELECTION"),
                             ({"line": "2.25"}, "LINE_MUST_BE_CANONICAL_INTEGER_OR_HALF"),
                             ({"line": "02.0"}, "LINE_MUST_BE_CANONICAL_INTEGER_OR_HALF"),
                             ({"line": 2.5}, "LINE_MUST_BE_CANONICAL_INTEGER_OR_HALF")):
            with self.subTest(edits=edits), self.assertRaisesRegex(ValueError, error):
                self.candidate(selection=market(**edits))
        extra = copy.deepcopy(self.second.source.payload)
        extra["data"]["periods"][0]["period"] = "ExtraTime"
        result = self.candidate(training=[self.first, self.observation(self.second.fixture, 5, payload=extra)])
        self.assertIsNone(result["value"])
        self.assertEqual(result["training_unique_matches"], 1)

    def test_scope_cutoff_fixture_leakage_and_duplicates(self):
        with self.assertRaisesRegex(ValueError, "COUNT_FREEZE_AT_OR_AFTER_CUTOFF"):
            self.candidate(captured="2026-11-07T14:30:00Z")
        with self.assertRaisesRegex(ValueError, "DUPLICATE_COUNT_FIXTURE"):
            self.candidate(training=[self.first, self.second, self.first])
        with self.assertRaisesRegex(ValueError, "FORECAST_FIXTURE_IN_TRAINING"):
            self.candidate(training=[*self.training, Observation(self.next, None)])
        with self.assertRaisesRegex(ValueError, "FIXTURE_SCOPE_EXCLUDED"):
            self.candidate(match=replace(self.next, scope="ENG"))

    def test_ready_to_train_requires_maturity_clock_identity_and_independent_host(self):
        source = self.second.source
        for incorrect_observation in (
            self.observation(self.second.fixture, 5, register=False, minutes=2),
            self.observation(self.second.fixture, 5, hours=60),
            self.observation(self.second.fixture, 5, hours=2),
            replace(self.second, fixture=replace(self.second.fixture, match_id="m_000009")),
            replace(self.second, fixture=replace(self.second.fixture, home_id=self.second.fixture.away_id,
                                                 away_id=self.second.fixture.home_id)),
            replace(self.second, source=replace(source, payload_sha256="4" * 64)),
        ):
            with self.subTest(observation=incorrect_observation):
                report = self.candidate(training=[self.first, incorrect_observation], captured="2026-11-03T13:30:00Z")
                self.assertEqual(report["training_unique_matches"], 1)

    def test_cards_count_second_yellow_and_exclude_red_extra_time_and_bench(self):
        match = fixture(5, 3)
        events = [
            ("yellow", "p1", PERIOD, "active"),
            ("second_yellow", "p1", PERIOD, "active"),
            ("straight_red", "p2", PERIOD, "active"),
            ("yellow", "p3", PERIOD, "bench"),
            ("yellow", "p4", "EXTRA_TIME", "active"),
            ("yellow", "p5", "HALF_TIME", "active"),
        ]
        event_rows = [{"id": str(i), "team_id": match.home_id, "kind": kind, "player_id": player, "period": period,
                       "participant": role} for i, (kind, player, period, role) in enumerate(events)]
        payload = {**identity(match), "period": PERIOD, "complete": True, "events": event_rows}
        row = self.observation(match, None, payload=payload)
        yellow = market(target="yellow_cards")
        count = self.research.observed_count(self.research.definition(yellow), yellow, row, as_utc(self.captured))
        self.assertEqual(count.value, 2)
        conflict = copy.deepcopy(payload)
        conflict["events"][0]["kind"] = "non_card"
        row = self.observation(match, None, payload=conflict)
        count = self.research.observed_count(self.research.definition(yellow), yellow, row, as_utc(self.captured))
        self.assertEqual((count.value, count.reason), (None, "SECOND_YELLOW_WITHOUT_FIRST_CAUTION"))

    def test_chronological_paired_split_excludes_late_and_missing_without_refitting(self):
        sample = [*self.training, self.observation(fixture(4, 6), 99, hours=30),
                  self.observation(fixture(5, 7), 4), self.observation(fixture(6, 14), 0), Observation(fixture(7, 14), None)]
        options = {"league": "POL", "holdout_start_utc": "2026-11-07T16:00:00Z", "evaluated_at_utc": "2026-11-16T00:00:00Z"}
        report = compare_chronologically(self.research, market(), sample, **options)
        audit = report["value"]
        self.assertFalse(report["forward_proof"])
        self.assertIsNone(report["roi"])
        self.assertEqual(audit["training_unique_matches"], 2)
        self.assertEqual(audit["parameters"]["mean"], 2.5)
        self.assertEqual(audit["matched_fixture_ids"], ["m_000005", "m_000006"])
        self.assertEqual(len(audit["per_iso_week"]), 2)
        self.assertEqual(audit["skipped"], {"COUNT_SOURCE_OR_HOST_MISSING": 1})
        for model in MODELS:
            self.assertEqual(audit["summary"]["models"][model]["scored_rows"], 2)
            self.assertIsNotNone(audit["summary"]["models"][model]["log_loss"])
        unavailable = compare_chronologically(self.research, market(), self.training, **options)
        self.assertEqual((unavailable["value"], unavailable["reason"]), (None, "NO_APPROVED_MATURE_HOLDOUT_FIXTURES"))

    def test_integer_and_half_line_outcomes_are_distinct(self):
        self.assertEqual(outcome(market(line="2.0"), 2), "PUSH")
        self.assertEqual(outcome(market(line="2.5"), 2), "LOSS")
        self.assertEqual(outcome(market(line="2.5", selection="UNDER"), 2), "WIN")
        self.assertEqual(outcome(market(line="2.0", selection="UNDER"), 2), "PUSH")


class CountLedgerTests(CountFixtures, unittest.TestCase):
    def setUp(self):
        super().setUp()
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "count.sqlite"
        self.ledger = CountLedger(self.path, self.research)
        self.final = replace(self.next, status="finished")
        self.evaluated = "2026-11-07T21:00:00Z"

    def append(self, selection=None):
        candidate = self.candidate(selection=selection)["value"]
        reference = self.attest(candidate, f"synthetic:freeze:{digest(candidate)}", "2026-11-07T14:00:00Z").reference
        return self.ledger.append_freeze(candidate, host_reference=reference)

    def test_independent_host_is_required_and_strictly_before_cutoff(self):
        candidate = self.candidate()["value"]
        for created in ("2026-11-07T13:20:00Z", "2026-11-07T14:30:00Z", "invalid"):
            self.attest(candidate, "synthetic:freeze", created)
            with self.assertRaisesRegex(ValueError, "COUNT_FREEZE_HOST_MISSING_OR_OUTSIDE_CUTOFF"):
                self.ledger.append_freeze(candidate, host_reference="synthetic:freeze")
        self.attest(candidate, "synthetic:freeze", "2026-11-07T14:01:00Z")
        with self.assertRaisesRegex(ValueError, "COUNT_FREEZE_HOST_MISSING_OR_OUTSIDE_CUTOFF"):
            self.ledger.append_freeze(candidate, host_reference="synthetic:missing")
        self.assertIsNone(self.ledger.report()["value"])

    def test_changed_freeze_and_rehashed_wrong_probabilities_are_rejected(self):
        candidate = self.candidate()["value"]
        proof = self.attest(candidate, "synthetic:freeze", "2026-11-07T14:00:00Z")
        changed = copy.deepcopy(candidate)
        changed["probabilities"]["poisson"]["p_win"] = 1
        with self.assertRaisesRegex(ValueError, "COUNT_FREEZE_HASH_MISMATCH"):
            self.ledger.append_freeze(changed, host_reference=proof.reference)
        del changed["freeze_sha256"]
        changed["freeze_sha256"] = digest(changed)
        proof = self.attest(changed, "synthetic:changed", "2026-11-07T14:01:00Z")
        with self.assertRaisesRegex(ValueError, "COUNT_FREEZE_PROBABILITIES_MISMATCH"):
            self.ledger.append_freeze(changed, host_reference=proof.reference)

    def test_append_only_duplicate_identity_triggers_and_separate_storage(self):
        freeze_id = self.append()
        with self.assertRaisesRegex(ValueError, "DUPLICATE_COUNT_FREEZE"):
            self.append()
        candidate = self.candidate(captured="2026-11-07T13:40:00Z")["value"]
        proof = self.attest(candidate, "synthetic:freeze-alt", "2026-11-07T14:00:00Z")
        with self.assertRaisesRegex(ValueError, "DUPLICATE_COUNT_FREEZE"):
            self.ledger.append_freeze(candidate, host_reference=proof.reference)
        self.ledger.append_settlement(freeze_id, result=self.observation(self.final, 4), evaluated_at_utc=self.evaluated)
        with self.assertRaisesRegex(ValueError, "DUPLICATE_COUNT_SETTLEMENT"):
            self.ledger.append_settlement(freeze_id, result=self.observation(self.final, 4), evaluated_at_utc=self.evaluated)
        with self.ledger.connect() as db:
            for command in ("UPDATE freezes SET body='altered'", "DELETE FROM settlements",
                            "INSERT OR REPLACE INTO freezes SELECT * FROM freezes"):
                with self.assertRaisesRegex(sqlite3.IntegrityError, "COUNT_LEDGER_IMMUTABLE"):
                    db.execute(command)
        with self.assertRaisesRegex(ValueError, "COUNT_LEDGER_ORIGIN_MISMATCH"):
            CountLedger(self.path, Research(origin="AUTHORIZED_RESEARCH"))
        other = self.path.with_name("other.sqlite")
        with sqlite3.connect(other) as db:
            db.execute("CREATE TABLE protected(id INTEGER)")
        with self.assertRaisesRegex(ValueError, "COUNT_LEDGER_NEEDS_DEDICATED_SQLITE"):
            CountLedger(other, self.research)

    def test_maturity_missing_and_delay_do_not_write_and_result_identity_is_exact(self):
        freeze_id = self.append()
        for result, evaluated, reason in (
            (None, self.evaluated, "COUNT_RESULT_MISSING_OR_DELAYED"),
            (self.observation(self.final, 0), "2026-11-07T18:59:00Z", "COUNT_RESULT_NOT_MATURE"),
            (self.observation(self.final, 0, hours=5, minutes=1), self.evaluated, "COUNT_NOT_AVAILABLE_AS_OF"),
            (self.observation(self.final, 0, register=False, minutes=2), self.evaluated, "COUNT_HOST_NOT_VERIFIED_AS_OF"),
        ):
            with self.subTest(reason=reason):
                result = self.ledger.append_settlement(freeze_id, result=result, evaluated_at_utc=evaluated)
                self.assertEqual((result["value"], result["reason"]), (None, reason))
        for wrong in (replace(self.final, scope="GER"), replace(self.final, home_id="t_000008"),
                      replace(self.final, kickoff_utc="2026-11-07T16:01:00Z")):
            with self.subTest(wrong=wrong), self.assertRaisesRegex(ValueError, "COUNT_SETTLEMENT_FIXTURE_MISMATCH"):
                self.ledger.append_settlement(freeze_id, result=self.observation(wrong, 0), evaluated_at_utc=self.evaluated)
        pending = self.ledger.report()["value"][0]
        self.assertEqual((pending["pending_unique_matches"], pending["unique_matches"]), (1, 0))
        record = self.ledger.append_settlement(freeze_id, result=self.observation(self.final, 0), evaluated_at_utc=self.evaluated)
        self.assertEqual((record["value"]["count"], record["value"]["result_delay_seconds"]), (0, 10800.0))
        self.assertEqual(record["value"]["outcome"], "LOSS")

    def test_push_void_scoring_and_per_league_unique_count(self):
        push_market = market(line="2.0")
        push_id = self.append(push_market)
        pushed = self.ledger.append_settlement(push_id, result=self.observation(self.final, 2), evaluated_at_utc=self.evaluated)
        self.assertEqual(pushed["value"]["outcome"], "PUSH")
        void_id = self.append(market())
        void = OperatorVoid(self.final, market(), "2026-11-07T18:30:00Z", "synthetic:void")
        pending = self.ledger.append_settlement(void_id, result=void, evaluated_at_utc=self.evaluated)
        self.assertEqual(pending["reason"], "COUNT_VOID_HOST_UNVERIFIED")
        with self.assertRaisesRegex(ValueError, "COUNT_VOID_MARKET_MISMATCH"):
            self.ledger.append_settlement(void_id, result=replace(void, market=push_market), evaluated_at_utc=self.evaluated)
        self.attest(void.payload(), void.reference, "2026-11-07T18:31:00Z")
        voided = self.ledger.append_settlement(void_id, result=void, evaluated_at_utc=self.evaluated)["value"]
        self.assertEqual(voided["outcome"], "VOID")
        self.assertIsNone(voided["count"])
        report = self.ledger.report()
        self.assertIsNone(report["roi"])
        for group, label in zip(report["value"], ("PUSH", "VOID")):
            self.assertEqual(group["league"], "POL")
            self.assertEqual(group["unique_matches"], 1)
            self.assertEqual(group["outcomes"][label], 1)
            if label == "PUSH":
                self.assertIsNotNone(group["models"]["poisson"]["brier"])
            else:
                self.assertIsNone(group["models"]["poisson"]["brier"])

    def test_nonpush_scores_and_report_metrics(self):
        freeze_id = self.append(market(line="2.0"))
        row = self.ledger.append_settlement(freeze_id, result=self.observation(self.final, 4), evaluated_at_utc=self.evaluated)["value"]
        self.assertEqual(row["outcome"], "WIN")
        prediction = self.candidate(selection=market(line="2.0"))["value"]["probabilities"]["poisson"]
        expected_brier = (1 - prediction["p_win"])**2 + prediction["p_loss"]**2 + prediction["p_push"]**2
        scored = self.ledger.report()["value"][0]["models"]["poisson"]
        self.assertAlmostEqual(scored["brier"], expected_brier)
        self.assertAlmostEqual(scored["log_loss"], -math.log(prediction["p_win"]))
        self.assertEqual(scored["scored_rows"], 1)

    def test_report_preserves_market_id(self):
        self.append(market(market_id="operator-market-a"))
        self.append(market(market_id="operator-market-b"))
        report = self.ledger.report()["value"]
        self.assertEqual([row["market_id"] for row in report], ["operator-market-a", "operator-market-b"])
        self.assertEqual([row["frozen_unique_matches"] for row in report], [1, 1])

    def test_all_zero_training_still_penalizes_unexpected_nonpush(self):
        zeros = (self.first, self.observation(self.second.fixture, 0))
        candidate = self.candidate(training=zeros, selection=market(line="0.0"))["value"]
        proof = self.attest(candidate, "synthetic:zeros", "2026-11-07T14:00:00Z")
        freeze_id = self.ledger.append_freeze(candidate, host_reference=proof.reference)
        self.ledger.append_settlement(freeze_id, result=self.observation(self.final, 1), evaluated_at_utc=self.evaluated)
        models = self.ledger.report()["value"][0]["models"]
        for model in MODELS:
            self.assertEqual(models[model]["scored_rows"], 1)
            self.assertEqual(models[model]["brier"], 2.0)
            self.assertAlmostEqual(models[model]["log_loss"], -math.log(1e-15))
