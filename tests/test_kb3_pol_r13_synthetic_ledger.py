import json
from hashlib import sha256
from pathlib import Path
import sqlite3
import tempfile
import unittest

from scripts import kb3_pol_r13_contract as c
from scripts.kb3_pol_r13_synthetic_ledger import Ledger, PINS

P = {name: str(i+1)*64 for i, name in enumerate(PINS)}
MID = "match_syn1"
SEASON = "season_syn1"
BEFORE = "2026-12-27T09:00:00Z"
CUTOFF = "2026-12-27T10:30:00Z"
AFTER = "2026-12-27T15:00:00Z"
STATS_AT = "2026-12-27T15:01:00Z"
START = "2026-12-27T00:00:00Z"
END = "2026-12-28T00:00:00Z"


def receipt(payload, kind, when, mid=None):
    raw = json.dumps(payload).encode()
    return c.Receipt(raw, sha256(raw).hexdigest(), when, kind, 200, True, mid)


def row(status="scheduled", **kw):
    d = dict(id=MID, status=status, competition_id=c.COMPETITION,
             season_id=SEASON, utc_date="2026-12-27T12:00:00Z", stage="regular",
             home_team={"id":"team_synHome"}, away_team={"id":"team_synAway"}, score=None)
    if status == "finished":
        d["score"] = dict(regulation={"home":2, "away":1},
                          went_to_extra_time=False, went_to_penalties=False,
                          after_extra_time=None, penalty_shootout=None)
    d.update(kw)
    return d


def stats_payload():
    return {"data":{"match_id":MID, "overview":{"total_shots":{
        "all":{"home":15,"away":10}, "first_half":{"home":8,"away":4},
        "second_half":{"home":7,"away":6}}}}}


