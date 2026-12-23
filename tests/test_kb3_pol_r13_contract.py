"""Synthetic receipts only; nothing here contacts the provider."""
from dataclasses import replace
from hashlib import sha256
import json
import unittest

from scripts import kb3_pol_r13_contract as c

SEASON = "season_test"
BEFORE = "2026-12-27T09:00:00Z"
CUTOFF = "2026-12-27T10:30:00Z"
KICK = "2026-12-27T12:00:00Z"
AFTER = "2026-12-27T15:00:00Z"
STATS_AT = "2026-12-27T15:01:00Z"
START = "2026-12-27T00:00:00Z"
END = "2026-12-28T00:00:00Z"
MID = "match_test"


def receipt(payload, kind, when, mid=None):
    raw = json.dumps(payload).encode()
    return c.Receipt(raw, sha256(raw).hexdigest(), when, kind, 200, True, mid)


def row(status="scheduled", **kw):
    d = dict(id=MID, status=status, competition_id=c.COMPETITION,
             season_id=SEASON, utc_date=KICK, stage="regular",
             home_team={"id": "team_home"}, away_team={"id": "team_away"},
             score=None)
    if status == "finished":
        d["score"] = dict(regulation={"home": 2, "away": 1},
                          went_to_extra_time=False, went_to_penalties=False,
                          after_extra_time=None, penalty_shootout=None)
    d.update(kw)
    return d


def stat_payload():
    return {"data": {"match_id": MID, "overview": {"total_shots": {
        "all": {"home": 15, "away": 10},
        "first_half": {"home": 8, "away": 4},
        "second_half": {"home": 7, "away": 6}}}}}


