"""Offline R13 kickoff, clock and one-time projection regression tests."""

from collections import defaultdict
from datetime import timedelta
import io
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import zipfile

from research.t16 import r13_kickoff_review as review
from research.t16 import r13_retained_sources as retained

ORIGINAL = "2026-12-01T18:00:00Z"
CHANGED = "2026-12-01T16:30:00Z"
LATER = "2026-12-03T18:00:00Z"
BEFORE = "2026-12-01T10:00:00Z"
FOLLOW_UP = "2026-12-01T11:00:00Z"
AFTER = "2026-12-04T00:00:00Z"


def observation(kickoff, observed, status, *, host=None, scope="ESP", **extra):
    return {"kind": "FIXTURE_LIST", "kickoff_utc": kickoff, "observed_utc": observed,
            "host_utc": host or observed, "status": status, "raw": kickoff,
            "resource": f"pitchapi:step17xg:fixtures:{scope}:2026/2027", **extra}


def case(other, *evidence):
    return {"league": "ESP", "native_id": "m_111111",
            "clocks": {"R13_EXPORT": [ORIGINAL], "M0_720": [ORIGINAL], "STEP17_R13_CACHE": [other]},
            "evidence": evidence, "occurrences": [{"role": "SETTLED"}, {"role": "HISTORY_FEATURE"}]}


