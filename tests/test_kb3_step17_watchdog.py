import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import tempfile
import unittest

from scripts.kb3_step17_watchdog import check, SCHEMA, ARTIFACT, SCOPES

class Step17WatchdogTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.now=datetime(2026,12,6,9,tzinfo=timezone.utc)
        self.run={"id":7,"head_branch":"main","event":"schedule",
                  "created_at":"2026-12-06T06:41:00Z","status":"completed","conclusion":"success"}
        self.art={"id":9,"name":ARTIFACT,"expired":False,"created_at":"2026-12-06T06:44:00Z",
                  "digest":"sha256:"+"a"*64}
        raw=b"synthetic ciphertext"
        sha=hashlib.sha256(raw).hexdigest()
        self.receipt={"schema":SCHEMA,"observed_at_utc":"2026-12-06T06:43:00Z",
                      "network_calls":31,"hard_limit_calls":33,"leagues":sorted(SCOPES),
                      "original_m0_modified":False,"protected_premier_league_TEST_2026_27_requested":False,
                      "encrypted_source_sha256":sha}
        (self.root/"XG_SOURCE.enc").write_bytes(raw)
        (self.root/"XG_SOURCE.manifest.json").write_text(json.dumps({"ciphertext_sha256":sha}))
        self.save()
    def save(self):
        (self.root/"XG_READINESS_RECEIPT.json").write_text(json.dumps(self.receipt))
    def status(self, runs=None, arts=None,state="active"):
        result=check(self.now,state,[self.run] if runs is None else runs,
                     {7:[self.art]} if arts is None else arts,self.root)
        self.assertEqual(result["provider_api_calls"],0)
        self.assertIs(result["dispatch_performed"],False)
        return result["status"]
    def test_available(self):
        self.assertEqual(self.status(),"SOURCE_AVAILABLE")
    def test_missing_and_disabled(self):
        self.assertEqual(self.status(runs=[]),"MISSING_RUN")
        self.assertEqual(self.status(state="disabled_manually"),"WORKFLOW_NOT_ACTIVE")
    def test_code_push_is_not_a_source_run(self):
        push = {**self.run, "id": 8, "event": "push"}
        self.assertEqual(self.status(runs=[push], arts={8: [self.art]}), "MISSING_RUN")
        self.run.update(status="in_progress", conclusion=None)
        self.assertEqual(self.status(runs=[push, self.run]), "RUN_ACTIVE")
    def test_later_manual_run_cannot_attest_an_earlier_capture(self):
        manual = {**self.run, "id": 8, "event": "workflow_dispatch",
                  "created_at": "2026-12-06T07:15:00Z"}
        artifact = {**self.art, "created_at": "2026-12-06T07:16:00Z"}
        self.assertEqual(self.status(runs=[manual], arts={8: [artifact]}), "NO_FRESH_SUCCESS_ARTIFACT")
    def test_active_failed_previous_day(self):
        self.run["status"]="in_progress"
        self.assertEqual(self.status(),"RUN_ACTIVE")
        self.run.update(status="completed",conclusion="failure")
        self.assertEqual(self.status(),"NO_SUCCESSFUL_RUN")
        self.run["created_at"]="2026-12-05T06:41:00Z"
        self.assertEqual(self.status(),"MISSING_RUN")
    def test_missing_or_old_artifact(self):
        self.assertEqual(self.status(arts={}),"NO_FRESH_SUCCESS_ARTIFACT")
        self.art["expired"]=True
        self.assertEqual(self.status(),"NO_FRESH_SUCCESS_ARTIFACT")
        self.art.update(expired=False,created_at="2026-12-06T06:42:00Z")
        self.assertEqual(self.status(),"NO_FRESH_SUCCESS_ARTIFACT")
    def test_ambiguous(self):
        self.assertEqual(self.status(arts={7:[self.art,{**self.art,"id":10}]}),"AMBIGUOUS_ARTIFACT")
    def test_receipt_integrity(self):
        self.receipt["network_calls"]=34
        self.save()
        self.assertEqual(self.status(),"RECEIPT_MISSING_OR_INVALID")
        self.receipt["network_calls"]=31
        self.save()
        (self.root/"XG_SOURCE.enc").write_bytes(b"changed")
        self.assertEqual(self.status(),"RECEIPT_MISSING_OR_INVALID")
    def test_receipt_stale(self):
        self.receipt["observed_at_utc"]="2026-12-05T06:43:00Z"
        self.save()
        self.assertEqual(self.status(),"RECEIPT_MISSING_OR_INVALID")
