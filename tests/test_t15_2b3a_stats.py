"""Offline-only; fake transport; synthetic B2 owner completion & B3 stats."""
import json
import io
from contextlib import redirect_stdout
from unittest.mock import patch
import unittest
import test_t15_2b2_suffix_execute as fixture
import test_t15_2b2_execute as base
import kb3_t15_2b3a_stats as a


class StatsTests(unittest.TestCase):
    def setUp(self):
        self.f=fixture.SuffixTests("test_complete_suffix_without_repeat")
        self.addCleanup(self.f.doCleanups)
        self.f.setUp()
        rejected={("FRA","2024/2025"),("GER","2023/2024"),
                  ("GER","2025/2026"),("NED","2025/2026")}
        for t in self.f.p["targets"]:
            if (t["scope"],t["season"]) in rejected:
                self.f.f.payload[t["endpoint"]]["data"][0]["score"]["went_to_extra_time"]=True
        out=self.f.run_s()
        self.assertEqual(len(out["accepted"]),14)
        self.assertEqual(len(out["negatives"]),4)
        self.db=self.f.db
        self.store=self.f.directory.parent
        self.directory=self.store/"stats"
        self.calls=[]
        self.remaining=[969,60]
        p=patch.object(a.s,"DIRNAME",self.f.directory.name);p.start();self.addCleanup(p.stop)
        self.source,self.bad=a.source_state(self.db,self.store)
        self.payload={a.b1.PROBE:{"data":{"id":a.schema.COMPETITION}}}
        for t in self.source:
            m=t["sample"]
            self.payload[t["stats_endpoint"]]={"data":{"match_id":m["match_id"],
                "competition_id":m["competition_id"],"season_id":m["season_id"],
                "home_team_id":m["home"],"away_team_id":m["away"],
                "overview":{field:{"all":{"home":10,"away":8},"first_half":{"home":4,"away":3},
                    "second_half":{"home":6,"away":5}} for field in a.FIELDS}}}

    def clock(self):
        return self.f.f.clock()

    def send(self,ep,key):
        self.assertEqual(key,base.KEY)
        self.calls.append(ep)
        self.assertLessEqual(len(self.calls),17)
        self.remaining=[v-1 for v in self.remaining]
        h=[]
        epoch=base.EPOCH
        for prefix,limit,remaining,reset in (
            ("X-Daily-Quota",1000,self.remaining[0],int(epoch-epoch%86400+86400)),
            ("X-RateLimit",60,self.remaining[1],int(epoch)+60)):
            h.extend((prefix+"-"+k,str(v)) for k,v in (
                ("Limit",limit),("Remaining",remaining),("Reset",reset)))
        return 200,h,json.dumps(self.payload[ep]).encode()

    def run_a(self,send=None):
        with redirect_stdout(io.StringIO()):
            return a.run(self.db,self.directory,base.KEY,send=send or self.send,clock=self.clock)

    def test_exact_16_stats(self):
        out=self.run_a()
        self.assertEqual(out["status"],"COMPLETE")
        self.assertEqual(len(out["accepted"]),16)
        self.assertEqual(out["attempts"],17)
        self.assertEqual(self.calls,[a.b1.PROBE]+[t["stats_endpoint"] for t in self.source])
        self.assertTrue(all(v["period_sum_available"]["fouls"] for v in out["accepted"]))
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM fixtures").fetchone()[0],0)
        self.assertEqual(len(a.auto.unresolved_attempts(self.db)),5)

    def test_reuse_verified_legacy(self):
        ep=self.source[0]["stats_endpoint"]
        raw=json.dumps(self.payload[ep]).encode()
        sha=a.c.digest(raw)
        self.db.execute("INSERT INTO raw VALUES(?,?)",(sha,raw))
        rid=self.db.execute("""INSERT INTO receipts(endpoint,sha,raw_sha,recorded_utc,origin,decision)
             VALUES(?,?,?,?,?,?)""",(ep,sha,sha,a.schema.stamp(base.EPOCH-10),
             "LEGACY_LOCAL_FILE","ACCEPTED")).lastrowid
        self.db.execute("INSERT INTO checkpoints VALUES(?,?,?)",(ep,rid,"{}"))
        out=self.run_a()
        self.assertEqual(len(out["reused"]),1)
        self.assertEqual(len(out["accepted"]),15)
        self.assertEqual(out["attempts"],16)
        self.assertNotIn(ep,self.calls)

    def test_partial_periods_do_not_stop(self):
        ep=self.source[0]["stats_endpoint"]
        self.payload[ep]["data"]["overview"]["fouls"].pop("first_half")
        out=self.run_a()
        self.assertFalse(out["accepted"][0]["period_sum_available"]["fouls"])
        self.assertEqual(len(out["accepted"]),16)

    def test_endpoint_bound_no_echo(self):
        t=self.source[0]
        self.payload[t["stats_endpoint"]]["data"].pop("match_id")
        out=self.run_a()
        self.assertEqual(out["accepted"][0]["identity"],"LIVE_ENDPOINT_BOUND_TO_VERIFIED_LIST")

    def test_wrong_match_stops(self):
        self.payload[self.source[0]["stats_endpoint"]]["data"]["match_id"]="match_wrong"
        with self.assertRaisesRegex(a.schema.Stop,"STATS_SUBRESOURCE_IDENTITY_CONFLICT"):
            self.run_a()
        self.assertEqual(len(self.calls),2)

    def test_wrong_team_stops(self):
        self.payload[self.source[0]["stats_endpoint"]]["data"]["home_team_id"]="team_wrong"
        with self.assertRaisesRegex(a.schema.Stop,"STATS_SUBRESOURCE_IDENTITY_CONFLICT"):
            self.run_a()
        self.assertEqual(len(self.calls),2)

    def test_404_stops(self):
        def send(ep,key):
            if ep!=a.b1.PROBE:
                self.calls.append(ep)
                return 404,[],b"{}"
            return self.send(ep,key)
        with self.assertRaisesRegex(a.schema.Stop,"HTTP_STOP"):self.run_a(send)
        self.assertEqual(len(self.calls),2)

    def test_quota_insufficient_stops(self):
        self.remaining=[16,60]
        with self.assertRaisesRegex(a.schema.Stop,"PROVIDER_QUOTA_INSUFFICIENT"):self.run_a()
        self.assertEqual(self.calls,[a.b1.PROBE])

    def test_no_retry_after_success(self):
        self.run_a()
        with self.assertRaisesRegex(a.schema.Stop,"APPROVAL_ALREADY_USED"):self.run_a()
        self.assertEqual(len(self.calls),17)

    def test_other_history_blocks(self):
        self.db.execute("INSERT INTO attempts(endpoint,started,approval_sha) VALUES(?,?,?)",
                         ("/unrelated",0,"other"))
        with self.assertRaisesRegex(a.schema.Stop,"OTHER_UNRESOLVED_HISTORY"):self.run_a()
        self.assertEqual(self.calls,[])

    def test_legacy_echo_reuse_required(self):
        ep=self.source[0]["stats_endpoint"]
        payload=self.payload[ep]
        payload["data"].pop("match_id")
        raw=json.dumps(payload).encode()
        sha=a.c.digest(raw)
        self.db.execute("INSERT INTO raw VALUES(?,?)",(sha,raw))
        rid=self.db.execute("""INSERT INTO receipts(endpoint,sha,raw_sha,recorded_utc,origin,decision)
             VALUES(?,?,?,?,?,?)""",(ep,sha,sha,a.schema.stamp(base.EPOCH-10),
             "LEGACY_LOCAL_FILE","ACCEPTED")).lastrowid
        self.db.execute("INSERT INTO checkpoints VALUES(?,?,?)",(ep,rid,"{}"))
        with self.assertRaisesRegex(a.schema.Stop,"LEGACY_STATS_MATCH_ECHO_REQUIRED"):self.run_a()
        self.assertEqual(self.calls,[])

    def test_credential_withheld(self):
        self.payload[self.source[0]["stats_endpoint"]]["data"]["note"]=base.KEY
        with self.assertRaisesRegex(a.schema.Stop,"RESPONSE_BODY_WITHHELD"):self.run_a()
        self.assertFalse(any(base.KEY.encode() in row[0] for row in self.db.execute("SELECT body FROM raw")))

if __name__=="__main__":unittest.main()