class TestLedger(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "test.pol-r13-synthetic.sqlite"
        self.now = BEFORE
        self.l = Ledger(self.path, P, synthetic_clock=lambda: self.now, create=True)

    def tearDown(self):
        self.l.close()
        self.tmp.cleanup()

    def freeze(self, **kw):
        args = dict(listing=receipt({"data":[row()]}, "list", BEFORE),
                    details=receipt({"data":row()}, "details", BEFORE, MID),
                    season_id=SEASON, start=START, end=END, pins=P, p_over=.52)
        args.update(kw)
        return self.l.freeze(**args)

    def result(self, **kw):
        args = dict(match_id=MID, details=receipt({"data":row("finished")}, "details", AFTER, MID),
                    stats=receipt(stats_payload(), "stats", STATS_AT, MID))
        args.update(kw)
        return self.l.result(**args)

    def reject(self, code, fn, **kw):
        with self.assertRaisesRegex(c.Rejected, "^" + code + "$"):
            fn(**kw)

    def test_append_and_reopen(self):
        h1 = self.freeze()
        self.assertEqual(self.l.audit(h1)["events"], 1)
        self.now = STATS_AT
        h2 = self.result()
        self.assertNotEqual(h1,h2)
        self.l.close()
        self.l = Ledger(self.path,P,synthetic_clock=lambda:self.now)
        result = self.l.audit(h2)
        self.assertEqual((result["events"],result["freezes"],result["results"]),(2,1,1))
        body = json.loads(self.l.db.execute("SELECT body FROM events WHERE seq=2").fetchone()[0])
        self.assertEqual((body["total_shots"],body["side"]),(25,"OVER"))

    def test_duplicate_freeze(self):
        h = self.freeze()
        self.reject("DUPLICATE_FREEZE",self.freeze)
        self.assertEqual(self.l.audit(h)["events"],1)

    def test_duplicate_result(self):
        self.freeze()
        self.now = STATS_AT
        h = self.result()
        self.reject("DUPLICATE_RESULT",self.result)
        self.assertEqual(self.l.audit(h)["results"],1)

    def test_result_without_freeze(self):
        self.now = STATS_AT
        self.reject("RESULT_WITHOUT_FREEZE",self.result)
        self.assertEqual(self.l.audit()["events"],0)

    def test_retro_freeze(self):
        self.now = "2026-12-27T10:30:01Z"
        self.reject("CUTOFF_PASSED",self.freeze)
        self.assertEqual(self.l.audit()["events"],0)

    def test_exact_cutoff(self):
        self.now = CUTOFF
        self.freeze()
        self.assertEqual(self.l.audit()["freezes"],1)

    def test_result_before_maturity(self):
        self.freeze()
        self.now = "2026-12-27T14:59:59Z"
        self.reject("RESULT_MATURITY_OR_ORDER", self.result,
                    details=receipt({"data":row("finished")}, "details", self.now,MID),
                    stats=receipt(stats_payload(),"stats",self.now,MID))
        self.assertEqual(self.l.audit()["results"],0)

    def test_wrong_pins(self):
        self.reject("FIT_PIN_MISMATCH",self.freeze,pins={k:"a"*64 for k in P})

    def test_invalid_probs(self):
        for v in (True, -1, 1.1, float("nan"), "0.5"):
            self.reject("SYNTHETIC_PROBABILITY_INVALID",self.freeze,p_over=v)

    def test_real_id_rejected(self):
        self.reject("REAL_IDENTIFIER_FORBIDDEN",self.freeze,
                    listing=receipt({"data":[row(id="match_other")]}, "list", BEFORE))

    def test_unselected_real_id_rejected(self):
        later = row(id="match_other",utc_date="2026-12-27T13:00:00Z")
        self.reject("REAL_IDENTIFIER_FORBIDDEN",self.freeze,
                    listing=receipt({"data":[row(),later]}, "list", BEFORE))
        self.assertEqual(self.l.audit()["events"],0)

    def test_second_connection_cannot_duplicate(self):
        h = self.freeze()
        second = Ledger(self.path,P,synthetic_clock=lambda:self.now)
        try:
            self.reject("DUPLICATE_FREEZE", second.freeze,
                        listing=receipt({"data":[row()]}, "list", BEFORE),
                        details=receipt({"data":row()}, "details", BEFORE,MID),
                        season_id=SEASON,start=START,end=END,pins=P,p_over=.52)
            self.assertEqual(second.audit(h)["events"],1)
        finally:
            second.close()

    def test_result_invalid_halves(self):
        self.freeze()
        self.now = STATS_AT
        s=stats_payload()
        s["data"]["overview"]["total_shots"]["first_half"]["home"]+=1
        self.reject("HALVES_DO_NOT_SUM",self.result,stats=receipt(s,"stats",STATS_AT,MID))
        self.assertEqual(self.l.audit()["events"],1)

    def test_changed_fixture(self):
        self.freeze()
        self.now=STATS_AT
        self.reject("FIXTURE_CHANGED",self.result,details=receipt(
            {"data":row("finished",utc_date="2026-12-27T13:00:00Z")}, "details",AFTER,MID))

    def test_reversed_clock(self):
        self.freeze()
        self.now="2026-12-27T08:59:59Z"
        self.reject("LEDGER_CLOCK_REVERSED",self.freeze)

    def test_update_delete_blocked(self):
        self.freeze()
        for sql in ("UPDATE events SET at='bad'", "DELETE FROM events",
                    "UPDATE meta SET body='bad'", "DELETE FROM meta"):
            with self.assertRaisesRegex(sqlite3.IntegrityError,"APPEND_ONLY"):
                self.l.db.execute(sql)

    def test_replace_blocked(self):
        self.freeze()
        with self.assertRaisesRegex(sqlite3.IntegrityError,"APPEND_ONLY"):
            self.l.db.execute("INSERT OR REPLACE INTO events SELECT * FROM events")

    def test_tampering_detected(self):
        self.freeze()
        # Simulate a file owner actively removing a database guard.
        self.l.db.execute("DROP TRIGGER events_no_update")
        self.l.db.execute("UPDATE events SET body='{}'")
        self.reject("LEDGER_CHAIN_MISMATCH",self.l.audit)

    def test_external_anchor_detects_suffix_removal(self):
        self.freeze()
        self.now = STATS_AT
        h=self.result()
        self.l.db.execute("DROP TRIGGER events_no_delete")
        self.l.db.execute("DELETE FROM events WHERE seq=2")
        self.reject("EXTERNAL_HEAD_MISMATCH",self.l.audit,expected_head=h)

    def test_wrong_db_name(self):
        self.reject("SYNTHETIC_DB_FILENAME_REQUIRED",Ledger,path=Path(self.tmp.name)/"history.sqlite",
                    pins=P,synthetic_clock=lambda:self.now,create=True)

    def test_create_never_overwrites(self):
        self.freeze()
        with self.assertRaises(FileExistsError):
            Ledger(self.path,P,synthetic_clock=lambda:self.now,create=True)
        self.assertEqual(self.l.audit()["events"],1)


if __name__ == "__main__":
    unittest.main()
