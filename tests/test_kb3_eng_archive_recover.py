import contextlib
from datetime import datetime, timedelta, timezone
import io
import json
from pathlib import Path
import tempfile
import unittest

from scripts import kb3_eng_archive_recover as recovery
from scripts import kb3_eng_soccer_collect as collect
from scripts.kb3_eng_archive_plan import CORE, SEASONS, Blocked


def put(root, name, doc):
    raw = recovery.encoded(doc)
    (root / name).write_bytes(raw)
    return recovery.sha256(raw)


def inputs():
    fixtures = []
    required = []
    exports = {}
    catalog = []
    for i, season in enumerate(SEASONS):
        start = datetime(int(season[:4]), 8, 1, tzinfo=timezone.utc)
        block = [
            {"id": f"eng_{i}_{j}", "season": season,
             "kickoff_utc": (start + timedelta(hours=j)).isoformat(),
             "home": "canonical_home", "away": "canonical_away"}
            for j in range((304, 304, 303)[i])
        ]
        fixtures += block
        required += [row["id"] for row in block]
        catalog.append({"season": season, "season_id": f"season_{i}", "covered_team_stats": 380})
        for provider in ("pitchapi", "soccer-data"):
            key = {name: block[0][name] for name in ("id", "kickoff_utc", "home", "away")}
            packet = {"native_id": f"pitch_{i}", "payload_sha256": "a" * 64,
                      "verified_90m": True, "both_sides_fields": list(CORE)}
            if provider == "soccer-data":
                key.update(native_id=f"match_{i}", competition_id="competition_eng",
                           season_id=f"season_{i}", home_team_id="team_home",
                           away_team_id="team_away")
            else:
                key["native_id"] = packet["native_id"]
            exports[f"{provider}-{i}.json"] = (
                "archive", {"schema": 1, "league": "ENG", "provider": provider,
                            "season": season, "mappings": [key],
                            "packets": [packet] if i == 0 and provider == "pitchapi" else []},
            )
    extra = {**fixtures[0], "id": "extra", "home": "extra_home"}
    exports.update({
        "audit.json": ("audit", {"schema": 1, "league": "ENG", "audit_reference": "completed-audit",
                                 "required_ids": required[::-1]}),
        "fixtures.json": ("fixtures", {"schema": 1, "league": "ENG", "fixtures": fixtures + [extra]}),
        "catalog.json": ("soccer_catalog", {"schema": 1, "league": "ENG",
                                          "competition_id": "competition_eng", "coverage": catalog}),
    })
    return exports


def staging(root, exports):
    sources = [{"kind": kind, "file": name, "sha256": put(root, name, doc),
                "provenance": "reviewed-copy", "record_disjoint": True}
               for name, (kind, doc) in exports.items()]
    return put(root, recovery.PROOF_FILE, {
        "schema": 1, "league": "ENG", "seasons": list(SEASONS),
        "protected_scope": recovery.PROTECTED, "review_reference": "independent-review",
        "method": "CUSTODIAN_VERIFIED_RECORD_AND_NATIVE_ID_EXCLUSION", "sources": sources,
    })


class RecoveryTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.exports = inputs()

    def recover(self):
        return recovery.recover(self.root, staging(self.root, self.exports))

    def test_exact_membership_and_repeatable_private_candidate(self):
        pin = staging(self.root, self.exports)
        result = recovery.recover(self.root, pin)
        original = self.exports["audit.json"][1]["required_ids"]
        self.assertEqual(result["required_fixture_ids"], sorted(original))
        self.assertFalse(next(f for f in result["fixtures"] if f["id"] == "extra")["required_by_audit"])
        raw = recovery.encoded(result)
        recovery.save_candidate(self.root, raw)
        recovery.save_candidate(self.root, raw)
        self.assertEqual((self.root / recovery.MANIFEST_FILE).stat().st_mode & 0o777, 0o600)
        self.assertFalse((self.root / "allowlist.json").exists())
        accepted = collect.reviewed_manifest(self.root, pin, recovery.sha256(raw))
        requests, _ = collect.make_plan(accepted, recovery.sha256(raw))
        self.assertEqual([r.fixture.match_id for r in requests], ["match_0", "match_0",
                                                                "match_1", "match_1",
                                                                "match_2", "match_2"])
        report = recovery.coverage_report(result)
        self.assertEqual(report["providers"]["pitchapi"]["uncovered_vs_audit_911"], 910)
        self.assertEqual(report["providers"]["soccer-data"]["uncovered_vs_audit_911"], 911)
        with self.assertRaisesRegex(Blocked, "METADATA_SHA_MISMATCH"):
            recovery.save_candidate(self.root, b"{}")

    def test_duplicate_or_unknown_audit_key_blocks_even_with_911_rows(self):
        required = self.exports["audit.json"][1]["required_ids"]
        original = required[0]
        required[0] = required[1]
        with self.assertRaisesRegex(Blocked, "EXACT_911_AUDIT_KEYS_REQUIRED"):
            self.recover()
        required[0] = "unknown"
        with self.assertRaisesRegex(Blocked, "AUDITED_FIXTURE_KEY_MISSING"):
            self.recover()
        required[0] = original

    def test_conflicting_crosswalk_and_protected_date_are_rejected(self):
        row = self.exports["soccer-data-0.json"][1]["mappings"][0]
        row["home"] = "other"
        with self.assertRaisesRegex(Blocked, "ARCHIVE_FIXTURE_IDENTITY_MISMATCH"):
            self.recover()
        row["home"] = "canonical_home"
        self.exports["fixtures.json"][1]["fixtures"][0]["kickoff_utc"] = "2026-08-01T00:00:00Z"
        with self.assertRaisesRegex(Blocked, "KICKOFF_OUTSIDE_HISTORICAL_SEASON"):
            self.recover()

    def test_proof_binding_and_per_record_attestation_before_sources(self):
        pin = staging(self.root, self.exports)
        proof = json.loads((self.root / recovery.PROOF_FILE).read_bytes())
        proof["sources"][-1]["record_disjoint"] = False
        changed = put(self.root, recovery.PROOF_FILE, proof)
        (self.root / "fixtures.json").unlink()
        with self.assertRaisesRegex(Blocked, "METADATA_SHA_MISMATCH"):
            recovery.recover(self.root, pin)
        with self.assertRaisesRegex(Blocked, "SOURCE_SCOPE_NOT_APPROVED"):
            recovery.recover(self.root, changed)

    def test_missing_local_evidence_cli_does_not_create_candidate(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = recovery.main(("--root", str(self.root), "--proof-sha256", "a" * 64,
                                  "--write-candidate"))
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out.getvalue())["status"], "ENG_SCOPE_EVIDENCE_FILE_MISSING")
        self.assertFalse((self.root / recovery.MANIFEST_FILE).exists())


if __name__ == "__main__":
    unittest.main()
