"""Fake transport, real SQLite receipts for the 27 approved native POL targets."""
import unittest
from unittest.mock import patch
from copy import deepcopy
from collections import Counter
from contextlib import redirect_stdout
from datetime import datetime,timezone,timedelta
from pathlib import Path
import tempfile,sqlite3,json,io
import kb3_t15_3b_pol_profile_execute as e

class BlockTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store=Path(self.temp.name)
        self.directory=self.store/"details"
        self.path=self.store/"history.sqlite"
        self.db=sqlite3.connect(self.path,isolation_level=None)
        self.addCleanup(self.db.close)
        self.path.chmod(0o600)
        self.db.executescript(e.c.SQL)
        self.now=datetime(2026,12,26,12,tzinfo=timezone.utc)
        self.epo=self.now.timestamp()
        self.key="synthetic-key-123"
        self.payload={e.pilot.PROBE:{"data":{"id":e.schema.COMPETITION}}}
        targets=[]
        self.remaining=[950,60]
        self.calls=[]
        for i in range(27):
            row={"id":f"match_{i}","competition_id":e.schema.COMPETITION,"season_id":"season_test",
                 "status":"finished","utc_date":e.schema.stamp((datetime(2025,8,1,tzinfo=timezone.utc)+timedelta(days=i)).timestamp()),
                 "home_team":{"id":"team_h","name":"Home"},"away_team":{"id":"team_a","name":"Away"},
                 "score":{"regulation":{"home":2,"away":1},"went_to_extra_time":False,
                          "went_to_penalties":False,"after_extra_time":None,"penalty_shootout":None},
                 "referee_id":f"referee_{i%4}"}
            ep="/v1/matches/"+row["id"]
            self.payload[ep]={"data":row}
            f=e.schema.fixture(row,e.a.BLOCK_SEASON,"season_test",self.epo)
            self.db.execute("INSERT INTO fixtures VALUES(?,?)",(f["id"],json.dumps(f)))
            fields={"fouls":i<3,"yellow_cards":i<26,"red_cards":True}
            stat={"match_id":f["id"],"overview":{
                fld:{"all":{"home":10,"away":8},"first_half":{"home":4,"away":3},
                     "second_half":{"home":6,"away":5}} for fld in e.a.FIELDS if fields[fld]}}
            raw=json.dumps({"data":stat}).encode();digest=e.c.digest(raw)
            self.db.execute("INSERT INTO raw VALUES(?,?)",(digest,raw))
            rid=self.db.execute("""INSERT INTO receipts(endpoint,sha,raw_sha,recorded_utc,origin,decision)
                                VALUES(?,?,?,?,?,?)""",
                                (ep+"/stats",digest,digest,e.schema.stamp(self.epo-1),
                                "LEGACY_LOCAL_FILE","ACCEPTED")).lastrowid
            self.db.execute("INSERT INTO checkpoints VALUES(?,?,?)",(ep+"/stats",rid,json.dumps(e.schema.stats(stat))))
            targets.append({"fixture":f,"endpoint":ep,"season_id":"season_test","stats_sha256":digest,
                            "period_sum_available":fields})
        self.plan={"schema":"kb3.t15.3a.pol.native-profile-block.v1","scope":"POL",
                   "competition_id":e.schema.COMPETITION,"coverage_sha256":"a"*64,"list_pins":[],
                   "block_season":"2025/2026","block_size":27,"block_match_ids":[t["fixture"]["id"] for t in targets],
                   "targets":targets,"probe":e.pilot.PROBE,"max_http_attempts":28,
                   "no_retry":True,"no_stats":True,"no_lineups":True,"pit_certified":False}
        for obj,name,kw in [(e,"PLAN_SHA",{"new":e.sha(self.plan)}),
                            (e,"verified_history",{"return_value":[]}),
                            (e,"check_pins",{}),(e.a,"check_local",{}),
                            (e.a,"make_plan",{"return_value":({},[],self.plan,True)})]:
            q=patch.object(obj,name,**kw);q.start();self.addCleanup(q.stop)
        self.before=dict(self.db.execute("SELECT endpoint,receipt_id FROM checkpoints"))
    def clock(self):
        return self.epo
    def send(self,ep,key):
        self.assertEqual(key,self.key)
        self.calls.append(ep)
        self.assertLessEqual(len(self.calls),28)
        self.remaining=[v-1 for v in self.remaining]
        headers=[]
        for prefix,limit,remaining,reset in (
            ("X-Daily-Quota",1000,self.remaining[0],int(self.epo-self.epo%86400+86400)),
            ("X-RateLimit",60,self.remaining[1],int(self.epo)+60)):
            headers.extend((prefix+"-"+k,str(v)) for k,v in (
                ("Limit",limit),("Remaining",remaining),("Reset",reset)))
        return 200,headers,json.dumps(self.payload[ep]).encode()
    def execute(self,send=None):
        with redirect_stdout(io.StringIO()):
            return e.run(self.db,self.directory,self.key,send=send or self.send,clock=self.clock)
    def first(self):return self.plan["targets"][0]["endpoint"]
    def test_exact28_native_and_reaudit(self):
        out=self.execute()
        self.assertEqual(out["status"],"COMPLETE")
        self.assertEqual(out["attempts"],28)
        self.assertEqual(len(out["accepted"]),27)
        self.assertEqual(len({r["ref_id"] for r in out["accepted"]}),4)
        self.assertEqual(self.calls,[e.pilot.PROBE]+[t["endpoint"] for t in self.plan["targets"]])
        after=dict(self.db.execute("SELECT endpoint,receipt_id FROM checkpoints"))
        self.assertEqual({k:after[k] for k in self.before},self.before)
        self.assertEqual(len(after)-len(self.before),27)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM fixtures").fetchone()[0],27)
        with patch.object(e.c,"transport",side_effect=AssertionError("network forbidden")):
            before=self.path.read_bytes()
            self.assertEqual(e.read_audit(self.store,self.directory),out)
            self.assertEqual(self.path.read_bytes(),before)
        with redirect_stdout(io.StringIO()) as x:e.report(out)
        self.assertNotIn("referee_0",x.getvalue())
        self.assertIn("yellow_cards 26",x.getvalue())
    def test_duplicate_run_blocked(self):
        self.execute()
        with self.assertRaisesRegex(e.schema.Stop,"APPROVAL_ALREADY_USED"):self.execute()
        self.assertEqual(len(self.calls),28)
    def test_wrong_approval(self):
        with patch.object(e,"PLAN_SHA","0"*64):
            with self.assertRaisesRegex(e.schema.Stop,"APPROVED_PLAN_CHANGED"):self.execute()
        self.assertEqual(self.calls,[])
    def test_stats_drift_blocks_target(self):
        self.db.execute("UPDATE checkpoints SET normalized='{}' WHERE endpoint=?",(self.first()+"/stats",))
        with self.assertRaisesRegex(e.schema.Stop,"STATS_NORMALIZED_DRIFT"):self.execute()
        self.assertEqual(len(self.calls),1)
    def test_prior_history_no_calls(self):
        self.db.execute("INSERT INTO attempts(endpoint,started,approval_sha) VALUES(?,?,?)",(self.first(),self.epo-1,"unrelated"))
        with self.assertRaisesRegex(e.schema.Stop,"DETAIL_ALREADY_OBSERVED"):self.execute()
        self.assertEqual(self.calls,[])
    def test_wrong_match_stop(self):
        self.payload[self.first()]["data"]["id"]="match_wrong"
        with self.assertRaisesRegex(e.schema.Stop,"DETAILS_IDENTITY_CONFLICT"):self.execute()
        self.assertEqual(len(self.calls),2)
        self.assertEqual(e.audit_receipts(self.db,self.plan)["status"],"INCOMPLETE_REVIEW_REQUIRED")
    def test_name_only_not_profile(self):
        row=self.payload[self.first()]["data"]
        row.pop("referee_id");row["referee"]={"name":"Synthetic name"}
        out=self.execute()
        self.assertEqual(out["accepted"][0]["shape"],"NAME_OR_TEXT_ONLY")
        self.assertIsNone(out["accepted"][0]["ref_id"])
    def test_referee_conflict_stops(self):
        self.payload[self.first()]["data"]["referee"]={"id":"referee_other"}
        with self.assertRaisesRegex(e.schema.Stop,"REFEREE_ID_CONFLICT"):self.execute()
        self.assertEqual(len(self.calls),2)
    def test_nonregulation_stop(self):
        self.payload[self.first()]["data"]["score"]["went_to_extra_time"]=True
        with self.assertRaisesRegex(e.schema.Stop,"NON_REGULATION_MATCH"):self.execute()
        self.assertEqual(len(self.calls),2)
    def test_http_failure_stop(self):
        def send(ep,key):
            if ep!=e.pilot.PROBE:
                self.calls.append(ep);return 429,[],b""
            return self.send(ep,key)
        with self.assertRaisesRegex(e.schema.Stop,"HTTP_STOP"):self.execute(send)
        self.assertEqual(len(self.calls),2)
    def test_insufficient_provider_quota_stop(self):
        self.remaining=[27,60]
        with self.assertRaisesRegex(e.schema.Stop,"PROVIDER_QUOTA_INSUFFICIENT_OR_EXPIRED"):self.execute()
        self.assertEqual(len(self.calls),1)
    def test_modified_field_count_rejected(self):
        self.plan["targets"][0]["period_sum_available"]["fouls"]=False
        with patch.object(e,"PLAN_SHA",e.sha(self.plan)):
            with self.assertRaisesRegex(e.schema.Stop,"APPROVED_FIELD_COUNTS_CHANGED"):self.execute()
        self.assertEqual(self.calls,[])
    def test_out_of_order_rejected(self):
        self.plan["targets"][:2]=self.plan["targets"][:2][::-1]
        self.plan["block_match_ids"][:2]=self.plan["block_match_ids"][:2][::-1]
        with patch.object(e,"PLAN_SHA",e.sha(self.plan)):
            with self.assertRaisesRegex(e.schema.Stop,"CHRONOLOGICAL_ORDER_CHANGED"):self.execute()
        self.assertEqual(self.calls,[])

if __name__=="__main__":unittest.main()
