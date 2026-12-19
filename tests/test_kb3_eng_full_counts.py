import base64
import hashlib
import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch
from datetime import timedelta

from scripts import kb3_eng_full_counts as full
from test_kb3_eng_pitchapi_pilot import NOW, COHORT, PLAN, stats


class FullCountsTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.root = Path(self.dir.name)
        self.cohort = full.json_bytes(dict(COHORT, match_count=1140))
        self.plan = full.json_bytes(dict(PLAN, cohort_sha256=full.digest(self.cohort)))
        for module, name, value in [(full, "COHORT_SHA", full.digest(self.cohort)),
                                    (full.pilot, "PLAN_SHA", full.digest(self.plan))]:
            p = patch.object(module, name, value)
            p.start()
            self.addCleanup(p.stop)
        p = patch("socket.getaddrinfo", side_effect=AssertionError("network prohibited"))
        p.start()
        self.addCleanup(p.stop)
        selected = [min((f for f in PLAN["matches"] if f["season"] == s),
                      key=lambda f:f["chronological_rank_in_season"]) for s in full.pilot.SEASONS]
        self.reuse = full.json_bytes({
            "phase":"shots_diagnostic", "plan_id":full.pilot.COHORT_ID,
            "plan_sha256":full.pilot.PLAN_SHA, "expected_matches":3,
            "attempted_http_requests":3, "validated_responses":3,
            "complete_all_four":3, "complete_both_sides_by_field":dict.fromkeys(full.pilot.FIELDS,3),
            "fixtures":[{"fixture":f["match_id"], "season":f["season"], "state":"observed",
                         "http_status":200, "observed_at_utc":NOW.isoformat(),
                         "fields":{k:{"home":0,"away":4} for k in full.pilot.FIELDS}} for f in selected]
        })
        self.packed = full.encode_input(self.cohort, self.reuse)
        self.approval = full.approval_for(self.packed,self.cohort,self.reuse,"A"*40,NOW)
        encoded = base64.b64encode(self.packed).decode()
        self.env = {
            "GITHUB_REPOSITORY":full.pilot.REPO,"GITHUB_REF":"refs/heads/main",
            "GITHUB_EVENT_NAME":"workflow_dispatch","GITHUB_RUN_ATTEMPT":"1",
            "GITHUB_ACTOR":full.pilot.OWNER,"GITHUB_TRIGGERING_ACTOR":full.pilot.OWNER,
            "GITHUB_SHA":"b"*40,"GH_TOKEN":"test-gh","PITCHAPI_API_KEY":"test-provider",
            "ENG_PILOT_PLAN_B64":base64.b64encode(self.plan).decode(),
            "ENG_PILOT_RECIPIENT":"test-public",
            "ENG_FULL_APPROVAL":json.dumps(self.approval)}
        for i in range(full.CHUNK_COUNT):
            self.env[f"ENG_FULL_INPUT_{i:02d}"]=encoded[i*full.CHUNK_SIZE:(i+1)*full.CHUNK_SIZE] or "."
        self.tags={full.pilot.MARKER,full.pilot.DIAGNOSTIC_MARKER}
        self.calls=[]
        self.status=200
        self.report=None

    def send(self,host,method,path,headers,body=None):
        if host=="api.github.com":
            self.assertEqual(headers["Authorization"],"Bearer test-gh")
            if method=="GET":
                ref="refs/"+path.split("/git/ref/")[1]
                return (200 if ref in self.tags else 404),b""
            ref=json.loads(body)["ref"]
            self.assertNotIn(ref,self.tags)
            self.tags.add(ref)
            return 201,b""
        self.assertEqual(host,"api.pitchapi.dev")
        self.assertEqual(method,"GET")
        self.assertEqual(headers["X-API-KEY"],"test-provider")
        self.assertNotIn("Authorization",headers)
        self.assertRegex(path,r"^/v1/matches/m_[0-9]{6}/stats$")
        self.calls.append(path.split("/")[3])
        return self.status,stats(self.calls[-1])

    def recipient(self,directory,key,fingerprint):
        self.assertEqual((key,fingerprint),(b"test-public","A"*40))
        return self

    def encrypt(self,raw):
        self.report=json.loads(raw)
        self.assertNotIn("test-provider",raw.decode())
        return b"ciphertext sample"

    def launch(self,i):
        return full.launch(i,self.env,self.send,self.recipient,lambda:NOW,
                           self.root/f"batch{i}.gpg",wait=lambda _:None)

    def test_partition(self):
        by_id,reused,batches=full.inputs(self.plan,self.cohort,self.reuse)
        ids=[f["match_id"] for b in batches for f in b]
        self.assertEqual([len(b) for b in batches],[190]*5+[187])
        self.assertEqual(len(ids),len(set(ids)))
        self.assertEqual(set(ids)|set(reused),set(by_id))
        self.assertFalse(set(ids)&set(reused))

    def test_pins_and_reuse(self):
        for bad in [b"{}",full.json_bytes(dict(json.loads(self.reuse),complete_all_four=2))]:
            with self.assertRaises((ValueError,KeyError)):
                full.inputs(self.plan,self.cohort,bad)
        with self.assertRaises(ValueError):
            full.inputs(self.plan,self.cohort+b" ",self.reuse)

    def test_pack_and_approval(self):
        self.assertEqual(full.decode_input(self.packed),(self.cohort,self.reuse))
        for k,v in [("max_additional_http_attempts",1138),("route","GET_SHOTS"),
                    ("cost_policy","unknown"),("expires_utc",NOW.isoformat()),
                    ("cohort_sha256","0"*64)]:
            with self.assertRaises(ValueError):
                full.verify_approval(json.dumps(dict(self.approval,**{k:v})),
                    self.packed,self.cohort,self.reuse,NOW)

    def test_all_batches_exactly_1137(self):
        _,reused,batches=full.inputs(self.plan,self.cohort,self.reuse)
        for i,b in enumerate(batches):
            self.assertTrue(self.launch(i))
            self.assertEqual(self.report["complete_all_four"],len(b))
            (self.root/f"eng-full-batch-{i:02d}.json").write_bytes(full.json_bytes(self.report))
        self.assertEqual(self.calls,[f["match_id"] for b in batches for f in b])
        self.assertEqual(len(self.calls),1137)
        self.assertFalse(set(self.calls)&set(reused))
        for i in range(6):
            (self.root/f"batch{i}.gpg").unlink()
            with self.assertRaisesRegex(ValueError,"FULL_BATCH_ALREADY_RESERVED"):
                self.launch(i)
        self.assertEqual(len(self.calls),1137)
        for name,value in [("plan",self.plan),("cohort",self.cohort),("reuse",self.reuse)]:
            (self.root/name).write_bytes(value)
        full.combine(self.root/"plan",self.root/"cohort",self.root/"reuse",self.root,self.root/"combined")
        r=json.loads((self.root/"combined").read_bytes())
        self.assertEqual(r["complete_all_four"],1140)
        self.assertEqual(r["additional_attempts"],1137)
        self.assertFalse(r["training_allowed"])

    def test_http_failure_stops_and_seals(self):
        self.status=429
        self.assertFalse(self.launch(0))
        self.assertEqual(len(self.calls),1)
        self.assertEqual(self.report["validated_responses"],0)
        self.assertTrue((self.root/"batch0.gpg").exists())

    def test_out_of_order_blocked(self):
        with self.assertRaisesRegex(ValueError,"FULL_PRIOR_RESERVATION_MISSING"):
            self.launch(1)
        self.assertEqual(self.calls,[])

    def test_rerun_blocked(self):
        self.env["GITHUB_RUN_ATTEMPT"]="2"
        with self.assertRaisesRegex(ValueError,"FULL_WORKFLOW_CONTEXT_INVALID"):
            self.launch(0)
        self.assertEqual(self.calls,[])

    def test_expired_before_request(self):
        self.env["ENG_FULL_APPROVAL"]=json.dumps(dict(self.approval,expires_utc=NOW.isoformat()))
        with self.assertRaisesRegex(ValueError,"FULL_APPROVAL_EXPIRED"):
            self.launch(0)
        self.assertEqual(self.calls,[])

    def test_deadline(self):
        _,_,batches=full.inputs(self.plan,self.cohort,self.reuse)
        self.assertEqual(full.collect_batch(batches[0],"test",self.send,lambda:NOW,
                            NOW+timedelta(seconds=10),wait=lambda _:None),([],0))


if __name__=="__main__":
    unittest.main()
