"""Offline-only B3b planner: synthetic receipts; never sends HTTP."""
from copy import deepcopy
from datetime import datetime,timezone
from contextlib import redirect_stdout
import io
import unittest
from unittest.mock import patch, Mock

import kb3_t15_2b3b_plan as p

# Separate fixture transcription from owner terminal 26 Dec 09:16 CET.
# Columns: STATS FOULS_SUM YELLOW_SUM RED_SUM LIST_REFEREE_ID.
OWNER_AUDIT = {
    "BEL": (2, 0, 2, 2, 2),
    "ESP": (3, 1, 3, 3, 3),
    "FRA": (2, 1, 1, 2, 2),
    "GER": (1, 0, 1, 1, 1),
    "ITA": (3, 1, 3, 3, 3),
    "NED": (2, 0, 2, 2, 2),
    "TUR": (3, 1, 3, 3, 3),
}

class PlannerTests(unittest.TestCase):
    def setUp(self):
        self.db=Mock()
        self.source=[]; self.rows=[]; self.saved={}; self.hashes={}; self.stats={}; self.seen=set()
        self.now=datetime(2026,12,26,tzinfo=timezone.utc)
        self.bad=[("reviewed",i) for i in range(5)]
        for scope, years in p.a.EXPECTED.items():
            for i,year in enumerate(years):
                mid=f"match_{scope.lower()}{i}"
                kickoff=f"{year[:4]}-08-03T10:00:00.000000Z"
                m={"scope":scope,"season":year,"match_id":mid,
                   "competition_id":p.b1.COMPETITIONS[scope],"season_id":f"season_{scope.lower()}{i}",
                   "kickoff_utc":kickoff,"home":f"team_{scope.lower()}h{i}",
                   "away":f"team_{scope.lower()}a{i}","regulation_verified":True}
                le=f"/v1/matches?{scope}{i}"; st="/v1/matches/"+mid+"/stats"
                row={"id":mid,"competition_id":m["competition_id"],"season_id":m["season_id"],
                     "utc_date":kickoff,"status":"finished","home_team":{"id":m["home"]},
                     "away_team":{"id":m["away"]},"referee_id":f"referee_{scope.lower()}{i}",
                     "score":{"went_to_extra_time":False,"went_to_penalties":False,"after_extra_time":None,
                              "penalty_shootout":None,"regulation":{"home":1,"away":2}}}
                self.hashes[le]=p.sha(row)
                self.saved[le]=({"data":[row]},m,self.now,"2026-12-26T00:00:00Z")
                t={"sample":m,"list_endpoint":le,"list_sha256":self.hashes[le],
                   "stats_endpoint":st,"list_referee_shape":"ID"}
                summary={"scope":scope,"season":year,"match_id":mid,"list_sha256":t["list_sha256"],
                    "list_referee_shape":"ID","identity":"MATCH_ID_ECHO",
                    "classification":"SOURCE_NATIVE_PROVISIONAL","phase_scope":"UNVERIFIED",
                    "period_sum_available":{"fouls":i<OWNER_AUDIT[scope][1],
                                           "yellow_cards":i<OWNER_AUDIT[scope][2],"red_cards":i<OWNER_AUDIT[scope][3]}}
                self.source.append(t); self.rows.append(summary)
                self.stats[st]={"sha256":p.sha(summary),"summary":summary}
        self.result={"status":"COMPLETE","plan_sha256":p.BOUND_PLAN,"attempts":17,
            "accepted":self.rows,"reused":[],"blocked":[],
            "quota":{"day":{"remaining":952},"minute":{"remaining":43}}}
        for obj,name,kw in [
            (p.b0,"receipt",{"side_effect":lambda db,ep:self.saved.get(ep)}),
            (p.pilot.plan,"raw_sha",{"side_effect":lambda db,ep:self.hashes[ep]}),
            (p.a,"cache",{"side_effect":lambda db,t:self.stats.get(t["stats_endpoint"])}),
            (p.pilot.plan,"was_seen",{"side_effect":lambda db,ep:ep in self.seen}),
            (p.auto,"unresolved_attempts",{"return_value":self.bad}),
            (p.auto,"unresolved_probes",{"return_value":[]}),
            (p.s,"check_local",{"return_value":None})]:
            q=patch.object(obj,name,**kw);q.start();self.addCleanup(q.stop)

    def plan(self):
        return p.make_plan(self.db,self.source,self.bad,self.result,self.now.timestamp())

    def detail(self, i=0):
        t=self.source[i]; ep="/v1/matches/"+t["sample"]["match_id"]
        row=deepcopy(self.saved[t["list_endpoint"]][0]["data"][0])
        self.saved[ep]=({"data":row},{},self.now,"2026-12-26T00:00:00Z")
        self.hashes[ep]=p.sha(row)
        return ep,row

    def test_exact_cohort_limit_and_determinism(self):
        plan,ok=self.plan()
        self.assertTrue(ok)
        self.assertEqual(len(plan["targets"]),16)
        self.assertEqual(plan["max_http_attempts"],17)
        self.assertTrue(plan["no_stats"] and plan["no_retry"] and plan["no_lineups"])
        self.assertEqual(sum(t["period_sum_available"]["fouls"] for t in plan["targets"]),4)
        self.assertEqual(p.sha(plan),p.sha(self.plan()[0]))
        self.db.execute.assert_not_called()

    def test_owner_audit_transcription(self):
        self.assertEqual(p.EXPECTED, OWNER_AUDIT)
        self.assertEqual(tuple(map(sum,zip(*OWNER_AUDIT.values()))),(16,4,15,16,16))
        plan,ok=self.plan()
        self.assertTrue(ok)
        self.assertEqual(sum(t["period_sum_available"]["yellow_cards"] for t in plan["targets"]),15)

    def test_previous_wrong_fra_pin_fails_with_scope(self):
        with patch.dict(p.EXPECTED,{"FRA":(2,1,2,2,2)}):
            with self.assertRaisesRegex(p.schema.Stop,
                   "B3A_OWNER_AGGREGATE_MISMATCH FRA actual=2/1/1/2/2 expected=2/1/2/2/2"):
                self.plan()

    def test_result_aggregate_drift_stops(self):
        self.rows[0]["period_sum_available"]["fouls"]=True
        with self.assertRaisesRegex(p.schema.Stop,"B3A_OWNER_AGGREGATE_MISMATCH"):self.plan()

    def test_result_plan_drift_stops(self):
        self.result["plan_sha256"]="bad"
        with self.assertRaisesRegex(p.schema.Stop,"B3A_OWNER_RESULT_MISMATCH"):self.plan()

    def test_stats_hash_and_identity_checked(self):
        self.stats[self.source[0]["stats_endpoint"]]["summary"]=dict(self.rows[0],identity="OTHER")
        with self.assertRaisesRegex(p.schema.Stop,"B3A_STATS_RECEIPT_DRIFT"):self.plan()

    def test_list_hash_drift_stops(self):
        self.hashes[self.source[0]["list_endpoint"]]="bad"
        with self.assertRaisesRegex(p.schema.Stop,"B2_LIST_RECEIPT_DRIFT"):self.plan()

    def test_reuse_verified_detail(self):
        ep,row=self.detail()
        plan,ok=self.plan()
        self.assertTrue(ok)
        self.assertEqual(len(plan["reused"]),1)
        self.assertEqual(len(plan["targets"]),15)
        self.assertEqual(plan["max_http_attempts"],16)
        self.assertNotIn(ep,[t["detail_endpoint"] for t in plan["targets"]])

    def test_referee_conflict_stops(self):
        ep,row=self.detail();row["referee_id"]="referee_wrong"
        with self.assertRaisesRegex(p.schema.Stop,"DETAIL_REFEREE_NOT_CORROBORATED"):self.plan()

    def test_match_conflict_stops(self):
        ep,row=self.detail();row["id"]="match_wrong"
        with self.assertRaisesRegex(p.schema.Stop,"DETAIL_IDENTITY_CONFLICT"):self.plan()

    def test_nonregulation_detail_stops(self):
        ep,row=self.detail();row["score"]["went_to_extra_time"]=True
        with self.assertRaisesRegex(p.schema.Stop,"NON_REGULATION_MATCH"):self.plan()

    def test_prior_history_is_not_retry(self):
        ep="/v1/matches/"+self.source[0]["sample"]["match_id"];self.seen.add(ep)
        plan,ok=self.plan()
        self.assertEqual(len(plan["prior_history_blocked"]),1)
        self.assertNotIn(ep,[t["detail_endpoint"] for t in plan["targets"]])
        with redirect_stdout(io.StringIO()) as out:p.report(plan,ok)
        self.assertIn("PLAN_BLOCKED_REVIEW_REQUIRED",out.getvalue())

    def test_quota_block(self):
        with patch.object(p.s,"check_local",side_effect=p.schema.Stop("LOCAL_QUOTA_STOP")):
            plan,ok=self.plan()
        self.assertFalse(ok)

    def test_output_is_aggregate_and_no_calls(self):
        plan,ok=self.plan()
        with redirect_stdout(io.StringIO()) as out:p.report(plan,ok)
        text=out.getvalue()
        self.assertIn("T15_2B3B_AUTHORIZED_HTTP_ATTEMPTS 0",text)
        self.assertIn("PLAN_READY_FOR_SEPARATE_HTTP_APPROVAL",text)
        self.assertIn("PHASE_CROSS_PROVIDER_QUALIFICATION_PENDING True",text)
        self.assertNotIn("referee_bel",text)
        self.assertNotIn("match_bel",text)
        self.assertNotIn("/v1/matches",text)

if __name__=="__main__":unittest.main()
