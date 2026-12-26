"""Fake responses and actual SQLite ledger; never calls provider."""
import unittest
from unittest.mock import patch
from collections import Counter
from contextlib import contextmanager, redirect_stdout
from datetime import datetime,timezone,timedelta
from tempfile import TemporaryDirectory
from pathlib import Path
import io,json,sqlite3,math
import kb3_t15_3d_pol_season_execute as x

class BatchTests(unittest.TestCase):
    def setUp(self):
        t=TemporaryDirectory();self.addCleanup(t.cleanup)
        self.store=Path(t.name);self.directory=self.store/"stage";self.path=self.store/"history.sqlite"
        self.db=sqlite3.connect(self.path,isolation_level=None);self.addCleanup(self.db.close)
        self.path.chmod(0o600);self.db.executescript(x.c.SQL)
        self.epoch=datetime(2026,12,26,12,tzinfo=timezone.utc).timestamp()
        self.key="synthetic-key-xyz";self.calls=[];self.waits=[];self.active=False
        self.remaining=950;self.minute=60;self.reset=None
        self.payload={x.pilot.PROBE:{"data":{"id":x.schema.COMPETITION}}}
        targets=[]
        for i in range(275):
            item={"id":f"match_{i+1000}","competition_id":x.schema.COMPETITION,"season_id":"season_test",
                  "status":"finished","utc_date":x.schema.stamp((datetime(2025,8,1,tzinfo=timezone.utc)+timedelta(hours=i)).timestamp()),
                  "home_team":{"id":"team_h","name":"Home"},"away_team":{"id":"team_a","name":"Away"},
                  "score":{"regulation":{"home":2,"away":1},"went_to_extra_time":False,
                           "went_to_penalties":False,"after_extra_time":None,"penalty_shootout":None},
                  "referee_id":f"referee_{i%25}"}
            ep="/v1/matches/"+item["id"];self.payload[ep]={"data":item}
            f=x.schema.fixture(item,x.d.TARGET_SEASON,"season_test",self.epoch)
            self.db.execute("INSERT INTO fixtures VALUES(?,?)",(f["id"],json.dumps(f)))
            fields={"fouls":i<218,"yellow_cards":i<273,"red_cards":True}
            stat={"match_id":f["id"],"overview":{
                fld:{"all":{"home":10,"away":8},"first_half":{"home":4,"away":3},
                     "second_half":{"home":6,"away":5}} for fld in x.a.FIELDS if fields[fld]}}
            raw=json.dumps({"data":stat}).encode();digest=x.c.digest(raw)
            self.db.execute("INSERT INTO raw VALUES(?,?)",(digest,raw))
            rid=self.db.execute("""INSERT INTO receipts(endpoint,sha,raw_sha,recorded_utc,origin,decision)
                VALUES(?,?,?,?,?,?)""",(ep+"/stats",digest,digest,x.schema.stamp(self.epoch-1),
                                        "LEGACY_LOCAL_FILE","ACCEPTED")).lastrowid
            self.db.execute("INSERT INTO checkpoints VALUES(?,?,?)",(ep+"/stats",rid,json.dumps(x.schema.stats(stat))))
            targets.append({"fixture":f,"endpoint":ep,"season_id":"season_test","stats_sha256":digest,
                            "period_sum_available":fields})
        self.bad=[("old",i) for i in range(6)]
        self.plan={"schema":"kb3.t15.3d.pol.full-eligible-season.v1","scope":"POL","season":x.d.TARGET_SEASON,
                   "season_size":306,"selection":"WHOLE_SEASON_NATIVE_ELIGIBLE_CHRONOLOGICAL",
                   "coverage_sha256":"a"*64,"list_pins":[],"inventory_sha256":"b"*64,
                   "prior_anchor":{"coverage_sha256":"a"*64,"list_pins":[],"original_block_ids":[f"match_old{i}" for i in range(27)],
                   "excluded_endpoint":"/v1/matches/match_old16","approval_sha256":x.e.APPROVAL_SHA,
                   "plan_sha256":x.e.PLAN_SHA,"receipt_pins":[[i,i,"c"*64] for i in range(11)],
                   "reviewed_exclusions":self.bad},"targets":targets,"batch_detail_sizes":[25]*11,
                   "max_http_attempts":286,"probe":x.pilot.PROBE,"hard_cap_http":286,"batch_detail_cap":25,
                   "no_retry":True,"no_stats":True,"no_lineups":True,"pit_certified":False}
        self.before=dict(self.db.execute("SELECT endpoint,receipt_id FROM checkpoints"))
        self.guard_fail=False
        patches=[(x,"PLAN_SHA",{"new":x.sha(self.plan)}),
                 (x.d,"make_plan",{"return_value":({},self.plan,{},True,True)}),
                 (x,"immutable_anchor",{"return_value":(self.bad,[])}),
                 (x.e.old,"check_pins",{}),
                 (x.b.pre,"preflight",{"side_effect":self.preflight}),
                 (x.b.auto,"unresolved_attempts",{"side_effect":self.unresolved}),
                 (x.b.auto,"unresolved_probes",{"return_value":[]}),
                 (x.pilot,"bound_key",{"return_value":self.key}),
                 (x.a,"make_plan",{"return_value":({},[],{},True)})]
        for obj,name,kw in patches:
            p=patch.object(obj,name,**kw);p.start();self.addCleanup(p.stop)
    def clock(self):return self.epoch
    def unresolved(self,db):
        rows=x.arows(db)
        return self.bad+[(r[0],) for r in rows if r[4:6]!=(200,"ACCEPTED")]
    def preflight(self,db,now):
        rows=x.arows(db)
        return {"POL_LOCAL_ACCOUNT_BINDING_PRESENT":True,"POL_LOCAL_PENDING_ATTEMPTS":int(self.guard_fail),
                "POL_LOCAL_PENDING_PROBES":0,"POL_LOCAL_LATEST_ATTEMPT_HTTP":rows[-1][4] if rows else 200,
                "POL_LOCAL_LATEST_PROBE_HTTP":200,"POL_LOCAL_UTC_DAY_CAP":800,
                "POL_LOCAL_ROLLING_MINUTE_CAP":30,"POL_LOCAL_UTC_DAY_RESERVATIONS":94+len(rows),
                "POL_LOCAL_ROLLING_MINUTE_RESERVATIONS":sum(r[2]>self.epoch-60 for r in rows)}
    @contextmanager
    def account(self,store):
        self.assertFalse(self.active);self.active=True
        try:yield self.db
        finally:self.active=False
    def sleep(self,sec):
        self.assertFalse(self.active);self.waits.append(sec);self.epoch+=sec
    def send(self,ep,key):
        self.assertTrue(self.active);self.assertEqual(key,self.key)
        self.calls.append(ep)
        if ep==x.pilot.PROBE:
            self.minute=60;self.reset=math.ceil(self.epoch+60)
        self.remaining-=1;self.minute-=1;self.epoch+=.05
        headers=[]
        for prefix,limit,remaining,reset in (
            ("X-Daily-Quota",1000,self.remaining,x.c.day_window(self.epoch)[1]),
            ("X-RateLimit",60,self.minute,self.reset)):
            headers.extend((prefix+"-"+k,str(v)) for k,v in (("Limit",limit),("Remaining",remaining),("Reset",reset)))
        return 200,headers,json.dumps(self.payload[ep]).encode()
    def execute(self,send=None):
        with redirect_stdout(io.StringIO()):
            return x.run(self.store,self.directory,send=send or self.send,clock=self.clock,sleep=self.sleep,account=self.account)
    def test_exact286_with_11_probes_and_readonly(self):
        out=self.execute()
        self.assertEqual(out["status"],"COMPLETE")
        self.assertEqual((out["attempts"],out["probes"],out["completed_batches"],len(out["accepted"])),(286,11,11,275))
        self.assertEqual(self.calls,[x.endpoint(t) for t in x.validate(self.plan)])
        self.assertEqual(self.waits,[65]*10)
        self.assertNotIn(self.plan["prior_anchor"]["excluded_endpoint"],self.calls)
        after=dict(self.db.execute("SELECT endpoint,receipt_id FROM checkpoints"))
        self.assertEqual({k:after[k] for k in self.before},self.before)
        self.assertEqual(len(after)-len(self.before),275)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM fixtures").fetchone()[0],275)
        before=self.path.read_bytes()
        with patch.object(x.c,"transport",side_effect=AssertionError("network forbidden")):
            self.assertEqual(x.read_audit(self.store,self.directory,clock=self.clock),out)
        self.assertEqual(self.path.read_bytes(),before)
        with redirect_stdout(io.StringIO()) as o:x.report(out)
        self.assertIn("T15_3D_EXEC_STATUS COMPLETE",o.getvalue());self.assertNotIn("match_",o.getvalue())
        self.assertNotIn("referee_0",o.getvalue())
        with self.assertRaisesRegex(x.schema.Stop,"APPROVAL_ALREADY_USED"):self.execute()
        self.assertEqual(len(self.calls),286)
    def test_503_stop_and_no_restart(self):
        def stop(ep,key):
            if ep!=x.pilot.PROBE:
                self.calls.append(ep);return 503,[],b"failure"
            return self.send(ep,key)
        with self.assertRaisesRegex(x.schema.Stop,"HTTP_STOP"):self.execute(stop)
        self.assertEqual(len(self.calls),2)
        out=x.read_audit(self.store,self.directory,clock=self.clock)
        self.assertEqual(out["status"],"INCOMPLETE_REVIEW_REQUIRED")
        self.assertEqual(out["attempts"],2);self.assertFalse(out["history_exact"])
        with self.assertRaisesRegex(x.schema.Stop,"APPROVAL_ALREADY_USED"):self.execute()
        self.assertEqual(len(self.calls),2)
    def test_insufficient_provider_day_only_probe(self):
        self.remaining=285
        with self.assertRaisesRegex(x.schema.Stop,"FULL_PLAN_PROVIDER_DAY_HEADROOM_STOP"):self.execute()
        self.assertEqual(self.calls,[x.pilot.PROBE])
    def test_ordinary_guard_rechecked(self):
        def send(ep,key):
            response=self.send(ep,key);self.guard_fail=True;return response
        with self.assertRaisesRegex(x.schema.Stop,"LOCAL_ACCOUNT_REVIEW_REQUIRED"):self.execute(send)
        self.assertEqual(self.calls,[x.pilot.PROBE])
    def test_bad_sha_stops_before_marker(self):
        with patch.object(x,"PLAN_SHA","0"*64):
            with self.assertRaisesRegex(x.schema.Stop,"APPROVED_PLAN_CHANGED"):self.execute()
        self.assertFalse(self.directory.exists());self.assertEqual(self.calls,[])
    def test_prior_attempt_blocks_before_probe(self):
        first=self.plan["targets"][0]["endpoint"]
        self.db.execute("INSERT INTO attempts(endpoint,started,approval_sha) VALUES(?,?,?)",(first,self.epoch-1,"unrelated"))
        with self.assertRaisesRegex(x.schema.Stop,"DETAIL_ALREADY_OBSERVED"):self.execute()
        self.assertEqual(self.calls,[])
    def test_changed_stats_blocks_before_probe(self):
        self.db.execute("UPDATE checkpoints SET normalized='{}' WHERE endpoint=?",(self.plan["targets"][0]["endpoint"]+"/stats",))
        with self.assertRaisesRegex(x.schema.Stop,"STATS_NORMALIZED_DRIFT"):self.execute()
        self.assertEqual(self.calls,[])
    def test_expired_minute_no_extra_probe(self):
        def send(ep,key):
            result=self.send(ep,key)
            self.epoch+=61
            return result
        with self.assertRaisesRegex(x.schema.Stop,"UNKNOWN_MINUTE_RESET"):self.execute(send)
        self.assertEqual(self.calls,[x.pilot.PROBE])
    def test_original_excluded_not_allowed(self):
        self.plan["prior_anchor"]["excluded_endpoint"]=self.plan["targets"][0]["endpoint"]
        with patch.object(x,"PLAN_SHA",x.sha(self.plan)):
            with self.assertRaisesRegex(x.schema.Stop,"APPROVED_ENDPOINT_CHANGED"):x.validate(self.plan)
    def test_name_only_does_not_count_id_and_no_retry(self):
        row=self.payload[self.plan["targets"][0]["endpoint"]]["data"]
        row.pop("referee_id");row["referee"]={"name":"Synthetic"}
        out=self.execute()
        self.assertEqual(out["accepted"][0]["shape"],"NAME_OR_TEXT_ONLY")
        self.assertIsNone(out["accepted"][0]["ref_id"])
        self.assertEqual(len(self.calls),286)

if __name__=="__main__":unittest.main()
