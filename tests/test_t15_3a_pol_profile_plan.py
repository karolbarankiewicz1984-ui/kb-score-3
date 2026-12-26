"""Read-only native POL profile planner tests with mocked receipts, not API."""
import unittest
from unittest.mock import patch,Mock
from datetime import datetime,timezone,timedelta
from copy import deepcopy
from contextlib import redirect_stdout
import io
import kb3_t15_3a_pol_profile_plan as x

class PlanTests(unittest.TestCase):
    def setUp(self):
        self.db=Mock()
        self.now=datetime(2026,12,26,tzinfo=timezone.utc)
        self.ko=datetime(2025,8,1,16,tzinfo=timezone.utc)
        self.saved={}
        self.seen=set()
        self.match={"id":"match_1","season":"2025/2026","kickoff_utc":x.schema.stamp(self.ko.timestamp()),
                    "home":"team_h","away":"team_a","regulation":{"home":2,"away":1}}
        self.sid="season_1"
        self.row={"id":self.match["id"],"competition_id":x.schema.COMPETITION,
             "season_id":self.sid,"status":"finished","utc_date":self.match["kickoff_utc"],
             "home_team":{"id":"team_h","name":"Home"},
             "away_team":{"id":"team_a","name":"Away"},
             "score":{"regulation":{"home":2,"away":1},"went_to_extra_time":False,
                      "went_to_penalties":False,"after_extra_time":None,"penalty_shootout":None},
             "referee_id":"referee_1"}
        self.stats={"match_id":self.match["id"],"overview":{
            f:{"all":{"home":10,"away":8},"first_half":{"home":4,"away":3},
               "second_half":{"home":6,"away":5}} for f in x.FIELDS}}
        self.ep="/v1/matches/"+self.match["id"]
        self.saved[self.ep+"/stats"]=({"data":self.stats},x.schema.stats(self.stats),self.now,None)
        for obj,name,kw in [
            (x.b.b0,"receipt",{"side_effect":lambda db,ep:self.saved.get(ep)}),
            (x.p,"raw_sha",{"side_effect":lambda db,ep:"a"*64}),
            (x.p,"was_seen",{"side_effect":lambda db,ep:ep in self.seen or ep in self.saved})]:
            q=patch.object(obj,name,**kw);q.start();self.addCleanup(q.stop)
    def inspect(self,listed=None):
        return x.inspect_match(self.db,self.match,self.sid,set() if listed is None else listed,self.now)
    def add_detail(self):
        self.saved[self.ep]=({"data":self.row},{"fixture":self.match},self.now,None)
    def test_missing_detail_eligible_with_exact_stats(self):
        r=self.inspect()
        self.assertTrue(r["eligible"])
        self.assertEqual(r["target"]["period_sum_available"],dict.fromkeys(x.FIELDS,True))
    def test_cached_detail_reuse(self):
        self.add_detail()
        r=self.inspect()
        self.assertFalse(r["eligible"])
        self.assertEqual(r["ref_id"],"referee_1")
    def test_list_id_reuse(self):
        r=self.inspect({"referee_1"})
        self.assertFalse(r["eligible"]);self.assertEqual(r["ref_id"],"referee_1")
    def test_conflict_excluded(self):
        self.add_detail()
        r=self.inspect({"referee_2"})
        self.assertTrue(r["ref_conflict"]);self.assertIsNone(r["ref_id"]);self.assertFalse(r["eligible"])
    def test_prior_history_no_retry(self):
        self.seen.add(self.ep)
        r=self.inspect()
        self.assertTrue(r["prior_detail_history"]);self.assertFalse(r["eligible"])
    def test_no_stats_not_eligible(self):
        self.saved.clear()
        self.assertFalse(self.inspect()["eligible"])
    def test_early_observation_not_eligible(self):
        payload,norm,recorded,_=self.saved[self.ep+"/stats"]
        self.saved[self.ep+"/stats"]=(payload,norm,recorded,x.schema.stamp(self.ko.timestamp()))
        r=self.inspect()
        self.assertFalse(r["stats_ok"]);self.assertFalse(r["eligible"])
    def test_yellow_exact_independent_of_fouls(self):
        self.stats["overview"]["fouls"].pop("first_half")
        self.stats["overview"]["red_cards"].pop("second_half")
        r=self.inspect()
        self.assertTrue(r["eligible"])
        self.assertEqual(r["target"]["period_sum_available"],{"fouls":False,"yellow_cards":True,"red_cards":False})
    def test_profile_support_grouped_by_id_and_field(self):
        self.add_detail()
        r=self.inspect()
        rows=[]
        for i in range(6):
            row=deepcopy(r);row["target"]["fixture"]["id"]="match_"+str(i)
            row["target"]["period_sum_available"]["red_cards"]=i==0
            rows.append(row)
        counts,distinct,per=x.profile_summary(rows)
        self.assertEqual(distinct,1)
        self.assertEqual(per["fouls"],(6,1,1,1,0))
        self.assertEqual(per["red_cards"],(1,1,0,0,0))
    def test_first_block_fixed_no_replacements(self):
        rows=[]
        for i in range(30):
            r=deepcopy(self.inspect())
            r["target"]["fixture"]["id"]="match_"+str(i)
            r["target"]["fixture"]["kickoff_utc"]=x.schema.stamp((self.ko+timedelta(days=i)).timestamp())
            r["eligible"]=i!=1
            rows.append(r)
        block,targets=x.select_block(list(reversed(rows)))
        self.assertEqual(len(block),27);self.assertEqual(len(targets),26)
        self.assertNotIn("match_27",[t["fixture"]["id"] for t in targets])
        self.assertNotIn("match_1",[t["fixture"]["id"] for t in targets])
    def test_shared_caps(self):
        state={"POL_LOCAL_ACCOUNT_BINDING_PRESENT":True,"POL_LOCAL_PENDING_ATTEMPTS":0,
            "POL_LOCAL_PENDING_PROBES":0,"POL_LOCAL_LATEST_ATTEMPT_HTTP":200,
            "POL_LOCAL_LATEST_PROBE_HTTP":200,"POL_LOCAL_UTC_DAY_CAP":800,
            "POL_LOCAL_ROLLING_MINUTE_CAP":30,"POL_LOCAL_UTC_DAY_RESERVATIONS":100,
            "POL_LOCAL_ROLLING_MINUTE_RESERVATIONS":2}
        with patch.object(x.b.pre,"preflight",return_value=state),patch.object(x.b.auto,"unresolved_attempts",return_value=[1]),patch.object(x.b.auto,"unresolved_probes",return_value=[]):
            x.check_local(self.db,self.now,28,[1])
            state["POL_LOCAL_ROLLING_MINUTE_RESERVATIONS"]=3
            with self.assertRaisesRegex(x.schema.Stop,"LOCAL_QUOTA_STOP"):x.check_local(self.db,self.now,28,[1])
            with self.assertRaisesRegex(x.schema.Stop,"LOCAL_ACCOUNT_REVIEW_REQUIRED"):x.check_local(self.db,self.now,29,[1])
    def test_unrelated_history_blocked(self):
        state={"POL_LOCAL_ACCOUNT_BINDING_PRESENT":True,"POL_LOCAL_PENDING_ATTEMPTS":0,
            "POL_LOCAL_PENDING_PROBES":0,"POL_LOCAL_LATEST_ATTEMPT_HTTP":200,
            "POL_LOCAL_LATEST_PROBE_HTTP":200,"POL_LOCAL_UTC_DAY_CAP":800,
            "POL_LOCAL_ROLLING_MINUTE_CAP":30,"POL_LOCAL_UTC_DAY_RESERVATIONS":100,
            "POL_LOCAL_ROLLING_MINUTE_RESERVATIONS":0}
        with patch.object(x.b.pre,"preflight",return_value=state),patch.object(x.b.auto,"unresolved_attempts",return_value=[1,2]),patch.object(x.b.auto,"unresolved_probes",return_value=[]):
            with self.assertRaisesRegex(x.schema.Stop,"OTHER_UNRESOLVED_HISTORY"):x.check_local(self.db,self.now,28,[1])
    def test_plan_exact_chronological_block_and_cap(self):
        catalog={season:{"id":"season_"+str(i),"finished":306}
                 for i,season in enumerate(x.SEASONS)}
        fixtures={}
        for i,season in enumerate(x.SEASONS):
            fixtures[season]={}
            for j in range(306):
                m=deepcopy(self.match)
                m["id"]=f"match_{i}_{j}"
                m["season"]=season
                m["kickoff_utc"]=x.schema.stamp((datetime(int(season[:4]),8,1,tzinfo=timezone.utc)+timedelta(hours=j)).timestamp())
                fixtures[season][m["id"]]=m
        def scoped(db,season,meta):
            return fixtures[season],4,4,{m:set() for m in fixtures[season]},{}
        sample=self.inspect()
        def inspect(db,m,sid,listed,now):
            r=deepcopy(sample)
            r["target"]["fixture"]=m
            r["target"]["season_id"]=sid
            r["target"]["endpoint"]="/v1/matches/"+m["id"]
            return r
        cov=({"data":{}},catalog,self.now,None)
        with patch.object(x.b.b0,"receipt",return_value=cov),patch.object(x.schema,"coverage",return_value=catalog),patch.object(x,"scoped_fixtures",side_effect=scoped),patch.object(x,"inspect_match",side_effect=inspect),patch.object(x,"check_local") as guard:
            by,block,plan,ok=x.make_plan(self.db,self.now,[])
        self.assertTrue(ok)
        self.assertEqual(sum(map(len,by.values())),918)
        self.assertEqual(len(block),27)
        self.assertEqual(plan["max_http_attempts"],28)
        self.assertEqual(len(plan["targets"]),27)
        self.assertEqual(len(plan["list_pins"]),15)
        guard.assert_called_once_with(self.db,self.now,28,[])
        self.assertTrue(all(t["fixture"]["season"]=="2025/2026" for t in plan["targets"]))
    def test_report_contains_no_ids_or_values(self):
        r=self.inspect()
        with redirect_stdout(io.StringIO()) as o:
            x.report({"2025/2026":[r]},[r],{"targets":[r["target"]],"max_http_attempts":2},True)
        display=o.getvalue()
        self.assertNotIn("match_1",display)
        self.assertNotIn("referee_1",display)
        self.assertIn("T15_3A_AUTHORIZED_HTTP_ATTEMPTS 0",display)
        self.assertIn("T15_3A_PREMATCH_ASSIGNMENT_CERTIFIED 0",display)

if __name__=="__main__":unittest.main()
