"""Synthetic source receipts, clocks and host attestations for R13."""
from dataclasses import asdict, replace
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.kb3_laliga_r13_preflight import inspect_cache
from src.kb3_laliga_r13 import LINES, ORIGIN, VARIANTS, R13Ledger, R13Research, rolling_rates
from src.kb3_p2_count_ledger import CountLedger
from src.kb3_p2_count_research import Observation, digest
from src.kb3_p2_source_contract import Fixture, HostProof, Source
from src.kb3_pit_ledger import as_utc


class R13Tests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        self.proofs = {}
        self.start = as_utc("2027-01-04T00:00:00Z")
        self.protocol = {"schema": "kb3-esp-r13-v1", "start_utc": self.start.isoformat(),
                         "code_sha": "a" * 40, "train": {
                             field: {"n": 312, "over": 150, "sha256": "b" * 64, "role_means": [13, 11]}
                             for field in LINES}}
        self.prove("protocol", self.protocol, self.start - timedelta(days=1))
        self.r = R13Research(self.protocol, protocol_reference="protocol", resolve_proof=self.proofs.get)
        self.ledger = R13Ledger(self.directory / "shadow.sqlite", self.r, clock=lambda: self.r.review_at)
        self.target = self.fixture(1, self.start + timedelta(days=1), status="scheduled")
        self.past = [self.fixture(i + 100, self.start - timedelta(days=3 + i), reverse=i % 2)
                     for i in range(16)]
        self.results = [self.observation(row) for row in self.past]

    def prove(self, reference, body, at):
        proof = HostProof(reference, at.isoformat(), digest(body))
        self.proofs[reference] = proof
        return proof

    @staticmethod
    def fixture(i, kickoff, *, status="finished", reverse=False):
        teams = ("t_123456", "t_123457")
        return Fixture("ESP", f"m_{i:06d}", *(teams[::-1] if reverse else teams), kickoff.isoformat(), status)

    def observation(self, fixture, *, delay=4, bad=False):
        fixture = replace(fixture, status="finished")
        def period(label, mult):
            return {"period": label, "groups": [{"items": [
                {"key": field, "home": (3 if field == "ShotsOnTarget" else 7) * mult,
                 "away": (2 if field == "ShotsOnTarget" else 6) * mult, "format_type": "integer"}
                for field in LINES]}]}
        body = {"match_id": fixture.match_id, "home_team": {"id": fixture.home_id},
                "away_team": {"id": fixture.away_id},
                "periods": [period("All", 2), period("FirstHalf", 1), period("SecondHalf", 1)]}
        if bad:
            body["periods"][0]["groups"][0]["items"][0]["home"] += 1
        kickoff = as_utc(fixture.kickoff_utc)
        proof = self.prove(f"stats-{fixture.match_id}-{delay}-{bad}", body,
                           kickoff + timedelta(hours=delay))
        return Observation(fixture, Source(body, (kickoff + timedelta(hours=3, minutes=30)).isoformat(),
                                           digest(body), host=proof))

    def freeze(self, *, target=None, results=None, field="fouls"):
        target = target or self.target
        kickoff = as_utc(target.kickoff_utc)
        at = kickoff - timedelta(hours=4)
        rows = sorted([*self.past, target], key=lambda row: row.kickoff_utc)
        index = self.prove(f"index-{target.match_id}", [asdict(row) for row in rows], at - timedelta(hours=1))
        schedule = self.prove(f"schedule-{target.match_id}", asdict(target), at - timedelta(hours=1))
        return self.r.freeze(target, field, fixtures=rows, index_reference=index.reference,
                             results=self.results if results is None else results,
                             captured_at_utc=at.isoformat(), schedule_reference=schedule.reference)

    def commit(self, f, *, lead=3):
        at = as_utc(f["fixture"]["kickoff_utc"]) - timedelta(hours=lead)
        proof = self.prove("freeze-" + f["freeze_sha256"], f, at)
        return self.ledger.append_freeze(f, host_reference=proof.reference)

    def report(self, fixtures, index_at, report_at):
        self.prove("report-index", [asdict(row) for row in fixtures], index_at)
        return self.ledger.report(as_of_utc=report_at.isoformat(), fixtures=fixtures,
                                  index_reference="report-index")["markets"]

    def test_exact_nested_formula(self):
        history = [[(10, 10)] * 5 + [(20, 20)] * 5 + [(30, 30)] * 5,
                   [(10, 10)] * 5 + [(20, 20)] * 5 + [(30, 30)] * 5]
        self.assertEqual(rolling_rates(history, [10, 10]), ((40 + 40 + 35) / 3, 40))

    def test_freeze_is_immutable_and_requires_host_before_two_hours(self):
        f = self.freeze()["value"]
        self.assertEqual(set(f["probabilities"]), set(VARIANTS))
        self.assertEqual(f["origin"], ORIGIN)
        self.assertEqual(f["probabilities"]["empirical_train"]["p_win"], 151 / 314)
        with self.assertRaisesRegex(ValueError, "R13_FREEZE_OUTSIDE_WINDOW"):
            self.commit(f, lead=2)
        fid = self.commit(f)
        with self.assertRaisesRegex(ValueError, "DUPLICATE_COUNT_FREEZE"):
            self.commit(f)
        with self.ledger.connect() as db, self.assertRaisesRegex(Exception, "COUNT_LEDGER_IMMUTABLE"):
            db.execute("DELETE FROM freezes WHERE sha256=?", (fid,))

    def test_r13_rejects_reuse_of_native_database(self):
        path = self.directory / "native.sqlite"
        CountLedger(path, type("Native", (), {"origin": "PITCHAPI_NATIVE_RESEARCH"})())
        with self.assertRaisesRegex(ValueError, "COUNT_LEDGER_ORIGIN_MISMATCH"):
            R13Ledger(path, self.r)

    def test_missing_latest_history_does_not_skip_to_older_fixture(self):
        reply = self.freeze(results=self.results[1:])
        self.assertEqual(reply["reason"], "R13_PREDECESSOR_STATS_MISSING")

    def test_late_history_host_does_not_backdate_availability(self):
        late = self.observation(self.past[0], delay=120)
        self.assertEqual(self.freeze(results=[late, *self.results[1:]])["reason"],
                         "R13_PREDECESSOR_STATS_MISSING")

    def test_bad_halves_remain_pending_and_valid_result_scores_all_variants(self):
        f = self.freeze()["value"]
        fid = self.commit(f)
        at = as_utc(self.target.kickoff_utc) + timedelta(hours=5)
        bad = self.ledger.append_settlement(fid, result=self.observation(self.target, bad=True),
                                            evaluated_at_utc=at.isoformat())
        self.assertEqual(bad["reason"], "NATIVE_RESULT_HALVES_DISAGREE")
        result = self.observation(self.target)
        with self.assertRaisesRegex(ValueError, "COUNT_SETTLEMENT_FIXTURE_MISMATCH"):
            self.ledger.append_settlement(fid, result=replace(result, fixture=replace(
                result.fixture, kickoff_utc=at.isoformat())), evaluated_at_utc=at.isoformat())
        settled = self.ledger.append_settlement(fid, result=result, evaluated_at_utc=at.isoformat())["value"]
        self.assertEqual(set(settled["scores"]), set(VARIANTS))
        self.assertEqual(settled["count"], 26)
        index = [replace(self.target, status="finished")]
        interim = self.report(index, at, at + timedelta(days=1))["fouls"]
        self.assertEqual(interim["status"], "COLLECTING_SHADOW")
        self.assertEqual(interim["settled"], 1)
        self.assertIsNone(interim["metrics"])
        final = self.report(index, self.r.end, self.r.review_at)["fouls"]
        self.assertEqual(final["status"], "INSUFFICIENT_COVERAGE")

    def test_full_fixed_sample_and_separate_field_coverage(self):
        fixtures = []
        for i in range(50):
            target = self.fixture(i + 1, self.start + timedelta(days=i + 1, hours=12))
            fixtures.append(target)
            frozen = self.freeze(target=replace(target, status="scheduled"))["value"]
            fid = self.commit(frozen)
            at = as_utc(target.kickoff_utc) + timedelta(hours=5)
            self.ledger.append_settlement(fid, result=self.observation(target), evaluated_at_utc=at.isoformat())
        report = self.report(fixtures, self.r.end, self.r.review_at)
        fouls = report["fouls"]
        self.assertEqual((fouls["status"], fouls["settled"], fouls["weeks"]), ("READY_FOR_REVIEW", 50, 8))
        ci = fouls["metrics"]["last15_minus_reference_ci95"]
        self.assertEqual(set(ci), set(VARIANTS[1:]))
        self.assertEqual(report["total_shots"]["missed"], 50)

    def test_preflight_returns_explicit_blocker_without_opening_private_inputs(self):
        absent = self.directory / "absent"
        self.assertEqual(inspect_cache(absent, absent, absent, at=self.start)["status"],
                         "BLOCKED_NO_LOCAL_STEP17_CACHE")


if __name__ == "__main__":
    unittest.main()
