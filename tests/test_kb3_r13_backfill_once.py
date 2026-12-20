import base64
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import kb3_r13_backfill_once as r
from src.kb3_pit_ledger import canonical, hexdigest

NOW=datetime(2026,12,20,0,tzinfo=timezone.utc)
def rows():
    out=[]
    n=0
    for scope,count in sorted(r.COUNTS.items()):
        for _ in range(count):
            out.append({"scope":scope,"match_id":f"m_{n:06d}","home_id":"t_000001",
                        "away_id":"t_000002","kickoff_utc":"2026-12-01T10:00:00+00:00"})
            n+=1
    return out

def plan():
    return {"schema":"kb3-r13-predecessor-stats-once-v1","snapshot_as_of_utc":r.AS_OF,
            "preflight_sha256":r.PREFLIGHT_SHA,"a7_cohort_sha256":r.A7_SHA,
            "reuse_receipt_sha256":"a"*64,"max_http_attempts":173,"provider_operation":"matches.stats",
            "fixtures":rows()}

def payload(f):
    def period(name,v):
        return {"period":name,"groups":[{"items":[{"key":k,"format_type":"integer","home":v,"away":v}
                   for k in r.FIELDS]}]}
    return {"data":{"match_id":f.match_id,"home_team":{"id":f.home_id},
                    "away_team":{"id":f.away_id},"periods":[period("All",4),period("FirstHalf",2),period("SecondHalf",2)]}}
def env_for(p):
    raw=canonical(p)
    return {"GITHUB_REPOSITORY":r.transport.REPO,"GITHUB_REF":"refs/heads/main",
            "GITHUB_EVENT_NAME":"workflow_dispatch","GITHUB_RUN_ATTEMPT":"1",
            "GITHUB_ACTOR":r.transport.OWNER,"GITHUB_TRIGGERING_ACTOR":r.transport.OWNER,
            "GITHUB_SHA":"b"*40,"GITHUB_RUN_ID":"123","R13_PLAN_SHA256":hexdigest(raw),
            "R13_BACKFILL_INPUT_B64":base64.b64encode(raw).decode(),
            "R13_BACKFILL_APPROVAL":canonical(r.approval_for(raw,NOW)).decode(),
            "PITCHAPI_API_KEY":"test","GH_TOKEN":"token","ENG_PILOT_RECIPIENT":"test"}

class FakeRecipient:
    def __init__(self,*_): pass
    def encrypt(self,raw): return b"TESTSEALED:"+raw

class PlanTests(unittest.TestCase):
    def test_owner_verified_a7_pin(self):
        # Original UserLAnd R13_REUSE_PLAN_REVIEW_READY screenshot, 20.12 00:55.
        self.assertEqual(r.A7_SHA,"361855c828310808854042e92f7f93861d9ed85b7498990fd0652934806c7e26")
    def test_owner_verified_recipient_pin(self):
        # Actual GPG fingerprint displayed in UserLAnd at 18:39 after
        # successful local encryption/decryption; primary key, not subkey.
        self.assertEqual(r.RECIPIENT, "B61092025F60762543E2B8122E44BC8BA72A30EB")
        self.assertRegex(r.RECIPIENT, r"^[A-F0-9]{40}$")
        self.assertEqual(r.approval_for(canonical(plan()), NOW)["recipient_fingerprint"], r.RECIPIENT)
    def test_exact_scope(self): self.assertEqual(len(r.validate_plan(plan())),173)
    def test_wrong_count(self):
        p=plan(); p["fixtures"].pop()
        with self.assertRaises(ValueError): r.validate_plan(p)
    def test_eng_rejected(self):
        p=plan(); p["fixtures"][0]["scope"]="ENG"
        with self.assertRaises(ValueError): r.validate_plan(p)
    def test_duplicate(self):
        p=plan(); p["fixtures"][1]=p["fixtures"][0]
        with self.assertRaises(ValueError): r.validate_plan(p)
    def test_no_future(self):
        p=plan(); p["fixtures"][0]["kickoff_utc"]="2026-12-21T00:00:00Z"
        with self.assertRaises(ValueError): r.validate_plan(p)
    def test_endpoint_fixed(self):
        p=plan(); p["provider_operation"]="matches.shots"
        with self.assertRaises(ValueError): r.validate_plan(p)
    def test_approval_expired(self):
        raw=canonical(plan()); a=r.approval_for(raw,NOW)
        with self.assertRaises(ValueError): r.validate_approval(a,raw,NOW+timedelta(hours=3))
    def test_pin_mismatch(self):
        with self.assertRaisesRegex(ValueError,"PREFLIGHT_SHA_MISMATCH"):
            r.prepare_plan(b"{}",b"{}",b"{}")

