import os
import sqlite3
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from datetime import datetime,timezone

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"research/t15"))
import kb3_t15_2_pol_referee_plan as p

def rows(n=9):
    return {f"match_{i}":{"id":f"match_{i}","kickoff_utc":f"2025-08-{i+1:02d}T12:00:00Z"} for i in range(n)}

def period():
    return {"overview":{"fouls":{"all":{"home":5,"away":0},"first_half":{"home":2,"away":0},"second_half":{"home":3,"away":0}}}}

class PlanTests(unittest.TestCase):
    def test_exact_period(self):
        self.assertTrue(p.exact_periods(period(),"fouls"))
    def test_bad_sum(self):
        x=period();x["overview"]["fouls"]["all"]["home"]=3
        self.assertFalse(p.exact_periods(x,"fouls"))
    def test_missing_period(self):
        x=period();del x["overview"]["fouls"]["second_half"]
        self.assertFalse(p.exact_periods(x,"fouls"))
    def test_negative_bool(self):
        for v in (-1,True,0.0,None):
            x=period();x["overview"]["fouls"]["all"]["away"]=v
            self.assertFalse(p.exact_periods(x,"fouls"))
    def test_choose_thirds(self):
        m=rows();self.assertEqual([x["id"] for x in p.choose(m,m)],["match_1","match_4","match_7"])
    def test_no_fill_missing_third(self):
        m=rows();c={k:v for k,v in m.items() if int(k.split("_")[1])<3}
        self.assertEqual(len(p.choose(m,c)),1)
    def test_order_invariant(self):
        m=rows();self.assertEqual(p.choose(m,m),p.choose(dict(reversed(m.items())),m))
    def test_exclude_prior(self):
        with sqlite3.connect(":memory:") as db:
            for t in ("attempts","receipts","checkpoints"):
                db.execute("CREATE TABLE "+t+" (endpoint TEXT)")
            self.assertFalse(p.was_seen(db,"/v1/matches/match_1"))
            for table,i in (("attempts",1),("receipts",2),("checkpoints",3)):
                ep=f"/v1/matches/match_{i}"
                db.execute("INSERT INTO "+table+" VALUES (?)",(ep,))
                self.assertTrue(p.was_seen(db,ep))
            self.assertFalse(p.was_seen(db,"/v1/matches/match_4"))
    def test_hash_canonical(self):
        self.assertEqual(p.sha({"a":1,"b":2}),p.sha({"b":2,"a":1}))
    def test_plan_caps(self):
        self.assertEqual(p.MAX_DETAILS,9);self.assertEqual(p.PROPOSED_HTTP_CAP,10)
    def test_empty_field(self):
        self.assertFalse(p.exact_periods(period(),"yellow_cards"))
    def test_no_fake_missing(self):
        x=period();x["overview"]["fouls"]["all"]["away"]=None
        self.assertFalse(p.exact_periods(x,"fouls"))
    def test_make_plan_integration(self):
        from datetime import timedelta
        from collections import defaultdict
        from unittest.mock import patch
        now=datetime(2026,12,24,tzinfo=timezone.utc)
        catalog={season:{"id":f"season_{i}","finished":306,"team_stats":306}
                 for i,season in enumerate(p.SEASONS)}
        fixture_map={}
        for i,season in enumerate(p.SEASONS):
            kickoff=datetime(int(season[:4]),8,1,tzinfo=timezone.utc)
            fixture_map[season]={f"match_{i}x{j}":{"id":f"match_{i}x{j}",
                         "kickoff_utc":(kickoff+timedelta(days=j//2,hours=j%2)).isoformat(),
                         "season":season,"home":"team_h","away":"team_a"}
                         for j in range(306)}
        def fake_receipt(db,ep):
            if "/coverage/" in ep:return {},catalog,now,None
            if ep.endswith("/stats"):
                return {"data":period()}, p.schema.stats(period()), now, None
            return None
        def fake_scope(db,season,meta):return fixture_map[season],4,4,defaultdict(set),defaultdict(set)
        account={"POL_LOCAL_ACCOUNT_BINDING_PRESENT":True, "POL_LOCAL_PENDING_ATTEMPTS":0,
                 "POL_LOCAL_PENDING_PROBES":0,"POL_LOCAL_UTC_DAY_RESERVATIONS":0,
                 "POL_LOCAL_UTC_DAY_CAP":800,"POL_LOCAL_ROLLING_MINUTE_RESERVATIONS":0,
                 "POL_LOCAL_ROLLING_MINUTE_CAP":30,"POL_LOCAL_LATEST_ATTEMPT_HTTP":200,
                 "POL_LOCAL_LATEST_PROBE_HTTP":200}
        with patch.object(p,"receipt",side_effect=fake_receipt), patch.object(p.schema,"coverage",return_value=catalog), patch.object(p,"scoped_fixtures",side_effect=fake_scope), patch.object(p,"account_preflight",return_value=account), patch.object(p,"was_seen",return_value=False), patch.object(p,"raw_sha",return_value="a"*64):
            plan,c,a,ok=p.make_plan(None,now)
            self.assertTrue(ok)
            self.assertEqual(len(plan["targets"]),9)
            self.assertEqual(len(set(x["endpoint"] for x in plan["targets"])),9)
            self.assertEqual([x["SELECTED"] for x in c.values()],[3,3,3])
            self.assertEqual(p.sha(plan),p.sha(p.make_plan(None,now)[0]))
            account["POL_LOCAL_PENDING_PROBES"]=1
            self.assertFalse(p.make_plan(None,now)[3])
            account["POL_LOCAL_PENDING_PROBES"]=0
            account["POL_LOCAL_ROLLING_MINUTE_RESERVATIONS"]=21
            self.assertFalse(p.make_plan(None,now)[3])

if __name__=="__main__":unittest.main()
