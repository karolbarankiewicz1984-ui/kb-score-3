import json
from datetime import datetime, timedelta, timezone
from dataclasses import asdict,replace
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, MagicMock
import zipfile

from scripts import kb3_r13_shadow_cycle as c
from scripts import kb3_r13_shadow_start as shadow
from src.kb3_p2_count_research import Market, Observation, digest, fixture_identity
from src.kb3_p2_source_contract import Fixture, HostProof, Source
from src.kb3_pit_ledger import canonical, hexdigest

AT=datetime(2026,12,20,10,tzinfo=timezone.utc)
TARGET=Fixture("ESP","m_000999","t_000001","t_000002",(AT+timedelta(hours=4)).isoformat(),"scheduled")
START=AT-timedelta(hours=1)
REVIEW=AT+timedelta(days=119)
FIT={"candidate":"poisson_last15","window":15,"line":"24.5","n":312,"train_ids_sha256":"e"*64,
     "controls":["empirical","static_poisson","poisson_last10"],"role_means":[12.,10.],"empirical_over":.4,
     "parameters":{"mean":22.,"negative_binomial_shape":5.,"negative_binomial_poisson_limit":False}}
MANIFEST=shadow.protocol({"train":{"ESP":{"fouls":FIT}},"index":{}},c.FORECAST_CODE,START)
PROOF=HostProof("ref",(START-timedelta(minutes=1)).isoformat(),digest(MANIFEST))
MARKET=Market(shadow.ORIGIN,digest(MANIFEST),"fouls","fouls","total","24.5","OVER",shadow.PERIOD)

def sample():
    past=[Fixture("ESP",f"m_{i:06d}","t_000001","t_000002",(AT-timedelta(days=20-i)).isoformat(),"finished") for i in range(15)]
    hist=[[{"fixture":fixture_identity(f),"for_against":[12,10] if side==0 else [10,12],"sources":[{"kind":"test"}]} for f in past] for side in range(2)]
    return {"schema":"kb3-r13-shadow-freeze-v1","fixture":fixture_identity(TARGET),"market":asdict(MARKET),"source_as_of_utc":AT.isoformat(),
            "captured_at_utc":(AT+timedelta(seconds=5)).isoformat(),"code_sha":c.FORECAST_CODE,"protocol_host":asdict(PROOF),
            "index":{"host_created_at_utc":(AT-timedelta(hours=1)).isoformat()},"schedule_host":{"created_at_utc":(AT-timedelta(hours=1)).isoformat()},
            "history":hist,"train_ids_sha256":FIT["train_ids_sha256"],"research_only":True,"odds":None,"probabilities":shadow.forecasts(FIT,hist,MARKET)}

def observation(kick=None,observed=None,host=None):
    f=replace(TARGET,status="finished",kickoff_utc=kick or TARGET.kickoff_utc)
    observed=observed or AT+timedelta(hours=8);host=host or observed+timedelta(minutes=1)
    return Observation(f,Source({},observed.isoformat(),"d"*64,host=HostProof("source",host.isoformat(),"d"*64)))

class SnapshotTests(unittest.TestCase):
    def test_exact_snapshot(self):
        b=sample();self.assertEqual(c.check_snapshot(b,shadow.slot(b),MANIFEST,PROOF),(TARGET,MARKET))
    def test_changed_probability(self):
        b=sample();b["probabilities"]["empirical"]["p_win"]=.9
        with self.assertRaisesRegex(ValueError,"FORECAST_DRIFT"):c.check_snapshot(b,shadow.slot(b),MANIFEST,PROOF)
    def test_late_capture(self):
        b=sample();b["captured_at_utc"]=(AT+timedelta(hours=2)).isoformat()
        with self.assertRaisesRegex(ValueError,"CAPTURE_CLOCK"):c.check_snapshot(b,shadow.slot(b),MANIFEST,PROOF)
    def test_wrong_protocol(self):
        b=sample();b["protocol_host"]["payload_sha256"]="0"*64
        with self.assertRaisesRegex(ValueError,"SNAPSHOT_SCOPE"):c.check_snapshot(b,shadow.slot(b),MANIFEST,PROOF)
    def test_wrong_history_order(self):
        b=sample();b["history"][0].reverse()
        with self.assertRaisesRegex(ValueError,"HISTORY"):c.check_snapshot(b,shadow.slot(b),MANIFEST,PROOF)
    def test_archive_hash_and_clock(self):
        with tempfile.TemporaryDirectory() as d:
            state=Path(d);root=state/"host-archives";root.mkdir();pin="a"*64
            path=root/"123.zip"
            proof=HostProof("github-native-commitment:123:"+pin,AT.isoformat(),pin)
            with zipfile.ZipFile(path,"w") as z:z.writestr("commitments.json",canonical([pin]))
            meta={"artifact_id":123,"host_created_at_utc":AT.isoformat(),"artifact_sha256":hexdigest(path.read_bytes())}
            (root/"123.json").write_bytes(canonical(meta));store=MagicMock();store.get.return_value=proof
            self.assertEqual(c.archive_proof(state,proof,store),proof)
            path.write_bytes(b"corrupt")
            with self.assertRaisesRegex(ValueError,"ARCHIVE_DRIFT"):c.archive_proof(state,proof,store)

