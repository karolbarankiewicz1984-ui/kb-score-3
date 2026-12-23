from datetime import datetime, timezone, timedelta
from hashlib import sha256
import json
import sqlite3
import unittest
from scripts import kb3_pol_r13_preflight as p

NOW = datetime(2026,12,23,8,30,tzinfo=timezone.utc)
REC = "2026-12-16T21:57:26Z"
ENDPOINT = p.COVERAGE_ENDPOINT


def catalog(year="26/27", sid="season_test", finished=160, covered=160):
    return {"data":{"id":p.COMPETITION,"seasons":[
        {"id":sid,"year":year,"events":{"finished":finished},
         "data_types":{"team_stats":{"covered_events":covered}}}]}}


class TestPreflight(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.executescript("""
        CREATE TABLE raw(sha TEXT PRIMARY KEY,body BLOB);
        CREATE TABLE receipts(id INTEGER PRIMARY KEY,endpoint TEXT,sha TEXT,raw_sha TEXT,
            recorded_utc TEXT,decision TEXT,request_id INTEGER,status INTEGER);
        CREATE TABLE checkpoints(endpoint TEXT PRIMARY KEY,receipt_id INTEGER);
        CREATE TABLE fixtures(match_id TEXT PRIMARY KEY,normalized TEXT);
        CREATE TABLE attempts(id INTEGER PRIMARY KEY,started REAL);
        CREATE TABLE settings(name TEXT PRIMARY KEY,value TEXT);
        CREATE TABLE auto_probes(id INTEGER PRIMARY KEY,started REAL);
        CREATE TABLE auto_probe_results(probe_id INTEGER PRIMARY KEY,status INTEGER);
        """)

    def tearDown(self):
        self.db.close()

    def install(self, body=None, raw=None, sha=None, stamp=REC, decision="ACCEPTED"):
        raw = json.dumps(catalog() if body is None else body).encode() if raw is None else raw
        actual = sha256(raw).hexdigest()
        self.db.execute("INSERT INTO raw VALUES(?,?)",(actual,raw))
        self.db.execute("INSERT INTO receipts VALUES(1,?,?,?,?,?,NULL,200)",
                        (ENDPOINT,sha or actual,actual,stamp,decision))
        self.db.execute("INSERT INTO checkpoints VALUES(?,1)",(ENDPOINT,))

    def test_valid(self):
        self.install()
        r=p.preflight(self.db,NOW)
        self.assertEqual(r["POL_SEASON_ID_HISTORICAL_CATALOG"],"season_test")
        self.assertEqual(r["POL_CATALOG_DECLARED_STATS"],160)
        self.assertEqual(r["POL_LOCAL_2627_FIXTURES"],0)
        self.assertEqual(r["POL_AUTHORIZED_ADDITIONAL_ATTEMPTS"],0)
        self.assertFalse(r["POL_REAL_PILOT_READY"])

    def test_catalog_full_year(self):
        self.install(catalog("2026/2027"))
        self.assertEqual(p.preflight(self.db,NOW)["POL_SEASON_ID_HISTORICAL_CATALOG"],"season_test")

    def test_local_reservations_including_probes(self):
        self.install()
        for idx,t in enumerate([NOW.timestamp()-10,NOW.timestamp()-90,NOW.timestamp()-86400],1):
            self.db.execute("INSERT INTO attempts VALUES(?,?)",(idx,t))
        self.db.execute("INSERT INTO auto_probes VALUES(1,?)",(NOW.timestamp()-15,))
        self.db.execute("INSERT INTO auto_probe_results VALUES(1,200)")
        r=p.preflight(self.db,NOW)
        self.assertEqual((r["POL_LOCAL_UTC_DAY_RESERVATIONS"],r["POL_LOCAL_ROLLING_MINUTE_RESERVATIONS"]),(3,2))
        self.assertEqual(r["POL_LOCAL_PENDING_ATTEMPTS"],3)
        self.assertEqual(r["POL_PROVIDER_REMAINING"],"UNKNOWN_NO_FRESH_PROBE")

    def test_cache_counts(self):
        self.install()
        self.db.execute("INSERT INTO fixtures VALUES('match_new',?)",(json.dumps({"season":p.TARGET}),))
        self.db.execute("INSERT INTO checkpoints VALUES('/v1/matches/match_new/stats',1)")
        self.db.execute("INSERT INTO settings VALUES('key_sha','NEVER_PRINT')")
        r=p.preflight(self.db,NOW)
        self.assertEqual((r["POL_LOCAL_2627_FIXTURES"],r["POL_LOCAL_2627_STATS_CHECKPOINTS"]),(1,1))
        self.assertTrue(r["POL_LOCAL_ACCOUNT_BINDING_PRESENT"])
        self.assertNotIn("NEVER_PRINT",str(r))
        self.assertFalse(r["POL_REAL_PILOT_READY"])

    def test_no_receipt(self):
        with self.assertRaisesRegex(p.Stop,"COVERAGE_RECEIPT_NOT_ACCEPTED"):
            p.preflight(self.db,NOW)

    def test_sha_mismatch(self):
        self.install(sha="0"*64)
        with self.assertRaisesRegex(p.Stop,"COVERAGE_RECEIPT_SHA_MISMATCH"):
            p.preflight(self.db,NOW)

    def test_rejected_receipt(self):
        self.install(decision="REJECTED")
        with self.assertRaisesRegex(p.Stop,"COVERAGE_RECEIPT_NOT_ACCEPTED"):
            p.preflight(self.db,NOW)

    def test_wrong_competition(self):
        body=catalog()
        body["data"]["id"]="competition_other"
        self.install(body)
        with self.assertRaisesRegex(p.Stop,"WRONG_COMPETITION"):
            p.preflight(self.db,NOW)

    def test_duplicate_mapping(self):
        body=catalog()
        body["data"]["seasons"] += catalog("2026/2027","season_other")["data"]["seasons"]
        self.install(body)
        with self.assertRaisesRegex(p.Stop,"CONFLICTING_SEASON_MAPPING"):
            p.preflight(self.db,NOW)

    def test_duplicate_json_keys(self):
        self.install(raw=b'{"data": {}, "data": {}}')
        with self.assertRaisesRegex(p.Stop,"DUPLICATE_JSON_KEYS"):
            p.preflight(self.db,NOW)

    def test_missing_target(self):
        self.install(catalog(year="25/26"))
        with self.assertRaisesRegex(p.Stop,"TARGET_SEASON_NOT_IN_CATALOG"):
            p.preflight(self.db,NOW)

    def test_future_receipt(self):
        self.install(stamp=(NOW+timedelta(seconds=1)).isoformat())
        with self.assertRaisesRegex(p.Stop,"COVERAGE_RECORDED_IN_FUTURE"):
            p.preflight(self.db,NOW)

    def test_future_reservation(self):
        self.install()
        self.db.execute("INSERT INTO auto_probes VALUES(1,?)",(NOW.timestamp()+1,))
        with self.assertRaisesRegex(p.Stop,"LOCAL_CLOCK_BEHIND_RESERVATIONS"):
            p.preflight(self.db,NOW)

    def test_invalid_coverage_counts(self):
        self.install(catalog(finished=159,covered=160))
        with self.assertRaisesRegex(p.Stop,"INVALID_CATALOG_COUNT"):
            p.preflight(self.db,NOW)


if __name__ == "__main__":
    unittest.main()
