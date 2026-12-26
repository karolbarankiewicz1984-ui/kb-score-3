"""Synthetic ledger only; zero network."""
from contextlib import closing, ExitStack
from datetime import datetime, timezone
import sqlite3
import unittest
from unittest.mock import patch
import kb3_t15_2b2_plan as b

class PlanTests(unittest.TestCase):
    def setUp(self):
        stack=ExitStack()
        self.addCleanup(stack.close)
        self.db=stack.enter_context(closing(sqlite3.connect(":memory:",isolation_level=None)))
        self.db.executescript(b.c.SQL)
        self.db.executescript(b.auto.SQL)
        self.now=datetime(2026,12,26,4,tzinfo=timezone.utc)
        self.report={"status":"COMPLETE","attempts":8,"catalogs":{},
                     "quota":{"day":{"remaining":992},"minute":{"remaining":52}}}
        self.rows=[]
        for i,ep in enumerate(b.b1.ENDPOINTS):
            sha=str(i)*64
            self.rows.append((i,ep,0,i,200,"ACCEPTED","{}",sha if i else None,"",sha))
        for i,(scope,counts) in enumerate(b.EXPECTED.items(),1):
            self.report["catalogs"][scope]={s:{"id":f"season_{i}{j}","finished":f,
                 "team_stats":t} for j,(s,(f,t)) in enumerate(zip(b.SEASONS,counts))}
        self.guard={"POL_LOCAL_ACCOUNT_BINDING_PRESENT":True,"POL_LOCAL_PENDING_ATTEMPTS":0,
            "POL_LOCAL_PENDING_PROBES":0,"POL_LOCAL_LATEST_ATTEMPT_HTTP":200,
            "POL_LOCAL_LATEST_PROBE_HTTP":200,"POL_LOCAL_UTC_DAY_RESERVATIONS":8,
            "POL_LOCAL_ROLLING_MINUTE_RESERVATIONS":0,"POL_LOCAL_UTC_DAY_CAP":800,
            "POL_LOCAL_ROLLING_MINUTE_CAP":30}
        stack.enter_context(patch.object(b.b1,"arows",return_value=self.rows))
        stack.enter_context(patch.object(b.pre,"preflight",return_value=self.guard))

    def plan(self):
        return b.make_plan(self.db,self.report,self.now)

    def test_exact_21_22_deterministic(self):
        p,rows,ok,_=self.plan()
        self.assertTrue(ok)
        self.assertEqual(len(p["targets"]),21)
        self.assertEqual(p["proposed_max_http_attempts"],22)
        self.assertEqual(sum(r["declared_finished"] for r in rows),7084)
        self.assertEqual(sum(r["declared_team_stats"] for r in rows),7080)
        self.assertEqual(p,b.make_plan(self.db,self.report,self.now)[0])
        self.assertTrue(all(x["endpoint"].endswith("&status=finished&page=1&per_page=1") for x in p["targets"]))
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM attempts").fetchone()[0],0)

    def test_reuse_exact_checkpoint(self):
        p,_,_,_=self.plan()
        ep=p["targets"][0]["endpoint"]
        self.db.execute("INSERT INTO checkpoints VALUES(?,?,?)",(ep,1,"{}"))
        p,rows,_,_=self.plan()
        self.assertEqual(rows[0]["status"],"REUSE_REVIEW_REQUIRED")
        self.assertEqual(len(p["targets"]),20)
        self.assertNotIn(ep,[x["endpoint"] for x in p["targets"]])

    def test_season_only_legacy_attempt(self):
        sid=self.report["catalogs"]["BEL"][b.SEASONS[0]]["id"]
        self.db.execute("INSERT INTO attempts(endpoint,started,approval_sha) VALUES(?,?,?)",
             (f"/v1/matches?season_id={sid}&status=finished&per_page=1",0,"old"))
        with patch.object(b.auto,"check_history"):
            p,rows,_,_=self.plan()
        self.assertEqual(rows[0]["status"],"REUSE_REVIEW_REQUIRED")
        self.assertEqual(len(p["targets"]),20)

    def test_competition_only_blocks_entire_league(self):
        cid=b.b1.COMPETITIONS["BEL"]
        self.db.execute("INSERT INTO checkpoints VALUES(?,?,?)",(f"/v1/matches?competition_id={cid}&page=1",1,"{}"))
        p,rows,_,_=self.plan()
        self.assertEqual([r["status"] for r in rows[:3]],["REUSE_REVIEW_REQUIRED"]*3)
        self.assertEqual(len(p["targets"]),18)

    def test_cross_competition_conflict_blocks(self):
        sid=self.report["catalogs"]["BEL"][b.SEASONS[0]]["id"]
        self.db.execute("INSERT INTO checkpoints VALUES(?,?,?)",
             (f"/v1/matches?competition_id=competition_foreign&season_id={sid}",1,"{}"))
        self.assertEqual(self.plan()[1][0]["status"],"REUSE_REVIEW_REQUIRED")

    def test_mismatch_blocks(self):
        self.report["catalogs"]["TUR"][b.SEASONS[0]]["finished"]-=1
        with self.assertRaisesRegex(b.schema.Stop,"B1_OWNER_COUNTS_MISMATCH"):self.plan()

    def test_incomplete_blocks(self):
        self.report["status"]="INCOMPLETE_REVIEW_REQUIRED"
        with self.assertRaisesRegex(b.schema.Stop,"B1_NOT_COMPLETE"):self.plan()

    def test_last_quota_mismatch(self):
        self.report["quota"]["day"]["remaining"]=991
        with self.assertRaisesRegex(b.schema.Stop,"B1_OWNER_QUOTA_RECEIPT_MISMATCH"):self.plan()

    def test_missing_receipt_blocks(self):
        self.rows[1]=self.rows[1][:7]+(None,)+self.rows[1][8:]
        with self.assertRaisesRegex(b.schema.Stop,"B1_COVERAGE_HASH_MISMATCH"):self.plan()

    def test_local_cap_no_authorization(self):
        self.guard["POL_LOCAL_ROLLING_MINUTE_RESERVATIONS"]=9
        self.assertFalse(self.plan()[2])

if __name__=="__main__":unittest.main()