class ResultTests(unittest.TestCase):
    def resolve(self,obs,now=AT+timedelta(hours=9),current=None,review=REVIEW):
        return c.resolve_result(sample(),obs,current,object(),now,review)
    def test_maturity_clock(self):self.assertEqual(self.resolve([observation()],now=AT+timedelta(hours=7))[1],"NOT_MATURE")
    def test_missing_result(self):self.assertEqual(self.resolve([])[1],"MISSING_RESULT_IN_CACHE")
    def test_rescheduled(self):
        self.assertEqual(self.resolve([observation(kick=(AT+timedelta(hours=5)).isoformat())])[1],"IDENTITY_OR_KICKOFF_CHANGED")
    def test_current_catalog_drift(self):
        self.assertEqual(self.resolve([observation()],current=replace(TARGET,away_id="t_000003"))[1],"IDENTITY_OR_KICKOFF_CHANGED")
    def test_result_early_or_after_review(self):
        self.assertEqual(self.resolve([observation(observed=AT+timedelta(hours=6))])[1],"NO_MATURE_ATTESTED_RESULT")
        self.assertEqual(self.resolve([observation()],review=AT+timedelta(hours=7,minutes=30))[1],"NO_MATURE_ATTESTED_RESULT")
    def test_conflict_blocks(self):
        with patch.object(c,"native_pair_checker",return_value=lambda *_:"PREDECESSOR_PERIOD_OR_FIELD_UNVERIFIED_OR_CONFLICTING"):
            self.assertIn("CONFLICTING",self.resolve([observation()])[1])
    def test_valid_result(self):
        with patch.object(c,"native_pair_checker",return_value=lambda *_:None),patch.object(shadow,"predecessor_pair",return_value=((15,10),[{"source":"proof"}])):
            data,reason=self.resolve([observation()],current=replace(TARGET,status="finished"))
        self.assertIsNone(reason);self.assertEqual(data["total"],25);self.assertEqual(data["outcome"],"WIN")
        self.assertEqual(self.resolve([observation()],current=TARGET)[1],"CURRENT_STATUS_CONFLICT")
    def test_append_once_and_correction_flag(self):
        b=sample();key=shadow.slot(b);frozen={key:{"snapshot":b,"snapshot_sha256":digest(b)}}
        data={"counts":{"home":15,"away":10},"total":25,"outcome":"WIN","source_evidence":[{"source":"proof"}]}
        def write_once(path,row):
            path.parent.mkdir(exist_ok=True,parents=True)
            with path.open("xb") as f:f.write(canonical(row))
        with tempfile.TemporaryDirectory() as d,patch.object(c,"resolve_result",return_value=(data,None)) as resolver:
            state=Path(d);now=AT+timedelta(hours=9)
            totals,_,_,new=c.reconcile(state,frozen,MANIFEST,{}, {},None,now,write_once)
            self.assertEqual((totals["SETTLED"],new),(1,1))
            file=state/"settled"/(key+".json");before=file.read_bytes()
            self.assertEqual(c.reconcile(state,frozen,MANIFEST,{}, {},None,now,write_once)[3],0)
            resolver.return_value=({**data,"total":24,"outcome":"LOSS","counts":{"home":14,"away":10}},None)
            self.assertEqual(c.reconcile(state,frozen,MANIFEST,{}, {},None,now,write_once)[0]["SETTLED_REVIEW_REQUIRED"],1)
            self.assertEqual(file.read_bytes(),before)

if __name__=="__main__":unittest.main()
