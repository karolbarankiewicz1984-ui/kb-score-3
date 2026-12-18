"""Validation for the private R11d Soccer Data collector."""
from datetime import datetime, timezone
from decimal import Decimal
import json
import re

COMPETITION = "competition_lvmv7dytkozr"
BASE_SEASONS = ("2023/2024", "2024/2025")
SHARED_SEASON = "2025/2026"
STAGES = ("stats", "details", "shotmap", "lineups")
FIELDS = ("fouls", "corner_kicks", "yellow_cards", "red_cards",
          "total_shots", "shots_on_target", "expected_goals")
SIDES = ("home", "away")


class Stop(ValueError):
    """A fixed diagnostic code safe to print without provider data."""


def require(condition, code):
    if not condition:
        raise Stop(code)


def obj(value):
    require(isinstance(value, dict), "INVALID_OBJECT")
    return value


def rows(value):
    require(isinstance(value, list), "INVALID_ARRAY")
    return value


def integer(value, low=0, high=10000):
    require(type(value) is int and low <= value <= high, "INVALID_INTEGER")
    return value


def native(value, kind):
    require(isinstance(value, str) and re.fullmatch(kind + r"_[a-zA-Z0-9]{1,48}", value),
            "INVALID_PROVIDER_ID")
    return value


def utc(value):
    require(isinstance(value, str) and value.endswith(("Z", "+00:00")), "UTC_REQUIRED")
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise Stop("INVALID_UTC") from None


def stamp(epoch):
    return datetime.fromtimestamp(epoch, timezone.utc).isoformat().replace("+00:00", "Z")


def number(value):
    require(type(value) in (int, float, Decimal) and 0 <= value <= 1000, "INVALID_NUMBER")
    return Decimal(str(value))


def decode(raw, *, exact=False):
    def pairs(items):
        result = dict(items)
        require(len(result) == len(items), "DUPLICATE_JSON_KEYS")
        return result

    def invalid(_value):
        raise Stop("INVALID_JSON_NUMBER")

    try:
        return json.loads(raw, object_pairs_hook=pairs, parse_constant=invalid,
                          parse_float=Decimal if exact else float)
    except (UnicodeError, ValueError, RecursionError) as exc:
        if isinstance(exc, Stop):
            raise
        raise Stop("INVALID_JSON") from None


def related(row, kind):
    """Support expanded references and the corresponding scalar IDs."""
    scalar = row.get(kind + "_id")
    nested = row.get(kind)
    if nested is not None:
        expanded = obj(nested).get("id")
        require(scalar is None or expanded == scalar, "CONFLICTING_PROVIDER_ID")
        scalar = expanded
    return native(scalar, "team" if kind in SIDES else kind)


def coverage(payload):
    data = obj(payload.get("data"))
    require(data.get("id") == COMPETITION, "OUTSIDE_POL_SCOPE")
    result = {}
    seen = set()
    for entry in rows(data.get("seasons")):
        row = obj(entry)
        year = row.get("year")
        require(isinstance(year, str), "INVALID_COVERAGE_YEAR")
        parts = re.fullmatch(r"(?:20)?(\d{2})/(?:20)?(\d{2})", year)
        if not parts:
            continue
        label = "20" + parts[1] + "/20" + parts[2]
        if label not in (*BASE_SEASONS, SHARED_SEASON):
            continue
        season = native(row.get("id"), "season")
        require(label not in result and season not in seen, "CONFLICTING_COVERAGE")
        seen.add(season)
        finished = integer(obj(row.get("events")).get("finished"), 1, 306)
        dataset = obj(obj(row.get("data_types")).get("team_stats"))
        result[label] = {"id": season, "finished": finished,
                         "team_stats": integer(dataset.get("covered_events"), 0, finished)}
    require(all(label in result for label in BASE_SEASONS), "MISSING_BASE_SEASON")
    return result


def regulation_score(row):
    score = obj(row.get("score"))
    regulation = obj(score.get("regulation"))
    # The observed list/detail contract carries explicit false flags and null
    # non-regulation segments, even for an ordinary finished league match.
    # Never infer 90-minute scope from absence, false-like values or empty objects.
    for name in ("went_to_extra_time", "went_to_penalties"):
        flag = score.get(name)
        require(type(flag) is bool, "REGULATION_SCOPE_UNVERIFIED")
        require(flag is False, "NON_REGULATION_MATCH")
    for name in ("after_extra_time", "penalty_shootout"):
        require(name in score, "REGULATION_SCOPE_UNVERIFIED")
        require(score[name] is None, "NON_REGULATION_MATCH")
    # Reject conflicting legacy aliases, if provided.
    for name in ("extra_time", "penalties"):
        require(score.get(name) is None, "NON_REGULATION_MATCH")
    return {side: integer(regulation.get(side), 0, 30) for side in SIDES}