class PreparationTests(unittest.TestCase):
    def make_inputs(self):
        missing=rows()
        n=1000
        private={}; candidates={}; a7rows=[]
        def mk(scope,mid,kickoff="2026-12-01T10:00:00+00:00"):
            return {"scope":scope,"match_id":f"m_{mid:06d}","home_id":"t_000001",
                    "away_id":"t_000002","kickoff_utc":kickoff}
        for scope in r.REUSED:
            absent=[x for x in missing if x["scope"]==scope]
            recovered=[mk(scope,n+i) for i in range(r.REUSED[scope])]
            n+=len(recovered)
            future=[mk(scope,n+i,"2026-12-21T00:00:00+00:00") for i in range(r.FUTURE[scope])]
            n+=len(future)
            a7rows.extend([dict(x,observed_at_utc="2026-12-02T00:00:00Z",
                    host={"created_at_utc":"2026-12-03T00:00:00Z"}) for x in recovered])
            private[scope]={"missing_predecessor_ids":[x["match_id"] for x in absent+recovered],
                "future_settlement_ids":[x["match_id"] for x in future],"unverified_predecessor_ids":[]}
            candidates[scope]={"uncovered_candidate_identities":absent,
                "a7_reusable_candidate_identities":recovered,"original_future_settlements":future,
                "identity_or_clock_review":[]}
        a7rows.extend([mk("BEL",i+100000) for i in range(7329-len(a7rows))])
        pre=canonical({"summary":{"status":"FEASIBILITY_ONLY_REVIEW_REQUIRED",
             "as_of_utc":r.AS_OF,"cache_commitment_sha256":r.CACHE_SHA},
             "private_missing_and_settlement_ids":private})
        a7=canonical({"split":{"TRAIN":a7rows}})
        reuse={"summary":{"schema":"kb3-r13-existing-data-reuse-v1","status":"REUSE_PLAN_REVIEW_REQUIRED",
              "source_receipt_sha256":hexdigest(pre),"a7_cohort_sha256":hexdigest(a7),
              "snapshot_as_of_utc":r.AS_OF,"missing_in_step17_and_a7":173,
              "a7_exact_identity_clock_matches":57,"a7_overlap_requires_review":0,
              "original_future_settlements_not_authorized":14,"provider_api_calls":0,
              "new_calls_authorized":0,"protected_eng_test_accessed":False,
              "production_changes":False,"fit_or_freeze_executed":False},
              "private_candidates":candidates}
        return pre,reuse,a7
    def test_prepare_exact_partition(self):
        pre,reuse,a7=self.make_inputs()
        with patch.object(r,"PREFLIGHT_SHA",hexdigest(pre)),patch.object(r,"A7_SHA",hexdigest(a7)):
            self.assertEqual(len(r.prepare_plan(pre,canonical(reuse),a7)["fixtures"]),173)
    def test_prepare_swapped_reused_denied(self):
        pre,reuse,a7=self.make_inputs()
        b=reuse["private_candidates"]["ESP"]
        b["uncovered_candidate_identities"][0],b["a7_reusable_candidate_identities"][0]=b["a7_reusable_candidate_identities"][0],b["uncovered_candidate_identities"][0]
        with patch.object(r,"PREFLIGHT_SHA",hexdigest(pre)),patch.object(r,"A7_SHA",hexdigest(a7)):
            with self.assertRaisesRegex(ValueError,"A7_REUSE_DRIFT"):
                r.prepare_plan(pre,canonical(reuse),a7)
    def test_prepare_extra_id_denied(self):
        pre,reuse,a7=self.make_inputs()
        reuse["private_candidates"]["ESP"]["uncovered_candidate_identities"][0]["match_id"]="m_999999"
        with patch.object(r,"PREFLIGHT_SHA",hexdigest(pre)),patch.object(r,"A7_SHA",hexdigest(a7)):
            with self.assertRaisesRegex(ValueError,"PARTITION_MISMATCH"):
                r.prepare_plan(pre,canonical(reuse),a7)

