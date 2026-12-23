"""Offline-only validation for the POL R13 prospective evidence contract.

No transport, credentials, database writes, prediction, freeze or settlement
writer. Receipt metadata must be supplied by a separately verified collector.
The calendar/market and cutoff are deliberately fixed to the approved pilot.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import re

COMPETITION = "competition_lvmv7dytkozr"
SEASON_START = datetime(2026, 7, 1, tzinfo=timezone.utc)
SEASON_END = datetime(2027, 7, 1, tzinfo=timezone.utc)
MIN_LEAD = timedelta(minutes=90)
MATURITY = timedelta(hours=3)
SIDES = ("home", "away")
MARKET_LINE = 24.5


class Rejected(ValueError):
    """Fixed diagnostic codes; do not expose sensitive receipt bodies."""


def need(condition, code):
    if not condition:
        raise Rejected(code)


def obj(value):
    need(isinstance(value, dict), "INVALID_OBJECT")
    return value


def utc(value):
    need(isinstance(value, str) and value.endswith(("Z", "+00:00")), "UTC_REQUIRED")
    try:
        # Reject dates without an explicit time.
        need("T" in value, "INVALID_UTC")
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise Rejected("INVALID_UTC") from None


def native(value, kind):
    need(isinstance(value, str) and re.fullmatch(kind + r"_[a-zA-Z0-9]{1,48}", value),
         "INVALID_PROVIDER_ID")
    return value


def integer(value, high=10000):
    need(type(value) is int and 0 <= value <= high, "INVALID_INTEGER")
    return value


def decode(raw):
    def pairs(items):
        result = dict(items)
        need(len(result) == len(items), "DUPLICATE_JSON_KEYS")
        return result

    def invalid(_value):
        raise Rejected("INVALID_JSON_NUMBER")

    try:
        return obj(json.loads(raw, object_pairs_hook=pairs, parse_constant=invalid))
    except Rejected:
        raise
    except (ValueError, UnicodeError, RecursionError, TypeError):
        raise Rejected("INVALID_JSON") from None


@dataclass(frozen=True)
class Receipt:
    raw: bytes
    digest: str
    observed_utc: str
    resource: str
    http_status: int
    # True is an assertion by the future collector, not proof in itself.
    fresh_verified: bool
    requested_match_id: str | None = None

    def read(self, resource, as_of, match_id=None):
        need(self.resource == resource and self.requested_match_id == match_id,
             "REQUEST_IDENTITY_MISMATCH")
        need(type(self.http_status) is int and self.http_status == 200, "HTTP_NOT_OK")
        need(self.fresh_verified is True, "FRESHNESS_UNVERIFIED")
        need(isinstance(self.raw, bytes) and sha256(self.raw).hexdigest() == self.digest,
             "RECEIPT_SHA_MISMATCH")
        at = utc(self.observed_utc)
        need(at <= utc(as_of), "FUTURE_OBSERVATION")
        return decode(self.raw), at


@dataclass(frozen=True)
class Fixture:
    match_id: str
    season_id: str
    kickoff: datetime
    home: str
    away: str

    @property
    def cutoff(self):
        return self.kickoff - MIN_LEAD

    @property
    def mature_at(self):
        return self.kickoff + MATURITY


def fixture(row, season):
    row = obj(row)
    need(row.get("competition_id") == COMPETITION
         and row.get("season_id") == native(season, "season"), "OUTSIDE_POL_SCOPE")
    if "stage" in row:
        need(row["stage"] == "regular", "OUTSIDE_REGULAR_STAGE")
    kickoff = utc(row.get("utc_date"))
    need(SEASON_START <= kickoff < SEASON_END, "OUTSIDE_SEASON")
    teams = []
    for side in SIDES:
        team = native(obj(row.get(side + "_team")).get("id"), "team")
        need(row.get(side + "_team_id", team) == team, "CONFLICTING_TEAM_ID")
        teams.append(team)
    need(teams[0] != teams[1], "SAME_PROVIDER_TEAM")
    return Fixture(native(row.get("id"), "match"), season, kickoff, *teams)


def scheduled(row):
    need(row.get("status") == "scheduled", "MATCH_NOT_SCHEDULED")
    # Scheduled score must not carry a result or non-regulation flag.
    # Fail closed on other nonempty score leaves.
    def empty(value):
        if isinstance(value, dict):
            return all(empty(child) for child in value.values())
        return value is None or value is False
    need(empty(row.get("score")), "PREMATCH_SCORE_PRESENT")


@dataclass(frozen=True)
class Candidate:
    fixture: Fixture
    listed_at: datetime
    list_sha: str


def select_candidate(receipt, season_id, window_start, window_end, as_of):
    """Choose earliest eligible fixture, then ID. No retry or pagination here."""
    payload, observed = receipt.read("list", as_of)
    start, end = utc(window_start), utc(window_end)
    need(SEASON_START <= start < end <= SEASON_END and observed <= end,
         "INVALID_LIST_WINDOW")
    rows = payload.get("data")
    need(isinstance(rows, list), "INVALID_LIST")
    candidates = []
    seen = set()
    for row in rows:
        f = fixture(row, season_id)
        scheduled(row)
        need(start <= f.kickoff < end, "OUTSIDE_LIST_WINDOW")
        need(f.match_id not in seen, "DUPLICATE_FIXTURE")
        seen.add(f.match_id)
        if observed <= f.cutoff:
            candidates.append(f)
    need(bool(candidates), "NO_ELIGIBLE_FIXTURE")
    selected = min(candidates, key=lambda x: (x.kickoff, x.match_id))
    return Candidate(selected, observed, receipt.digest)


@dataclass(frozen=True)
class PreMatchEvidence:
    candidate: Candidate
    observed_at: datetime
    detail_sha: str


def verify_pre_match(candidate, receipt, as_of):
    """Validate pre-match evidence; this is NOT a prediction or freeze."""
    f = candidate.fixture
    payload, observed = receipt.read("details", as_of, f.match_id)
    row = obj(payload.get("data"))
    need(fixture(row, f.season_id) == f, "FIXTURE_CHANGED")
    scheduled(row)
    need(candidate.listed_at <= observed <= f.cutoff, "PREMATCH_CUTOFF_OR_ORDER")
    need(utc(as_of) <= f.cutoff, "CUTOFF_PASSED")
    return PreMatchEvidence(candidate, observed, receipt.digest)


def regulation(row):
    score = obj(row.get("score"))
    for name in ("went_to_extra_time", "went_to_penalties"):
        need(score.get(name) is False, "REGULATION_SCOPE_UNVERIFIED")
    for name in ("after_extra_time", "penalty_shootout"):
        need(name in score and score[name] is None, "REGULATION_SCOPE_UNVERIFIED")
    for name in ("extra_time", "penalties"):
        need(score.get(name) is None, "NON_REGULATION_MATCH")
    result = obj(score.get("regulation"))
    for side in SIDES:
        integer(result.get(side), 30)


def stats_identity(payload, data, f):
    parents = [payload, data]
    events = [obj(parent["event"]) for parent in parents if "event" in parent]
    match_ids = [parent["match_id"] for parent in parents + events if "match_id" in parent]
    match_ids += [event["id"] for event in events if "id" in event]
    need(bool(match_ids) and all(mid == f.match_id for mid in match_ids),
         "STATS_MATCH_ID_UNVERIFIED")
    expected = {"competition_id": COMPETITION, "season_id": f.season_id,
                "home_team_id": f.home, "away_team_id": f.away}
    for parent in parents + events:
        for key, value in expected.items():
            need(key not in parent or parent[key] == value, "STATS_IDENTITY_MISMATCH")
        for side in SIDES:
            key = side + "_team"
            if key in parent:
                need(obj(parent[key]).get("id") == getattr(f, side),
                     "STATS_IDENTITY_MISMATCH")


@dataclass(frozen=True)
class ResultEvidence:
    fixture: Fixture
    detail_sha: str
    stats_sha: str
    observed_at: datetime
    home_shots: int
    away_shots: int

    @property
    def total_shots(self):
        return self.home_shots + self.away_shots


def verify_result(pre_match, detail, stats, as_of):
    """Validate paired result evidence; never writes or settles a prediction."""
    f = pre_match.candidate.fixture
    p, at_detail = detail.read("details", as_of, f.match_id)
    s, at_stats = stats.read("stats", as_of, f.match_id)
    need(f.mature_at <= at_detail <= at_stats, "RESULT_MATURITY_OR_ORDER")
    row = obj(p.get("data"))
    need(fixture(row, f.season_id) == f, "FIXTURE_CHANGED")
    need(row.get("status") == "finished", "MATCH_NOT_FINISHED")
    regulation(row)
    data = obj(s.get("data"))
    stats_identity(s, data, f)
    periods = obj(obj(data.get("overview")).get("total_shots"))
    values = {period: obj(periods.get(period))
              for period in ("all", "first_half", "second_half")}
    for side in SIDES:
        total = integer(values["all"].get(side))
        first = integer(values["first_half"].get(side))
        second = integer(values["second_half"].get(side))
        need(total == first + second, "HALVES_DO_NOT_SUM")
    return ResultEvidence(f, detail.digest, stats.digest, at_stats,
                          values["all"]["home"], values["all"]["away"])
