"""Offline R11f acquisition tests with a synthetic archive and provider."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from scripts import kb3_r11f_acquire as r
from scripts import kb3_r11f_experiment as experiment
from scripts import kb3_soccer_data_autorun as auto
from scripts import kb3_soccer_data_collector as c
from test_kb3_r11e_experiment import make_archive
from test_kb3_r11f_experiment import evaluation_games, import_reviewed_pilot
from test_kb3_soccer_data_autorun import Provider
from test_kb3_soccer_data_collector import NOW, listing, stats


class Provider2025(Provider):
    games = evaluation_games()

    def send(self, endpoint, key):
        status, headers, raw = super().send(endpoint, key)
        if status != 200:
            return status, headers, raw
        if endpoint.startswith("/v1/matches?"):
            params = parse_qs(urlsplit(endpoint).query)
            if params != {"competition_id": [c.schema.COMPETITION], "season_id": ["season_2025"],
                          "status": ["finished"], "page": params["page"], "per_page": ["100"]}:
                raise AssertionError("Unexpected list scope")
            page = int(params["page"][0])
            return status, headers, json.dumps(
                listing(self.games[(page - 1) * 100:page * 100], page=page, total=4)
            ).encode()
        if endpoint != auto.PROBE_ENDPOINT:
            permitted = {f'/v1/matches/{game["id"]}/stats' for game in self.games[:-1]}
            if endpoint not in permitted:
                raise AssertionError("Unexpected stats scope")
        return status, headers, raw


class AcquisitionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temporary.cleanup)
        cls.template = Path(temporary.name) / "archive"
        key = b"synthetic-r11f-account"
        record = c.record

        def historic_receipt(db, request, raw, now, status, **kwargs):
            if kwargs.get("attempt") is not None:
                kwargs["quota"] = {
                    "day": {"limit": 1000, "remaining": 300, "reset": c.day_window(NOW)[1]},
                    "minute": {"limit": 60, "remaining": 59, "reset": int(NOW) + 60},
                }
            return record(db, request, raw, now, status, **kwargs)

        with patch.object(c, "record", side_effect=historic_receipt):
            make_archive(cls.template, full=True)
        with c.archive(cls.template, write=True) as db:
            pilot = Provider2025.games[-1]
            import_reviewed_pilot(db, pilot)
            request = c.Request("stats", r.SEASON, "season_2025", pilot["id"])
            c.record(db, request, json.dumps(stats(pilot["id"])).encode(), NOW, 200, file_mtime=NOW)
            auto.setup_ledger(db)
            with db:
                db.execute("INSERT INTO settings VALUES ('key_sha',?)", (c.digest(key),))
                db.execute("INSERT INTO auto_probes(started) VALUES (?)", (NOW - 90,))
                db.execute("INSERT INTO auto_probe_results VALUES (1,?,200,'ACCEPTED',?)",
                           (NOW - 90, c.json_text({"day": {"limit": 1000, "remaining": 350,
                            "reset": c.day_window(NOW)[1]}, "minute": {"limit": 60,
                            "remaining": 59, "reset": int(NOW) - 30}})))
        experiment.run(cls.template, "freeze")

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.store = Path(temporary.name) / "archive"
        shutil.copytree(self.template, self.store)
        self.key = self.store.parent / "key"
        self.key.write_bytes(b"synthetic-r11f-account")
        self.key.chmod(0o600)
        self.p = Provider2025()
        self.p.now = c.day_window(NOW)[1] + 3600
        for guard in (patch.object(c, "KEY", self.key),
                      patch.object(c, "DEFAULT_STORE", self.store),
                      patch("socket.socket", side_effect=AssertionError("network not allowed"))):
            guard.start()
            self.addCleanup(guard.stop)

    def launch(self, phase, emit=lambda _item: None, send=None):
        with c.archive(self.store, write=phase != "plan") as db:
            return r.run(db, self.store, phase, send=send or self.p.send,
                         clock=self.p.clock, sleep=self.p.sleep, emit=emit)

    def test_plan_and_old_approval_are_offline(self):
        before = (self.store / "history.sqlite").read_bytes()
        self.key.unlink()
        with redirect_stdout(StringIO()) as output:
            self.assertEqual(r.main([]), 0)
            self.assertEqual(r.main(["resume", "--approve-calls", "650", "--approve-stats", "597",
                                     "--confirm-account-reviewed", "--review-first-page"]), 1)
        plan, reject = map(json.loads, output.getvalue().splitlines())
        self.assertEqual(plan["planned_calls_before_retries_upper_bound"], 327)
        self.assertEqual(plan["r11f_authorized_attempts"], 0)
        self.assertIsNone(plan["local_quota_snapshot"]["provider_remaining"])
        self.assertEqual(reject["status"], "R11F_SEPARATE_CAMPAIGN_APPROVAL_REQUIRED")
        self.assertEqual((self.store / "history.sqlite").read_bytes(), before)
        self.assertFalse(self.p.calls)

    def test_requires_existing_matching_freeze_and_verified_pilot(self):
        path = self.store / experiment.FREEZE_NAME
        saved = path.read_bytes()
        path.unlink()
        with self.assertRaisesRegex(c.Stop, "R11F_FREEZE_REQUIRED"):
            self.launch("first-page")
        path.write_bytes(saved.replace(b'"formal_pit": false', b'"formal_pit": true'))
        with self.assertRaisesRegex(c.Stop, "R11F_FREEZE_MISMATCH"):
            self.launch("first-page")
        path.write_bytes(saved)
        with c.archive(self.store, write=True) as db:
            db.execute("DROP TRIGGER checkpoints_no_delete")
            with db:
                db.execute("DELETE FROM checkpoints WHERE endpoint=?",
                           (c.Request("stats", match_id=self.p.games[-1]["id"]).endpoint,))
        with self.assertRaisesRegex(c.Stop, "CHECKPOINT_MISSING"):
            self.launch("first-page")
        self.assertFalse(self.p.calls)

    def test_first_page_requires_reset_and_resume_needs_first_page(self):
        with self.assertRaisesRegex(c.Stop, "FIRST_PAGE_APPROVAL_REQUIRED"):
            self.launch("resume")
        after_reset = self.p.now
        self.p.now = NOW + 100
        with self.assertRaisesRegex(c.Stop, "START_AFTER_UTC_RESET"):
            self.launch("first-page")
        self.assertFalse(self.p.calls)
        self.p.now = after_reset
        self.assertEqual(self.launch("first-page"), "R11F_FIRST_PAGE_REVIEW_REQUIRED")
        self.assertEqual(self.launch("first-page"), "R11F_FIRST_PAGE_REVIEW_REQUIRED")
        self.assertEqual(len(self.p.calls), 2)
        self.assertEqual(self.launch("plan")["missing_full_size_pages"], 3)

    def test_complete_replans_after_list_and_resumes_without_duplicate_or_holdout_read(self):
        self.launch("first-page")
        frozen = (self.store / experiment.FREEZE_NAME).read_bytes()
        with c.archive(self.store) as db:
            old_counts = auto.historic_calls(db)
            old_attempts = auto.attempt_rows(db)[:-1]

        def interrupt(item):
            if item.get("status") == "STATS_REQUIRED":
                self.assertEqual(item["remaining_stats_upper_bound"], 305)
                raise KeyboardInterrupt

        with self.assertRaises(KeyboardInterrupt):
            self.launch("resume", emit=interrupt)
        self.assertEqual(len(self.p.calls), 6)
        checkpoint = r.source.checkpoint

        def protect_holdout(db, request, **kwargs):
            if request.season == r.SEASON and request.kind == "stats":
                self.assertEqual(request.match_id, self.p.games[-1]["id"])
            return checkpoint(db, request, **kwargs)

        with patch.object(r.source, "checkpoint", side_effect=protect_holdout):
            self.assertEqual(self.launch("resume"), "R11F_ACQUISITION_COMPLETE")
            self.assertEqual(self.launch("resume"), "R11F_ACQUISITION_COMPLETE")
        probes = [when for when, url in self.p.calls if url == auto.PROBE_ENDPOINT]
        data = [url for _, url in self.p.calls if url != auto.PROBE_ENDPOINT]
        self.assertEqual((len(data), len(set(data)), len(probes)), (309, 309, 18))
        self.assertTrue(all(b - a >= 61 for a, b in zip(probes, probes[1:])))
        self.assertEqual(self.launch("plan")["r11f_calls_reserved"], 327)
        self.assertEqual((self.store / experiment.FREEZE_NAME).read_bytes(), frozen)
        with c.archive(self.store) as db:
            self.assertEqual(auto.historic_calls(db), old_counts)
            self.assertEqual(auto.attempt_rows(db)[:len(old_attempts)], old_attempts)

    def test_reuses_preexisting_page_and_stats_from_cache(self):
        page_request = c.Request("list", r.SEASON, "season_2025")
        game = self.p.games[0]
        with c.archive(self.store, write=True) as db:
            raw = json.dumps(listing(self.p.games[:100], page=1, total=4)).encode()
            self.assertEqual(c.record(db, page_request, raw, NOW, 200, file_mtime=NOW), "ACCEPTED")
            stats_request = c.Request("stats", r.SEASON, "season_2025", game["id"])
            raw = json.dumps(stats(game["id"])).encode()
            self.assertEqual(c.record(db, stats_request, raw, NOW, 200, file_mtime=NOW), "ACCEPTED")
        self.assertEqual(self.launch("first-page"), "R11F_FIRST_PAGE_REVIEW_REQUIRED")
        self.assertFalse(self.p.calls)
        with patch.object(r, "CALL_CAP", 8):
            with self.assertRaisesRegex(c.Stop, "CAMPAIGN_CALL_LIMIT"):
                self.launch("resume")
            self.assertEqual(len(self.p.calls), 8)
            endpoints = [url for _, url in self.p.calls]
            self.assertNotIn(page_request.endpoint, endpoints)
            self.assertNotIn(stats_request.endpoint, endpoints)

    def test_budget_counts_probes_and_never_uses_last_slot_for_another_probe(self):
        self.launch("first-page")
        old_counts = self.launch("plan")["local_quota_snapshot"]["local_day_reservations"]
        with patch.object(r, "CALL_CAP", 7):
            with self.assertRaisesRegex(c.Stop, "CAMPAIGN_CALL_LIMIT"):
                self.launch("resume")
            self.assertEqual(len(self.p.calls), 6)
            plan = self.launch("plan")
        self.assertEqual(plan["r11f_calls_reserved"], 6)
        self.assertEqual(plan["local_quota_snapshot"]["local_day_reservations"], old_counts + 4)

    def test_invalid_quota_is_recorded_without_checkpoint(self):
        def bad_header(endpoint, key):
            status, headers, raw = self.p.send(endpoint, key)
            if endpoint != auto.PROBE_ENDPOINT:
                headers += [headers[0]]
            return status, headers, raw

        self.assertEqual(self.launch("first-page", send=bad_header), "UNKNOWN_RESPONSE_QUOTA")
        self.assertEqual(len(self.p.calls), 2)
        self.assertEqual(self.launch("plan")["missing_full_size_pages"], 4)
        with self.assertRaisesRegex(c.Stop, "ATTEMPT_REVIEW_REQUIRED"):
            self.launch("first-page")
        self.assertEqual(len(self.p.calls), 2)

    def test_interrupted_probe_reservation_blocks_replay(self):
        def interrupted(_url, _key):
            raise KeyboardInterrupt

        with self.assertRaises(KeyboardInterrupt):
            self.launch("first-page", send=interrupted)
        with self.assertRaisesRegex(c.Stop, "QUOTA_PROBE_REVIEW_REQUIRED"):
            self.launch("first-page")
        self.assertEqual(self.launch("plan")["r11f_calls_reserved"], 1)
        self.assertFalse(self.p.calls)

    def test_interrupted_data_reservation_blocks_replay(self):
        def interrupted(endpoint, key):
            if endpoint != auto.PROBE_ENDPOINT:
                raise KeyboardInterrupt
            return self.p.send(endpoint, key)

        with self.assertRaises(KeyboardInterrupt):
            self.launch("first-page", send=interrupted)
        with self.assertRaisesRegex(c.Stop, "ATTEMPT_REVIEW_REQUIRED"):
            self.launch("first-page")
        self.assertEqual(self.launch("plan")["r11f_calls_reserved"], 2)
        self.assertEqual([url for _, url in self.p.calls], [auto.PROBE_ENDPOINT])

    def test_unavailable_stats_stops_without_deferral_or_placeholder(self):
        self.launch("first-page")

        def unavailable(endpoint, key):
            status, headers, raw = self.p.send(endpoint, key)
            if endpoint.endswith("/stats"):
                return 404, headers, b'{"error":{"code":"STATS_NOT_AVAILABLE","status_code":404}}'
            return status, headers, raw

        self.assertEqual(self.launch("resume", send=unavailable), "STATS_ABSENCE_UNVERIFIED")
        with self.assertRaisesRegex(c.Stop, "ATTEMPT_REVIEW_REQUIRED"):
            self.launch("resume")
        with c.archive(self.store) as db:
            self.assertFalse(c.unavailable_stats_ids(db, r.SEASON))
            self.assertFalse(c.deferred_stats_ids(db, r.SEASON))
        self.assertEqual(self.launch("plan")["remaining_stats_upper_bound"], 305)
        self.assertEqual(sum(url.endswith("/stats") for _, url in self.p.calls), 1)

    def test_exhausted_safe_account_budget_blocks_data_and_future_probes(self):
        self.p.extra_daily = 799
        self.assertEqual(self.launch("first-page"), "LOCAL_OR_PROVIDER_LIMIT")
        self.assertEqual([url for _, url in self.p.calls], [auto.PROBE_ENDPOINT])
        with self.assertRaisesRegex(c.Stop, "CAMPAIGN_CALL_LIMIT"):
            self.launch("first-page")
        self.assertEqual(len(self.p.calls), 1)

    def test_shared_local_caps_include_r11d_probes_and_data(self):
        with c.archive(self.store, write=True) as db:
            now = self.p.now
            with db:
                db.executemany("INSERT INTO auto_probes(started) VALUES (?)",
                               [(now - 10,)] * 29)
                db.execute("INSERT INTO attempts(endpoint,started,approval_sha) VALUES(?,?,?)",
                           ("synthetic-r11d-attempt", now - 1, "r11d"))
            with self.assertRaisesRegex(c.Stop, "LOCAL_MINUTE_LIMIT"):
                auto.probe(db, "", send=self.p.send, clock=self.p.clock, emit=lambda _: None)
            self.p.sleep(61)
            with db:
                db.executemany("INSERT INTO auto_probes(started) VALUES (?)",
                               [(now - 61,)] * 770)
            with self.assertRaisesRegex(c.Stop, "LOCAL_DAILY_LIMIT"):
                auto.probe(db, "", send=self.p.send, clock=self.p.clock, emit=lambda _: None)
        self.assertFalse(self.p.calls)
