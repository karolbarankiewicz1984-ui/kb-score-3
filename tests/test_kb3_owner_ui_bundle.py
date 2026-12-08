import json
from pathlib import Path
import tempfile
import unittest
from scripts.kb3_owner_ui_bundle import pack, private_path, ROOT

class OwnerBundleTest(unittest.TestCase):
    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            report=root/"report.json"
            audit=root/"audit.json"
            teams=root/"teams.json"
            out=root/"bundle.json"
            report.write_text(json.dumps({"schema":"kb3-owner-forecast-report-v1","rows":[]}))
            audit.write_text(json.dumps({"schema":"kb3-readonly-holdout-weekly-research-v1"}))
            teams.write_text(json.dumps({"schema":"kb3-owner-team-map-v1","teams":[]}))
            pack(report,out,audit,teams)
            data=json.loads(out.read_text())
            self.assertEqual(data["schema"],"kb3-owner-bundle-v1")
            self.assertEqual(data["report"]["rows"],[])
            self.assertEqual(data["team_map"]["teams"],[])
            self.assertEqual(data["audit"]["schema"],"kb3-readonly-holdout-weekly-research-v1")
            with self.assertRaises(ValueError): pack(report,report)
            before=out.read_bytes()
            audit.write_text("{}")
            with self.assertRaises(ValueError): pack(report,out,audit)
            self.assertEqual(out.read_bytes(),before)
    def test_no_repo_path(self):
        with self.assertRaises(ValueError): private_path(ROOT/"private.json")
