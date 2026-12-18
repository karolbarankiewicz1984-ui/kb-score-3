import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import kb3_eng_soccer_collect as pilot
from scripts import kb3_soccer_data_autorun as auto
from scripts import kb3_soccer_data_collector as c
from scripts.kb3_eng_soccer_pilot import Fixture
from scripts.kb3_eng_archive_plan import SEASONS
from test_kb3_eng_archive_recover import inputs, put, staging
from scripts import kb3_eng_archive_recover as recovery


class CollectorTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        archive = c.archive(self.root, write=True)
        self.db = archive.__enter__()
        self.addCleanup(archive.__exit__, None, None, None)
        self.now = c.schema.utc("2026-12-18T19:00:00Z").timestamp()
        self.key = b"synthetic-key"
        self.calls = []
        self.remaining_minute = 59
        self.remaining_day = 975
        self.break_send = None
        self.change_stats = None
        self.requests = []
        for i, season in enumerate(SEASONS):
            f = Fixture(season, "competition_eng", f"season_s{i}", f"match_m{i}",
                        "team_home", "team_away", f"{season[:4]}-08-01T12:00:00Z")
            self.requests += [pilot.Request("details", f), pilot.Request("stats", f)]
        self.config = {"account_key_sha256": c.digest(self.key), "max_attempts": 9}

    def send(self, endpoint, key):
        self.assertEqual(key, self.key.decode())
        self.calls.append(endpoint)
        if endpoint == self.break_send:
            raise ConnectionError
        status = 200
        head = {"day": (1000, self.remaining_day, c.day_window(self.now)[1]),
                "minute": (60, self.remaining_minute, int(self.now + 59))}
        headers = [(c.QUOTA_HEADERS[window][field], str(value))
                   for window, part in head.items()
                   for field, value in zip(("limit", "remaining", "reset"), part)]
        if endpoint == auto.PROBE_ENDPOINT:
            return status, headers, b"{}"
        request = next(r for r in self.requests if r.endpoint == endpoint)
        f = request.fixture
        if request.kind == "details":
            item = {"id": f.match_id, "season_id": f.season_id,
                    "competition_id": f.competition_id, "status": "finished",
                    "utc_date": f.kickoff_utc, "home_team": {"id": f.home},
                    "away_team": {"id": f.away},
                    "score": {"went_to_extra_time": False, "went_to_penalties": False,
                              "after_extra_time": None, "penalty_shootout": None,
                              "regulation": {"home": 2, "away": 0}}}
        else:
            item = {"match_id": f.match_id, "overview": {
                field: {"all": {"home": 6, "away": 0}}
                for field in ("fouls", "corner_kicks", "total_shots", "shots_on_target")
            }}
            if self.change_stats:
                self.change_stats(item)
        return status, headers, json.dumps({"data": item}).encode()

    def collect(self, approval_sha="a" * 64, expires=None):
        return pilot.run(self.db, self.requests, "b" * 64, approval_sha, self.config,
                         self.now + 300 if expires is None else expires,
                         key=self.key, send=self.send, clock=lambda: self.now)

    def test_shared_ledger_seven_calls_and_idempotent_resume(self):
        result = self.collect()
        self.assertEqual(result, {"status": "ENG_PILOT_COMPLETE", "attempts": 7,
                                  "total_reservations": 7})
        self.assertEqual(self.calls, [auto.PROBE_ENDPOINT, *(r.endpoint for r in self.requests)])
        self.assertEqual(c.reservation_count(self.db, self.now - 60), 7)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM fixtures").fetchone()[0], 0)
        self.assertIsNone(c.cached(self.db, c.Request("stats", match_id="match_m0")))
        self.assertEqual(self.collect()["attempts"], 0)

    def test_two_resumes_skip_previous_calls_and_use_all_nine_reservations(self):
        self.remaining_minute = 2
        self.assertEqual(self.collect()["status"], "PROVIDER_QUOTA_STOP")
        with self.assertRaisesRegex(c.Stop, "ENG_BATCH_WAIT_61_SECONDS"):
            self.collect()
        self.now += 61
        self.assertEqual(self.collect()["status"], "PROVIDER_QUOTA_STOP")
        self.now += 61
        self.remaining_minute = 59
        self.assertEqual(self.collect()["total_reservations"], 9)
        self.assertEqual(self.calls.count(auto.PROBE_ENDPOINT), 3)
        self.assertEqual([e for e in self.calls if e != auto.PROBE_ENDPOINT],
                         [r.endpoint for r in self.requests])
        self.assertEqual(self.collect()["attempts"], 0)

    def test_probe_consumes_reserved_budget_even_if_no_data_slot(self):
        self.remaining_day = 200
        self.assertEqual(self.collect()["total_reservations"], 1)
        self.assertEqual(self.calls, [auto.PROBE_ENDPOINT])
        self.now += 61
        with self.assertRaisesRegex(c.Stop, "LOCAL_DAILY_LIMIT"):
            self.collect()
        with self.assertRaisesRegex(c.Stop, "ENG_PILOT_APPROVAL_ALREADY_BOUND"):
            self.collect(approval_sha="c" * 64)

    def test_prior_account_reservations_consume_eng_daily_slots(self):
        auto.setup_ledger(self.db)
        started = self.now - 120
        quota = {"day": {"limit": 1000, "remaining": 500, "reset": c.day_window(started)[1]},
                 "minute": {"limit": 60, "remaining": 25, "reset": int(started + 55)}}
        with self.db:
            for n in range(799):
                endpoint = f"pol-reservation-{n}"
                reservation = self.db.execute(
                    "INSERT INTO attempts(endpoint,started,approval_sha) VALUES (?,?,?)",
                    (endpoint, started, "pol-approval"),
                ).lastrowid
                self.db.execute("""
                    INSERT INTO receipts(endpoint,sha,recorded_utc,observed_utc,origin,
                                         status,decision,request_id,quota)
                    VALUES (?,?,?,?,?,?,?,?,?)
                """, (endpoint, "a" * 64, c.schema.stamp(started), c.schema.stamp(started + 1),
                      "LIVE_GET", 200, "ACCEPTED", reservation, c.json_text(quota)))
        report = self.collect()
        self.assertEqual(report["status"], "LOCAL_OR_PROVIDER_LIMIT")
        self.assertEqual(self.calls, [auto.PROBE_ENDPOINT])
        start, end = c.day_window(self.now)
        self.assertEqual(c.reservation_count(self.db, start, end, include_start=True), 800)

    def test_interrupted_request_takes_a_slot_and_blocks_any_further_call(self):
        self.break_send = self.requests[1].endpoint
        with self.assertRaises(ConnectionError):
            self.collect()
        self.assertEqual(c.reservation_count(self.db, self.now - 60), 3)
        self.now += 61
        with self.assertRaisesRegex(c.Stop, "ATTEMPT_REVIEW_REQUIRED"):
            self.collect()
        self.assertEqual(len(self.calls), 3)

    def test_reject_foreign_scope_before_checkpoint(self):
        self.change_stats = lambda item: item.update(season_id="season_protected")
        self.assertEqual(self.collect()["status"], "OUTSIDE_APPROVED_SCOPE")
        rejected = self.db.execute("SELECT raw_sha FROM receipts WHERE decision='OUTSIDE_APPROVED_SCOPE'")
        self.assertEqual(rejected.fetchone(), (None,))
        self.assertEqual(len(self.calls), 3)

    def test_expired_approval_and_integrity_failure_never_resume(self):
        with self.assertRaisesRegex(c.Stop, "ENG_PILOT_APPROVAL_EXPIRED"):
            self.collect(expires=self.now)
        self.assertFalse(self.calls)
        self.collect()
        self.db.execute("DROP TRIGGER raw_no_UPDATE")
        self.db.execute("UPDATE raw SET body=? WHERE sha=(SELECT MIN(sha) FROM raw)", (b"{}",))
        with self.assertRaisesRegex(c.Stop, "ENG_CHECKPOINT_INTEGRITY_FAILURE"):
            self.collect()
        self.assertEqual(len(self.calls), 7)

    def test_cli_plan_and_missing_approval_do_not_access_transport(self):
        proof_sha = staging(self.root, inputs())
        manifest = recovery.recover(self.root, proof_sha)
        raw = recovery.encoded(manifest)
        recovery.save_candidate(self.root, raw)
        opts = ["--root", str(self.root), "--proof-sha256", proof_sha,
                "--manifest-sha256", recovery.sha256(raw)]
        with patch.object(c, "transport", side_effect=AssertionError), patch.object(c, "archive") as store:
            self.assertEqual(pilot.main(["plan", *opts]), 0)
            self.assertEqual(pilot.main(["run", *opts]), 1)
        store.assert_not_called()


if __name__ == "__main__":
    unittest.main()
