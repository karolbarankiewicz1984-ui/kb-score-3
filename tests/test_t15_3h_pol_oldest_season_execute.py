"""Fake responses and actual SQLite ledger; never calls provider."""
import unittest
from unittest.mock import patch
from collections import Counter
from contextlib import contextmanager, redirect_stdout
from datetime import datetime,timezone,timedelta
from tempfile import TemporaryDirectory
from pathlib import Path
import io,json,sqlite3,math
import kb3_t15_3h_pol_oldest_season_execute as x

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
        for i in range(304):
            item={"id":f"match_{i+1000}","competition_id":x.schema.COMPETITION,"season_id":"season_test",
                  "status":"finished","utc_date":x.schema.stamp((datetime(2023,8,1,tzinfo=timezone.utc)+timedelta(hours=i)).timestamp()),
                  "home_team":{"id":"team_h","name":"Home"},"away_team":{"id":"team_a","name":"Away"},
                  "score":{"regulation":{"home":2,"away":1},"went_to_extra_time":False,
                           "went_to_penalties":False,"after_extra_time":None,"penalty_shootout":None},
                  "referee_id":f"referee_{i%25}"}
            ep="/v1/matches/"+item["id"];self.payload[ep]={"data":item}
            f=x.schema.fixture(item,x.planner.TARGET,"season_test",self.epoch)
            self.db.execute("INSERT INTO fixtures VALUES(?,?)",(f["id"],json.dumps(f)))
            fields={"fouls":False,"yellow_cards":i<302,"red_cards":True}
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
        old={"coverage_sha256":"a"*64,"list_pins":[],"original_block_ids":[f"match_old{i}" for i in range(27)],
             "excluded_endpoint":"/v1/matches/match_old16","approval_sha256":x.e.APPROVAL_SHA,
             "plan_sha256":x.e.PLAN_SHA,"receipt_pins":[[i,i,"c"*64] for i in range(11)],
             "reviewed_exclusions":self.bad}
        previous={"coverage_sha256":"a"*64,"list_pins":[],"approval_sha256":x.x.x.APPROVAL_SHA,
                  "plan_sha256":x.x.x.PLAN_SHA,"receipt_pins":[[i,i,"d"*64] for i in range(286)],
                  "prior_anchor":old,"reviewed_exclusions":self.bad}
        source={"coverage_sha256":"a"*64,"list_pins":[],"approval_sha256":x.x.APPROVAL_SHA,
                "plan_sha256":x.x.PLAN_SHA,"receipt_pins":[[i,i,"e"*64] for i in range(317)],
                "prior_anchor":previous,"reviewed_exclusions":self.bad,"prior_inventory_sha256":"f"*64}
        self.plan={"schema":"kb3.t15.3g.pol.oldest-season-plan.v1","scope":"POL","season":x.planner.TARGET,
                   "selection":"WHOLE_SEASON_NATIVE_ELIGIBLE_CHRONOLOGICAL",
                   "inventory_sha256":"b"*64,"source_anchor":source,"targets":targets,
                   "batch_detail_sizes":[25]*12+[4],
                   "max_http_attempts":317,"probe":x.pilot.PROBE,"hard_cap_http":317,"batch_detail_cap":25,
                   "no_retry":True,"no_stats":True,"no_lineups":True,"pit_certified":False}
        self.base_inventory={}
        for season in x.planner.EXPECTED:
            rows=[]
            if season==x.planner.TARGET:
                for t in targets:
                    rows.append({"target":t,"stats_accepted":True,"stats_ok":True,"detail_cached":False,
                                 "prior_detail_history":False,"ref_conflict":False,"ref_id":None,"eligible":True})
            for i in range(306-len(rows)):
                m={"id":"match_%s%03d"%(season[:4],i),"season":season}
                t={"fixture":m,"period_sum_available":dict.fromkeys(x.a.FIELDS,False)}
                rows.append({"target":t,"stats_accepted":False,"stats_ok":False,"detail_cached":False,
                             "prior_detail_history":False,"ref_conflict":False,"ref_id":None,"eligible":False})
            self.base_inventory[season]=sorted(rows,key=lambda r:r["target"]["fixture"]["id"])
        # Synthetic prior F inventory, with the original 304 targets now
        # cached. H must restore its own prefix before F can be verified.
        from copy import deepcopy
        ft=[];fr=[]
        for i,r in enumerate(self.base_inventory["2024/2025"][:304]):
            r["target"]["period_sum_available"]["red_cards"]=True
            r.update(stats_accepted=True,stats_ok=True,detail_cached=True,ref_id="referee_f%d"%(i%26),eligible=False)
            ft.append(r["target"]);fr.append({"ref_id":r["ref_id"]})
        pre_f=deepcopy(self.base_inventory)
        for r in pre_f["2024/2025"][:304]:
            r.update(detail_cached=False,ref_id=None,eligible=True)
        self.fp={"targets":ft,"inventory_sha256":x.sha(pre_f)}
        self.fr=fr
        source["prior_inventory_sha256"]=self.fp["inventory_sha256"]
        self.plan["inventory_sha256"]=x.sha(self.base_inventory)
        self.before=dict(self.db.execute("SELECT endpoint,receipt_id FROM checkpoints"))
        self.guard_fail=False
        patches=[(x,"PLAN_SHA",{"new":x.sha(self.plan)}),
                 (x.planner,"make_plan",{"return_value":({},self.plan,{},True,True)}),
                 (x,"immutable_anchor",{"return_value":(self.bad,self.fp,self.fr)}),
                 (x.e.old,"check_pins",{}),
                 (x.b.pre,"preflight",{"side_effect":self.preflight}),
                 (x.b.auto,"unresolved_attempts",{"side_effect":self.unresolved}),
                 (x.b.auto,"unresolved_probes",{"return_value":[]}),
                 (x.pilot,"bound_key",{"return_value":self.key}),
                 (x.a,"make_plan",{"side_effect":self.inventory})]
        for obj,name,kw in patches:
            p=patch.object(obj,name,**kw);p.start();self.addCleanup(p.stop)
    def inventory(self,db,now,bad):
        from copy import deepcopy
        by=deepcopy(self.base_inventory)
        for r in by[x.planner.TARGET]:
            t=r["target"]
            if r["eligible"] and x.b.b0.receipt(db,t["endpoint"]) is not None:
                saved=x.b.b0.receipt(db,t["endpoint"])
                _,rid=x.a.referee_shape(x.schema.obj(saved[0]["data"]))
                r.update(detail_cached=True,ref_id=rid,eligible=False)
        return by,[],{},True
    def clock(self):return self.epoch
    def unresolved(self,db):
        rows=x.arows(db)
        return self.bad+[(r[0],) for r in rows if r[4:6]!=(200,"ACCEPTED")]
    def preflight(self,db,now):
        rows=x.arows(db)
        return {"POL_LOCAL_ACCOUNT_BINDING_PRESENT":True,"POL_LOCAL_PENDING_ATTEMPTS":int(self.guard_fail),
                "POL_LOCAL_PENDING_PROBES":0,"POL_LOCAL_LATEST_ATTEMPT_HTTP":rows[-1][4] if rows else 200,
                "POL_LOCAL_LATEST_PROBE_HTTP":200,"POL_LOCAL_UTC_DAY_CAP":800,
                "POL_LOCAL_ROLLING_MINUTE_CAP":30,"POL_LOCAL_UTC_DAY_RESERVATIONS":317+len(rows),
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
    def test_exact317_with_13_probes_and_readonly(self):
        out=self.execute()
        self.assertEqual(out["status"],"COMPLETE")
        self.assertEqual((out["attempts"],out["probes"],out["completed_batches"],len(out["accepted"])),(317,13,13,304))
        self.assertEqual(self.calls,[x.endpoint(t) for t in x.validate(self.plan)])
        self.assertEqual(self.waits,[65]*12)
        self.assertNotIn(self.plan["source_anchor"]["prior_anchor"]["prior_anchor"]["excluded_endpoint"],self.calls)
        after=dict(self.db.execute("SELECT endpoint,receipt_id FROM checkpoints"))
        self.assertEqual({k:after[k] for k in self.before},self.before)
        self.assertEqual(len(after)-len(self.before),304)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM fixtures").fetchone()[0],304)
        before=self.path.read_bytes()
        with patch.object(x.c,"transport",side_effect=AssertionError("network forbidden")):
            self.assertEqual(x.read_audit(self.store,self.directory,clock=self.clock),out)
        self.assertEqual(self.path.read_bytes(),before)
        with redirect_stdout(io.StringIO()) as o:x.report(out)
        self.assertIn("T15_3H_EXEC_STATUS COMPLETE",o.getvalue());self.assertNotIn("match_",o.getvalue())
        self.assertNotIn("referee_0",o.getvalue())
        with self.assertRaisesRegex(x.schema.Stop,"APPROVAL_ALREADY_USED"):self.execute()
        self.assertEqual(len(self.calls),317)
    def test_prior_f_restored_inventory_must_match(self):
        self.fp["inventory_sha256"]="0"*64
        with self.assertRaisesRegex(x.schema.Stop,"NON_TARGET_INVENTORY_DRIFT"):
            self.execute()
        self.assertEqual(self.calls,[])
    def test_local_full_remaining_cap_blocks_before_probe(self):
        original=self.preflight
        def preflight(db,now):
            state=original(db,now);state["POL_LOCAL_UTC_DAY_RESERVATIONS"]=484+len(x.arows(db))
            return state
        with patch.object(x.b.pre,"preflight",side_effect=preflight):
            with self.assertRaisesRegex(x.schema.Stop,"FULL_PLAN_LOCAL_DAY_HEADROOM_STOP"):self.execute()
        self.assertEqual(self.calls,[])
    def test_final_inventory_drift_blocks_completion(self):
        def changed(db,now,bad):
            by,block,plan,ok=self.inventory(db,now,bad)
            if len(self.calls)==317:by["2025/2026"][0]["ref_id"]="referee_changed"
            return by,block,plan,ok
        with patch.object(x.a,"make_plan",side_effect=changed):
            with self.assertRaisesRegex(x.schema.Stop,"NON_TARGET_INVENTORY_DRIFT"):self.execute()
        self.assertEqual(len(self.calls),317)
        with self.assertRaisesRegex(x.schema.Stop,"APPROVAL_ALREADY_USED"):self.execute()
        self.assertEqual(len(self.calls),317)
    def test_non_target_drift_stops_before_next_probe(self):
        def changed(db,now,bad):
            by,block,p,ok=self.inventory(db,now,bad)
            if len(self.calls)>=26:by["2025/2026"][0]["ref_id"]="referee_changed"
            return by,block,p,ok
        with patch.object(x.a,"make_plan",side_effect=changed):
            with self.assertRaisesRegex(x.schema.Stop,"NON_TARGET_INVENTORY_DRIFT"):self.execute()
        self.assertEqual(len(self.calls),26)
    def test_final_target_mismatch_rejected(self):
        out=self.execute()
        by=self.inventory(self.db,None,None)[0]
        r=next(r for r in by[x.planner.TARGET] if r["detail_cached"])
        r["ref_id"]="referee_wrong"
        with self.assertRaisesRegex(x.schema.Stop,"FINAL_TARGET_INVENTORY_DRIFT"):
            x.verify_inventory(by,self.plan,out["accepted"],self.fp,self.fr)
    def test_partial_last_batch_and_no_restart(self):
        def stop(ep,key):
            # Last batch starts at attempt index 312, probe then 4 details.
            if len(self.calls)==315:
                self.calls.append(ep);return 503,[],b"failure"
            return self.send(ep,key)
        with self.assertRaisesRegex(x.schema.Stop,"HTTP_STOP"):self.execute(stop)
        self.assertEqual(len(self.calls),316)
        out=x.read_audit(self.store,self.directory,clock=self.clock)
        self.assertEqual(out["status"],"INCOMPLETE_REVIEW_REQUIRED")
        self.assertEqual((out["attempts"],out["probes"],out["completed_batches"],len(out["accepted"])),(316,13,12,302))
        with self.assertRaisesRegex(x.schema.Stop,"APPROVAL_ALREADY_USED"):self.execute()
        self.assertEqual(len(self.calls),316)
    def test_final_batch_only_five_requests(self):
        original=self.preflight
        # The last batch fits exactly 5 remaining rolling-minute reservations.
        def preflight(db,now):
            state=original(db,now)
            if 312<=len(x.arows(db))<317:
                state["POL_LOCAL_ROLLING_MINUTE_RESERVATIONS"]=25+len(x.arows(db))-312
            return state
        with patch.object(x.b.pre,"preflight",side_effect=preflight):
            out=self.execute()
        self.assertEqual(out["status"],"COMPLETE")
        self.assertEqual(len(self.calls[312:]),5)
    def test_scope_and_batch_layout_rejected_even_with_rehashed_plan(self):
        from copy import deepcopy
        for mutate in (lambda p:p.update(batch_detail_sizes=[25]*13),
                       lambda p:p["targets"][0]["fixture"].update(season="2025/2026"),
                       lambda p:p["targets"][0]["period_sum_available"].update(fouls=True)):
            p=deepcopy(self.plan);mutate(p)
            with patch.object(x,"PLAN_SHA",x.sha(p)),self.assertRaises(x.schema.Stop):
                x.validate(p)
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
        self.remaining=316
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
        self.plan["source_anchor"]["prior_anchor"]["prior_anchor"]["excluded_endpoint"]=self.plan["targets"][0]["endpoint"]
        with patch.object(x,"PLAN_SHA",x.sha(self.plan)):
            with self.assertRaisesRegex(x.schema.Stop,"APPROVED_ENDPOINT_CHANGED"):x.validate(self.plan)
    def test_name_only_does_not_count_id_and_no_retry(self):
        row=self.payload[self.plan["targets"][0]["endpoint"]]["data"]
        row.pop("referee_id");row["referee"]={"name":"Synthetic"}
        out=self.execute()
        self.assertEqual(out["accepted"][0]["shape"],"NAME_OR_TEXT_ONLY")
        self.assertIsNone(out["accepted"][0]["ref_id"])
        self.assertEqual(len(self.calls),317)

class AnchorTests(unittest.TestCase):
    def test_strict_and_readonly_anchor_pins(self):
        from unittest.mock import Mock
        db=Mock();store=Path("/synthetic");now=datetime(2026,12,27,tzinfo=timezone.utc)
        bad=[("old",i) for i in range(6)]
        source={"receipt_pins":[[i,i,"a"*64] for i in range(317)]}
        fp={"inventory_sha256":"c"*64};fr=[{"ref_id":"referee_1"}]*304
        from copy import deepcopy
        with patch.object(x.planner,"anchor",return_value=(bad,source,fp,fr)) as prev:
            plan={"source_anchor":deepcopy(source)}
            self.assertEqual(x.immutable_anchor(db,plan,store,now,True),(bad,fp,fr))
            prev.assert_called_with(db,store,now,True)
            self.assertEqual(x.immutable_anchor(db,plan,store,now,False),(bad,fp,fr))
            prev.assert_called_with(db,store,now,False)
            source["receipt_pins"][0][-1]="e"*64
            with self.assertRaisesRegex(x.schema.Stop,"T15_3G_SOURCE_ANCHOR_DRIFT"):
                x.immutable_anchor(db,plan,store,now,True)

if __name__=="__main__":unittest.main()
