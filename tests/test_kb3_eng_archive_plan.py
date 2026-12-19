import contextlib
import hashlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import kb3_eng_archive_plan as plan


class ArchivePlanTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.evidence = "e" * 64
        self.approval = {"schema": 1, "league": "ENG", "seasons": list(plan.SEASONS),
                         "disjoint_evidence_sha256": self.evidence, "archives": []}
        self.fixtures = [
            {"id": f"fixture-{i}", "season": season, "required_by_audit": True,
             "native_ids": {"pitchapi": f"pitch-{i}", "soccer-data": f"match_soccer{i}"}}
            for i, season in enumerate(plan.SEASONS)
        ]
        self.index()

    def write(self, name, data):
        raw = json.dumps(data).encode()
        (self.root / name).write_bytes(raw)
        return hashlib.sha256(raw).hexdigest()

    def index(self):
        index = {"schema": 1, "disjoint_evidence_sha256": self.evidence,
                 "fixtures": self.fixtures}
        self.approval["fixture_index"] = {"file": "fixtures.json",
                                          "sha256": self.write("fixtures.json", index)}

    def packet(self, native_id, fields, sha="a" * 64, verified=True):
        return {"native_id": native_id, "payload_sha256": sha,
                "verified_90m": verified, "both_sides_fields": list(fields)}

    def manifest(self, name, provider, season, packets):
        manifest = {"schema": 1, "provider": provider, "league": "ENG", "season": season,
                    "disjoint_evidence_sha256": self.evidence, "packets": packets}
        self.approval["archives"].append({"file": name, "provider": provider, "season": season,
                                           "sha256": self.write(name, manifest)})

    def cli(self, *args):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = plan.main(["--root", str(self.root), *args])
        return code, json.loads(output.getvalue())

    def report(self, show_gaps=False):
        return plan.build_report(self.root, self.approval, show_gaps)

    def test_requires_independent_pin_before_any_file_open(self):
        with patch.object(plan.os, "open", side_effect=AssertionError):
            code, result = self.cli()
        self.assertEqual((code, result["status"]), (1, "REVIEWED_ALLOWLIST_REQUIRED"))
        self.assertEqual(result["authorized_attempts"], 0)

    def test_unlisted_files_never_opened_and_scope_report_omits_ids(self):
        (self.root / "protected-TEST.json").symlink_to(self.root / "does-not-exist")
        sha = self.write("allowlist.json", self.approval)
        with patch("socket.socket", side_effect=AssertionError):
            code, result = self.cli("--allowlist-sha256", sha)
        self.assertEqual(code, 0)
        self.assertEqual(result["status"], "BLOCKED_STATS_UNVERIFIED")
        self.assertEqual(result["reviewed_audit_fixture_keys"], 3)
        self.assertEqual(result["soccer_data_estimates"]["pilot_seasons_mapped"], 3)
        self.assertNotIn("fixture-0", json.dumps(result))
        self.assertNotIn("match_soccer0", json.dumps(result))

    def test_refuses_symlink_hardlink_and_path_traversal(self):
        source = self.root / "fixtures.json"
        digest = self.approval["fixture_index"]["sha256"]
        (self.root / "alias.json").symlink_to(source)
        with self.assertRaises(OSError):
            plan.read_metadata(self.root, "alias.json", digest)
        os.link(source, self.root / "hardlink.json")
        with self.assertRaisesRegex(plan.Blocked, "UNSAFE_METADATA_FILE"):
            plan.read_metadata(self.root, "hardlink.json", digest)
        with self.assertRaisesRegex(plan.Blocked, "INVALID_METADATA_PATH"):
            plan.read_metadata(self.root, "../fixtures.json", digest)

    def test_pin_mismatch_blocks_reading_entries(self):
        with self.assertRaisesRegex(plan.Blocked, "METADATA_SHA_MISMATCH"):
            plan.read_metadata(self.root, "fixtures.json", "f" * 64)

    def test_manifest_scope_and_native_ids_are_season_bound(self):
        self.manifest("wrong-season.json", "pitchapi", plan.SEASONS[1],
                      [self.packet("pitch-0", plan.CORE)])
        with self.assertRaisesRegex(plan.Blocked, "PACKET_OUTSIDE_APPROVED_SCOPE"):
            self.report()

    def test_mapping_is_one_to_one_within_provider(self):
        self.fixtures[1]["native_ids"]["soccer-data"] = "match_soccer0"
        self.index()
        with self.assertRaisesRegex(plan.Blocked, "AMBIGUOUS_NATIVE_MAPPING"):
            self.report()

    def test_deduplicates_identical_receipts_and_quarantines_conflicts(self):
        item = self.packet("pitch-0", plan.CORE)
        for filename in ("first.json", "backup.json"):
            self.manifest(filename, "pitchapi", plan.SEASONS[0], [item])
        result = self.report()
        self.assertEqual(result["providers"]["pitchapi"]["uncovered_vs_audit_911"], 910)
        self.manifest("other-version.json", "pitchapi", plan.SEASONS[0],
                      [{**item, "payload_sha256": "b" * 64}])
        result = self.report(True)
        pitch = result["providers"]["pitchapi"]
        self.assertEqual(pitch["uncovered_vs_audit_911"], 911)
        self.assertTrue(pitch["conflicts_require_review"])
        self.assertIn("fixture-0", pitch["missing_audit_fixture_keys"])

    def test_never_assembles_a_packet_across_providers_or_revisions(self):
        self.manifest("pitch.json", "pitchapi", plan.SEASONS[0],
                      [self.packet("pitch-0", plan.CORE[:2])])
        self.manifest("soccer.json", "soccer-data", plan.SEASONS[0],
                      [self.packet("match_soccer0", plan.CORE[2:] + plan.CARDS)])
        self.manifest("unknown-period.json", "pitchapi", plan.SEASONS[1],
                      [self.packet("pitch-1", plan.CORE, verified=False)])
        result = self.report()
        for provider in plan.PROVIDERS:
            self.assertEqual(result["providers"][provider]["uncovered_vs_audit_911"], 911)
        self.assertEqual(result["cards_modeling"], "BLOCKED_DEFINITIONS_UNVERIFIED")
        self.assertEqual(result["soccer_data_estimates"]["pilot_seasons_mapped"], 3)

    def test_complete_cohort_only_advances_to_read_only_preflight(self):
        with patch.object(plan, "AUDIT_PACKAGES", 3):
            for i, season in enumerate(plan.SEASONS):
                self.manifest(f"pitch-{i}.json", "pitchapi", season,
                              [self.packet(f"pitch-{i}", plan.CORE)])
            result = self.report()
        self.assertEqual(result["candidate_provider"], "pitchapi")
        self.assertEqual(result["status"], "CANDIDATE_FOR_READ_ONLY_PREFLIGHT")
        self.assertFalse(result["soccer_data_estimates"]["pilot_scope_review_possible"])
        self.assertEqual(result["authorized_attempts"], 0)

    def test_cost_includes_pilot_and_phase_probe(self):
        self.assertEqual(plan.soccer_data_cost(0)["calls_before_failures"], 0)
        self.assertEqual(plan.soccer_data_cost(3)["calls_before_failures"], plan.PILOT_CAP)
        self.assertEqual(plan.soccer_data_cost(911)["calls_before_failures"], 963)
        self.assertEqual(plan.soccer_data_cost(1140)["calls_before_failures"], 1203)
        self.assertEqual(plan.soccer_data_cost(1140, 12)["calls_before_failures"], 1216)


if __name__ == "__main__":
    unittest.main()
