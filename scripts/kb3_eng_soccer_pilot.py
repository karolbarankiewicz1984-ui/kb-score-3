"""ENG pilot wire validation for the pinned R11d schema, with no transport."""
from dataclasses import dataclass
from datetime import datetime, timezone

from scripts.kb3_eng_archive_plan import CORE, SEASONS

WIRE_CORE = dict(zip(CORE, ("fouls", "corner_kicks", "total_shots", "shots_on_target")))
WIRE_CARDS = ("yellow_cards", "red_cards")


@dataclass(frozen=True)
class Fixture:
    """One already allowed, reviewed native match from the local crosswalk."""

    season: str
    competition_id: str
    season_id: str
    match_id: str
    home: str
    away: str
    kickoff_utc: str


def validate_detail(schema, fixture, raw, *, observed_utc):
    """Reuse the R11d guards with an explicit historical ENG fixture scope."""
    schema.require(fixture.season in SEASONS, "ENG_SEASON_NOT_APPROVED")
    for value, kind in ((fixture.competition_id, "competition"), (fixture.season_id, "season"),
                        (fixture.match_id, "match"), (fixture.home, "team"), (fixture.away, "team")):
        schema.native(value, kind)
    schema.require(fixture.home != fixture.away, "SAME_PROVIDER_TEAM")
    body = schema.obj(schema.decode(raw))
    row = schema.obj(body.get("data"))
    for name in ("id", "season_id", "competition_id"):
        attribute = "match_id" if name == "id" else name
        schema.require(row.get(name) == getattr(fixture, attribute), "ENG_DETAIL_ID_MISMATCH")
    schema.require(row.get("status") == "finished", "MATCH_NOT_FINISHED")
    kickoff = schema.utc(row.get("utc_date"))
    year = int(fixture.season[:4])
    schema.require(datetime(year, 7, 1, tzinfo=timezone.utc) <= kickoff
                   < datetime(year + 1, 7, 1, tzinfo=timezone.utc)
                   and kickoff == schema.utc(fixture.kickoff_utc)
                   and kickoff < schema.utc(observed_utc), "ENG_KICKOFF_NOT_VERIFIED")
    for side in schema.SIDES:
        schema.require(schema.obj(row.get(side + "_team")).get("id") == getattr(fixture, side),
                       "ENG_TEAM_ID_MISMATCH")
    return schema.regulation_score(row)


def validate_stats(schema, fixture, detail_raw, stats_raw, *, observed_utc):
    """Validate the stats and its paired 90-minute detail against the crosswalk."""
    validate_detail(schema, fixture, detail_raw, observed_utc=observed_utc)
    payload = schema.obj(schema.decode(stats_raw))
    item = schema.obj(payload.get("data"))
    parents = (payload, item)
    events = tuple(schema.obj(parent["event"]) for parent in parents if "event" in parent)
    echoes = [parent["match_id"] for parent in (*parents, *events) if "match_id" in parent]
    echoes.extend(event["id"] for event in events if "id" in event)
    schema.require(echoes and all(value == fixture.match_id for value in echoes),
                   "ENG_STATS_MATCH_ID_NOT_VERIFIED")
    for parent in (*parents, *events):
        for name in ("competition_id", "season_id", "home_team_id", "away_team_id"):
            attribute = name.removesuffix("_team_id") if name.endswith("_team_id") else name
            schema.require(name not in parent or parent[name] == getattr(fixture, attribute),
                           "ENG_STATS_SCOPE_MISMATCH")
    overview = schema.obj(item.get("overview"))
    fields = (*WIRE_CORE.values(), *WIRE_CARDS)
    values = schema.stats({"overview": {key: overview[key] for key in fields if key in overview}})
    for side in schema.SIDES:
        total = values[side]["total_shots"]
        on_target = values[side]["shots_on_target"]
        schema.require(total is None or on_target is None or on_target <= total,
                       "ON_TARGET_EXCEEDS_TOTAL")
    complete = tuple(name for name, wire in WIRE_CORE.items()
                     if all(values[side][wire] is not None for side in schema.SIDES))
    cards = tuple(name for name in WIRE_CARDS
                  if all(values[side][name] is not None for side in schema.SIDES))
    return {"verified_90m": True, "both_sides_fields": (*complete, *cards),
            "complete_core": complete == CORE, "modeling_cards": False}
