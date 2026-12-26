"""Offline-only; fake transport; synthetic SQLite, no real history/key."""
from contextlib import ExitStack,closing
from datetime import datetime,timezone
from pathlib import Path
import json
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
import kb3_t15_2b2_execute as x

EPOCH=datetime(2026,12,26,4,tzinfo=timezone.utc).timestamp()
KEY="testKey_123456789"


class ExecuteTests(unittest.TestCase):
    def setUp(self):
        stack=ExitStack()
        self.addCleanup(stack.close)
        self.db=stack.enter_context(closing(sqlite3.connect(":memory:",isolation_level=None)))
        self.db.executescript(x.c.SQL)
        self.db.executescript(x.auto.SQL)
        self.db.execute("INSERT INTO settings VALUES ('key_sha',?)",(x.c.digest(KEY.encode()),))
        self.directory=Path(stack.enter_context(tempfile.TemporaryDirectory()))/"b2"
        self.t=EPOCH
        self.calls=[]
        self.remaining=[1000,60]
        self.guard={"POL_LOCAL_ACCOUNT_BINDING_PRESENT":True,"POL_LOCAL_PENDING_ATTEMPTS":0,
            "POL_LOCAL_PENDING_PROBES":0,"POL_LOCAL_LATEST_ATTEMPT_HTTP":200,
            "POL_LOCAL_LATEST_PROBE_HTTP":200,"POL_LOCAL_UTC_DAY_RESERVATIONS":8,
            "POL_LOCAL_ROLLING_MINUTE_RESERVATIONS":0,"POL_LOCAL_UTC_DAY_CAP":800,
            "POL_LOCAL_ROLLING_MINUTE_CAP":30}
        stack.enter_context(patch.object(x.pre,"preflight",return_value=self.guard))
        self.b1_report={"status":"COMPLETE","attempts":8,"catalogs":{},
            "quota":{"day":{"remaining":992},"minute":{"remaining":52}}}
        b1_rows=[(0,x.b1.PROBE,0,0,200,"ACCEPTED","{}",None,"","0"*64)]
        for i,(scope,cid) in enumerate(x.b1.COMPETITIONS.items(),1):
            seasons=[]
            for j,(label,(finished,stats)) in enumerate(zip(x.planner.SEASONS,x.planner.EXPECTED[scope])):
                seasons.append({"id":f"season_{i}{j}","year":label,"events":{"finished":finished},
                                "data_types":{"team_stats":{"covered_events":stats}}})
            payload={"data":{"id":cid,"seasons":seasons}}
            normalized=x.b1.catalog(payload,cid)
            self.b1_report["catalogs"][scope]=normalized["historical_seasons"]
            raw=json.dumps(payload).encode()
            sha=x.c.digest(raw)
            ep="/v1/coverage/leagues/"+cid
            self.db.execute("INSERT INTO raw VALUES(?,?)",(sha,raw))
            rid=self.db.execute("""INSERT INTO receipts(endpoint,sha,raw_sha,recorded_utc,origin,decision)
                VALUES(?,?,?,?,?,?)""",(ep,sha,sha,x.schema.stamp(EPOCH-10),
                "LEGACY_LOCAL_FILE","ACCEPTED")).lastrowid
            self.db.execute("INSERT INTO checkpoints VALUES(?,?,?)",(ep,rid,json.dumps(normalized)))
            b1_rows.append((i,ep,0,rid,200,"ACCEPTED","{}",sha,"",sha))
        stack.enter_context(patch.object(x.b1,"arows",return_value=b1_rows))
        stack.enter_context(patch.object(x.planner,"verify_b1_marker",return_value=self.b1_report))
        self.plan=x.planner.make_plan(self.db,self.b1_report,x.pilot.now_utc(EPOCH))[0]
        stack.enter_context(patch.object(x,"PLAN_SHA",x.pilot.plan.sha(self.plan)))
        self.payload={x.b1.PROBE:{"data":{"id":x.schema.COMPETITION}}}
        for i,t in enumerate(self.plan["targets"]):
            self.payload[t["endpoint"]]={"meta":{"total_pages":t["declared_finished"],
                    "current_page":1,"per_page":1},
                "data":[{"id":f"match_{i}","competition_id":t["competition_id"],
                    "season_id":t["season_id"],"status":"finished",
                    "utc_date":t["season"][:4]+"-08-03T12:00:00Z",
                    "home_team":{"id":f"team_h{i}","name":"Home"},
                    "away_team":{"id":f"team_a{i}","name":"Away"},
                    "score":{"regulation":{"home":2,"away":1},
                        "went_to_extra_time":False,"went_to_penalties":False,
                        "after_extra_time":None,"penalty_shootout":None}}]}

    def clock(self):
        self.t+=.01
        return self.t

    def send(self,ep,key):
        self.assertEqual(key,KEY)
        self.calls.append(ep)
        self.assertLessEqual(len(self.calls),22)
        self.remaining=[v-1 for v in self.remaining]
        headers=[]
        for prefix,limit,remaining,reset in (
            ("X-Daily-Quota",1000,self.remaining[0],int(EPOCH-EPOCH%86400+86400)),
            ("X-RateLimit",60,self.remaining[1],int(EPOCH)+60)):
            headers += [(prefix+"-"+k,str(v)) for k,v in (
                ("Limit",limit),("Remaining",remaining),("Reset",reset))]
        return 200,headers,json.dumps(self.payload[ep]).encode()

    def run_b(self,send=None):
        return x.run(self.db,self.directory,KEY,send=send or self.send,clock=self.clock)

    def test_complete_and_no_pollution(self):
        result=self.run_b()
        self.assertEqual(self.calls,[x.b1.PROBE]+[t["endpoint"] for t in self.plan["targets"]])
        self.assertEqual(result["status"],"COMPLETE")
        self.assertEqual(len(result["samples"]),21)
        self.assertEqual(len({s["match_id"] for s in result["samples"]}),21)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM fixtures").fetchone()[0],0)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM checkpoints").fetchone()[0],28)
        self.assertEqual(x.audit(self.db,self.plan),result)
        self.assertFalse(any("score" in s or "regulation" in s for s in result["samples"]))
        self.assertTrue(all(s["phase_scope"]=="UNVERIFIED" for s in result["samples"]))

    def test_once_only(self):
        self.run_b()
        with self.assertRaisesRegex(x.schema.Stop,"APPROVAL_ALREADY_USED"):self.run_b()
        self.assertEqual(len(self.calls),22)

    def test_old_list_blocks_before_probe(self):
        ep=self.plan["targets"][0]["endpoint"]
        self.db.execute("INSERT INTO checkpoints VALUES(?,?,?)",(ep,1,"{}"))
        with self.assertRaisesRegex(x.schema.Stop,"APPROVED_PLAN_CHANGED"):self.run_b()
        self.assertEqual(self.calls,[])

    def test_local_cap_stops(self):
        self.guard["POL_LOCAL_ROLLING_MINUTE_RESERVATIONS"]=9
        with self.assertRaisesRegex(x.schema.Stop,"ORIGINAL_LOCAL_GUARDS_STOP"):self.run_b()
        self.assertEqual(self.calls,[])

    def test_provider_insufficient_stops(self):
        self.remaining=[21,60]
        with self.assertRaisesRegex(x.schema.Stop,"PROVIDER_QUOTA_INSUFFICIENT"):self.run_b()
        self.assertEqual(self.calls,[x.b1.PROBE])

    def test_http_failure(self):
        def send(ep,key):
            self.calls.append(ep)
            return 429,[],b"{}"
        with self.assertRaisesRegex(x.schema.Stop,"HTTP_STOP"):self.run_b(send)
        self.assertEqual(len(self.calls),1)

    def test_mismatch_count_stops(self):
        ep=self.plan["targets"][0]["endpoint"]
        self.payload[ep]["meta"]["total_pages"]-=1
        with self.assertRaisesRegex(x.schema.Stop,"LIST_CATALOG_COUNT_MISMATCH"):self.run_b()
        self.assertEqual(len(self.calls),2)

    def test_scope_mismatch_stops(self):
        ep=self.plan["targets"][0]["endpoint"]
        self.payload[ep]["data"][0]["season_id"]="season_wrong"
        with self.assertRaisesRegex(x.schema.Stop,"LIST_SCOPE_MISMATCH"):self.run_b()
        self.assertEqual(len(self.calls),2)

    def test_non_regulation_stops(self):
        ep=self.plan["targets"][0]["endpoint"]
        self.payload[ep]["data"][0]["score"]["went_to_extra_time"]=True
        with self.assertRaisesRegex(x.schema.Stop,"NON_REGULATION_MATCH"):self.run_b()
        self.assertEqual(len(self.calls),2)

    def test_native_duplicate_stops(self):
        ep=self.plan["targets"][1]["endpoint"]
        self.payload[ep]["data"][0]["id"]="match_0"
        with self.assertRaisesRegex(x.schema.Stop,"DUPLICATE_SAMPLE_MATCH"):self.run_b()
        self.assertEqual(len(self.calls),3)

    def test_existing_match_stops(self):
        self.db.execute("INSERT INTO fixtures VALUES(?,?)",("match_0","{}"))
        with self.assertRaisesRegex(x.schema.Stop,"MATCH_ALREADY_IN_EXISTING_FIXTURES"):self.run_b()
        self.assertEqual(len(self.calls),2)

    def test_prior_subresource_stops(self):
        self.db.execute("INSERT INTO checkpoints VALUES(?,?,?)",("/v1/matches/match_0/stats",1,"{}"))
        with self.assertRaisesRegex(x.schema.Stop,"MATCH_PRIOR_SUBRESOURCE_REVIEW_REQUIRED"):self.run_b()
        self.assertEqual(len(self.calls),2)

    def test_bad_quota_stops(self):
        def send(ep,key):
            status,h,raw=self.send(ep,key)
            return status,h[:-1],raw
        with self.assertRaisesRegex(x.schema.Stop,"UNKNOWN_RESPONSE_QUOTA"):self.run_b(send)
        self.assertEqual(len(self.calls),1)

    def test_credential_withheld(self):
        self.payload[self.plan["targets"][0]["endpoint"]]["data"][0]["note"]=KEY
        with self.assertRaisesRegex(x.schema.Stop,"RESPONSE_BODY_WITHHELD"):self.run_b()
        self.assertFalse(any(KEY.encode() in r[0] for r in self.db.execute("SELECT body FROM raw")))

    def test_interruption_no_retry(self):
        def send(ep,key):
            self.calls.append(ep)
            raise OSError("interruption")
        with self.assertRaises(OSError):self.run_b(send)
        self.assertEqual(x.used(self.db),1)
        with self.assertRaisesRegex(x.schema.Stop,"APPROVAL_ALREADY_USED"):self.run_b()
        self.assertEqual(len(self.calls),1)

    def test_audit_corruption(self):
        self.run_b()
        self.db.execute("UPDATE checkpoints SET normalized='{}' WHERE endpoint=?",
                        (self.plan["targets"][0]["endpoint"],))
        with self.assertRaisesRegex(x.schema.Stop,"LIST_NORMALIZED_DRIFT"):x.audit(self.db,self.plan)

if __name__=="__main__":unittest.main()