class CollectionTests(unittest.TestCase):
    def setUp(self): self.fixtures=r.validate_plan(plan())
    def test_exact_pairs(self):
        v,_=r.exact_pairs(payload(self.fixtures[0])["data"]);self.assertEqual(len(v),4)
    def test_all_only(self):
        d=payload(self.fixtures[0])["data"];d["periods"]=d["periods"][:1]
        self.assertEqual(r.exact_pairs(d)[0],{})
    def test_halves_disagree(self):
        d=payload(self.fixtures[0])["data"];d["periods"][0]["groups"][0]["items"][0]["home"]=5
        v,why=r.exact_pairs(d);self.assertNotIn("fouls",v);self.assertEqual(why["fouls"],"HALVES_DISAGREE")
    def test_429_no_retry(self):
        calls=[]
        def send(*a): calls.append(a);return 429,b""
        out=r.collect(self.fixtures[:3],"test",send,lambda:NOW,NOW+timedelta(hours=1),lambda _:None)
        self.assertEqual(len(calls),1);self.assertEqual(out[0]["state"],"http_error")
    def test_identity_mismatch_stops(self):
        calls=[]
        def send(*a):
            calls.append(a);return 200,canonical(payload(self.fixtures[1]))
        out=r.collect(self.fixtures[:3],"test",send,lambda:NOW,NOW+timedelta(hours=1),lambda _:None)
        self.assertEqual(len(calls),1);self.assertEqual(out[0]["state"],"unavailable_or_invalid")
    def test_no_repeat_and_full_cap(self):
        calls=[]
        byid={f.match_id:f for f in self.fixtures}
        def send(host,method,path,headers):
            self.assertEqual((host,method),("api.pitchapi.dev","GET"));calls.append(path)
            return 200,canonical(payload(byid[path.split("/")[3]]))
        out=r.collect(self.fixtures,"test",send,lambda:NOW,NOW+timedelta(hours=1),lambda _:None)
        self.assertEqual(len(calls),173);self.assertEqual(len(set(calls)),173)
        self.assertTrue(all(x["state"]=="observed" for x in out))
    def test_wrong_recipient_stops_before_reservation_and_provider(self):
        def wrong_recipient(*args):
            raise r.transport.PilotError("RECIPIENT_PUBLIC_KEY_MISMATCH")
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(ValueError, "RECIPIENT_PUBLIC_KEY_MISMATCH"):
                r.launch(env_for(plan()),lambda *a: self.fail("network"),wrong_recipient,lambda:NOW,Path(d)/"out.gpg")
    def test_reservation_denial_no_provider(self):
        calls=[]
        def send(*a): calls.append(a);return 422,b""
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(ValueError,"RESERVATION_DENIED"):
                r.launch(env_for(plan()),send,FakeRecipient,lambda:NOW,Path(d)/"out.gpg",lambda _:None)
        self.assertEqual(len(calls),1);self.assertEqual(calls[0][:2],("api.github.com","POST"))
    def test_partial_sealed(self):
        calls=[]
        def send(*a): calls.append(a);return (201,b"") if len(calls)==1 else (429,b"")
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"out.gpg"
            self.assertFalse(r.launch(env_for(plan()),send,FakeRecipient,lambda:NOW,path,lambda _:None))
            result=json.loads(path.read_bytes().removeprefix(b"TESTSEALED:"))
            self.assertEqual(result["attempts"],1);self.assertEqual(result["observed"],0)
    def test_rerun_blocked(self):
        env=env_for(plan()); env["GITHUB_RUN_ATTEMPT"]="2"
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(ValueError,"CONTEXT_DENIED"):
                r.launch(env,lambda *a: self.fail("network"),FakeRecipient,lambda:NOW,Path(d)/"out")
if __name__=="__main__":
    unittest.main()
