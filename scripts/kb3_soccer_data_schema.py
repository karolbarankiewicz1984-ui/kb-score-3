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
    require(type(value) in (int, float) and 0 <= value <= 1000, "INVALID_NUMBER")
    return Decimal(str(value))


def decode(raw):
    def pairs(items):
        result = dict(items)
        require(len(result) == len(items), "DUPLICATE_JSON_KEYS")
        return result

    def invalid(_value):
        raise Stop("INVALID_JSON_NUMBER")

    try:
        return json.loads(raw, object_pairs_hook=pairs, parse_constant=invalid)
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
    data = obj(obj(payload).get("data", payload))
    competition = data.get("competition_id")
    if "competition" in data:
        competition = related(data, "competition")
    require(competition == COMPETITION, "OUTSIDE_POL_SCOPE")
    result = {}
    seen = set()
    for entry in rows(data.get("seasons")):
        row = obj(entry)
        label = row.get("name")
        season = row.get("season_id", row.get("id"))
        if "season" in row:
            season = related(row, "season")
            label = obj(row["season"]).get("name", label)
        if isinstance(label, str):
            label = label.replace("-", "/")
            if re.fullmatch(r"20\d\d/\d\d", label):
                label = label[:5] + "20" + label[5:]
        if label not in (*BASE_SEASONS, SHARED_SEASON):
            continue
        season = native(season, "season")
        require(label not in result and season not in seen, "CONFLICTING_COVERAGE")
        seen.add(season)
        counts = obj(row.get("coverage", row))
        finished = integer(row.get("finished", row.get("finished_matches")), 1, 306)
        stats = counts.get("team_stats")
        if isinstance(stats, dict):
            stats = stats.get("covered")
        result[label] = {"id": season, "finished": finished,
                         "team_stats": integer(stats, 0, finished)}
    require(all(label in result for label in BASE_SEASONS), "MISSING_BASE_SEASON")
    return result


def fixture(row, label, season, now):
    row = obj(row)
    require(related(row, "competition") == COMPETITION and related(row, "season") == season,
            "OUTSIDE_APPROVED_SCOPE")
    require(isinstance(row.get("status"), str) and row["status"].lower() == "finished",
            "MATCH_NOT_FINISHED")
    kickoff = utc(row.get("kickoff_utc", row.get("kickoff")))
    year = int(label[:4])
    earliest = datetime(year, 7, 1, tzinfo=timezone.utc)
    latest = datetime(year + 1, 7, 1, tzinfo=timezone.utc)
    require(earliest <= kickoff < latest and kickoff.timestamp() < now, "OUTSIDE_HISTORIC_WINDOW")
    home, away = (related(row, side) for side in SIDES)
    require(home != away, "SAME_PROVIDER_TEAM")
    return {"id": native(row.get("id"), "match"), "season": label,
            "kickoff_utc": stamp(kickoff.timestamp()), "home": home, "away": away}


def stats(data):
    data = obj(data)
    if "periods" in data:
        data = obj(obj(data["periods"]).get("full_time"))
    else:
        require(data.get("period") == "full_time", "UNVERIFIED_STATS_PERIOD")
    result = {}
    for side in SIDES:
        side_data = obj(data.get(side))
        result[side] = {}
        for field in FIELDS:
            value = side_data.get(field)
            if value is not None:
                if field == "expected_goals":
                    number(value)
                else:
                    integer(value)
            result[side][field] = value
    return result


def compare_xg(stat_values, shots):
    """Each shot and the total can be rounded to two decimal places."""
    totals = dict.fromkeys(SIDES, Decimal(0))
    counts = dict.fromkeys(SIDES, 0)
    missing = set()
    seen = set()
    for item in rows(shots):
        shot = obj(item)
        side = shot.get("side")
        require(side in SIDES and shot.get("period") in ("first_half", "second_half"),
                "UNVERIFIED_SHOT_SIDE_OR_PERIOD")
        shot_id = native(shot.get("id"), "shot")
        require(shot_id not in seen, "DUPLICATE_SHOT")
        seen.add(shot_id)
        counts[side] += 1
        if shot.get("xg") is None:
            missing.add(side)
        else:
            totals[side] += number(shot["xg"])
    result = {}
    for side in SIDES:
        values = stat_values[side]
        if (side in missing or values["expected_goals"] is None
                or values["total_shots"] != counts[side]):
            result[side] = "INCOMPLETE"
            continue
        tolerance = Decimal("0.005") * (counts[side] + 1)
        delta = abs(totals[side] - number(values["expected_goals"]))
        result[side] = "WITHIN_ROUNDING" if delta <= tolerance else "DISCREPANCY"
    return result


def check_private_payload(payload):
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
                    require(competition == COMPETITION, "OUTSIDE_POL_SCOPE")
                pending.append(child)
        elif isinstance(value, list):
            pending.extend(value)
