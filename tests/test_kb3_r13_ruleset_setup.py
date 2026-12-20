"""Offline regression for the exact owner-side GitHub tag ruleset verifier."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = (Path(__file__).resolve().parents[1] / "scripts/kb3_r13_backfill_userland.sh").read_text()
CODE = SCRIPT.split('gh api "repos/$repo/rulesets/$rule" | "$py" -c \'\n',1)[1].split("\n' \"$here/expected-rule.json\"",1)[0]
EXPECTED = {"name":"KB3 R13 predecessor reservation","target":"tag","enforcement":"active","bypass_actors":[],
            "conditions":{"ref_name":{"include":["refs/tags/kb3-r13-predecessors-20261220-reserved"],"exclude":[]}},
            "rules":[{"type":"update","parameters":{"update_allows_fetch_and_merge":False}},{"type":"deletion"}]}

class RulesetTests(unittest.TestCase):
    def run_rule(self, actual, passed):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"expected.json"; p.write_text(json.dumps(EXPECTED))
            r=subprocess.run([sys.executable,"-c",CODE,str(p)],input=json.dumps(actual),text=True,capture_output=True)
            self.assertEqual(r.returncode==0,passed,(r.stdout,r.stderr))
            if passed: self.assertIn("R13_RESERVATION_RULE_VERIFIED",r.stdout)
    def test_explicit_false(self): self.run_rule(copy.deepcopy(EXPECTED),True)
    def test_optional_parameters_omitted(self):
        actual=copy.deepcopy(EXPECTED); del actual["rules"][0]["parameters"]; self.run_rule(actual,True)
    def test_empty_parameters(self):
        actual=copy.deepcopy(EXPECTED); actual["rules"][0]["parameters"]={}; self.run_rule(actual,True)
    def test_true_rejected(self):
        actual=copy.deepcopy(EXPECTED); actual["rules"][0]["parameters"]["update_allows_fetch_and_merge"]=True; self.run_rule(actual,False)
    def test_no_bypass(self):
        actual=copy.deepcopy(EXPECTED); actual["bypass_actors"]=[{"actor_id":1}]; self.run_rule(actual,False)
    def test_no_missing_deletion(self):
        actual=copy.deepcopy(EXPECTED); actual["rules"].pop(); self.run_rule(actual,False)
    def test_inactive_rejected(self):
        actual=copy.deepcopy(EXPECTED); actual["enforcement"]="disabled"; self.run_rule(actual,False)
    def test_wrong_tag_rejected(self):
        actual=copy.deepcopy(EXPECTED); actual["conditions"]["ref_name"]["include"]=["refs/tags/*"]; self.run_rule(actual,False)
    def test_unknown_parameter_rejected(self):
        actual=copy.deepcopy(EXPECTED); actual["rules"][0]["parameters"]={"other":True}; self.run_rule(actual,False)
if __name__=="__main__": unittest.main()
