"""Synthetic tests only. No provider, real fixtures or protected TEST rows."""
from dataclasses import asdict, replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from src.kb3_p2_native_forward import NativeResearch, NativeLedger, ORIGIN, FIELDS
from src.kb3_p2_count_research import Observation, digest
from src.kb3_p2_source_contract import Fixture, HostProof, Source


class NativeForwardTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.proofs={}
        self.report={"schema":"kb3-p2-native-retro-fit-v1","owner_policy":"2026-12-03",
            "source":"PITCHAPI_NATIVE_COUNTS","research_only":True,"retrospective_only":True,
            "bookmaker_compatibility_proven":False,"historical_pit_proven":False,
            "settlement_eligible":False,"odds":None,"roi":None,"cohort_sha256":"a"*64,
            "split_counts":{"RETRO_TRAIN":5130,"RETRO_VALIDATION":1099,"RETRO_EVALUATION":1100},
            "fits":[{"scope":"POL","native_field":f,"side":"total","train_n":100,
                    "parameters":{"mean":10.0,"negative_binomial_shape":5.0,
                    "negative_binomial_poisson_limit":False}} for f in FIELDS]}
        self.prove("fit",self.report,"2026-12-04T08:00:00Z")
        self.r=NativeResearch(self.report,report_reference="fit",resolve_proof=self.proofs.get)
        self.fixture=Fixture("POL","m_123456","t_123456","t_123457","2026-12-10T18:00:00Z","scheduled")
        self.prove("schedule",asdict(self.fixture),"2026-12-10T12:00:00Z")
        self.ledger=NativeLedger(Path(self.tmp.name)/"native.sqlite",self.r)

    def prove(self,ref,body,at):
        self.proofs[ref]=HostProof(ref,at,digest(body))
        return self.proofs[ref]

    def freeze(self,**kw):
        opts={"captured_at_utc":"2026-12-10T13:00:00Z","code_sha":"a"*40,"schedule_reference":"schedule"}
        opts.update(kw)
        return self.r.freeze(self.fixture,"corners","9.5",**opts)["value"]

    def result(self,*,extra=False,bad_sum=False,bad_side=False):
        fixture=replace(self.fixture,status="finished")
        def period(label,scale):
            return {"period":label,"groups":[{"items":[
                {"key":f,"home":3*scale,"away":3*scale,"format_type":"integer"} for f in FIELDS]}]}
        data={"match_id":fixture.match_id,"home_team":{"id":fixture.home_id},
              "away_team":{"id":fixture.away_id},"periods":[period("All",2),
                  period("FirstHalf",1),period("SecondHalf",1)]}
        if extra: data["periods"].append(period("FirstExtraHalf",1))
        if bad_sum: data["periods"][0]["groups"][0]["items"][0]["home"]+=1
        if bad_side: data["away_team"]["id"]="t_999999"
        host=self.prove("result",data,"2026-12-10T22:00:00Z")
        return Observation(fixture,Source(data,"2026-12-10T21:30:00Z",digest(data),host=host))

    def append(self):
        f=self.freeze()
        self.prove("freeze",f,"2026-12-10T13:05:00Z")
        return f,self.ledger.append_freeze(f,host_reference="freeze")

    def test_native_freeze_settlement_audit_and_duplicate(self):
        f,fid=self.append()
        self.assertEqual(f["origin"],ORIGIN)
        self.assertFalse(f["bookmaker_compatibility_proven"])
        self.assertIsNone(f["odds"])
        self.assertEqual(self.ledger.report()["value"][0]["pending_unique_matches"],1)
        result=self.result()
        s=self.ledger.append_settlement(fid,result=result,evaluated_at_utc="2026-12-10T23:00:00Z")["value"]
        self.assertEqual(s["count"],12)
        self.assertEqual(s["outcome"],"WIN")
        audit=self.ledger.report()["value"][0]
        self.assertEqual(audit["unique_matches"],1)
        self.assertEqual(audit["pending_unique_matches"],0)
        self.assertIsNotNone(audit["models"]["poisson"]["brier"])
        with self.assertRaisesRegex(ValueError,"DUPLICATE_COUNT_SETTLEMENT"):
            self.ledger.append_settlement(fid,result=result,evaluated_at_utc="2026-12-10T23:00:00Z")

    def test_missing_model_schedule_or_late_freeze_rejected(self):
        with self.assertRaisesRegex(ValueError,"NATIVE_SCHEDULE_HOST_PROOF_REQUIRED"):
            self.freeze(schedule_reference="missing")
        with self.assertRaisesRegex(ValueError,"COUNT_FREEZE_AT_OR_AFTER_CUTOFF"):
            self.freeze(captured_at_utc="2026-12-10T16:30:00Z")
        del self.proofs["fit"]
        with self.assertRaisesRegex(ValueError,"NATIVE_A7_HOST_PROOF_REQUIRED"):
            self.freeze()

    def test_missing_or_late_publication_and_fit_tampering(self):
        f=self.freeze()
        with self.assertRaisesRegex(ValueError,"COUNT_FREEZE_HOST_MISSING_OR_OUTSIDE_CUTOFF"):
            self.ledger.append_freeze(f,host_reference="absent")
        self.prove("late",f,"2026-12-10T16:30:00Z")
        with self.assertRaisesRegex(ValueError,"COUNT_FREEZE_HOST_MISSING_OR_OUTSIDE_CUTOFF"):
            self.ledger.append_freeze(f,host_reference="late")
        f["training_unique_matches"]=999
        f["freeze_sha256"]=digest({k:v for k,v in f.items() if k!="freeze_sha256"})
        self.prove("changed",f,"2026-12-10T13:05:00Z")
        with self.assertRaisesRegex(ValueError,"NATIVE_FREEZE_FIT_DRIFT"):
            self.ledger.append_freeze(f,host_reference="changed")

    def test_result_exceptions_remain_pending(self):
        _,fid=self.append()
        for opts,reason in [({"extra":True},"NATIVE_RESULT_PERIODS_NOT_EXACT"),
                           ({"bad_sum":True},"NATIVE_RESULT_HALVES_DISAGREE"),
                           ({"bad_side":True},"NATIVE_TEAM_SIDE_MISMATCH")]:
            result=self.ledger.append_settlement(fid,result=self.result(**opts),
                evaluated_at_utc="2026-12-10T23:00:00Z")
            self.assertIsNone(result["value"])
            self.assertEqual(result["reason"],reason)
        self.assertEqual(self.ledger.report()["value"][0]["pending_unique_matches"],1)

    def test_calibration_threshold_and_no_auto_activation(self):
        _,fid=self.append()
        self.ledger.append_settlement(fid,result=self.result(),evaluated_at_utc="2026-12-10T23:00:00Z")
        c=self.ledger.calibration(scope="POL",field="corners",line="9.5",model="poisson",
            cutoff_utc="2026-12-11T00:00:00Z",review_utc="2026-12-12T00:00:00Z")
        self.assertEqual(c["train_unique_matches"],1)
        self.assertEqual(c["evaluation_unique_matches"],0)
        self.assertFalse(c["auto_activation"])
        self.assertIsNone(c["value"])

    def test_reject_operator_and_non_native_report(self):
        with self.assertRaisesRegex(ValueError,"NATIVE_RESEARCH_LINE_OR_IDENTITY_INVALID"):
            self.r.definition(replace(self.r.market("corners","9.5"),operator="Superbet"))
        with self.assertRaisesRegex(ValueError,"NATIVE_RESEARCH_LINE_OR_IDENTITY_INVALID"):
            self.r.definition(self.r.market("corners","9.0"))
        with self.assertRaisesRegex(ValueError,"NATIVE_A7_REPORT_REQUIRED"):
            NativeResearch({**self.report,"settlement_eligible":True},report_reference="fit",
                           resolve_proof=self.proofs.get)
