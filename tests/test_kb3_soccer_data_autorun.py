"""Offline campaign tests with synthetic provider responses and a virtual clock."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from scripts import kb3_soccer_data_autorun as a
from scripts import kb3_soccer_data_collector as c

NOW = 1797444000.0


def fixture(year, i):
    return {"id": f"match_{year}m{i}", "competition_id": c.schema.COMPETITION,
            "season_id": f"season_{year}", "status": "finished",
            "utc_date": f"{year}-10-01T14:00:00Z",
            "home_team": {"id": "team_home", "name": "Synthetic Home"},
            "away_team": {"id": "team_away", "name": "Synthetic Away"},
            "score": {"regulation": {"home": 2, "away": 1},
                      "went_to_extra_time": False, "went_to_penalties": False,
                      "after_extra_time": None, "penalty_shootout": None}}


def listing(year, page, per_page):
    return {"data": [fixture(year,i) for i in
                     range((page-1)*per_page, min(page*per_page, 306))],
            "meta": {"current_page": page, "total_pages": (306 + per_page - 1)//per_page}}


def stats(mid):
    return {"match_id": mid, "data": {"overview": {
        "fouls": {"all": {"home": 9, "away": 12}},
        "expected_goals": {"all": {"home": 1.2, "away": 0.5}}}}}


class Provider:
    def __init__(self):
        self.now = NOW
        self.calls = []
        self.failure = None
        self.extra_daily = 0

    def clock(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds

    def send(self, endpoint, _key):
        self.now += 0.25
        self.calls.append((self.now, endpoint))
        if self.failure:
            failure = self.failure(endpoint)
            if failure is not None:
                return failure
        reset = (int(self.now)//60+1)*60
        day_start, day_reset = c.day_window(self.now)
        daily_used = self.extra_daily + sum(t >= day_start for t, _ in self.calls)
        minute_used = sum(t >= reset-60 for t, _ in self.calls)
        q = {"day": {"limit": 1000, "remaining": 1000-daily_used, "reset": day_reset},
             "minute": {"limit": 60, "remaining": 60-minute_used, "reset": reset}}
        headers = [(c.QUOTA_HEADERS[w][k], str(v)) for w, fields in q.items() for k,v in fields.items()]
        if endpoint == a.PROBE_ENDPOINT:
            value = {"data": []}
        elif endpoint.endswith("/stats"):
            value = stats(endpoint.split("/")[-2])
        else:
            query = parse_qs(urlparse(endpoint).query)
            value = listing(int(query["season_id"][0].split("_")[1]),
                            int(query["page"][0]), int(query["per_page"][0]))
        return 200, headers, json.dumps(value).encode()


class CampaignTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir="/tmp")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.store = self.root / "archive"
        self.key = self.root / "key"
        self.key.write_text("synthetic-secret-1234")
        self.key.chmod(0o600)
        self.p = Provider()
        for patcher in (patch.object(c, "KEY", self.key),
                        patch("socket.create_connection", side_effect=AssertionError("network"))):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.previous = self.root / "second.json"
        with c.archive(self.store, write=True) as db:
            def record(request, body):
                self.assertEqual(c.record(db,request,json.dumps(body).encode(),NOW,
                                          200,file_mtime=NOW),"ACCEPTED")
            coverage = {"data": {"id": c.schema.COMPETITION, "seasons": [
                {"id": f"season_{y}", "year": f"{y%100:02d}/{(y+1)%100:02d}",
                 "events": {"finished": 306},
                 "data_types": {"team_stats": {"covered_events": 305 if y == 2023 else 306}}}
                for y in (2023, 2024)]}}
            record(c.Request("coverage"), coverage)
            for label, y in zip(c.schema.BASE_SEASONS, (2023, 2024)):
                record(c.Request("list",label,f"season_{y}",per_page=1),listing(y,1,1))
                mid = fixture(y,0)["id"]
                record(c.Request("stats",label,f"season_{y}",mid),stats(mid))
            for n, cap in enumerate((1,20)):
                self.p.sleep(61)
                _, headers, _ = self.p.send(a.PROBE_ENDPOINT, "")
                q = c.response_quota(headers,self.p.clock())
                approval = dict.fromkeys(("terms_reviewed","pro_account_verified","exclusive_account_use",
                                          "wire_contract_reviewed","userland_offline_reviewed"),True)
                approval.update(phase="stats",max_attempts=cap,first_pilot_reviewed=bool(n),
                                initial_quota={"observed_utc":c.schema.stamp(self.p.clock()),**q})
                path = self.previous if n else self.root/"first.json"
                a.write_approval(path, approval)
                self.assertEqual(c.collect(db,path,send=self.p.send,clock=self.p.clock)["status"],
                                 "APPROVAL_LIMIT_REACHED")
            self.assertEqual(c.plan(db)["base_upper_bound"],597)
            self.assertEqual(c.plan(db)["lifetime_attempts"],21)
        self.baseline_calls = len(self.p.calls)

    def launch(self, emit=lambda _item: None, review_probe_id=None, review_stats=False, defer_stats=False):
        with c.archive(self.store,write=True) as db:
            return a.run(db,store=self.store,previous_approval=self.previous,
                         send=self.p.send,clock=self.p.clock,sleep=self.p.sleep,emit=emit,
                         review_probe_id=review_probe_id,review_latest_stats_404=review_stats,
                         defer_latest_stats_not_found=defer_stats)

    def error404(self, code, reset_offset=None):
        now = self.p.now
        used = len(self.p.calls)
        q = {"day": {"limit": 1000, "remaining": 1000-used, "reset": c.day_window(now)[1]},
             "minute": {"limit": 60, "remaining": 59,
                        "reset": int(now)+reset_offset if reset_offset else (int(now)//60+1)*60}}
        headers = [(c.QUOTA_HEADERS[w][k], str(v))
                   for w, fields in q.items() for k,v in fields.items()]
        return 404, headers, json.dumps({"error":{"code":code,"status_code":404}}).encode()

    def test_completes_after_clean_interruption_and_never_repeats(self):
        def stop_after_batch(item):
            if item.get("batch_status") == "APPROVAL_LIMIT_REACHED":
                raise KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            self.launch(stop_after_batch)
        with c.archive(self.store) as db:
            self.assertEqual(a.state(db),(20,1,577))
        self.assertEqual(self.launch(),"PHASE_COMPLETE")
        with c.archive(self.store) as db:
            self.assertEqual(a.state(db),(597,30,0))
        collected=[endpoint for _,endpoint in self.p.calls[self.baseline_calls:]]
        self.assertEqual(len(collected),627)
        matches=[e for e in collected if e.endswith("/stats")]
        self.assertEqual(len(set(matches)),597)
        for t,_ in self.p.calls[self.baseline_calls:]:
            self.assertLessEqual(sum(t-60 < ts <= t for ts,_ in self.p.calls),30)
        self.assertEqual(self.launch(),"PHASE_COMPLETE")
        self.assertEqual(len(self.p.calls)-self.baseline_calls,627)

    def test_failed_stats_requires_review_and_does_not_retry(self):
        self.p.failure=lambda endpoint: (429,[],b"") if endpoint.endswith("/stats") else None
        with self.assertRaisesRegex(c.Stop,"ATTEMPT_REVIEW_REQUIRED"):
            self.launch()
        self.assertEqual(len(self.p.calls)-self.baseline_calls,2)
        with self.assertRaisesRegex(c.Stop,"ATTEMPT_REVIEW_REQUIRED"):
            self.launch()
        self.assertEqual(len(self.p.calls)-self.baseline_calls,2)

    def test_interrupted_probe_is_not_auto_repeated(self):
        def interrupt(endpoint):
            if endpoint == a.PROBE_ENDPOINT:
                raise KeyboardInterrupt
        self.p.failure=interrupt
        with self.assertRaises(KeyboardInterrupt):
            self.launch()
        self.assertEqual(len(self.p.calls)-self.baseline_calls,1)
        with self.assertRaisesRegex(c.Stop,"QUOTA_PROBE_REVIEW_REQUIRED"):
            self.launch()
        self.assertEqual(len(self.p.calls)-self.baseline_calls,1)

    def test_invalid_quota_stops_before_match_fetch(self):
        self.p.failure=lambda endpoint: (200,[],b"{}") if endpoint==a.PROBE_ENDPOINT else None
        with self.assertRaisesRegex(c.Stop,"QUOTA_PROBE_REVIEW_REQUIRED"):
            self.launch()
        self.assertEqual(len(self.p.calls)-self.baseline_calls,1)

    def test_daily_cap_includes_quota_probe_and_account_usage(self):
        self.p.extra_daily = 775
        self.assertEqual(self.launch(),"LOCAL_DAILY_LIMIT")
        self.assertEqual(len(self.p.calls)-self.baseline_calls,2)
        with c.archive(self.store) as db:
            self.assertEqual(a.state(db),(1,1,596))
        self.assertEqual(self.launch(),"LOCAL_DAILY_LIMIT")
        self.assertEqual(len(self.p.calls)-self.baseline_calls,2)

    def test_campaign_total_cap_includes_quota_probe(self):
        with patch.object(a,"CALL_CAP",4):
            self.assertEqual(self.launch(),"CAMPAIGN_CALL_LIMIT_REACHED")
            self.assertEqual(len(self.p.calls)-self.baseline_calls,4)
            self.assertEqual(self.launch(),"CAMPAIGN_CALL_LIMIT_REACHED")
            self.assertEqual(len(self.p.calls)-self.baseline_calls,4)

    def test_review_exact_failed_probe_after_140_stats_then_complete(self):
        def bad_eighth_probe(endpoint):
            if endpoint != a.PROBE_ENDPOINT or len(self.p.calls)-self.baseline_calls != 148:
                return None
            q = {"day": {"limit": 1000, "remaining": 829, "reset": c.day_window(self.p.now)[1]},
                 "minute": {"limit": 60, "remaining": 59, "reset": int(self.p.now)+62}}
            headers = [(c.QUOTA_HEADERS[w][k], str(v))
                       for w, fields in q.items() for k,v in fields.items()]
            return 200, headers, b"{}"
        self.p.failure = bad_eighth_probe
        messages = []
        with self.assertRaisesRegex(c.Stop,"QUOTA_PROBE_REVIEW_REQUIRED"):
            self.launch(messages.append)
        self.assertEqual(len(self.p.calls)-self.baseline_calls,148)
        self.assertEqual(messages[-1]["decision"],"UNKNOWN_MINUTE_RESET")
        self.assertIsInstance(messages[-1]["safe_headers"]["minute"]["reset"],int)
        with c.archive(self.store) as db:
            failed = db.execute("SELECT * FROM auto_probe_results WHERE probe_id=8").fetchone()
            self.assertEqual(failed[2:],(200,"UNKNOWN_MINUTE_RESET",None))
            self.assertEqual(c.plan(db)["base_upper_bound"],457)
        with self.assertRaisesRegex(c.Stop,"PROBE_REVIEW_NOT_ALLOWED"):
            self.launch(review_probe_id=7)
        with self.assertRaisesRegex(c.Stop,"PROBE_REVIEW_WAIT_REQUIRED"):
            self.launch(review_probe_id=8)
        with self.assertRaisesRegex(c.Stop,"QUOTA_PROBE_REVIEW_REQUIRED"):
            self.launch()
        self.assertEqual(len(self.p.calls)-self.baseline_calls,148)
        self.p.sleep(61)
        self.p.failure = None
        self.assertEqual(self.launch(review_probe_id=8),"PHASE_COMPLETE")
        with c.archive(self.store) as db:
            self.assertEqual(a.state(db),(597,31,0))
            self.assertEqual(db.execute("SELECT * FROM auto_probe_results WHERE probe_id=8").fetchone(),
                             failed)
            self.assertEqual(db.execute("SELECT probe_id FROM auto_probe_reviews").fetchall(),[(8,)])
        collected = [e for _,e in self.p.calls[self.baseline_calls:]]
        self.assertEqual(len(collected),628)
        self.assertEqual(len(set(e for e in collected if e.endswith("/stats"))),597)
        self.assertEqual(self.launch(review_probe_id=8),"PHASE_COMPLETE")
        self.assertEqual(len(self.p.calls)-self.baseline_calls,628)

    def test_review_does_not_clear_other_probe_errors_or_unanswered_probe(self):
        self.p.failure=lambda endpoint: (429,[],b"") if endpoint == a.PROBE_ENDPOINT else None
        with self.assertRaisesRegex(c.Stop,"QUOTA_PROBE_REVIEW_REQUIRED"):
            self.launch()
        self.p.sleep(61)
        with self.assertRaisesRegex(c.Stop,"PROBE_REVIEW_NOT_ALLOWED"):
            self.launch(review_probe_id=1)
        self.assertEqual(len(self.p.calls)-self.baseline_calls,1)

    def test_reviewed_old_probe_counts_against_daily_limit_before_next_probe(self):
        # The previous baseline receipt observed 797 used; the recorded failed
        # probe plus another fresh query could otherwise reach the cap blindly.
        self.p.extra_daily = 774
        def malformed_reset(endpoint):
            if endpoint != a.PROBE_ENDPOINT:
                return None
            q = {"day": {"limit": 1000, "remaining": 202, "reset": c.day_window(self.p.now)[1]},
                 "minute": {"limit": 60, "remaining": 59, "reset": int(self.p.now)+62}}
            return 200, [(c.QUOTA_HEADERS[w][k], str(v))
                         for w, fields in q.items() for k,v in fields.items()], b"{}"
        self.p.failure = malformed_reset
        with self.assertRaisesRegex(c.Stop,"QUOTA_PROBE_REVIEW_REQUIRED"):
            self.launch()
        self.p.sleep(61)
        self.p.failure = None
        with c.archive(self.store,write=True) as db:
            # Exercise the prior-evidence path without mutating immutable receipts.
            observed,_ = a.latest_evidence(db)
            q = {"day":{"limit":1000,"remaining":202,"reset":c.day_window(self.p.now)[1]},
                 "minute":{"limit":60,"remaining":59,"reset":int(observed)+60}}
            with patch.object(a,"latest_evidence",return_value=(observed,q)):
                self.assertEqual(a.run(db,store=self.store,previous_approval=self.previous,
                    send=self.p.send,clock=self.p.clock,sleep=self.p.sleep,emit=lambda _:None,
                    review_probe_id=1),"LOCAL_DAILY_LIMIT")
        self.assertEqual(len(self.p.calls)-self.baseline_calls,1)

    def test_migrates_existing_campaign_without_diagnostics_tables(self):
        failed = (1,self.p.now,200,"UNKNOWN_MINUTE_RESET",None)
        with c.archive(self.store,write=True) as db:
            db.executescript(a.SQL.split("CREATE TABLE IF NOT EXISTS auto_probe_reviews")[0])
            with db:
                db.execute("INSERT INTO auto_campaign VALUES (1,?,?,?,?)",
                           (a.STATS_CAP,a.CALL_CAP,a.START_ATTEMPTS,c.schema.stamp(self.p.now)))
                db.execute("INSERT INTO auto_probes VALUES (1,?)",(self.p.now,))
                db.execute("INSERT INTO auto_probe_results VALUES (?,?,?,?,?)",failed)
        self.p.sleep(61)
        def pause(item):
            if item.get("batch_status") == "APPROVAL_LIMIT_REACHED":
                raise KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            self.launch(pause, review_probe_id=1)
        with c.archive(self.store) as db:
            self.assertEqual(a.state(db),(20,2,577))
            self.assertEqual(db.execute("SELECT * FROM auto_probe_results WHERE probe_id=1").fetchone(),
                             failed)
            self.assertEqual(db.execute("SELECT probe_id FROM auto_probe_diagnostics").fetchall(),[(2,)])

    def test_diagnostics_mask_unexpected_header_text(self):
        data = a.safe_quota_headers([("X-RateLimit-Reset","secret-not-numeric"),
                                     ("x-api-key","synthetic-secret")])
        self.assertEqual(data["minute"]["reset"],"INVALID")
        self.assertNotIn("secret",json.dumps(data))

    def test_old_404_after_140_then_confirm_absent_and_finish(self):
        def old_error(endpoint):
            count = len(self.p.calls)-self.baseline_calls
            if endpoint == a.PROBE_ENDPOINT and count == 148:
                _, headers, raw = self.error404("IGNORED", reset_offset=62)
                return 200, headers, raw
            if endpoint.endswith("/stats") and count == 150:
                return self.error404("OLD_UNCLASSIFIED_RESPONSE")
        self.p.failure=old_error
        with self.assertRaisesRegex(c.Stop,"QUOTA_PROBE_REVIEW_REQUIRED"):
            self.launch()
        self.p.sleep(61)
        with self.assertRaisesRegex(c.Stop,"ATTEMPT_REVIEW_REQUIRED"):
            self.launch(review_probe_id=8)
        with c.archive(self.store) as db:
            self.assertEqual(c.plan(db)["base_upper_bound"],457)
            endpoint=db.execute("SELECT endpoint FROM attempts ORDER BY id DESC LIMIT 1").fetchone()[0]
            self.assertEqual(a.campaign_calls(db),150)
        with self.assertRaisesRegex(c.Stop,"STATS_404_REVIEW_WAIT_REQUIRED"):
            self.launch(review_stats=True)
        self.p.sleep(61)
        self.p.failure=lambda e:self.error404("STATS_NOT_AVAILABLE") if e==endpoint else None
        self.assertEqual(self.launch(review_stats=True),"PHASE_COMPLETE")
        with c.archive(self.store) as db:
            self.assertEqual(a.state(db)[0],596)
            self.assertEqual(a.state(db)[2],0)
            self.assertEqual(c.plan(db)["stats_unavailable"],1)
            self.assertEqual(c.plan(db)["quarantine"],{})
            self.assertEqual(db.execute("SELECT count(*) FROM checkpoints WHERE endpoint=?",(endpoint,)).fetchone()[0],0)
            self.assertEqual(db.execute("SELECT count(*) FROM unavailable_stats WHERE endpoint=?",(endpoint,)).fetchone()[0],1)
            self.assertEqual(db.execute("SELECT decision FROM receipts WHERE endpoint=? AND request_id IS NOT NULL ORDER BY request_id",(endpoint,)).fetchall(),
                             [("HTTP_404",),("STATS_NOT_AVAILABLE",)])
            self.assertEqual(a.campaign_calls(db),631)
        self.assertEqual(sum(e==endpoint for _,e in self.p.calls),2)
        self.assertEqual(self.launch(review_stats=True),"PHASE_COMPLETE")

    def test_ambiguous_404_retry_not_found_stops_without_missing_marker(self):
        self.p.failure=lambda e:self.error404("OLD_UNCLASSIFIED_RESPONSE") if e.endswith("/stats") else None
        with self.assertRaisesRegex(c.Stop,"ATTEMPT_REVIEW_REQUIRED"):
            self.launch()
        self.p.sleep(61)
        self.p.failure=lambda e:self.error404("NOT_FOUND") if e.endswith("/stats") else None
        with self.assertRaisesRegex(c.Stop,"ATTEMPT_REVIEW_REQUIRED"):
            self.launch(review_stats=True)
        with c.archive(self.store) as db:
            self.assertEqual(c.plan(db)["stats_unavailable"],0)
            self.assertEqual(c.plan(db)["base_upper_bound"],597)
        calls=len(self.p.calls)
        with self.assertRaisesRegex(c.Stop,"STATS_404_REVIEW_NOT_ALLOWED"):
            self.launch(review_stats=True)
        self.assertEqual(len(self.p.calls),calls)

    def test_second_confirmed_absence_beyond_catalog_deficit_stops(self):
        self.p.failure=lambda e:self.error404("STATS_NOT_AVAILABLE") if e.endswith("/stats") else None
        with self.assertRaisesRegex(c.Stop,"ATTEMPT_REVIEW_REQUIRED"):
            self.launch()
        with c.archive(self.store) as db:
            report=c.plan(db)
            self.assertEqual(report["stats_unavailable"],1)
            self.assertEqual(report["base_upper_bound"],596)
            self.assertEqual(report["quarantine"],{"STATS_ABSENCE_COVERAGE_CONFLICT":1})

    def test_actual_157_stats_then_confirm_not_found_defer_and_finish_others(self):
        def failures(endpoint):
            count = len(self.p.calls)-self.baseline_calls
            if endpoint == a.PROBE_ENDPOINT and count == 148:
                _, headers, raw = self.error404("IGNORED", reset_offset=62)
                return 200, headers, raw
            if endpoint.endswith("/stats") and count == 167:
                return self.error404("OLD_UNCLASSIFIED_RESPONSE")
        self.p.failure=failures
        with self.assertRaisesRegex(c.Stop,"QUOTA_PROBE_REVIEW_REQUIRED"):
            self.launch()
        self.p.sleep(61)
        with self.assertRaisesRegex(c.Stop,"ATTEMPT_REVIEW_REQUIRED"):
            self.launch(review_probe_id=8)
        with c.archive(self.store) as db:
            self.assertEqual(a.campaign_calls(db),167)
            self.assertEqual(c.plan(db)["base_upper_bound"],440)
            endpoint=db.execute("SELECT endpoint FROM attempts ORDER BY id DESC LIMIT 1").fetchone()[0]
        self.p.sleep(61)
        self.p.failure=lambda e:self.error404("NOT_FOUND") if e==endpoint else None
        with self.assertRaisesRegex(c.Stop,"ATTEMPT_REVIEW_REQUIRED"):
            self.launch(review_stats=True)
        self.assertEqual(len(self.p.calls)-self.baseline_calls,169)
        with self.assertRaisesRegex(c.Stop,"STATS_DEFER_WAIT_REQUIRED"):
            self.launch(defer_stats=True)
        self.p.sleep(61)
        messages=[]
        def later_probe_failure(e):
            if e==a.PROBE_ENDPOINT and len(self.p.calls)-self.baseline_calls==296:
                _, headers, raw=self.error404("IGNORED",reset_offset=62)
                return 200,headers,raw
            if e==endpoint:
                return self.error404("NOT_FOUND")
        self.p.failure=later_probe_failure
        with self.assertRaisesRegex(c.Stop,"QUOTA_PROBE_REVIEW_REQUIRED"):
            self.launch(messages.append,defer_stats=True)
        self.assertEqual(messages[0]["remaining_stats"],439)
        self.assertEqual(messages[0]["remaining_including_deferred"],440)
        with c.archive(self.store) as db:
            self.assertEqual(a.campaign_calls(db),296)
            self.assertEqual(c.plan(db)["base_upper_bound"],319)
        self.p.sleep(61.1)
        def rounded_fresh_probe(e):
            if e==a.PROBE_ENDPOINT and len(self.p.calls)-self.baseline_calls==297:
                _,headers,raw=self.error404("IGNORED",reset_offset=61)
                return 200,headers,raw
            if e==endpoint:
                return self.error404("NOT_FOUND")
        self.p.failure=rounded_fresh_probe
        self.assertEqual(self.launch(review_probe_id=17),"PHASE_COMPLETE_WITH_DEFERRED_STATS")
        with c.archive(self.store) as db:
            report=c.plan(db)
            self.assertEqual(report["base_upper_bound"],0)
            self.assertEqual(report["base_upper_bound_including_deferred"],1)
            self.assertEqual(report["stats_unavailable"],0)
            self.assertEqual(report["stats_deferred"],1)
            self.assertEqual(a.state(db)[0],596)
            self.assertEqual(a.campaign_calls(db),631)
            self.assertEqual(db.execute("SELECT count(*) FROM checkpoints WHERE endpoint=?",(endpoint,)).fetchone()[0],0)
            self.assertEqual(db.execute("SELECT count(*) FROM deferred_stats WHERE endpoint=?",(endpoint,)).fetchone()[0],1)
            self.assertEqual(db.execute("SELECT decision FROM receipts WHERE endpoint=? AND request_id IS NOT NULL ORDER BY request_id",(endpoint,)).fetchall(),
                             [("HTTP_404",),("HTTP_404_NOT_FOUND",)])
            with self.assertRaisesRegex(c.Stop,"DEFERRED_STATS_REVIEW_REQUIRED"):
                c.next_request(db,"details")
        self.assertEqual(sum(e==endpoint for _,e in self.p.calls),2)
        self.assertEqual(self.launch(defer_stats=True),"PHASE_COMPLETE_WITH_DEFERRED_STATS")
        self.assertEqual(len(self.p.calls)-self.baseline_calls,631)

    def test_deferral_rejects_unreviewed_single_not_found(self):
        self.p.failure=lambda e:self.error404("NOT_FOUND") if e.endswith("/stats") else None
        with self.assertRaisesRegex(c.Stop,"ATTEMPT_REVIEW_REQUIRED"):
            self.launch()
        self.p.sleep(61)
        count=len(self.p.calls)
        with self.assertRaisesRegex(c.Stop,"STATS_DEFER_NOT_ALLOWED"):
            self.launch(defer_stats=True)
        self.assertEqual(len(self.p.calls),count)
        with c.archive(self.store) as db:
            self.assertEqual(c.plan(db)["stats_deferred"],0)

    def test_default_and_unapproved_execution_never_touch_network(self):
        with patch.object(c,"DEFAULT_STORE",self.store), patch.object(a,"run",side_effect=AssertionError):
            for args,result in (([],0),(["--execute"],1)):
                with patch("sys.argv",["autorun",*args]):
                    self.assertEqual(a.main(),result)
        self.assertEqual(len(self.p.calls),self.baseline_calls)


if __name__ == "__main__":
    unittest.main()
