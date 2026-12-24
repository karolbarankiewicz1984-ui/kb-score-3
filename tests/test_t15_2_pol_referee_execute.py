"""Offline-only tests. Every send is injected; no network, no real owner data."""
from contextlib import ExitStack
from datetime import datetime, timezone
from pathlib import Path
import json
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import kb3_t15_2_pol_referee_execute as x

EPOCH = datetime(2026,12,24,1,tzinfo=timezone.utc).timestamp()
KEY = "testKey_123456789"


class LiveTests(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.db = self.stack.enter_context(sqlite3.connect(":memory:", isolation_level=None))
        self.db.executescript(x.c.SQL)
        self.db.executescript(x.auto.SQL)
        self.db.execute("INSERT INTO settings VALUES ('key_sha',?)",(x.c.digest(KEY.encode()),))
        self.dir = Path(self.stack.enter_context(tempfile.TemporaryDirectory()))/"pilot"
        self.t = EPOCH
        self.calls = []
        self.remaining = [998,58]
        self.details = {}
        self.targets = []
        for i in range(4):
            season = "2024/2025" if i==0 else "2025/2026"
            sid = "season_a" if i==0 else "season_b"
            mid = f"match_test{i}"
            row = {"id":mid,"season_id":sid,"competition_id":x.schema.COMPETITION,
                   "utc_date":season[:4]+"-08-03T12:00:00Z","status":"finished",
                   "home_team":{"id":"team_home","name":"Home"},
                   "away_team":{"id":"team_away","name":"Away"},
                   "score":{"regulation":{"home":2,"away":1},
                            "went_to_extra_time":False,"went_to_penalties":False,
                            "after_extra_time":None,"penalty_shootout":None},
                   "referee":{"id":f"referee_r{i}"}}
            f=x.schema.fixture(row,season,sid,EPOCH)
            ep="/v1/matches/"+mid
            self.details[ep]={"data":row}
            self.db.execute("INSERT INTO fixtures VALUES (?,?)",(mid,json.dumps(f)))
            # The selection has already verified the stats and its receipt hash.
            raw=b"{}"
            sha=x.c.digest(raw)
            self.db.execute("INSERT OR IGNORE INTO raw VALUES (?,?)",(sha,raw))
            rid=self.db.execute("""INSERT INTO receipts(endpoint,sha,raw_sha,recorded_utc,
                origin,decision) VALUES(?,?,?,?,?,?)""",
                (ep+"/stats",sha,sha,x.schema.stamp(EPOCH-10),"LEGACY_LOCAL_FILE","ACCEPTED")).lastrowid
            self.db.execute("INSERT INTO checkpoints VALUES(?,?,?)",(ep+"/stats",rid,"{}"))
            self.targets.append({"fixture":f,"endpoint":ep,"season_id":sid,"stats_sha256":sha,
                                 "period_sum_available":{k:True for k in x.plan.FIELDS}})
        self.p={"schema":x.plan.PLAN_SCHEMA,"competition":x.schema.COMPETITION,
                "coverage_sha256":"a"*64,"detail_cap":9,"proposed_http_cap":10,
                "targets":self.targets}
        self.stack.enter_context(patch.object(x,"PLAN_SHA",x.plan.sha(self.p)))
        self.stack.enter_context(patch.object(x.plan,"make_plan",return_value=(self.p,{}, {},True)))
        self.s={"POL_LOCAL_ACCOUNT_BINDING_PRESENT":True,"POL_LOCAL_PENDING_ATTEMPTS":0,
                "POL_LOCAL_PENDING_PROBES":0,"POL_LOCAL_LATEST_ATTEMPT_HTTP":200,
                "POL_LOCAL_LATEST_PROBE_HTTP":200,"POL_LOCAL_UTC_DAY_RESERVATIONS":2,
                "POL_LOCAL_ROLLING_MINUTE_RESERVATIONS":0,"POL_LOCAL_UTC_DAY_CAP":800,
                "POL_LOCAL_ROLLING_MINUTE_CAP":30}
        self.stack.enter_context(patch.object(x.pre,"preflight",return_value=self.s))

    def clock(self):
        self.t += .01
        return self.t

    def send(self, ep, key):
        self.assertEqual(key,KEY)
        self.calls.append(ep)
        self.assertLessEqual(len(self.calls),5)
        self.remaining=[v-1 for v in self.remaining]
        day_reset=int(EPOCH-EPOCH%86400+86400)
        headers=[]
        for prefix,limit,remaining,reset in (
            ("X-Daily-Quota",1000,self.remaining[0],day_reset),
            ("X-RateLimit",60,self.remaining[1],int(EPOCH)+60)):
            headers += [(prefix+"-"+k,str(v)) for k,v in (
                ("Limit",limit),("Remaining",remaining),("Reset",reset))]
        body={"data":{"id":x.schema.COMPETITION}} if ep==x.PROBE else self.details[ep]
        return 200,headers,json.dumps(body).encode()

    def run_pilot(self, send=None):
        return x.run(self.db,self.dir,KEY,send=send or self.send,clock=self.clock)

    def test_complete_reuses_original_receipts_and_checkpoints(self):
        result=self.run_pilot()
        self.assertEqual(self.calls,[x.PROBE]+[t["endpoint"] for t in self.targets])
        self.assertEqual(result["T15_2A_PILOT_STATUS"],"COMPLETE")
        self.assertEqual(result["T15_2A_REFEREE_ID"],4)
        self.assertEqual(result["T15_2A_DISTINCT_REFEREES"],4)
        self.assertEqual(x.used(self.db),5)
        self.assertIsNone(self.db.execute("SELECT receipt_id FROM checkpoints WHERE endpoint=?",(x.PROBE,)).fetchone())
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM fixtures").fetchone()[0],4)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM checkpoints").fetchone()[0],8)
        self.assertEqual(x.verify_audit(self.db,self.p),result)
        self.assertEqual(x.auto.unresolved_attempts(self.db),[])

    def test_one_use(self):
        self.run_pilot()
        with self.assertRaises(x.schema.Stop): self.run_pilot()
        self.assertEqual(len(self.calls),5)

    def test_plan_changed(self):
        self.p["detail_cap"]=8
        with self.assertRaisesRegex(x.schema.Stop,"PLAN_SHA"):
            self.run_pilot()
        self.assertEqual(self.calls,[])

    def test_original_guards_stop(self):
        x.plan.make_plan.return_value=(self.p,{}, {},False)
        with self.assertRaisesRegex(x.schema.Stop,"ORIGINAL_LOCAL_GUARDS_STOP"): self.run_pilot()
        self.assertEqual(self.calls,[])

    def test_local_cap_stop(self):
        self.s["POL_LOCAL_UTC_DAY_RESERVATIONS"]=797
        with self.assertRaisesRegex(x.schema.Stop,"LOCAL_QUOTA_STOP"): self.run_pilot()
        self.assertEqual(self.calls,[])

    def test_pending_stop(self):
        self.s["POL_LOCAL_PENDING_PROBES"]=1
        with self.assertRaises(x.schema.Stop): self.run_pilot()
        self.assertEqual(self.calls,[])

    def test_quota_insufficient(self):
        self.remaining=[4,58]
        with self.assertRaisesRegex(x.schema.Stop,"PROVIDER_QUOTA_INSUFFICIENT"): self.run_pilot()
        self.assertEqual(self.calls,[x.PROBE])
        self.assertEqual(x.used(self.db),1)

    def test_bad_probe_no_detail(self):
        def send(ep,key):
            self.calls.append(ep)
            return 429,[],b"{}"
        with self.assertRaisesRegex(x.schema.Stop,"HTTP_STOP"): self.run_pilot(send)
        self.assertEqual(self.calls,[x.PROBE])
        self.assertEqual(self.db.execute("SELECT status FROM receipts WHERE request_id IS NOT NULL").fetchone(),(429,))

    def test_missing_referee_is_observed_negative(self):
        self.details[self.targets[0]["endpoint"]]["data"].pop("referee")
        result=self.run_pilot()
        self.assertEqual(result["T15_2A_REFEREE_ID"],3)
        self.assertEqual(result["T15_2A_REFEREE_MISSING"],1)

    def test_name_only(self):
        self.details[self.targets[0]["endpoint"]]["data"]["referee"]={"name":"Test Referee"}
        result=self.run_pilot()
        self.assertEqual(result["T15_2A_REFEREE_NAME_ONLY"],1)
        self.assertEqual(result["T15_2A_REFEREE_ID"],3)

    def test_conflicting_referee_stops(self):
        self.details[self.targets[0]["endpoint"]]["data"]["referee_id"]="referee_wrong"
        with self.assertRaisesRegex(x.schema.Stop,"REFEREE_ID_CONFLICT"): self.run_pilot()
        self.assertEqual(len(self.calls),2)
        self.assertIsNone(self.db.execute("SELECT 1 FROM checkpoints WHERE endpoint=?",(self.targets[0]["endpoint"],)).fetchone())

    def test_identity_conflict_stops(self):
        self.details[self.targets[0]["endpoint"]]["data"]["id"]="match_wrong"
        with self.assertRaisesRegex(x.schema.Stop,"DETAILS_IDENTITY_CONFLICT"): self.run_pilot()
        self.assertEqual(len(self.calls),2)
        self.assertEqual(x.verify_audit(self.db,self.p)["T15_2A_PILOT_STATUS"],"INCOMPLETE_REVIEW_REQUIRED")

    def test_missing_quota_stops(self):
        def send(ep,key):
            status,headers,raw=self.send(ep,key)
            return status,headers[:-1],raw
        with self.assertRaisesRegex(x.schema.Stop,"UNKNOWN_RESPONSE_QUOTA"): self.run_pilot(send)
        self.assertEqual(len(self.calls),1)

    def test_quota_did_not_decrease(self):
        def send(ep,key):
            if ep!=x.PROBE: self.remaining=[v+1 for v in self.remaining]
            return self.send(ep,key)
        with self.assertRaisesRegex(x.schema.Stop,"QUOTA_DID_NOT_DECREASE"): self.run_pilot(send)
        self.assertEqual(len(self.calls),2)

    def test_embedded_key_withheld(self):
        self.details[self.targets[0]["endpoint"]]["data"]["note"]=KEY
        with self.assertRaisesRegex(x.schema.Stop,"RESPONSE_BODY_WITHHELD"): self.run_pilot()
        self.assertEqual(len(self.calls),2)
        self.assertFalse(any(KEY.encode() in row[0] for row in self.db.execute("SELECT body FROM raw")))

    def test_interrupted_attempt_not_retried(self):
        def send(ep,key):
            self.calls.append(ep)
            raise OSError("simulated interruption")
        with self.assertRaises(OSError): self.run_pilot(send)
        self.assertEqual(x.used(self.db),1)
        self.assertEqual(x.verify_audit(self.db,self.p)["T15_2A_PILOT_STATUS"],"INCOMPLETE_REVIEW_REQUIRED")
        with self.assertRaises(x.schema.Stop): self.run_pilot()
        self.assertEqual(len(self.calls),1)

    def test_previous_target_attempt_blocks(self):
        ep=self.targets[0]["endpoint"]
        aid=self.db.execute("INSERT INTO attempts(endpoint,started,approval_sha) VALUES(?,?,?)",
                            (ep,EPOCH-10,"old")).lastrowid
        self.db.execute("""INSERT INTO receipts(endpoint,sha,recorded_utc,origin,status,decision,request_id,quota)
                           VALUES(?,?,?,?,?,?,?,?)""",(ep,"a"*64,x.schema.stamp(EPOCH-9),
                           "LIVE_GET",200,"ACCEPTED",aid,"{}"))
        # A stale/mocked selection is rejected before even the probe.
        with self.assertRaisesRegex(x.schema.Stop,"DETAIL_ALREADY_OBSERVED"): self.run_pilot()
        self.assertEqual(self.calls,[])


if __name__=="__main__":
    unittest.main()
