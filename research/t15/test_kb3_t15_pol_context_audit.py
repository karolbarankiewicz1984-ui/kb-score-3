import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

import kb3_soccer_data_schema as schema
import kb3_t15_pol_context_audit as audit

SCHEMA = """
CREATE TABLE raw(sha TEXT PRIMARY KEY,body BLOB);
CREATE TABLE receipts(id INTEGER PRIMARY KEY,endpoint TEXT,sha TEXT,raw_sha TEXT,
  recorded_utc TEXT,observed_utc TEXT,origin TEXT,status INTEGER,decision TEXT);
CREATE TABLE checkpoints(endpoint TEXT PRIMARY KEY,receipt_id INTEGER,normalized TEXT);
CREATE TABLE fixtures(match_id TEXT PRIMARY KEY,normalized TEXT);
"""


class AuditTest(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.executescript(SCHEMA)
        catalog = {"data": {"id": schema.COMPETITION, "seasons": [
            {"id": "season_s"+str(i), "year": season, "events": {"finished": 1},
             "data_types": {"team_stats": {"covered_events": 1}}}
            for i, season in enumerate(audit.SEASONS)]}}
        self.save("/v1/coverage/leagues/" + schema.COMPETITION,
                  catalog, schema.coverage(catalog))
        self.mid = "match_m0"
        self.ep = "/v1/matches/" + self.mid
        self.raw = {
            "id": self.mid, "competition_id": schema.COMPETITION, "season_id": "season_s0",
            "status": "finished", "utc_date": "2023-08-01T14:00:00Z",
            "home_team": {"id": "team_a", "name": "A"},
            "away_team": {"id": "team_b", "name": "B"},
            "score": {"regulation": {"home": 1,"away": 0}, "went_to_extra_time": False,
                      "went_to_penalties": False, "after_extra_time": None, "penalty_shootout": None},
            "referee": {"id": "referee_r", "name": "Synthetic referee"},
        }
        self.match = schema.fixture(self.raw, audit.SEASONS[0], "season_s0", 1798000000)
        self.db.execute("INSERT INTO fixtures VALUES (?,?)", (self.mid, json.dumps(self.match)))
        self.page = audit.list_endpoint("season_s0", 1)
        self.save(self.page, {"data": [self.raw], "meta": {"total_pages": 1, "current_page": 1}},
                  {"total_pages": 1, "ids": [self.mid], "fixtures": [self.match]})
        self.save(self.ep, {"data": self.raw}, {"fixture": self.match})
        lineup = {"type": "played",
                  "home": {"id": "team_a", "starting_xi": [None]*11},
                  "away": {"id": "team_b", "starting_xi": [None]*11}}
        self.save(self.ep + "/lineups", {"data": lineup}, schema.lineups(lineup,self.match))
        stats = {"overview": {"fouls": {"all":{"home":11,"away":12}},
                              "yellow_cards": {"all":{"home":1,"away":2}}}}
        self.save(self.ep+"/stats", {"data": stats}, schema.stats(stats))

    def tearDown(self):
        self.db.close()

    def save(self, ep, payload, normalized, *, observed="2026-12-19T10:00:00Z",
             origin="LIVE_GET", status=200):
        body = json.dumps(payload).encode()
        sha = hashlib.sha256(body).hexdigest()
        self.db.execute("INSERT OR IGNORE INTO raw VALUES(?,?)",(sha,body))
        rid = self.db.execute(
            "INSERT INTO receipts(endpoint,sha,raw_sha,recorded_utc,observed_utc,origin,status,decision)"
            " VALUES(?,?,?,?,?,?,?,?)",(ep,sha,sha,"2026-12-19T10:00:00Z",
                                        observed,origin,status,"ACCEPTED")).lastrowid
        self.db.execute("INSERT OR REPLACE INTO checkpoints VALUES(?,?,?)",
                        (ep,rid,json.dumps(normalized)))
        self.db.commit()

    def test_synthetic_complete_late(self):
        row = audit.inspect(self.db)[audit.SEASONS[0]]
        self.assertEqual(row["verified_list_fixtures"],1)
        self.assertEqual(row["referee_id"],1)
        self.assertEqual(row["list_referee_id"],1)
        self.assertEqual(row["lineup_played"],1)
        self.assertEqual(row["referee_id_with_both_fouls_and_yellows"],1)
        self.assertEqual(row["detail_observed_late"],1)
        self.assertEqual(row["lineup_observed_late"],1)

    def test_missing_other_seasons_not_zero_catalog(self):
        result = audit.inspect(self.db)[audit.SEASONS[1]]
        self.assertEqual(result["catalog_finished"],1)
        self.assertEqual(result["verified_list_fixtures"],0)

    def test_corrupt_raw(self):
        self.db.execute("UPDATE raw SET body=? WHERE sha=(SELECT raw_sha FROM receipts WHERE endpoint=?)",
                        (b"{}",self.ep))
        with self.assertRaisesRegex(schema.Stop,"RAW_HASH_MISMATCH"):
            audit.inspect(self.db)

    def test_wrong_team_in_fixture(self):
        self.db.execute("UPDATE fixtures SET normalized='{}'")
        with self.assertRaisesRegex(schema.Stop,"FIXTURE_IDENTITY_DRIFT"):
            audit.inspect(self.db)

    def test_missing_checkpoint_not_false_presence(self):
        self.db.execute("DELETE FROM checkpoints WHERE endpoint=?",(self.ep,))
        row = audit.inspect(self.db)[audit.SEASONS[0]]
        self.assertEqual(row["detail_no_receipt"],1)
        self.assertEqual(row["referee_id"],0)
        self.assertEqual(row["list_referee_id_without_detail"],1)

    def test_list_detail_referee_disagreement(self):
        edited = dict(self.raw, referee={"id":"referee_other"})
        self.save(self.ep, {"data":edited}, {"fixture":self.match})
        row = audit.inspect(self.db)[audit.SEASONS[0]]
        self.assertEqual(row["list_detail_referee_id_conflict"],1)

    def test_legacy_is_not_prematch(self):
        self.save(self.ep, {"data":self.raw}, {"fixture":self.match},
                  observed=None,origin="LEGACY_LOCAL_FILE",status=None)
        row = audit.inspect(self.db)[audit.SEASONS[0]]
        self.assertEqual(row["detail_clock_unknown"],1)
        self.assertEqual(row["detail_observed_late"],0)

    def test_early_finished_is_conflict(self):
        self.save(self.ep, {"data":self.raw}, {"fixture":self.match},
                  observed="2023-08-01T10:00:00Z")
        self.assertEqual(audit.inspect(self.db)[audit.SEASONS[0]]["detail_early_finished_conflict"],1)

    def test_lineup_wrong_match(self):
        body = {"type":"played","match_id":"match_wrong",
                "home":{"id":"team_a","starting_xi":[None]*11},
                "away":{"id":"team_b","starting_xi":[None]*11}}
        self.save(self.ep+"/lineups", {"data":body}, schema.lineups(body,self.match))
        with self.assertRaisesRegex(schema.Stop,"SUBRESOURCE_IDENTITY_CONFLICT"):
            audit.inspect(self.db)

    def test_name_does_not_infer_id(self):
        self.assertEqual(audit.referee_shape({"referee":"Synthetic Referee"}),
                         ("NAME_OR_TEXT_ONLY",None))
        self.assertEqual(audit.referee_shape({"referee_id":42}),("OTHER_ID_SHAPE",None))

    def test_conflicting_referee_ids(self):
        with self.assertRaisesRegex(schema.Stop,"REFEREE_ID_CONFLICT"):
            audit.referee_shape({"referee_id":"referee_a","referee":{"id":"referee_b"}})

    def test_outside_pol_list_rejected(self):
        row = dict(self.raw, competition_id="competition_other")
        self.save(self.page, {"data":[row],"meta":{"total_pages":1,"current_page":1}},
                  {"ids":[self.mid],"fixtures":[self.match]})
        with self.assertRaisesRegex(schema.Stop,"OUTSIDE_APPROVED_SCOPE"):
            audit.inspect(self.db)

    def test_readonly_connection(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"history.sqlite"
            out = sqlite3.connect(p)
            self.db.backup(out)
            out.close()
            before=hashlib.sha256(p.read_bytes()).hexdigest()
            ro=sqlite3.connect(p.as_uri()+"?mode=ro",uri=True)
            ro.execute("PRAGMA query_only=ON")
            ro.execute("BEGIN")
            self.assertEqual(audit.inspect(ro)[audit.SEASONS[0]]["referee_id"],1)
            ro.close()
            self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(),before)


if __name__ == "__main__":
    unittest.main()
