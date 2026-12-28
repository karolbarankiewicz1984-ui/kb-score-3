from datetime import datetime, timedelta, timezone
from dataclasses import replace
from pathlib import Path
import json
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from scripts import kb3_r13_protocol_intake as p
from src.kb3_p2_source_contract import Fixture
from src.kb3_pit_ledger import canonical,hexdigest

class IndexTests(unittest.TestCase):
    def make(self,scope="GER"):
        rows=[]
        for year in (2025,2026):
            teams=[f"t_{i:06d}" for i in range(p.TEAM_COUNTS[scope])]
            for a in teams:
                for b in teams:
                    if a!=b:
                        rows.append(Fixture(scope,f"m_{len(rows):06d}",a,b,
                            datetime(year,8,1,tzinfo=timezone.utc).isoformat(),"scheduled"))
        return rows
    def test_exact_round_robin(self):
        self.assertTrue(p.structural_index(self.make(),"GER")["structurally_complete"])
    def test_count_is_not_proof(self):
        rows=self.make()
        rows[-1]=replace(rows[-2],match_id=rows[-1].match_id)
        self.assertFalse(p.structural_index(rows,"GER")["structurally_complete"])
    def test_missing_one(self):
        self.assertFalse(p.structural_index(self.make()[:-1],"GER")["structurally_complete"])
    def test_extra_season_blocks(self):
        rows=self.make()
        rows.append(replace(rows[0],kickoff_utc="2027-08-01T10:00:00Z",match_id="m_900000"))
        self.assertFalse(p.structural_index(rows,"GER")["structurally_complete"])

class TrainTests(unittest.TestCase):
    def test_esp_exact_selector_rebuild_train_and_warmup_only(self):
        with tempfile.TemporaryDirectory() as d:
            db=Path(d)/"source.sqlite"
            conn=sqlite3.connect(db)
            conn.execute("CREATE TABLE finished_fixture_index (scope,match_id,season,kickoff_utc,home_team_id,away_team_id)")
            conn.execute("CREATE TABLE observations (scope,match_id,season,kickoff_utc,home_team_id,away_team_id,source_observed_at_utc,stat_items_json,stats_payload_sha256,research_only)")
            teams=[f"t_{i:06d}" for i in range(20)]
            a7=[]; mid=0
            counts={"fouls":{"home":13,"away":10},"total_shots":{"home":15,"away":11},
                    "ShotsOnTarget":{"home":5,"away":4}}
            items=[{"key":k,**v} for k,v in counts.items()]
            train_ids=[]
            for year in (2023,2024):
                time=datetime(year,8,1,tzinfo=timezone.utc)
                for a in teams:
                    for b in teams:
                        if a==b: continue
                        x=f"m_{mid:06d}";mid+=1
                        season=f"{year}/{year+1}"
                        at=time.isoformat(); obs=(time+timedelta(days=1)).isoformat()
                        conn.execute("INSERT INTO finished_fixture_index VALUES (?,?,?,?,?,?)",("ESP",x,season,at,a,b))
                        conn.execute("INSERT INTO observations VALUES (?,?,?,?,?,?,?,?,?,?)",("ESP",x,season,at,a,b,obs,json.dumps(items),"a"*64,1))
                        a7.append({"scope":"ESP","match_id":x,"kickoff_utc":at,"home_id":a,"away_id":b,
                                   "observed_at_utc":obs,"payload_sha256":"a"*64,"values":counts})
                        if year==2024: train_ids.append(x)
                        time+=timedelta(hours=12)
            # Inaccessible to the TRAIN selector: invalid later-season row.
            conn.execute("INSERT INTO finished_fixture_index VALUES (?,?,?,?,?,?)",("ESP","later","2025/2026","invalid","a","a"))
            conn.commit();conn.close()
            with patch.object(p,"DB_SHA",p.file_sha(db)):
                samples=p.esp_train_only(db,a7)
            self.assertEqual(list(samples),list(counts))
            self.assertEqual([x for x,_ in samples["fouls"]],train_ids)
            self.assertEqual(samples["fouls"][0][1],(13,10))
    def make(self,d,scope="GER",bad=None):
        path=Path(d)/"test";path.mkdir()
        n=p.PINS[scope][2]
        pre={"scope":scope,"status":"READY_FOR_REVIEW","source_sha256":p.DB_SHA,
             "candidate_fields":[f for f,_,_ in p.CANDIDATES[scope]],
             "a7":{"private_cohort_sha256":"a","receipt_sha256":"b"},
             "phases":{"TRAIN":{"fields":{f:{"common_n":n,"common_ids_sha256":"c"*64}
                for f,_,_ in p.CANDIDATES[scope]}}}}
        raw=canonical(pre);pin=hexdigest(raw)
        (path/"preflight.json").write_bytes(raw)
        (path/"benchmark.started").write_bytes(canonical({"approved_preflight_sha256":pin}))
        fields={f:{"line":p.LINES[f],"train_n":n,"empirical_over":(n//2+1)/(n+2),
                   "train_parameters":{"mean":20.0,"mean_home":11.0,"mean_away":9.0,
                            "negative_binomial_shape":3.0,"negative_binomial_poisson_limit":False}}
                for f,_,_ in p.CANDIDATES[scope]}
        report={"scope":scope,"preflight_sha256":pin,"status":"COMPLETE_RESEARCH_ONLY",
                 "research_only":True,"provider_api_calls":0,"historical_pit_proven":False,
                 "independent_holdout":False,"fields":fields}
        if bad: bad(report)
        (path/"benchmark.json").write_bytes(canonical(report))
        return Path(d),{**p.PINS,scope:("test",pin,n)}
    def test_existing_train_only(self):
        with tempfile.TemporaryDirectory() as d:
            root,pin=self.make(d)
            with patch.object(p,"PINS",pin):
                fields=p.extract_scope(root,"GER","a","b")
            self.assertEqual(fields["fouls"]["candidate"],"negative_binomial_last15")
            self.assertIn("poisson_last15",fields["fouls"]["controls"])
            self.assertEqual(fields["fouls"]["role_means"],[11.0,9.0])
    def test_wrong_report_pin_blocked(self):
        with tempfile.TemporaryDirectory() as d:
            root,pin=self.make(d,bad=lambda x:x.update(preflight_sha256="wrong"))
            with patch.object(p,"PINS",pin),self.assertRaisesRegex(ValueError,"BENCHMARK_BINDING"):
                p.extract_scope(root,"GER","a","b")
    def test_wrong_train_count_blocked(self):
        with tempfile.TemporaryDirectory() as d:
            root,pin=self.make(d,bad=lambda x:x["fields"]["fouls"].update(train_n=12))
            with patch.object(p,"PINS",pin),self.assertRaisesRegex(ValueError,"TRAIN_SCOPE_OR_LINE"):
                p.extract_scope(root,"GER","a","b")

if __name__=="__main__":unittest.main()
