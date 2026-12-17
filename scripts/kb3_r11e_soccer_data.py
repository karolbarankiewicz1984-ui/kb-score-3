"""Read-only adapter for the private Soccer Data R11d archive."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from scripts import kb3_soccer_data_collector as collector
from scripts import kb3_soccer_data_schema as schema

SOURCE = "SOCCER_DATA_PRO"
EXPECTED_FIXTURES = 306
ROLLING_KEYS = {"fouls": "fouls", "corner_kicks": "corners", "yellow_cards": "yellow_cards",
                "total_shots": "total_shots", "shots_on_target": "ShotsOnTarget"}
SHOT_FIELDS = {"total_shots", "shots_on_target"}


@dataclass(frozen=True)
class Match:
    id: str
    season: str
    kickoff: datetime
    teams: tuple[str, str]
    goals: tuple[int, int]
    stats: dict | None

    @property
    def shots_conflict(self):
        if self.stats is None:
            return False
        for side in schema.SIDES:
            values = self.stats[side]
            total, on_target = values["total_shots"], values["shots_on_target"]
            if total is not None and on_target is not None and on_target > total:
                return True
        return False

    def count_pair(self, field):
        if self.stats is None or (field in SHOT_FIELDS and self.shots_conflict):
            return None, None
        return tuple(self.stats[side][field] for side in schema.SIDES)


def checkpoint(db, request, *, required=True):
    """Verify the payload behind the checkpoint before reusing the R11d parser."""
    row = db.execute("""
        SELECT c.normalized, r.endpoint, r.sha, r.raw_sha, raw.body,
               r.decision, r.origin, r.status, r.recorded_utc, r.observed_utc,
               r.file_mtime_utc, a.endpoint
        FROM checkpoints c
        LEFT JOIN receipts r ON r.id=c.receipt_id
        LEFT JOIN raw ON raw.sha=r.raw_sha
        LEFT JOIN attempts a ON a.id=r.request_id
        WHERE c.endpoint=?
    """, (request.endpoint,)).fetchone()
    if row is None:
        schema.require(not required, "R11E_CHECKPOINT_MISSING")
        return None
    (stored, endpoint, sha, raw_sha, body, decision, origin, status, recorded,
     observed, mtime, attempted_endpoint) = row
    schema.require(decision == "ACCEPTED" and endpoint == request.endpoint and
                   isinstance(body, bytes) and sha == raw_sha == collector.digest(body),
                   "R11E_RECEIPT_INTEGRITY")
    recorded = schema.utc(recorded)
    if origin == "LIVE_GET":
        schema.require(status == 200 and attempted_endpoint == endpoint and
                       schema.utc(observed) == recorded, "R11E_LIVE_RECEIPT_INTEGRITY")
        received = recorded
    else:
        schema.require(origin == "LEGACY_LOCAL_FILE" and status is None and observed is None and
                       attempted_endpoint is None, "R11E_LEGACY_RECEIPT_INTEGRITY")
        received = min(recorded, schema.utc(mtime))
        if request.kind == "stats":
            payload = schema.obj(schema.decode(body))
            known = collector.known_fixture(db, request.match_id)
            schema.require(known is not None, "R11E_FIXTURE_RECEIPT_MISMATCH")
            if not collector.verify_subresource_identity(payload, schema.obj(payload.get("data")),
                                                         known, request):
                checkpoint(db, collector.Request("details", request.season, request.season_id,
                                                 request.match_id))
    parsed = collector.verified_body(db, request, body, received.timestamp(),
                                     legacy=origin == "LEGACY_LOCAL_FILE")
    schema.require(schema.decode(stored) == parsed, "R11E_NORMALIZED_CHECKPOINT_MISMATCH")
    return parsed


def load_catalog(db):
    schema.require(db.execute("PRAGMA quick_check").fetchall() == [("ok",)],
                   "R11E_SQLITE_INTEGRITY")
    schema.require(db.execute("PRAGMA foreign_key_check").fetchone() is None,
                   "R11E_SQLITE_REFERENCE")
    return checkpoint(db, collector.Request("coverage"))


def load_season(db, catalog, season):
    """Read the complete finished fixture list, including fixtures without stats."""
    season_id = catalog[season]["id"]
    finished = catalog[season]["finished"]
    schema.require(season in schema.BASE_SEASONS and finished == EXPECTED_FIXTURES,
                   "R11E_UNEXPECTED_FIXTURE_COVERAGE")
    fixtures = []
    for page in range(1, (finished + 99) // 100 + 1):
        listing = checkpoint(db, collector.Request("list", season, season_id, page=page))
        fixtures.extend(listing["fixtures"])
    schema.require(len(fixtures) == len({row["id"] for row in fixtures}) == finished,
                   "R11E_FIXTURE_LIST_INCOMPLETE")
    indexed = {match_id for (match_id,) in db.execute(
        "SELECT match_id FROM fixtures WHERE json_extract(normalized, '$.season')=?", (season,)
    )}
    schema.require(indexed == {row["id"] for row in fixtures}, "R11E_FIXTURE_INDEX_MISMATCH")
    matches = []
    for row in fixtures:
        match_id = row["id"]
        schema.require(collector.known_fixture(db, match_id) == row,
                       "R11E_FIXTURE_RECEIPT_MISMATCH")
        stats = checkpoint(db, collector.Request("stats", season, season_id, match_id),
                           required=False)
        matches.append(Match(match_id, season, schema.utc(row["kickoff_utc"]),
                             (row["home"], row["away"]),
                             tuple(row["regulation"][side] for side in schema.SIDES), stats))
    return sorted(matches, key=lambda match: (match.kickoff, match.id))
