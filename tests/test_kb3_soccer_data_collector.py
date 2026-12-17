"""Synthetic, socket-free tests for the Android R11d collector."""
from contextlib import redirect_stdout
from datetime import datetime, timezone
import io
import json
import multiprocessing
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from scripts import kb3_soccer_data_collector as c
from scripts import kb3_soccer_data_schema as s

NOW = datetime(2026, 12, 16, 18, tzinfo=timezone.utc).timestamp()
SECRET = "synthetic-secret-1234"


def fixture(year=2023, number=0):
    return {"id": f"match_{year}m{number}", "competition_id": s.COMPETITION,
            "season_id": f"season_{year}", "status": "finished",
            "utc_date": f"{year}-10-01T14:00:00Z",
            "home_team": {"id": "team_home", "name": "Synthetic Home"},
            "away_team": {"id": "team_away", "name": "Synthetic Away"},
            "score": {"regulation": {"home": 2, "away": 1},
                      "went_to_extra_time": False, "went_to_penalties": False,
                      "after_extra_time": None, "penalty_shootout": None}}


def listing(matches, page=1, total=1):
    return {"data": matches, "meta": {"current_page": page, "total_pages": total}}


def stats(mid="match_2023m0"):
    return {"match_id": mid, "data": {"overview": {
        "yellow_cards": {"all": {"home": 2, "away": 1}, "first_half": None},
        "expected_goals": {"all": {"home": 0.35, "away": 0}, "second_half": None},
        "total_shots": {"all": {"home": 1, "away": 0}},
        "fouls": {"all": {"home": 0, "away": None}},
    }}}


def coverage(finished=1):
    return {"data": {"id": s.COMPETITION, "seasons": [
        {"year": label[2:4] + "/" + label[-2:], "id": f"season_{label[:4]}",
         "events": {"finished": finished}, "data_types": {"team_stats": {"covered_events": finished}}}
        for label in (*s.BASE_SEASONS, s.SHARED_SEASON, "2026/2027")
    ]}}


def lineups():
    return {"data": {"type": "played",
                     **{side: {"id": "team_" + side,
                               "starting_xi": [{"id": f"player_{side}{i}"} for i in range(11)]}
                        for side in s.SIDES}}}


def shotmap(mid="match_2023m0"):
    return {"match_id": mid,
            "event": {"home_team_id": "team_home", "away_team_id": "team_away"},
            "data": [{"team_id": "team_home", "expected_goals": 0.34213, "minute": 93}],
            "meta": {"is_final": True}}


def contend(path, pipe):
    try:
        with c.archive(path, write=True):
            pipe.send("ACQUIRED")
    except c.Stop as exc:
        pipe.send(str(exc))
    finally:
        pipe.close()


class CollectorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir="/tmp")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.home = self.root / "archive"
        self.key = self.private("secret.key", SECRET.encode())
        key_patch = patch.object(c, "KEY", self.key)
        network_patch = patch("socket.create_connection", side_effect=AssertionError("network"))
        for fixture_patch in (key_patch, network_patch):
            fixture_patch.start()
            self.addCleanup(fixture_patch.stop)
        self.headers = {"minute": {"limit": "X-RateLimit-Limit",
                                   "remaining": "X-RateLimit-Remaining",
                                   "reset": "X-RateLimit-Reset"},
                        "day": {"limit": "X-Daily-Quota-Limit",
                                "remaining": "X-Daily-Quota-Remaining",
                                "reset": "X-Daily-Quota-Reset"}}


    def private(self, filename, content):
        path = self.root / filename
        path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes) else json.dumps(content).encode())
        path.chmod(0o600)
        os.utime(path, (NOW, NOW))
        return path

    def coverage(self, db, finished=1):
        self.assertEqual(self.record(db, c.Request("coverage"), coverage(finished)), "ACCEPTED")

    def record(self, db, request, content):
        raw = content if isinstance(content, bytes) else json.dumps(content).encode()
        return c.record(db, request, raw, NOW, 200, file_mtime=NOW)

    def quota(self, now=NOW, remaining=50):
        return {"day": {"limit": 1000, "remaining": remaining, "reset": c.day_window(now)[1]},
                "minute": {"limit": 60, "remaining": remaining, "reset": int(now) + 60}}

    def reply(self, body, status=200, quota=True, now=NOW):
        headers = [(self.headers[window][key], str(value))
                   for window, fields in self.quota(now).items() for key, value in fields.items()]
        raw = body if isinstance(body, bytes) else json.dumps(body).encode()
        return status, headers if quota else [], raw

    def approval(self, now=NOW, **overrides):
        data = {"terms_reviewed": True, "pro_account_verified": True,
                "exclusive_account_use": True, "wire_contract_reviewed": True,
                "userland_offline_reviewed": True, "phase": "stats", "max_attempts": 5,
                "initial_quota": {"observed_utc": s.stamp(now), **self.quota(now)}}
        return self.private("approval.json", {**data, **overrides})

    def test_default_and_collect_without_execute_are_offline_and_do_not_create_store(self):
        for command in ([], ["collect"]):
            with patch("sys.argv", ["collector", "--store", str(self.home), *command]), \
                 patch.object(c, "private_file", side_effect=AssertionError("file")), \
                 redirect_stdout(io.StringIO()) as out:
                self.assertEqual(c.main(), 0)
                self.assertEqual(json.loads(out.getvalue())["mode"], "OFFLINE")
        self.assertFalse(self.home.exists())

    def test_archive_rejects_repo_path(self):
        with self.assertRaisesRegex(c.Stop, "PRIVATE_PATH_REQUIRED"):
            with c.archive(Path(__file__).parent, write=True):
                pass

    def test_plan_full_and_reuse(self):
        with c.archive(self.home, write=True) as db:
            self.coverage(db, 306)
            report = c.plan(db)
            self.assertEqual(report["base_upper_bound"], 620)
            self.assertEqual(report["all_stages_upper_bound"], 2456)
            self.assertEqual(report["local_days_at_cap_minimum"], 4)
            self.record(db, c.Request("list", s.BASE_SEASONS[0], "season_2023", per_page=1),
                        listing([fixture()], total=306))
            self.record(db, c.Request("stats", s.BASE_SEASONS[0], "season_2023", "match_2023m0"),
                        stats())
            self.assertEqual(c.plan(db)["base_upper_bound"], 619)

    def test_legacy_import_keeps_original_bytes_and_indirect_clock_and_deduplicates(self):
        with c.archive(self.home, write=True) as db:
            self.coverage(db)
            raw = json.dumps(listing([fixture()])).encode()
            self.private("legacy-list.json", raw)
            manifest = self.private("inventory.json", [{"file": "legacy-list.json", "kind": "list",
                                                       "season": s.BASE_SEASONS[0]}])
            for _ in range(2):
                self.assertEqual(c.import_legacy(db, manifest, NOW), {"ACCEPTED": 1})
            self.assertEqual(db.execute("""SELECT status,observed_utc,file_mtime_utc,sha
                                           FROM receipts WHERE source_file=?""",
                                        ("legacy-list.json",)).fetchall(),
                             [(None, None, s.stamp(NOW), c.digest(raw))])
            self.assertEqual(db.execute("SELECT body FROM raw WHERE sha=?",
                                        (c.digest(raw),)).fetchone()[0], raw)
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("DELETE FROM raw")

    def test_two_processes_exclude_writer_and_release_lock(self):
        ctx = multiprocessing.get_context("spawn")
        with c.archive(self.home, write=True):
            reader, writer = ctx.Pipe(False)
            process = ctx.Process(target=contend, args=(self.home, writer))
            process.start()
            writer.close()
            try:
                self.assertTrue(reader.poll(10))
                self.assertEqual(reader.recv(), "COLLECTOR_ALREADY_RUNNING")
            finally:
                reader.close()
                process.join(10)
                if process.is_alive():
                    process.terminate()
                    process.join()
            self.assertEqual(process.exitcode, 0)
        with c.archive(self.home, write=True):
            pass

    def test_stop_http_statuses_count_as_attempts(self):
        for status in (401, 403, 429):
            with self.subTest(status=status), c.archive(self.root / str(status), write=True) as db:
                self.coverage(db)
                calls = []
                def send(endpoint, _key):
                    calls.append(endpoint)
                    return self.reply({"echo": SECRET}, status)
                result = c.collect(db, self.approval(), send=send, clock=lambda: NOW)
                self.assertEqual(result["attempts"], 1)
                self.assertEqual(len(calls), 1)
                self.assertEqual(db.execute("SELECT count(*) FROM attempts").fetchone()[0], 1)
                self.assertFalse(db.execute("SELECT 1 FROM raw WHERE instr(body,?)",
                                            (SECRET,)).fetchall())

    def test_unknown_quota_commits_success_and_stops_before_next_request(self):
        with c.archive(self.home, write=True) as db:
            self.coverage(db)
            response = self.reply(listing([fixture()]), quota=False)
            result = c.collect(db, self.approval(), send=lambda *_args: response, clock=lambda: NOW)
            self.assertEqual(result["status"], "PROVIDER_QUOTA_STOP")
            self.assertEqual(c.next_request(db, "stats").season, s.BASE_SEASONS[1])
            with self.assertRaisesRegex(c.Stop, "PROVIDER_QUOTA_UNKNOWN"):
                c.collect(db, self.approval(), send=lambda *_args: self.fail(), clock=lambda: NOW)

    def test_missing_and_exhausted_initial_quota_fail_closed(self):
        with c.archive(self.home, write=True) as db:
            self.coverage(db)
            for quota, error in ((self.quota(remaining=0), "PROVIDER_QUOTA_STOP"),
                                 ({}, "INVALID_OBJECT")):
                with self.assertRaisesRegex(c.Stop, error):
                    c.collect(db, self.approval(initial_quota={"observed_utc": s.stamp(NOW), **quota}),
                              send=lambda *_args: self.fail(), clock=lambda: NOW)
            self.assertEqual(db.execute("SELECT count(*) FROM attempts").fetchone()[0], 0)

    def test_resume_skips_checkpointed_list_pages_and_pilot_stats(self):
        with c.archive(self.home, write=True) as db:
            self.coverage(db)
            seen = []
            replies = iter([listing([fixture()]), listing([fixture(2024)]),
                            stats(), stats("match_2024m0")])
            def send(endpoint, _key):
                seen.append(endpoint)
                return self.reply(next(replies))
            approval = self.approval()
            first = c.next_request(db, "stats")
            with patch.object(c, "next_request", side_effect=[first, KeyboardInterrupt()]):
                with self.assertRaises(KeyboardInterrupt):
                    c.collect(db, approval, send=send, clock=lambda: NOW)
            result = c.collect(db, approval, send=send, clock=lambda: NOW)
            self.assertEqual(result["status"], "PHASE_COMPLETE")
            self.assertEqual(len(seen), len(set(seen)))
            self.assertEqual(len(seen), 4)

    def test_unanswered_reservation_needs_reconciliation(self):
        with c.archive(self.home, write=True) as db:
            self.coverage(db)
            def interrupted(*_args):
                raise KeyboardInterrupt
            approval = self.approval()
            with self.assertRaises(KeyboardInterrupt):
                c.collect(db, approval, send=interrupted, clock=lambda: NOW)
            self.assertEqual(db.execute("SELECT count(*) FROM attempts").fetchone()[0], 1)
            with self.assertRaisesRegex(c.Stop, "PROVIDER_QUOTA_UNKNOWN"):
                c.collect(db, approval, send=lambda *_args: self.fail(), clock=lambda: NOW)

    def test_transient_retry_is_explicit_delayed_and_bounded(self):
        with c.archive(self.home, write=True) as db:
            self.coverage(db)
            approval = self.approval()
            run = lambda when: c.collect(db, approval,
                                        send=lambda *_args: self.reply({}, 503, now=when),
                                        clock=lambda: when)
            self.assertEqual(run(NOW)["status"], "HTTP_503")
            later = NOW + 61
            approval = self.approval(later, first_pilot_reviewed=True, retry_transient=True)
            self.assertEqual(run(later)["status"], "HTTP_503")
            with self.assertRaisesRegex(c.Stop, "REQUEST_REVIEW_REQUIRED"):
                later += 61
                approval = self.approval(later, first_pilot_reviewed=True, retry_transient=True)
                run(later)
            self.assertEqual(db.execute("SELECT count(*) FROM attempts").fetchone()[0], 2)

    def test_retry_after_is_persisted_and_honored(self):
        with c.archive(self.home, write=True) as db:
            self.coverage(db)
            def limited(*_args):
                status, headers, raw = self.reply({}, 429)
                return status, headers + [("Retry-After", "180")], raw
            c.collect(db, self.approval(), send=limited, clock=lambda: NOW)
            self.assertEqual(db.execute("SELECT retry_not_before FROM receipts WHERE status=429")
                             .fetchone()[0], NOW + 180)
            now = NOW + 90
            approval = self.approval(now, first_pilot_reviewed=True, account_issue_resolved=True,
                                     interrupted_or_account_attempt_reviewed=True)
            with self.assertRaisesRegex(c.Stop, "ACCOUNT_REVIEW_REQUIRED"):
                c.collect(db, approval, send=lambda *_args: self.fail(), clock=lambda: now)

    def test_quota_headers_are_unique_and_case_insensitive(self):
        _, headers, _ = self.reply({})
        mixed = [(name.swapcase(), value) for name, value in headers]
        self.assertEqual(c.response_quota(mixed, NOW), self.quota())
        with self.assertRaisesRegex(c.Stop, "UNKNOWN_RESPONSE_QUOTA"):
            c.response_quota(mixed + headers[:1], NOW)

    def test_minute_reset_integer_rounding_observed_provider_probe(self):
        observed = 1797485273.782788
        q = {"day": {"limit": 1000, "remaining": 680, "reset": 1797552000},
             "minute": {"limit": 60, "remaining": 59, "reset": 1797485334}}
        headers = [(self.headers[window][key], str(value))
                   for window, fields in q.items() for key, value in fields.items()]
        self.assertEqual(c.response_quota(headers, observed), q)
        # Exactly one integer-second rounding boundary, not a generic tolerance.
        for reset in (1797485273, 1797485335, 1797485394):
            invalid = dict(q, minute=dict(q["minute"], reset=reset))
            with self.assertRaisesRegex(c.Stop, "UNKNOWN_MINUTE_RESET"):
                c.quota_snapshot(invalid, observed)
        with self.assertRaisesRegex(c.Stop, "UNKNOWN_MINUTE_RESET"):
            c.quota_snapshot(q, 1797485273.0)
        invalid_day = dict(q, day=dict(q["day"], reset=1797552001))
        with self.assertRaisesRegex(c.Stop, "UNKNOWN_DAILY_RESET"):
            c.quota_snapshot(invalid_day, observed)

    def test_utc_day_and_rolling_minute(self):
        with c.archive(self.home, write=True) as db:
            self.coverage(db)
            midnight = c.day_window(NOW)[0]
            request = c.next_request(db, "stats")
            with db:
                db.executemany("INSERT INTO attempts(endpoint,started,approval_sha) VALUES (?,?,?)",
                               [("old", midnight + 100, "a")] * 800)
            with self.assertRaisesRegex(c.Stop, "LOCAL_DAILY_LIMIT"):
                c.reserve(db, request, "a", {}, NOW)
            tomorrow = midnight + 86400
            with db:
                db.executemany("INSERT INTO attempts(endpoint,started,approval_sha) VALUES (?,?,?)",
                               [("recent", tomorrow - 5, "a")] * 30)
            with self.assertRaisesRegex(c.Stop, "LOCAL_MINUTE_LIMIT"):
                c.reserve(db, request, "a", {}, tomorrow)
            config = {"seed": (tomorrow + 61, self.quota(tomorrow + 61)),
                      "phase": "stats", "max_attempts": 50, "first_pilot_reviewed": True}
            self.assertIsNotNone(c.reserve(db, request, "new", config, tomorrow + 61))

    def test_first_approval_cannot_expand_or_be_swapped_without_review(self):
        with c.archive(self.home, write=True) as db:
            self.coverage(db)
            with self.assertRaisesRegex(c.Stop, "INVALID_INTEGER"):
                c.approval_file(self.approval(max_attempts=51), NOW)
            response = self.reply(listing([fixture()]))
            def collect(approval):
                return c.collect(db, approval, send=lambda *_args: response, clock=lambda: NOW)
            self.assertEqual(collect(self.approval(max_attempts=1))["attempts"], 1)
            self.assertEqual(collect(self.approval(max_attempts=1))["attempts"], 0)
            with self.assertRaisesRegex(c.Stop, "FIRST_PILOT_REVIEW_REQUIRED"):
                collect(self.approval(max_attempts=2))

    def test_pagination_refuses_repeat_or_changed_page_count(self):
        with c.archive(self.home, write=True) as db:
            self.coverage(db, 101)
            first = c.next_request(db, "stats")
            self.assertEqual(self.record(db, first,
                                         listing([fixture(number=i) for i in range(100)], total=2)),
                             "ACCEPTED")
            second = c.next_request(db, "stats")
            self.assertEqual(second.page, 2)
            self.assertEqual(self.record(db, second, listing([fixture()], 2, 2)),
                             "DUPLICATE_ACROSS_PAGES")
            self.assertEqual(self.record(db, second, listing([fixture(number=100)], 2, 3)),
                             "PAGINATION_CHANGED")
            self.assertEqual(self.record(db, second, listing([fixture(number=100)], 2, 2)),
                             "ACCEPTED")
            self.assertEqual(c.next_request(db, "stats").season, s.BASE_SEASONS[1])

    def test_invalid_or_protected_payload_has_no_raw_and_no_checkpoint(self):
        with c.archive(self.home, write=True) as db:
            self.coverage(db)
            request = c.next_request(db, "stats")
            for body, decision in (
                (b"{broken", "INVALID_JSON"),
                (listing([{**fixture(), "competition_id": "competition_eng"}]), "OUTSIDE_POL_SCOPE"),
                (listing([{**fixture(), "utc_date": "2027-01-01T10:00:00Z"}]),
                 "OUTSIDE_HISTORIC_WINDOW"),
                (listing([{**fixture(), "id": None}]), "INVALID_PROVIDER_ID"),
                (listing([{**fixture(), "status": "scheduled"}]), "MATCH_NOT_FINISHED"),
                (listing([{**fixture(), "secret": "sensitive"}]), "CREDENTIAL_FIELD_WITHHELD"),
            ):
                self.assertEqual(self.record(db, request, body), decision)
            self.assertIsNone(c.cached(db, request))
            self.assertEqual(db.execute("SELECT count(*) FROM raw").fetchone()[0], 1)

    def test_stats_null_zero_and_identity(self):
        with c.archive(self.home, write=True) as db:
            self.coverage(db)
            self.record(db, c.next_request(db, "stats"), listing([fixture()]))
            request = c.Request("stats", s.BASE_SEASONS[0], "season_2023", "match_2023m0")
            self.assertEqual(self.record(db, request, stats("match_wrong")), "RESPONSE_MATCH_ID_MISMATCH")
            self.assertEqual(self.record(db, request, stats(None)), "INVALID_PROVIDER_ID")
            value = stats()
            self.assertEqual(self.record(db, request, value), "ACCEPTED")
            self.assertEqual(c.cached(db, request)["home"]["fouls"], 0)
            self.assertIsNone(c.cached(db, request)["away"]["fouls"])
            value["data"]["overview"]["fouls"]["all"]["home"] = 1
            self.assertEqual(self.record(db, request, value), "CONFLICTING_RESPONSE")
            self.assertEqual(c.cached(db, request)["home"]["fouls"], 0)

    def test_stats_rejects_bad_types_and_ignores_partial_periods(self):
        for totals, error in (([], "INVALID_OBJECT"), ({"home": 1}, "STAT_SIDES_REQUIRED"),
                              ({"home": False, "away": None}, "INVALID_INTEGER")):
            with self.subTest(totals=totals), self.assertRaisesRegex(c.Stop, error):
                s.stats({"overview": {"fouls": {"all": totals}}})
        periods = {"all": None, "first_half": {"home": 4, "away": 6}}
        self.assertIsNone(s.stats({"overview": {"fouls": periods}})["home"]["fouls"])

    def test_details_must_agree_with_list_on_regulation_and_identity(self):
        with c.archive(self.home, write=True) as db:
            self.coverage(db)
            self.record(db, c.next_request(db, "stats"), listing([fixture()]))
            request = c.Request("details", s.BASE_SEASONS[0], "season_2023", "match_2023m0")
            for changes, decision in (
                ({"score": {**fixture()["score"], "regulation": {"home": 4, "away": 1}}}, "DETAILS_IDENTITY_CONFLICT"),
                ({"score": {**fixture()["score"],
                            "extra_time": {"home": 0, "away": 0}}}, "NON_REGULATION_MATCH"),
                ({"home_team": {"id": "team_wrong", "name": "Synthetic Wrong"}},
                 "DETAILS_IDENTITY_CONFLICT"),
                ({"score": {**fixture()["score"], "regulation": {"home": True, "away": 1}}}, "INVALID_INTEGER"),
            ):
                self.assertEqual(self.record(db, request, {"data": {**fixture(), **changes}}), decision)
            self.assertEqual(self.record(db, request, {"data": fixture()}), "ACCEPTED")

    def test_regulation_scope_requires_explicit_provider_flags_and_segments(self):
        for field in ("went_to_extra_time", "went_to_penalties"):
            for value, decision in ((True, "NON_REGULATION_MATCH"),
                                    (0, "REGULATION_SCOPE_UNVERIFIED"),
                                    ("false", "REGULATION_SCOPE_UNVERIFIED"),
                                    (None, "REGULATION_SCOPE_UNVERIFIED")):
                row = fixture()
                row["score"][field] = value
                with self.subTest(field=field, value=value), self.assertRaisesRegex(c.Stop, decision):
                    s.regulation_score(row)
        for field in ("went_to_extra_time", "went_to_penalties",
                      "after_extra_time", "penalty_shootout"):
            row = fixture()
            del row["score"][field]
            with self.subTest(missing=field), self.assertRaisesRegex(c.Stop, "REGULATION_SCOPE_UNVERIFIED"):
                s.regulation_score(row)
        for field in ("after_extra_time", "penalty_shootout", "extra_time", "penalties"):
            for value in ({}, {"home": None, "away": None}, {"home": 0, "away": 0}):
                row = fixture()
                row["score"][field] = value
                with self.subTest(field=field, value=value), self.assertRaisesRegex(c.Stop, "NON_REGULATION_MATCH"):
                    s.regulation_score(row)
        self.assertEqual(s.regulation_score(fixture()), {"home": 2, "away": 1})

    def test_non_regulation_list_and_detail_are_not_checkpointed(self):
        with c.archive(self.home, write=True) as db:
            self.coverage(db)
            request = c.next_request(db, "stats")
            row = fixture()
            row["score"]["went_to_extra_time"] = True
            self.assertEqual(self.record(db, request, listing([row])), "NON_REGULATION_MATCH")
            self.assertIsNone(c.cached(db, request))
            self.assertIsNone(c.known_fixture(db, fixture()["id"]))
            self.assertEqual(self.record(db, request, listing([fixture()])), "ACCEPTED")
            detail = c.Request("details", s.BASE_SEASONS[0], "season_2023", fixture()["id"])
            row = fixture()
            row["score"]["after_extra_time"] = {"home": 2, "away": 1}
            self.assertEqual(self.record(db, detail, {"data": row}), "NON_REGULATION_MATCH")
            self.assertIsNone(c.cached(db, detail))

    def test_lineups_uses_top_level_type_and_requires_two_matching_teams(self):
        with c.archive(self.home, write=True) as db:
            self.coverage(db)
            self.record(db, c.next_request(db, "stats"), listing([fixture()]))
            request = c.Request("lineups", s.BASE_SEASONS[0], "season_2023", "match_2023m0")
            for field, value, decision in (("id", "team_wrong", "LINEUP_TEAM_ID_MISMATCH"),
                                            ("starting_xi", [], "INVALID_STARTING_XI")):
                payload = lineups()
                payload["data"]["home"][field] = value
                self.assertEqual(self.record(db, request, payload), decision)
            self.assertEqual(self.record(db, request, lineups()), "ACCEPTED")

    def test_shotmap_validates_wire_and_keeps_source_precision_in_quarantine(self):
        with c.archive(self.home, write=True) as db:
            self.coverage(db)
            self.record(db, c.next_request(db, "stats"), listing([fixture()]))
            request = c.Request("shotmap", s.BASE_SEASONS[0], "season_2023", "match_2023m0")
            raw = json.dumps(shotmap()).replace("0.34213", "0.3421300000000000001").encode()
            self.assertEqual(self.record(db, request, raw), "SHOTMAP_REGULATION_DEFINITION_UNVERIFIED")
            self.assertIsNone(c.cached(db, request))
            self.assertEqual(db.execute("SELECT body FROM raw WHERE sha=?", (c.digest(raw),))
                             .fetchone()[0], raw)
            payload = shotmap()
            payload["meta"]["is_final"] = False
            self.assertEqual(self.record(db, request, payload), "SHOTMAP_NOT_FINAL")
            payload = shotmap()
            payload["data"][0]["team_id"] = "team_foreign"
            self.assertEqual(self.record(db, request, payload), "SHOTMAP_TEAM_ID_MISMATCH")
            with self.assertRaisesRegex(c.Stop, "SHOTMAP_REGULATION_DEFINITION_UNVERIFIED"):
                c.collect(db, self.approval(phase="shotmap", definitions_reviewed=True),
                          send=lambda *_args: self.fail(), clock=lambda: NOW)

    def test_collect_requires_explicit_offline_phone_acceptance(self):
        with c.archive(self.home, write=True) as db:
            self.coverage(db)
            with self.assertRaisesRegex(c.Stop, "OWNER_REVIEW_REQUIRED"):
                c.collect(db, self.approval(userland_offline_reviewed=False),
                          send=lambda *_args: self.fail(), clock=lambda: NOW)

    def pilot_files(self):
        self.private("soccer-coverage-test.json", coverage(306))
        for year in (2023, 2024, 2025):
            prefix = f"soccer-pilot-test/{year % 100}-{(year + 1) % 100}"
            row = fixture(year)
            self.private(prefix + "-list.json", listing([row], total=306))
            self.private(prefix + "-detail.json", {"data": row})
            # The save is associated through the checked companion list and detail.
            self.private(prefix + "-stats.json", {"data": stats()["data"]})
            self.private(prefix + "-lineups.json", lineups())

    def test_auto_import_13_files_preserves_pilot_endpoint_and_deduplicates(self):
        self.pilot_files()
        preview = c.preview_pilot(self.root, NOW)
        counts = preview["pilot_import"]
        self.assertEqual((counts["coverage_files_found"], counts["pilot_files_found"],
                          counts["accepted_files"]), (1, 12, 13))
        self.assertEqual(counts["quarantine"], {})
        self.assertFalse(self.home.exists())
        self.assertEqual(preview["base_upper_bound"], 618)
        with c.archive(self.home, write=True) as db:
            self.assertEqual(c.import_pilot(db, self.root, NOW)["new_receipts"], 13)
            self.assertEqual(c.import_pilot(db, self.root, NOW)["new_receipts"], 0)
            endpoint, canonical, observed = db.execute(
                """SELECT r.endpoint,c.endpoint,r.observed_utc FROM receipts r
                   JOIN checkpoints c ON c.receipt_id=r.id WHERE r.source_file=?""",
                ("soccer-pilot-test/23-24-list.json",)).fetchone()
            self.assertEqual(endpoint, "/v1/matches?season_id=season_2023&status=finished&per_page=1")
            self.assertIn("competition_id=", canonical)
            self.assertIn("&page=1", canonical)
            self.assertIsNone(observed)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM attempts").fetchone()[0], 0)
            self.assertEqual(c.next_request(db, "stats").per_page, 100)

    def test_auto_import_reports_incomplete_and_conflicting_packs(self):
        self.pilot_files()
        (self.root / "soccer-pilot-test/24-25-lineups.json").unlink()
        self.private("soccer-pilot-test/23-24-detail.json", {"data": fixture(2023, number=7)})
        report = c.preview_pilot(self.root, NOW)["pilot_import"]
        self.assertEqual(report["accepted_files"], 9)
        self.assertEqual(report["quarantine"], {"PILOT_FILES_MISSING": 1,
                                                "DETAILS_IDENTITY_CONFLICT": 1,
                                                "PILOT_DETAILS_REQUIRED": 2})

    def test_failed_prototype_receipt_does_not_prevent_reimport(self):
        path = self.private("soccer-coverage-test.json", coverage())
        raw = path.read_bytes()
        with c.archive(self.home, write=True) as db:
            with db:
                db.execute(
                    """INSERT INTO receipts(endpoint,sha,recorded_utc,file_mtime_utc,
                       origin,decision,source_file) VALUES (?,?,?,?,?,?,?)""",
                    (c.Request("coverage").endpoint, c.digest(raw), s.stamp(NOW), s.stamp(NOW),
                     "LEGACY_LOCAL_FILE", "OUTSIDE_POL_SCOPE", path.name))
                db.execute("DROP INDEX legacy_receipt_decision")
                db.execute(
                    """CREATE UNIQUE INDEX legacy_receipt
                       ON receipts(endpoint,sha,source_file,file_mtime_utc)
                       WHERE origin='LEGACY_LOCAL_FILE'""")
        with c.archive(self.home, write=True) as db:
            self.assertEqual(c.import_pilot(db, self.root, NOW)["accepted_files"], 1)
            self.assertEqual(c.plan(db)["quarantine"], {})
            self.assertEqual(db.execute("SELECT COUNT(*) FROM receipts").fetchone()[0], 2)

    def test_cli_plan_previews_and_import_persists_without_key(self):
        self.pilot_files()
        for command in ("plan", "import-legacy"):
            with patch("sys.argv", ["collector", "--store", str(self.home), command,
                                    "--from-private", str(self.root)]), \
                 redirect_stdout(io.StringIO()) as output:
                self.assertEqual(c.main(), 0)
                self.assertEqual(json.loads(output.getvalue())["pilot_import"]["accepted_files"], 13)
            self.assertEqual(self.home.exists(), command == "import-legacy")

    def test_live_echoed_key_is_not_archived_or_printed(self):
        with c.archive(self.home, write=True) as db:
            self.coverage(db)
            value = listing([{**fixture(), "extra": SECRET}])
            result = c.collect(db, self.approval(), send=lambda *_args: self.reply(value),
                               clock=lambda: NOW)
            self.assertEqual(result["status"], "RESPONSE_BODY_WITHHELD")
            self.assertNotIn(SECRET, json.dumps(result))
            self.assertNotIn(SECRET.encode(), (self.home / "history.sqlite").read_bytes())

    def test_compare_reuses_existing_pilot_gate(self):
        from scripts.kb3_secondary_source_pilot import SCHEMA
        label = s.BASE_SEASONS[0]
        request = lambda kind: c.Request(kind, label, "season_2023", "match_2023m0")
        with c.archive(self.home, write=True) as db:
            self.coverage(db)
            self.record(db, c.next_request(db, "stats"), listing([fixture()]))
            self.record(db, request("stats"), stats())
            self.record(db, request("details"), {"data": fixture()})
            primary = self.private("pilot.json", {"schema": SCHEMA, "samples": [
                {"scope": "POL", "season": label, "pitchapi_match_id": "123",
                 "kickoff_utc": fixture()["utc_date"], "home_team_id": "21",
                 "away_team_id": "22", "fulltime_home_goals": 2, "fulltime_away_goals": 1}]})
            review = {"license_reviewed": True,
                      "yellow_semantics": "FULLTIME_YELLOW_EVENTS_INCLUDING_SECOND_YELLOW",
                      "matches": [{"pitchapi_match_id": "123", "soccer_match_id": "match_2023m0",
                                   "verified": True, "evidence_uri": "https://example.test/m"}],
                      "teams": [{"season": label, "name": "Synthetic " + side.title(),
                                 "soccer_team_id": "team_" + side, "verified": True,
                                 "original_pitchapi_team_id": str(pid),
                                 "evidence_uri": "https://example.test/t"}
                                for side, pid in (("home", 21), ("away", 22))]}
            mapping = self.private("crosswalk.json", review)
            self.assertEqual(c.compare(db, primary, mapping)["decisions"],
                             {"MATCHED_RESEARCH_ONLY_NOT_ORIGINAL_HISTORICAL_PIT": 1})
            # Real provider ID shape, using synthetic identifiers only.
            native_primary = json.loads(primary.read_text())
            native_primary["samples"][0].update(pitchapi_match_id="m_Synthetic123",
                                                home_team_id="t_SyntheticHome",
                                                away_team_id="t_SyntheticAway")
            review["matches"][0]["pitchapi_match_id"] = "m_Synthetic123"
            review["teams"][0]["original_pitchapi_team_id"] = "t_SyntheticHome"
            review["teams"][1]["original_pitchapi_team_id"] = "t_SyntheticAway"
            primary = self.private("pilot.json", native_primary)
            self.assertEqual(c.compare(db, primary, self.private("crosswalk.json", review))["decisions"],
                             {"MATCHED_RESEARCH_ONLY_NOT_ORIGINAL_HISTORICAL_PIT": 1})
            review["yellow_semantics"] = "UNKNOWN"
            self.assertEqual(c.compare(db, primary, self.private("crosswalk.json", review))["decisions"],
                             {"REJECT_YELLOW_SEMANTICS_UNCERTAIN": 1})
            for invalid in ("m_", "t_Synthetic123", "m_a/b", " m_abc", "m_" + "a" * 49):
                with self.subTest(invalid=invalid):
                    review["matches"][0]["pitchapi_match_id"] = invalid
                    with self.assertRaisesRegex(s.Stop, "DUPLICATE_OR_INVALID_MATCH_REVIEW"):
                        c.compare(db, primary, self.private("crosswalk.json", review))
            review["matches"][0]["pitchapi_match_id"] = "m_Synthetic123"
            review["matches"].append(dict(review["matches"][0]))
            with self.assertRaisesRegex(s.Stop, "DUPLICATE_OR_INVALID_MATCH_REVIEW"):
                c.compare(db, primary, self.private("crosswalk.json", review))


if __name__ == "__main__":
    unittest.main()