def fixture(row, label, season, now):
    row = obj(row)
    require(row.get("competition_id") == COMPETITION and row.get("season_id") == season,
            "OUTSIDE_APPROVED_SCOPE")
    require(isinstance(row.get("status"), str) and row["status"].lower() == "finished",
            "MATCH_NOT_FINISHED")
    kickoff = utc(row.get("utc_date"))
    year = int(label[:4])
    earliest = datetime(year, 7, 1, tzinfo=timezone.utc)
    latest = datetime(year + 1, 7, 1, tzinfo=timezone.utc)
    require(earliest <= kickoff < latest and kickoff.timestamp() < now, "OUTSIDE_HISTORIC_WINDOW")
    teams = [obj(row.get(side + "_team")) for side in SIDES]
    for team in teams:
        name = team.get("name")
        require(isinstance(name, str) and name.strip(), "TEAM_NAME_MISSING")
    home, away = (native(team.get("id"), "team") for team in teams)
    require(home != away, "SAME_PROVIDER_TEAM")
    return {"id": native(row.get("id"), "match"), "season": label,
            "kickoff_utc": stamp(kickoff.timestamp()), "home": home, "away": away,
            "regulation": regulation_score(row)}


def stats(data):
    overview = obj(data.get("overview"))
    require(any(field in overview for field in FIELDS), "STATS_OVERVIEW_EMPTY")
    result = {side: {} for side in SIDES}
    for field in FIELDS:
        periods = overview.get(field)
        totals = obj(periods).get("all") if periods is not None else None
        if totals is not None:
            totals = obj(totals)
            require(all(side in totals for side in SIDES), "STAT_SIDES_REQUIRED")
        for side in SIDES:
            value = None if totals is None else totals[side]
            if value is not None:
                if field == "expected_goals":
                    number(value)
                else:
                    integer(value)
            result[side][field] = value
    return result


def lineups(data, match):
    require(data.get("type") == "played", "UNVERIFIED_LINEUP_TYPE")
    for side in SIDES:
        team = obj(data.get(side))
        require(native(team.get("id"), "team") == match[side], "LINEUP_TEAM_ID_MISMATCH")
        require(len(rows(team.get("starting_xi"))) == 11, "INVALID_STARTING_XI")
    return {"type": "played", "starting_xi_per_side": 11}


def shotmap(payload, match):
    """Validate the documented shape. Minute and finality alone do not prove scope."""
    require(native(payload.get("match_id"), "match") == match["id"], "RESPONSE_MATCH_ID_MISMATCH")
    event = obj(payload.get("event"))
    for side in SIDES:
        team = native(event.get(side + "_team_id"), "team")
        require(team == match[side], "SHOTMAP_TEAM_ID_MISMATCH")
    require(obj(payload.get("meta")).get("is_final") is True, "SHOTMAP_NOT_FINAL")
    teams = {match[side] for side in SIDES}
    for entry in rows(payload.get("data")):
        shot = obj(entry)
        require(native(shot.get("team_id"), "team") in teams, "SHOTMAP_TEAM_ID_MISMATCH")
        integer(shot.get("minute"), 0, 180)
        require("expected_goals" in shot, "SHOT_XG_FIELD_REQUIRED")
        if shot["expected_goals"] is not None:
            require(number(shot["expected_goals"]) <= 1, "INVALID_SHOT_XG")
    # Keep the original decimals in the raw bytes. The contract as reviewed does
    # not establish excluded own goals, shootout attempts, or regulation filters.
    return {"decision": "SHOTMAP_REGULATION_DEFINITION_UNVERIFIED"}


def check_private_payload(payload, *, competition_id=COMPETITION, season_id=None):
    """Reject credential-bearing envelopes and explicitly foreign competition IDs."""
    pending = [payload]
    while pending:
        value = pending.pop()
        if isinstance(value, dict):
            for key, child in value.items():
                normalized = re.sub(r"[^a-z]", "", key.lower())
                require(normalized not in {"authorization", "apikey", "xapikey",
                                           "accesstoken", "token", "password", "secret"},
                        "CREDENTIAL_FIELD_WITHHELD")
                if key == "competition_id" or key == "competition":
                    competition = child.get("id") if isinstance(child, dict) else child
                    code = "OUTSIDE_POL_SCOPE" if competition_id == COMPETITION else "OUTSIDE_APPROVED_SCOPE"
                    require(competition == competition_id, code)
                if season_id is not None and key in ("season_id", "season"):
                    season = child.get("id") if isinstance(child, dict) else child
                    require(season == season_id, "OUTSIDE_APPROVED_SCOPE")
                pending.append(child)
        elif isinstance(value, list):
            pending.extend(value)
