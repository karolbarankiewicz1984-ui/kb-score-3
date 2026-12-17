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


def checkpoint(db, request, *, required=True, pilot=False):
    """Verify the payload behind the checkpoint before reusing the R11d parser."""
    # R11d indexes the checkpoint by its canonical request and preserves the
    # actual one-match pilot URL separately on the legacy receipt.
    expected_endpoint = request.pilot_endpoint if pilot else request.endpoint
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
    schema.require(decision == "ACCEPTED" and endpoint == expected_endpoint and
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


def season_item(catalog, season):
    item = catalog.get(season)
    schema.require(season in (*schema.BASE_SEASONS, schema.SHARED_SEASON)
                   and item is not None and item["finished"] == EXPECTED_FIXTURES,
                   "R11E_UNEXPECTED_FIXTURE_COVERAGE")
    return item


def fixture_pages(db, catalog, season, *, required=True):
    """Validate full-size R11d pages, independently of the one-match pilot."""
    item = season_item(catalog, season)
    pages = []
    for page in range(1, (item["finished"] + 99) // 100 + 1):
        request = collector.Request("list", season, item["id"], page=page)
        listing = checkpoint(db, request, required=required)
        if listing is not None:
            schema.require(len(pages) == page - 1, "R11E_FIXTURE_PAGE_GAP")
            pages.append(listing["fixtures"])
    return pages


def load_season(db, catalog, season, *, exclude_stats=()):
    """Read the complete finished fixture list, including fixtures without stats."""
    item = season_item(catalog, season)
    fixtures = [row for page in fixture_pages(db, catalog, season) for row in page]
    fixture_ids = {row["id"] for row in fixtures}
    schema.require(len(fixtures) == len(fixture_ids) == item["finished"],
                   "R11E_FIXTURE_LIST_INCOMPLETE")
    indexed = {match_id for (match_id,) in db.execute(
        "SELECT match_id FROM fixtures WHERE json_extract(normalized, '$.season')=?", (season,)
    )}
    schema.require(indexed == fixture_ids, "R11E_FIXTURE_INDEX_MISMATCH")
    schema.require(fixture_ids.issuperset(exclude_stats), "R11E_EXCLUDED_FIXTURE_NOT_FOUND")
    matches = []
    for row in fixtures:
        match_id = row["id"]
        schema.require(collector.known_fixture(db, match_id) == row,
                       "R11E_FIXTURE_RECEIPT_MISMATCH")
        stats = None
        if match_id not in exclude_stats:
            request = collector.Request("stats", season, item["id"], match_id)
            stats = checkpoint(db, request, required=False)
        matches.append(Match(match_id, season, schema.utc(row["kickoff_utc"]),
                             (row["home"], row["away"]),
                             tuple(row["regulation"][side] for side in schema.SIDES), stats))
    return sorted(matches, key=lambda match: (match.kickoff, match.id))
