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
                 "data_types": {"team_stats": {"covered_events": 306}}}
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

    def launch(self, emit=lambda _item: None):
        with c.archive(self.store,write=True) as db:
            return a.run(db,store=self.store,previous_approval=self.previous,
                         send=self.p.send,clock=self.p.clock,sleep=self.p.sleep,emit=emit)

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

    def test_default_and_unapproved_execution_never_touch_network(self):
        with patch.object(c,"DEFAULT_STORE",self.store), patch.object(a,"run",side_effect=AssertionError):
            for args,result in (([],0),(["--execute"],1)):
                with patch("sys.argv",["autorun",*args]):
                    self.assertEqual(a.main(),result)
        self.assertEqual(len(self.p.calls),self.baseline_calls)


if __name__ == "__main__":
    unittest.main()
