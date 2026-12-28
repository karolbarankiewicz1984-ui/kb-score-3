from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
import json
from tempfile import TemporaryDirectory
import unittest

from research.t16 import userland_cohort_overlap as tool

PROPOSAL = json.loads((Path(__file__).resolve().parent / "evidence" / "forward-cohort-proposal-2026-12-28.json").read_bytes())
NOW = datetime(2026, 12, 28, 17, tzinfo=timezone.utc)

def row(m, role="FROZEN"):
    return {k: m[k] for k in ("league", "native_match_id", "home_team_id", "away_team_id", "kickoff_utc")} | {
        "role": role, "freeze_sha256": "a"*64, "scope_sha256": None, "crosswalk": "EXACT",
        "canonical_m0": {k: m[k] for k in ("source", "league", "season", "native_match_id", "forecast_id")}}

def entry(rows):
    from collections import Counter
    return {"status": "OBSERVED_ID_ONLY", "records": rows,
            "by_role": dict(Counter(r["role"] for r in rows)),
            "by_crosswalk": dict(Counter(r["crosswalk"] for r in rows))}

def inventory(p0=(), r13=()):
    return {"schema": "KB3_T16_4_USERLAND_INVENTORY_V1", "m0_snapshot_sha256": PROPOSAL["snapshot_sha256"],
            "started_at_utc": "2026-12-28T15:00:00Z", "observed_at_utc": "2026-12-28T15:01:00Z",
            "complete_consumer_coverage": False, "admission_proof": False,
            "consumers": {"P0": entry(list(p0)), "R13": entry(list(r13))}}

class LocalOverlap(unittest.TestCase):
    def run_overlap(self, value):
        return tool.overlap(PROPOSAL, value, now=NOW)

    def test_duplicates_and_shared_consumer_are_unique(self):
        m = PROPOSAL["members"][0]
        r = row(m)
        out = self.run_overlap(inventory([r, r], [row(m, "HISTORY_FEATURE")]))
        self.assertEqual(out["unique_union_hits"], 1)
        self.assertEqual(out["consumers"]["P0"]["records"], 2)
        self.assertEqual(out["consumers"]["P0"]["verified_candidate_identity_hits"], 1)
        self.assertEqual(out["consumers"]["R13"]["unique_hits_by_role"], {"HISTORY_FEATURE": 1})
        self.assertNotIn(m["native_match_id"], json.dumps(out))
        self.assertFalse(out["admission_proof"])

    def test_unresolved_same_native_is_potential_hit(self):
        m = PROPOSAL["members"][1]
        r = row(m) | {"canonical_m0": None, "crosswalk": "UNRESOLVED", "away_team_id": "t_other"}
        out = self.run_overlap(inventory([], [r]))
        self.assertEqual(out["unique_union_hits"], 1)
        self.assertEqual(out["consumers"]["R13"]["uncertain_candidate_identity_hits"], 1)

    def test_kickoff_shift_with_canonical_identity(self):
        m = PROPOSAL["members"][0]
        r = row(m) | {"kickoff_utc": "2027-01-03T19:00:00Z", "crosswalk": "EXACT_ID_SIDES_KICKOFF_DRIFT"}
        self.assertEqual(self.run_overlap(inventory([r]))["consumers"]["P0"]["verified_candidate_identity_hits"], 1)

    def test_no_hits_is_not_clearance(self):
        r = row(PROPOSAL["members"][0]) | {"native_match_id": "m_other", "canonical_m0": None, "crosswalk": "UNRESOLVED"}
        out = self.run_overlap(inventory([], [r]))
        self.assertEqual(out["no_recorded_hit"], 28)
        self.assertFalse(out["complete_consumer_coverage"])
        self.assertFalse(out["reservation_active"])

    def test_bad_snapshot_aggregate_or_consumer_blocks(self):
        for v in (inventory() | {"m0_snapshot_sha256": "0"*64},
                  inventory() | {"observed_at_utc": "2026-12-28T14:00:00Z"},
                  inventory() | {"consumers": {"P0": {"status": "UNAVAILABLE"}, "R13": entry([])}},
                  inventory() | {"consumers": {"P0": entry([]) | {"by_role": {"SETTLED": 1}}, "R13": entry([])}}):
            with self.assertRaises(ValueError):
                self.run_overlap(v)

    def test_labels_and_eng_are_rejected(self):
        m = PROPOSAL["members"][0]
        for r in (row(m) | {"score": 1}, row(m) | {"league": "ENG"}):
            with self.assertRaises(ValueError):
                self.run_overlap(inventory([r]))

    def test_latest_file_does_not_fall_back_to_old_or_symlink(self):
        with TemporaryDirectory() as d:
            root = Path(d).resolve()
            first = root / "t16-4-inventory-20261228T150000Z.json"
            first.write_text(json.dumps(inventory()))
            first.chmod(0o600)
            self.assertEqual(tool.latest_inventory(root)["schema"], inventory()["schema"])
            latest = root / "t16-4-inventory-20261228T160000Z.json"
            latest.symlink_to(first)
            with self.assertRaises(ValueError):
                tool.latest_inventory(root)

if __name__ == "__main__":
    unittest.main()
