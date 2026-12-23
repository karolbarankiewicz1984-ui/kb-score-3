import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone

from scripts.kb3_r13_multileague_preflight import CANDIDATES, inspect_league, MemoryProofs
from src.kb3_p2_count_research import Observation
from src.kb3_p2_source_contract import Fixture, HostProof

AT = datetime(2026, 12, 20, tzinfo=timezone.utc)
def fixture(i, when, status="finished", scope="ESP"):
    return Fixture(scope, f"m_{i:06d}", "t_000001", "t_000002", when.isoformat(), status)
def setup(scope="ESP"):
    past = [fixture(i, AT - timedelta(days=19-i), scope=scope) for i in range(15)]
    target = fixture(999, AT+timedelta(days=1), "scheduled", scope)
    return past, target
def inspect(past, target, observations, check=lambda *_: None):
    return inspect_league(target.scope, past+[target], [target], observations, at=AT, check_pair=check)
def obs(rows):
    return [Observation(x, None) for x in rows]

class PreflightTests(unittest.TestCase):
    def test_all_nominations(self):
        self.assertEqual({k:len(v) for k,v in CANDIDATES.items()}, {"ESP":3,"GER":2,"FRA":2,"ITA":1})
    def test_missing_dedup_across_sides_and_fields(self):
        rows, target = setup()
        summary, private = inspect(rows, target, obs(rows[:-2]))
        self.assertEqual(summary["distinct_mature_predecessors_missing_stats"], 2)
        self.assertEqual(len(private["missing_predecessor_ids"]),2)
        self.assertEqual(summary["distinct_future_settlements_for_complete_windows"],0)
        self.assertEqual(summary["distinct_visible_future_settlements"],1)
    def test_complete(self):
        rows, target = setup()
        summary, _ = inspect(rows, target, obs(rows))
        self.assertTrue(all(v["complete_visible_windows"]==1 for v in summary["candidate_windows"].values()))
        self.assertEqual(summary["distinct_future_settlements_for_complete_windows"],1)
    def test_fra_uses_five_for_corners(self):
        rows, target = setup("FRA")
        summary, _ = inspect(rows, target, obs(rows[-5:]))
        self.assertEqual(summary["candidate_windows"]["corners"]["complete_visible_windows"],1)
        self.assertEqual(summary["candidate_windows"]["fouls"]["complete_visible_windows"],0)
    def test_mature_not_finished(self):
        rows, target = setup()
        rows[-1]=replace(rows[-1],status="scheduled")
        summary, _ = inspect(rows,target,obs(rows[:-1]))
        self.assertEqual(summary["distinct_mature_predecessors_missing_stats"],0)
        self.assertIn("PREDECESSOR_NOT_FINISHED",summary["candidate_windows"]["fouls"]["blockers"])
    def test_no_skip_unmature(self):
        rows, target = setup()
        future = fixture(100, AT+timedelta(hours=1),"scheduled")
        summary,_=inspect(rows+[future],target,obs(rows))
        self.assertIn("PREDECESSOR_NOT_YET_MATURE",summary["candidate_windows"]["fouls"]["blockers"])
        self.assertEqual(summary["distinct_future_settlements_for_complete_windows"],0)
    def test_incomplete_index(self):
        rows,target = setup()
        summary,_=inspect(rows[:5],target,obs(rows[:5]))
        self.assertIn("INCOMPLETE_VISIBLE_FIXTURE_WINDOW",summary["candidate_windows"]["fouls"]["blockers"])
    def test_review_not_get(self):
        rows,target=setup()
        summary,_=inspect(rows,target,obs(rows),lambda *_:"PREDECESSOR_PERIOD_OR_FIELD_UNVERIFIED")
        self.assertEqual(summary["distinct_mature_predecessors_missing_stats"],0)
        self.assertEqual(summary["distinct_predecessors_with_unverified_or_conflicting_stats"],15)
    def test_identity_drift_not_get(self):
        rows,target=setup()
        observations=obs(rows[:-1]+[replace(rows[-1],home_id="t_000003")])
        summary,_=inspect(rows,target,observations)
        self.assertEqual(summary["distinct_mature_predecessors_missing_stats"],0)
        self.assertEqual(summary["distinct_predecessors_with_unverified_or_conflicting_stats"],1)
    def test_conflicting_identity_even_with_exact_observation(self):
        rows,target=setup()
        summary,_=inspect(rows,target,obs(rows+[replace(rows[-1],home_id="t_000003")]))
        self.assertIn("PREDECESSOR_IDENTITY_DRIFT",summary["candidate_windows"]["fouls"]["blockers"])
        self.assertEqual(summary["distinct_mature_predecessors_missing_stats"],0)
    def test_equivalent_utc_repr(self):
        rows,target=setup()
        changed=replace(rows[-1],kickoff_utc=rows[-1].kickoff_utc.replace("+00:00","Z"))
        summary,_=inspect(rows,target,obs(rows[:-1]+[changed]))
        self.assertEqual(summary["distinct_future_settlements_for_complete_windows"],1)
    def test_eng_excluded(self):
        rows,target=setup("ENG")
        with self.assertRaisesRegex(ValueError,"SCOPE_EXCLUDED"):
            inspect(rows,target,[])
    def test_pol_pitchapi_excluded(self):
        rows,target=setup("POL")
        with self.assertRaisesRegex(ValueError,"SCOPE_EXCLUDED"):
            inspect(rows,target,[])
    def test_cutoff_strict(self):
        rows,target=setup()
        target=replace(target,kickoff_utc=(AT+timedelta(hours=2)).isoformat())
        with self.assertRaisesRegex(ValueError,"CUTOFF"):
            inspect(rows,target,[])
    def test_same_kickoff_at_boundary(self):
        rows,target=setup()
        extra=fixture(100,datetime.fromisoformat(rows[0].kickoff_utc))
        summary,_=inspect(rows+[extra],target,obs(rows+[extra]))
        self.assertIn("AMBIGUOUS_FIXTURE_WINDOW",summary["candidate_windows"]["fouls"]["blockers"])
    def test_proof_conflict(self):
        proofs=MemoryProofs()
        p=HostProof("ref",AT.isoformat(),"0"*64)
        self.assertEqual(proofs.add(p),p)
        self.assertEqual(proofs.add(p),p)
        with self.assertRaisesRegex(ValueError,"PROOF_CONFLICT"):
            proofs.add(replace(p,payload_sha256="1"*64))
if __name__=="__main__":
    unittest.main()
