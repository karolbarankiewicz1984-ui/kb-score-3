"""Synthetic source evidence; no API, private writes outside temporary tests."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import kb3_t15_7a_pol_referee_forward_plan as t

KICK=t.c.utc(t.EXPECTED_KICK)
MID="match_synthetic"
H="team_synh";A="team_syna"
F=t.c.Fixture(MID,t.SEASON,KICK,H,A)
LIST_AT=t.c.utc("2026-12-23T09:00:00Z")
CAND=t.c.Candidate(F,LIST_AT,"a"*64)
NOW=t.c.utc("2026-12-27T09:00:00Z")
EARLY=KICK-timedelta(hours=36)
FINAL=KICK-timedelta(minutes=100)
RESULT=KICK+timedelta(hours=3)

def row(status="scheduled",ref="referee_syn1",**kw):
    d=dict(id=MID,competition_id=t.old.COMPETITION,season_id=t.SEASON,status=status,
           stage="regular",utc_date=KICK.isoformat(),home_team={"id":H,"name":"Synthetic H"},
           away_team={"id":A,"name":"Synthetic A"},score=None,referee={"id":ref} if ref else None)
    if status=="finished":
        d["score"]={"regulation":{"home":2,"away":1},"went_to_extra_time":False,
                    "went_to_penalties":False,"after_extra_time":None,"penalty_shootout":None}
    d.update(kw);return d

def envelope(data,n,when,*,resource="details",**kw):
    raw=json.dumps({"data":data}).encode()
    return replace(t.Envelope(raw,sha256(raw).hexdigest(),
                   "/v1/matches/"+MID+("/stats" if resource=="stats" else ""),n,
                   when.isoformat(),when.isoformat(),when.isoformat(),200,"MISS"),**kw)

def capture(slot,when,ref="referee_syn1",n=1,**kw):
    return t.capture(CAND,envelope(row(ref=ref,**kw),n,when),slot,when.isoformat())

def stats():
    good={"all":{"home":12,"away":9},"first_half":{"home":5,"away":4},
          "second_half":{"home":7,"away":5}}
    return {"match_id":MID,"overview":{"fouls":good,"yellow_cards":{
        "all":{"home":0,"away":1},"first_half":{"home":0,"away":1},"second_half":{"home":0,"away":0}}}}

class ContractTests(unittest.TestCase):
    def two(self,early="referee_syn1",final="referee_syn1"):
        return capture("EARLY",EARLY,early,1),capture("FINAL",FINAL,final,2)
    def result(self,early=None,final=None,data=None,detail=None,when=RESULT):
        if early is None:early,final=self.two()
        last=when+timedelta(seconds=1)
        return t.result_observation(early,final,envelope(row("finished") if detail is None else detail,3,when),
             envelope(stats() if data is None else data,4,last,resource="stats"),last.isoformat())
    def test_plan_reuses_list_no_new_discovery(self):
        plan=t.build_plan(CAND)
        self.assertEqual(plan["max_proposed_http"],7);self.assertEqual(plan["authorized_http"],0)
        self.assertEqual([x["max_attempts"] for x in plan["slots"]],[2,2,3])
        self.assertTrue(all("/v1/matches?" not in ep for x in plan["slots"] for ep in x["endpoints"]))
    def test_windows(self):
        p=t.build_plan(CAND)
        self.assertEqual(p["slots"][0]["from_utc"],(KICK-timedelta(hours=48)).isoformat())
        self.assertEqual(p["slots"][1]["through_utc"],F.cutoff.isoformat())
        self.assertEqual(p["slots"][2]["from_utc"],F.mature_at.isoformat())
    def test_wait_and_guard_status(self):
        p=t.build_plan(CAND)
        self.assertEqual(t.classify_plan(p,NOW,(0,0,0),True),"WAIT_FOR_EARLY_WINDOW_SEPARATE_APPROVAL")
        self.assertEqual(t.classify_plan(p,NOW,(1,1,0),True),"EXISTING_TARGET_EVIDENCE_REVIEW_REQUIRED")
        self.assertEqual(t.classify_plan(p,NOW,(0,0,0),False),"LOCAL_GUARD_REVIEW_REQUIRED")
    def test_missed_window_never_backfill(self):
        p=t.build_plan(CAND)
        self.assertEqual(t.classify_plan(p,FINAL,(0,0,0),True),"EARLY_WINDOW_MISSED_REVIEW_REQUIRED")
        self.assertEqual(t.classify_plan(p,KICK,(0,0,0),True),"CUTOFF_PASSED_NO_BACKFILL")
    def test_valid_same_ref(self):
        early,final=self.two()
        f=t.frozen_assignment(early,final)
        self.assertEqual(f["early_to_final"],"SAME");self.assertEqual(f["ref_id"],"referee_syn1")
        self.assertIsNone(f["source_published_utc"])
    def test_change_does_not_replace_final(self):
        early,final=self.two(final="referee_syn2")
        f=t.frozen_assignment(early,final)
        self.assertEqual((f["early_to_final"],f["ref_id"]),("CHANGED","referee_syn2"))
        result=self.result(early,final)
        self.assertEqual(result["frozen_ref_id"],"referee_syn2")
        self.assertEqual(result["assignment_relation"],"CHANGED")
    def test_missing_final_no_fallback_to_early(self):
        early,final=self.two(final=None);f=t.frozen_assignment(early,final)
        self.assertIsNone(f["ref_id"]);self.assertFalse(f["assignment_candidate"])
    def test_new_id_after_early_missing(self):
        early,final=self.two(early=None)
        self.assertEqual(t.frozen_assignment(early,final)["early_to_final"],"ID_NEWLY_OBSERVED")
    def test_name_is_not_id(self):
        self.assertEqual(t.referee({"referee":{"name":"A referee"}}),("NAME_OR_TEXT_ONLY",None))
        self.assertEqual(t.referee({"referee":"referee_text"}),("NAME_OR_TEXT_ONLY",None))
    def test_native_scalar_nested_conflict(self):
        with self.assertRaises(t.c.Rejected):t.referee({"referee_id":"referee_a","referee":{"id":"referee_b"}})
    def test_explicit_native_scalar(self):
        self.assertEqual(t.referee({"referee_id":"referee_a"}),("ID","referee_a"))
    def test_cutoff_inclusive_and_late_record(self):
        self.assertEqual(capture("FINAL",F.cutoff).recorded,F.cutoff)
        e=envelope(row(),2,F.cutoff,recorded_utc=(F.cutoff+timedelta(seconds=1)).isoformat())
        with self.assertRaises(t.c.Rejected):t.capture(CAND,e,"FINAL",e.recorded_utc)
    def test_seal_after_cutoff_rejected(self):
        with self.assertRaises(t.c.Rejected):
            t.capture(CAND,envelope(row(),2,FINAL),"FINAL",KICK.isoformat())
    def test_early_outside_slot(self):
        with self.assertRaises(t.c.Rejected):capture("EARLY",FINAL)
    def test_freshness_or_sha(self):
        for kw in ({"x_cache":"HIT"},{"sha":"0"*64},{"http_status":429}):
            with self.assertRaises(t.c.Rejected):t.capture(CAND,envelope(row(),1,EARLY,**kw),"EARLY",EARLY.isoformat())
    def test_fixture_change(self):
        with self.assertRaises(t.c.Rejected):capture("EARLY",EARLY,utc_date=(KICK+timedelta(hours=1)).isoformat())
    def test_score_leak(self):
        with self.assertRaises(t.c.Rejected):capture("EARLY",EARLY,score={"regulation":{"home":0}})
    def test_receipt_clock_order(self):
        e=envelope(row(),1,EARLY,observed_utc=(EARLY-timedelta(seconds=1)).isoformat())
        with self.assertRaises(t.c.Rejected):t.capture(CAND,e,"EARLY",EARLY.isoformat())
    def test_attempt_reuse_rejected(self):
        early,final=self.two()
        with self.assertRaises(t.c.Rejected):t.frozen_assignment(early,replace(final,attempt_id=early.attempt_id))
    def test_result_independent_fields_zero(self):
        result=self.result()
        self.assertEqual(result["fields"],{"fouls":(12,9),"yellow_cards":(0,1),"red_cards":None})
        self.assertEqual(result["assignment_relation"],"SAME")
    def test_inexact_field_only_excluded(self):
        d=stats();d["overview"]["fouls"]["all"]["home"]=99
        result=self.result(data=d)
        self.assertIsNone(result["fields"]["fouls"])
        self.assertEqual(result["fields"]["yellow_cards"],(0,1))
    def test_result_requires_maturity_and_match_echo(self):
        with self.assertRaises(t.c.Rejected):self.result(when=RESULT-timedelta(seconds=1))
        d=stats();d["match_id"]="match_wrong"
        with self.assertRaises(t.c.Rejected):self.result(data=d)
    def test_result_regulation(self):
        d=row("finished");d["score"]["went_to_extra_time"]=True
        with self.assertRaises(t.c.Rejected):self.result(detail=d)

class ReadPlanTests(unittest.TestCase):
    """Actual old audit/preflight functions against temporary SQLite and files."""
    def setUp(self):
        tmp=TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.store=Path(tmp.name)/"soccer-data";self.store.mkdir(mode=0o700)
        folder=self.store/t.old.DIRNAME;folder.mkdir(mode=0o700);self.folder=folder
        self.db=sqlite3.connect(self.store/"history.sqlite");self.addCleanup(self.db.close)
        (self.store/"history.sqlite").chmod(0o600)
        self.db.executescript("""
        CREATE TABLE raw(sha TEXT PRIMARY KEY,body BLOB);
        CREATE TABLE attempts(id INTEGER PRIMARY KEY,endpoint TEXT,started REAL,approval_sha TEXT);
        CREATE TABLE receipts(id INTEGER PRIMARY KEY,endpoint TEXT,sha TEXT,raw_sha TEXT,recorded_utc TEXT,
           observed_utc TEXT,origin TEXT,status INTEGER,decision TEXT,request_id INTEGER,quota TEXT,source_file TEXT);
        CREATE TABLE checkpoints(endpoint TEXT PRIMARY KEY,receipt_id INTEGER,normalized TEXT);
        CREATE TABLE fixtures(match_id TEXT PRIMARY KEY,normalized TEXT);
        CREATE TABLE settings(name TEXT,value TEXT);
        CREATE TABLE auto_probes(id INTEGER PRIMARY KEY,started REAL);
        CREATE TABLE auto_probe_results(probe_id INTEGER,status INTEGER);
        """)
        start=LIST_AT-timedelta(seconds=2);probe_at=LIST_AT-timedelta(seconds=1)
        plan={"authorized_attempts":0,"max_proposed_attempts":2,"probe_path":t.old.PROBE,
              "list_path":t.old.LIST,"retry":False,"pagination":False}
        sig=t.old.digest(t.old.canonical({"owner_approval_commit":t.old.APPROVAL_REF,
                     "plan_commit":t.old.PLAN_REF,"plan":plan}).encode())
        def write(name,data):
            p=folder/name;p.write_text(json.dumps(data));p.chmod(0o600)
        write("approval.json",{"approval_ref":t.old.APPROVAL_REF,"plan_ref":t.old.PLAN_REF,
                 "owner_authorized_attempts":2,"approval_sha":sig,"plan":plan,"started_utc":start.isoformat()})
        raw=json.dumps({"data":[row(),row(id="match_synthetic2",utc_date=(KICK+timedelta(hours=2)).isoformat())],
             "meta":{"page":1,"per_page":100,"total":2,"total_pages":1}}).encode()
        self.sha=sha256(raw).hexdigest();self.db.execute("INSERT INTO raw VALUES(?,?)",(self.sha,raw))
        quota={"day":{"remaining":998},"minute":{"remaining":58}}
        for i,ep,name,at,obs,sha in ((1,t.old.PROBE,"probe.json",start,probe_at,"f"*64),
                                          (2,t.old.LIST,"list.json",probe_at,LIST_AT,self.sha)):
            data={"attempt_id":i,"http":200,"decision":"ACCEPTED","started_utc":at.isoformat(),
                   "observed_utc":obs.isoformat(),"body_complete":True,"body_sha256":sha,"quota":quota}
            if i==2:data.update(body_bytes_read=len(raw),safe_headers=[["x-cache","MISS"]],
                 status="CANDIDATE_DISCOVERY_ONLY",candidate={"match_id":MID,"kickoff_utc":KICK.isoformat(),
                    "cutoff_utc":F.cutoff.isoformat(),"home":H,"away":A})
            write(name,data)
            self.db.execute("INSERT INTO attempts VALUES(?,?,?,?)",(i,ep,at.timestamp(),sig))
            self.db.execute("INSERT INTO receipts VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",(i,ep,sha,None if i==1 else sha,
                obs.isoformat(),obs.isoformat(),t.old.ORIGIN,200,"ACCEPTED",i,json.dumps(quota),t.old.DIRNAME+"/"+name))
        cv=json.dumps({"data":{"id":t.old.COMPETITION,"seasons":[{"year":"2026/2027","id":t.SEASON,
                    "events":{"finished":160},"data_types":{"team_stats":{"covered_events":160}}}]}}).encode()
        sh=sha256(cv).hexdigest();self.db.execute("INSERT INTO raw VALUES(?,?)",(sh,cv))
        self.db.execute("INSERT INTO receipts VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",(3,t.pre.COVERAGE_ENDPOINT,sh,sh,
            LIST_AT.isoformat(),LIST_AT.isoformat(),"LIVE_GET",200,"ACCEPTED",None,None,None))
        self.db.execute("INSERT INTO checkpoints VALUES(?,?,?)",(t.pre.COVERAGE_ENDPOINT,3,"{}"))
        self.db.execute("INSERT INTO settings VALUES('key_sha','synthetic')")
        self.db.execute("INSERT INTO auto_probes VALUES(1,?)",(LIST_AT.timestamp(),))
        self.db.execute("INSERT INTO auto_probe_results VALUES(1,200)")
        self.db.commit()
    def read(self):
        with patch.object(t,"EXPECTED_LIST_SHA",self.sha),patch.object(t,"EXPECTED_MATCH",MID):
            return t.read_plan(self.store,NOW)
    def test_reuse_full_read_only(self):
        before=(self.store/"history.sqlite").read_bytes()
        o,p,counts,local,status,shape=self.read()
        self.assertEqual((counts,status,shape),((0,0,0),"WAIT_FOR_EARLY_WINDOW_SEPARATE_APPROVAL","ID"))
        self.assertEqual(p["max_proposed_http"],7)
        self.assertEqual(before,(self.store/"history.sqlite").read_bytes())
        self.assertFalse((self.store/t.DIRNAME).exists())
    def test_existing_attempt_requires_review(self):
        self.db.execute("INSERT INTO attempts VALUES(4,?,?,?)",("/v1/matches/"+MID,LIST_AT.timestamp(),"other"))
        self.db.commit()
        self.assertEqual(self.read()[4],"EXISTING_TARGET_EVIDENCE_REVIEW_REQUIRED")
    def test_broken_list_fails(self):
        self.db.execute("UPDATE raw SET body=? WHERE sha=?",(b"{}",self.sha));self.db.commit()
        with self.assertRaises(t.old.Stop):self.read()
    def test_existing_forward_directory_stops_plan(self):
        (self.store/t.DIRNAME).mkdir(mode=0o700)
        self.assertEqual(self.read()[4],"EXISTING_FORWARD_LEDGER_REVIEW_REQUIRED")

if __name__=="__main__":unittest.main()
