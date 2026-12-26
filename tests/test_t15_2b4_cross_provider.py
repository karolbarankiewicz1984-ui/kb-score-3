"""Offline diagnostic join tests. No real data, keys, or network."""
from copy import deepcopy
from datetime import datetime,timezone,timedelta
from contextlib import redirect_stdout,closing
import io
import json
import os
from pathlib import Path
import tempfile
import sqlite3
import unittest
from unittest.mock import patch
import kb3_t15_2b4_cross_provider as x

class CrossTests(unittest.TestCase):
    def setUp(self):
        self.ko=datetime(2025,9,1,16,tzinfo=timezone.utc)
        self.case={"scope":"BEL","season":"2025/2026","id":"match_private",
                   "kickoff":self.ko,"names":("club a","club b"),"score":(2,1),
                   "source_ok":True,"values":{"fouls":(11,12),"yellow_cards":(2,3)}}
        self.m={"id":"m_123456","kickoff":self.ko,"names":("club a","club b"),
                "tids":("t_111111","t_222222"),"score":(2,1),"referee_shape":"MISSING"}
        self.alias={"club a":{"t_111111"},"club b":{"t_222222"}}
        self.groups={("BEL","2025/2026"):([self.m],self.alias)}
    def result(self):
        return x.candidates([self.case],self.groups)[0]
    def test_strict_name_and_time_candidate_only(self):
        case,c,m=self.result()
        self.assertEqual(m,self.m)
        self.assertEqual(c["CANDIDATE_SCORE_AGREES"],1)
        self.assertEqual(c["PITCH_REFEREE_ID_FIELD"],0)
        with redirect_stdout(io.StringIO()) as out:x.report([(case,c,m)])
        self.assertIn("T15_2B4_REVIEWED_CROSS_PROVIDER_MATCHES 0",out.getvalue())
        self.assertNotIn("match_private",out.getvalue())
        self.assertNotIn("club a",out.getvalue())
    def test_normalization_conservative(self):
        self.assertEqual(x.name_key("  CLUB    A "),"club a")
        self.assertNotEqual(x.name_key("Łódź"),x.name_key("Lodz"))
    def test_nearby_wrong_name_not_matched(self):
        self.m["names"]=("club ax","club b")
        _,c,m=self.result()
        self.assertEqual(c["NO_EXACT_NAME_PAIR"],1);self.assertIsNone(m)
    def test_reversed_teams_not_matched(self):
        self.m["names"]=("club b","club a")
        self.assertIsNone(self.result()[2])
    def test_clock_outside_bound(self):
        self.m["kickoff"]+=timedelta(seconds=901)
        self.assertEqual(self.result()[1]["TIME_NEAR"],0)
        self.assertIsNone(self.result()[2])
    def test_score_is_post_check_not_tiebreaker(self):
        duplicate=dict(self.m,id="m_654321",score=(0,0))
        self.groups[("BEL","2025/2026")][0].append(duplicate)
        self.assertEqual(self.result()[1]["AMBIGUOUS_NAME_PAIR"],1)
        self.assertIsNone(self.result()[2])
    def test_name_to_multiple_native_ids(self):
        self.alias["club a"].add("t_333333")
        self.assertEqual(self.result()[1]["AMBIGUOUS_NAME_PAIR"],1)
        self.assertIsNone(self.result()[2])
    def test_score_conflict(self):
        self.m["score"]=(1,2)
        self.assertEqual(self.result()[1]["CANDIDATE_SCORE_CONFLICT"],1)
        self.assertIsNone(self.result()[2])
    def test_duplicate_target_candidate_rejected(self):
        r=x.candidates([self.case,dict(self.case,id="match_duplicate")],self.groups)
        self.assertTrue(all(c["DUPLICATE_CANDIDATE"] and m is None for _,c,m in r))
    def test_source_disagreement(self):
        self.case["source_ok"]=False
        self.assertEqual(self.result()[1]["SD_NAME_OR_SCORE_CONFLICT"],1)
        self.assertIsNone(self.result()[2])
    def test_protected_scope_not_inspected(self):
        # ENG record intentionally has no payload/clock; should not be read.
        r=x.pitch_index([{"resource":"pitchapi:history:fixtures:ENG:2025/2026"}],
                        {("BEL","2025/2026")})
        self.assertEqual(r,{})
    def test_targeted_pitch_list_inventory(self):
        item={"id":"m_123456","home_team":{"id":"t_111111","name":"Club A"},
              "away_team":{"id":"t_222222","name":"Club B"},"time_utc":self.ko.isoformat(),
              "status":"finished","score_home":2,"score_away":1}
        rec={"resource":"pitchapi:history:fixtures:BEL:2025/2026",
             "completed_at_utc":(self.ko+timedelta(days=1)).isoformat(),
             "payload":{"matches":[item]}}
        with patch.dict(x.pitch.EXPECTED,{"BEL":(311,312,1,135)}):
            groups=x.pitch_index([rec,{"resource":"pitchapi:history:fixtures:ENG:2025/2026"}],
                                 {("BEL","2025/2026")})
        self.assertEqual(groups["BEL","2025/2026"][0][0],self.m)
    def test_pair_requires_unique_nonnegative_integers(self):
        row={"key":"fouls","home":"11","away":"12"}
        self.assertEqual(x.pair([row],"fouls"),(11,12))
        self.assertIsNone(x.pair([row,row],"fouls"))
        self.assertIsNone(x.pair([dict(row,away="-1")],"fouls"))
    def local_db(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path=Path(tmp.name)/"pinned.sqlite"
        with closing(sqlite3.connect(path)) as db:
            db.execute("""CREATE TABLE observations(scope,match_id,season,kickoff_utc,
                 home_team_id,away_team_id,goals_home_90,goals_away_90,source_observed_at_utc,
                 provider_first_published_at_utc,stat_items_json,stats_payload_sha256,research_only)""")
            items=[{"key":"fouls","home":"11","away":"12"},{"key":"yellow_cards","home":"3","away":"2"},
                   {"key":"red_cards","home":"0","away":"0"}]
            db.execute("INSERT INTO observations VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                ("BEL",self.m["id"],self.case["season"],self.ko.isoformat(),*self.m["tids"],
                 *self.m["score"],(self.ko+timedelta(hours=4)).isoformat(),
                 None,json.dumps(items),"a"*64,1))
            db.commit()
        return path
    def test_local_paired_equal_different_and_missing(self):
        path=self.local_db()
        rows=[self.result()]
        receipts=[{"resource":"pitchapi:history:stats:"+self.m["id"],"payload_sha256":"a"*64}]
        before=path.read_bytes()
        with patch.object(x.pitch,"DB_SHA",x.pitch.file_sha(path)):
            x.compare_local(path,rows,receipts)
        c=rows[0][1]
        self.assertEqual((c["PITCH_STATS_LOCAL"],c["PITCH_STATS_RAW_SHA_MATCH"],c["FOULS_PAIRED"],c["FOULS_EQUAL"],
                          c["YELLOW_PAIRED"],c["YELLOW_EQUAL"],c["RED_PAIRED"]),(1,1,1,1,1,0,0))
        self.assertEqual(path.read_bytes(),before)
    def test_raw_receipt_missing_is_not_claimed(self):
        path=self.local_db();rows=[self.result()]
        with patch.object(x.pitch,"DB_SHA",x.pitch.file_sha(path)):x.compare_local(path,rows,[])
        c=rows[0][1]
        self.assertEqual((c["PITCH_STATS_RAW_SHA_MATCH"],c["PITCH_STATS_RAW_SHA_OTHER"],c["FOULS_PAIRED"]),(0,0,1))
    def test_local_identity_conflict_no_values(self):
        path=self.local_db();rows=[self.result()]
        with closing(sqlite3.connect(path)) as db:
            db.execute("UPDATE observations SET away_team_id='t_999999'");db.commit()
        with patch.object(x.pitch,"DB_SHA",x.pitch.file_sha(path)):x.compare_local(path,rows,[])
        c=rows[0][1]
        self.assertEqual(c["PITCH_STATS_IDENTITY_CONFLICT"],1)
        self.assertEqual(c["FOULS_PAIRED"],0)
    def test_wrong_db_hash_stop(self):
        with self.assertRaisesRegex(x.schema.Stop,"PITCH_PINNED_DB_REQUIRED"):
            x.compare_local(self.local_db(),[self.result()],[])

class SoccerSourceTests(unittest.TestCase):
    def test_readonly_b3b_source_chain(self):
        from test_t15_2b3b_execute import DetailsTests
        f=DetailsTests("test_exact_17_and_read_audit")
        self.addCleanup(f.doCleanups)
        f.setUp()
        f.run_b()
        path=f.store/"history.sqlite"
        with closing(sqlite3.connect(path)) as dest:f.db.backup(dest)
        os.chmod(path,0o600)
        before=path.read_bytes()
        with patch.object(x,"PLAN_SHA",x.e.PLAN_SHA),patch.object(x.e,"DIRNAME",f.directory.name):
            cases=x.soccer_cases(f.store)
        self.assertEqual(len(cases),16)
        self.assertEqual(len({c["id"] for c in cases}),16)
        self.assertEqual(tuple(sum(field in c["values"] for c in cases) for field in x.FIELDS),(4,15,16))
        self.assertTrue(all(c["source_ok"] for c in cases))
        self.assertEqual(before,path.read_bytes())

if __name__=="__main__":unittest.main()