class TestContract(unittest.TestCase):
    def listing(self, rows=None, time=BEFORE, **kw):
        r = receipt({"data": [row()] if rows is None else rows}, "list", time)
        return c.select_candidate(replace(r, **kw), SEASON, START, END, time)

    def pre(self, detail=None, time=BEFORE, as_of=None):
        return c.verify_pre_match(self.listing(), receipt({"data": row() if detail is None
                                  else detail}, "details", time, MID), as_of or time)

    def result(self, detail=None, stats=None, detail_at=AFTER, stats_at=STATS_AT):
        return c.verify_result(self.pre(), receipt({"data": row("finished") if detail is None
                               else detail}, "details", detail_at, MID),
                               receipt(stat_payload() if stats is None else stats,
                                       "stats", stats_at, MID), STATS_AT)

    def reject(self, code, fn, *args, **kw):
        with self.assertRaisesRegex(c.Rejected, "^" + code + "$"):
            fn(*args, **kw)

    def test_valid(self):
        r = self.result()
        self.assertEqual((r.home_shots, r.away_shots, r.total_shots), (15, 10, 25))
        self.assertEqual(r.fixture.cutoff, c.utc(CUTOFF))
        self.assertEqual(r.fixture.mature_at, c.utc(AFTER))

    def test_deterministic_order(self):
        x = self.listing([row(id="match_z"), row(id="match_a")])
        self.assertEqual(x.fixture.match_id, "match_a")

    def test_empty_list(self):
        self.reject("NO_ELIGIBLE_FIXTURE", self.listing, [])

    def test_duplicate_list(self):
        self.reject("DUPLICATE_FIXTURE", self.listing, [row(), row()])

    def test_scope_and_stage(self):
        self.reject("OUTSIDE_POL_SCOPE", self.listing, [row(season_id="season_other")])
        self.reject("OUTSIDE_REGULAR_STAGE", self.listing, [row(stage="playoff")])

    def test_window(self):
        self.reject("OUTSIDE_LIST_WINDOW", self.listing,
                    [row(utc_date="2026-12-28T12:00:00Z")])

    def test_same_team(self):
        self.reject("SAME_PROVIDER_TEAM", self.listing,
                    [row(away_team={"id": "team_home"})])

    def test_conflicting_team(self):
        self.reject("CONFLICTING_TEAM_ID", self.listing,
                    [row(home_team_id="team_other")])

    def test_freshness(self):
        self.reject("FRESHNESS_UNVERIFIED", self.listing, fresh_verified=False)

    def test_sha(self):
        self.reject("RECEIPT_SHA_MISMATCH", self.listing, digest="0"*64)

    def test_http(self):
        self.reject("HTTP_NOT_OK", self.listing, http_status=429)

    def test_future_observation(self):
        r = receipt({"data": [row()]}, "list", BEFORE)
        self.reject("FUTURE_OBSERVATION", c.select_candidate, r, SEASON,
                    START, END, "2026-12-27T08:00:00Z")

    def test_duplicate_json(self):
        self.reject("DUPLICATE_JSON_KEYS", c.decode, b'{"data":[],"data":[]}')

    def test_invalid_json_number(self):
        self.reject("INVALID_JSON_NUMBER", c.decode, b'{"x":NaN}')

    def test_exact_cutoff(self):
        self.assertEqual(self.pre(time=CUTOFF).observed_at, c.utc(CUTOFF))

    def test_late_detail(self):
        self.reject("PREMATCH_CUTOFF_OR_ORDER", self.pre, time="2026-12-27T10:30:01Z")

    def test_late_execution(self):
        self.reject("CUTOFF_PASSED", self.pre, as_of="2026-12-27T10:30:01Z")

    def test_outcome_info(self):
        self.reject("PREMATCH_SCORE_PRESENT", self.pre,
                    row(score={"regulation": {"home": 0, "away": 0}}))
        self.reject("MATCH_NOT_SCHEDULED", self.pre, row("finished"))

    def test_rescheduled(self):
        self.reject("FIXTURE_CHANGED", self.pre, row(utc_date="2026-12-27T13:00:00Z"))
        self.reject("FIXTURE_CHANGED", self.result,
                    row("finished", utc_date="2026-12-27T13:00:00Z"))

    def test_swapped_teams(self):
        self.reject("FIXTURE_CHANGED", self.result,
                    row("finished", home_team={"id":"team_away"}, away_team={"id":"team_home"}))

    def test_maturity_and_receipt_order(self):
        self.reject("RESULT_MATURITY_OR_ORDER", self.result, detail_at="2026-12-27T14:59:59Z")
        self.reject("RESULT_MATURITY_OR_ORDER", self.result, stats_at="2026-12-27T14:59:59Z")

    def test_not_finished(self):
        self.reject("MATCH_NOT_FINISHED", self.result, row())

    def test_extra_time(self):
        d = row("finished")
        d["score"]["went_to_extra_time"] = True
        self.reject("REGULATION_SCOPE_UNVERIFIED", self.result, d)

    def test_missing_regulation_flag(self):
        d = row("finished")
        del d["score"]["went_to_penalties"]
        self.reject("REGULATION_SCOPE_UNVERIFIED", self.result, d)

    def test_match_echo(self):
        s = stat_payload()
        del s["data"]["match_id"]
        self.reject("STATS_MATCH_ID_UNVERIFIED", self.result, stats=s)
        s["match_id"] = "match_other"
        self.reject("STATS_MATCH_ID_UNVERIFIED", self.result, stats=s)

    def test_conflicting_match_echo(self):
        s = stat_payload()
        s["event"] = {"id":"match_other"}
        self.reject("STATS_MATCH_ID_UNVERIFIED", self.result, stats=s)

    def test_conflicting_stats_team(self):
        s = stat_payload()
        s["data"]["home_team_id"] = "team_away"
        self.reject("STATS_IDENTITY_MISMATCH", self.result, stats=s)

    def test_mismatched_half_each_side(self):
        for side in c.SIDES:
            s = stat_payload()
            s["data"]["overview"]["total_shots"]["first_half"][side] += 1
            self.reject("HALVES_DO_NOT_SUM", self.result, stats=s)

    def test_missing_half(self):
        s = stat_payload()
        del s["data"]["overview"]["total_shots"]["second_half"]
        self.reject("INVALID_OBJECT", self.result, stats=s)

    def test_invalid_numbers(self):
        for value in (None, True, -1, 1.0, "4"):
            s = stat_payload()
            s["data"]["overview"]["total_shots"]["all"]["away"] = value
            self.reject("INVALID_INTEGER", self.result, stats=s)

    def test_valid_zero(self):
        s = stat_payload()
        for period in s["data"]["overview"]["total_shots"].values():
            period["away"] = 0
        self.assertEqual(self.result(stats=s).away_shots, 0)

    def test_requested_id(self):
        r = receipt({"data": row()}, "details", BEFORE, "match_other")
        self.reject("REQUEST_IDENTITY_MISMATCH", c.verify_pre_match, self.listing(), r, BEFORE)


if __name__ == "__main__":
    unittest.main()