class R13KickoffReviewTests(unittest.TestCase):
    def test_change_keeps_earlier_revised_kickoff(self):
        data = case(CHANGED, observation(ORIGINAL, BEFORE, "scheduled"),
                    observation(CHANGED, FOLLOW_UP, "scheduled"),
                    observation(CHANGED, AFTER, "finished"))
        status, earliest, original, latest = review.chronology(data)
        self.assertEqual((status, earliest, original, latest),
                         ("DOCUMENTED_KICKOFF_CHANGE", *map(review.utc, [CHANGED, ORIGINAL, CHANGED])))

    def test_postponement_preserves_original_cutoff(self):
        data = case(LATER, observation(LATER, AFTER, "finished"),
                    observation(LATER, FOLLOW_UP, "scheduled"),
                    observation(ORIGINAL, BEFORE, "scheduled"))
        status, earliest, original, revised = review.chronology(data)
        self.assertEqual((status, earliest, original, revised),
                         ("DOCUMENTED_POSTPONEMENT", *map(review.utc, [ORIGINAL, ORIGINAL, LATER])))

    def test_later_capture_with_conflicting_finished_evidence_is_blocked(self):
        data = case(LATER, observation(ORIGINAL, BEFORE, "scheduled"),
                    observation(LATER, FOLLOW_UP, "scheduled"),
                    observation(LATER, AFTER, "finished"),
                    observation(ORIGINAL, AFTER, "finished"))
        self.assertEqual(review.chronology(data)[::3], ("SOURCE_CONFLICT", None))

    def test_a_postmatch_fixture_list_cannot_establish_change_chronology(self):
        data = case(LATER, observation(LATER, AFTER, "finished"),
                    observation(ORIGINAL, AFTER, "scheduled"))
        self.assertEqual(review.chronology(data)[0], "INSUFFICIENT_EVIDENCE")

    def test_cet_magnitude_requires_proof_even_with_explicit_offset(self):
        revised = "2026-12-01T17:00:00Z"
        data = case(revised, observation(revised, BEFORE, "scheduled") | {"raw": "2026-12-01T18:00:00+01:00"},
                    observation(revised, AFTER, "finished"))
        self.assertEqual(review.chronology(data)[0], "UTC_CET_PATTERN_UNPROVEN")

    def test_stored_r13_cutoff_pass_does_not_clear_earlier_cutoff(self):
        flags = review.cutoff_flags(*map(review.utc, [
            "2026-12-01T14:00:00Z", "2026-12-01T15:00:00Z", "2026-12-01T15:15:00Z", ORIGINAL, CHANGED]))
        self.assertEqual(flags, {"r13_original_cutoff": "PASS", "r13_earliest_cutoff_sensitivity": "FAIL",
                                 "t16_4_90m_cutoff": "FAIL"})

    def test_r13_strict_at_two_hours_and_t16_host_inclusive_at_ninety_minutes(self):
        start, kickoff = map(review.utc, [BEFORE, ORIGINAL])
        r13_boundary = kickoff - timedelta(hours=2)
        t16_boundary = kickoff - timedelta(minutes=90)
        flags = review.cutoff_flags(start, r13_boundary, r13_boundary, kickoff, kickoff)
        self.assertEqual(flags["r13_original_cutoff"], "FAIL")
        flags = review.cutoff_flags(start, t16_boundary - timedelta(seconds=1), t16_boundary, kickoff, kickoff)
        self.assertEqual(flags["t16_4_90m_cutoff"], "PASS")
        flags = review.cutoff_flags(start, t16_boundary, t16_boundary, kickoff, kickoff)
        self.assertEqual(flags["t16_4_90m_cutoff"], "FAIL")

    def test_revised_result_maturity_keeps_observation_and_host_cutoff_separate(self):
        original, revised, observed, host, deadline = map(review.utc, [
            ORIGINAL, LATER, "2026-12-03T20:00:00Z", "2026-12-03T22:00:00Z", AFTER])
        source = {"kind": "R13"}
        key = review.digest(source)
        bindings = {key: {(original, observed, host), (revised, observed, host)}}
        self.assertEqual(review.result_window([source], bindings, deadline, original), "RESULT_CLOCK_VERIFIED")
        self.assertEqual(review.result_window([source], bindings, deadline, revised),
                         "RESULT_OBSERVED_BEFORE_MATURITY")
        self.assertEqual(review.result_window([source], bindings, host, original), "RESULT_PROOF_AFTER_CUTOFF")
        self.assertEqual(review.result_window([source], bindings, revised + timedelta(hours=3), revised),
                         "RESULT_NOT_MATURE_AT_CUTOFF")
        self.assertEqual(review.result_window([source], bindings, deadline, None), "RESULT_KICKOFF_UNRESOLVED")

    def test_source_contributions_count_unique_and_occurrences_without_ids(self):
        data = case(LATER)
        key = ("ESP", data["native_id"])
        report = review.aggregate({"cases": [data]}, {key: review.chronology(data)}, defaultdict(list))
        self.assertEqual(report["ESP"]["blocked_unique_matches"], 1)
        self.assertEqual(report["ESP"]["blocked_occurrences"], 2)
        self.assertEqual(report["ESP"]["by_source"]["STEP17_R13_CACHE"][
            "removal_drops_distinct_clock_conflict_occurrences"], 2)
        self.assertEqual(report["ESP"]["by_role_clock_checks"]["SETTLED"]["OCCURRENCE_PROOF_UNAVAILABLE"], 1)
        self.assertNotIn(data["native_id"], json.dumps(report))

    def test_reuses_projection_and_rejects_tampering_without_replaying(self):
        with TemporaryDirectory() as tmp:
            private = Path(tmp) / "KB3/private"
            private.mkdir(parents=True)
            with patch.object(review, "verify_projection"), patch.object(review, "build_projection",
                                                                         return_value={"example": 1}) as build:
                blob, _ = review.projection(private, {})
                result, mode = review.projection(private, {})
                self.assertEqual((mode, result), ("REUSED_VERIFIED_LOCAL_PROJECTION", blob))
                build.assert_called_once()
                path = next(private.parent.glob("t16-4-r13-kickoff-research/*.json"))
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
                envelope = json.loads(path.read_bytes())
                envelope["body"]["example"] = 2
                path.write_text(json.dumps(envelope))
                with self.assertRaisesRegex(ValueError, "R13_PROJECTION_SHA"):
                    review.projection(private, {})
                build.assert_called_once()

    def test_retained_freeze_and_settlement_link_occurrences_to_their_own_cutoffs(self):
        target = {"scope": "ESP", "match_id": "m_111111", "home_id": "t_111111",
                  "away_id": "t_222222", "kickoff_utc": ORIGINAL}
        history = target | {"match_id": "m_222222", "kickoff_utc": "2026-11-28T15:00:00Z"}
        protocol = {"cutoff_hours": 2, "maturity_hours": 3, "review_utc": AFTER}
        baseline = review.r13.BASELINE_OBSERVED_UTC
        setup = {key: {} for key in ("host", "snapshot")}
        setup["snapshot"] = {"fixture": target, "market": {"target": "corners"}, "protocol_host": {},
                             "schedule_host": {"created_at_utc": BEFORE},
                             "history": [[{"fixture": history, "sources": []}], []]}
        setup["snapshot_sha256"] = review.digest(setup["snapshot"])
        slot = review.digest(["ESP", target["match_id"], "corners"]) + ".json"
        pin = review.digest(protocol)
        settled = {"schema": "kb3-r13-shadow-settlement-v1", "fixture": target,
                   "market": setup["snapshot"]["market"], "protocol_sha256": pin,
                   "snapshot_sha256": setup["snapshot_sha256"], "research_only": True,
                   "settled_at_utc": AFTER, "source_evidence": []}
        revised_history = "2026-12-01T14:00:00Z"
        data = {"schedules": [], "index_receipts": [], "cases": [
            {"league": "ESP", "native_id": row["match_id"], "evidence": [],
             "occurrences": [{"role": role, "kickoff_utc": row["kickoff_utc"],
                              "freeze_sha256": setup["snapshot_sha256"]}]}
            for row, role in [(target, "SETTLED"), (history, "HISTORY_FEATURE")]]}
        target_key = ("ESP", target["match_id"])
        history_key = ("ESP", history["match_id"])
        decisions = {target_key: ("DOCUMENTED_KICKOFF_CHANGE", *map(review.utc, [CHANGED, ORIGINAL, CHANGED])),
                     history_key: ("DOCUMENTED_POSTPONEMENT", *map(review.utc, [
                         history["kickoff_utc"], history["kickoff_utc"], revised_history]))}
        clocks = (*map(review.utc, (BEFORE, FOLLOW_UP, FOLLOW_UP, ORIGINAL)), True)
        with TemporaryDirectory() as tmp:
            private = Path(tmp)
            state = private / "r13-shadow-v1"
            for folder in ("frozen", "settled"):
                (state / folder).mkdir(parents=True)
            (state / "frozen" / slot).write_text(json.dumps(setup))
            (state / "settled" / slot).write_text(json.dumps({"sha256": review.digest(settled), "body": settled}))
            (state / "protocol.json").write_text(json.dumps(protocol))
            with patch.object(review, "PROTOCOL_PIN", pin), patch.object(review, "committed", return_value=True), \
                    patch.object(review, "audit_freeze_clock", return_value=clocks):
                result = review.review_impacts(private, data, decisions)
        self.assertGreater(review.utc(baseline), review.utc(AFTER))
        self.assertEqual(result[target_key][0]["r13_kickoff_guard"], "CHANGED")
        self.assertEqual(result[history_key][0]["historical_r13_maturity"], "PASS")
        self.assertEqual(result[history_key][0]["revised_result_clock"], "RESULT_NOT_MATURE_AT_CUTOFF")

    def test_cache_projects_fixture_and_stats_provenance_without_payload_or_second_restore(self):
        output = io.BytesIO()
        member = "step17_native_xg_eight/2026-12-01/XG_SOURCE"
        with zipfile.ZipFile(output, "w") as archive:
            archive.writestr(member + ".enc", "cipher")
            archive.writestr(member + ".manifest.json", "manifest")
        fixture_row = {"id": "m_111111", "home_team": {"id": "t_111111"},
                       "away_team": {"id": "t_222222"}, "time_utc": ORIGINAL, "status": "finished"}
        receipts = [
            {"resource": "pitchapi:step17xg:fixtures:ESP:2026/2027", "completed_at_utc": AFTER,
             "payload": {"matches": [fixture_row]}, "payload_sha256": "a" * 64},
            {"resource": "pitchapi:step17xg:stats:m_111111", "completed_at_utc": AFTER,
             "payload": {"secret": "value"}, "payload_sha256": "b" * 64},
        ]
        rows, seen = [], {}
        restore = unittest.mock.Mock(return_value={"receipts": receipts})
        args = (output.getvalue(), None, review.utc(AFTER), {"m_111111"}, review.r13.fixture,
                restore, seen, re.compile(r"step17_native_xg_eight/(\d{4}-\d{2}-\d{2})/XG_SOURCE\.enc$"))
        retained.cache_identities(*args, evidence=rows)
        replayed = []
        retained.cache_identities(*args, evidence=replayed)
        self.assertEqual(rows, replayed)
        restore.assert_called_once()
        self.assertEqual({detail["kind"] for _, detail in rows}, {"FIXTURE_LIST", "STATS"})
        self.assertNotIn("secret", str(rows))


if __name__ == "__main__":
    unittest.main()
