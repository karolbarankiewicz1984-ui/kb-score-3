"""Offline, aggregate-only acquisition plan for the R11f Soccer Data cohort."""
from __future__ import annotations

from datetime import datetime, timezone

from scripts import kb3_r11e_soccer_data as source
from scripts import kb3_soccer_data_collector as collector
from scripts.kb3_soccer_data_schema import SHARED_SEASON, require

ACCOUNT_DAILY_LIMIT = collector.WINDOWS["day"]
CAMPAIGN_CEILING = 650  # R11d precedent, with zero authorization for R11f.
PLANNED_BATCH_SIZE = 20
MIN_SECONDS_BETWEEN_BATCHES = 61


def pilot_id(db, catalog):
    """Recover the one previously reviewed fixture from its verified R11c list."""
    season = source.season_item(catalog, SHARED_SEASON)
    request = collector.Request("list", SHARED_SEASON, season["id"], per_page=1)
    listing = source.checkpoint(db, request, required=False, pilot=True)
    require(listing is not None and len(listing["fixtures"]) == 1, "R11F_REVIEWED_PILOT_REQUIRED")
    fixture, = listing["fixtures"]
    require(collector.known_fixture(db, fixture["id"]) == fixture, "R11F_PILOT_INDEX_MISMATCH")
    return fixture["id"]


def local_capacity(db, now):
    """Count local reservations, including R11d quota probes and failed attempts."""
    start, end = collector.day_window(now)
    has_probes = db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='auto_probes'"
    ).fetchone() is not None
    day_count = minute_count = 0
    for table in ("attempts", "auto_probes") if has_probes else ("attempts",):
        day_count += db.execute(f"SELECT COUNT(*) FROM {table} WHERE started>=? AND started<?",
                                (start, end)).fetchone()[0]
        minute_count += db.execute(f"SELECT COUNT(*) FROM {table} WHERE started>? AND started<=?",
                                   (now - 60, now)).fetchone()[0]
    return {
        "local_utc_date": datetime.fromtimestamp(start, timezone.utc).date().isoformat(),
        "local_day_reservations": day_count,
        "local_rolling_minute_reservations": minute_count,
        "local_day_slots": max(0, collector.CAP_DAY - day_count),
        "local_rolling_minute_slots": max(0, collector.CAP_MINUTE - minute_count),
        "provider_remaining": None,
    }


def acquisition_plan(db, catalog, excluded_id, now):
    season = source.season_item(catalog, SHARED_SEASON)
    pages = source.fixture_pages(db, catalog, SHARED_SEASON, required=False)
    fixtures = {row["id"] for page in pages for row in page}
    page_count = (season["finished"] + 99) // 100
    pages_left = page_count - len(pages)
    if not pages_left:
        require(len(fixtures) == season["finished"] and excluded_id in fixtures,
                "R11F_PILOT_OR_COHORT_MISSING_FROM_FULL_LIST")
    eligible = season["finished"] - 1
    known = fixtures - {excluded_id}
    absent = collector.unavailable_stats_ids(db, SHARED_SEASON) - {excluded_id}
    deferred = collector.deferred_stats_ids(db, SHARED_SEASON) - {excluded_id}
    checked = {mid for mid in known if db.execute(
        "SELECT 1 FROM checkpoints WHERE endpoint=?",
        (collector.Request("stats", match_id=mid).endpoint,),
    ).fetchone() is not None}
    require(not (absent & deferred or checked & (absent | deferred)),
            "R11F_STATS_OUTCOME_CONFLICT")
    if not pages_left:
        require(known.issuperset(absent | deferred), "R11F_STATS_MARKER_OUTSIDE_COHORT")
    reviewed = known & (absent | deferred)
    stats_left = eligible - len(checked) - len(reviewed)
    pending = pages_left + stats_left
    probes = (pending + PLANNED_BATCH_SIZE - 1) // PLANNED_BATCH_SIZE
    status = ("LIST_PAGES_REQUIRED" if pages_left else
              "STATS_REQUIRED" if stats_left else "READY_FOR_OFFLINE_BENCHMARK")
    return {
        "status": status, "season": SHARED_SEASON, "provider_api_calls": 0,
        "finished_fixtures": season["finished"], "declared_team_stats": season["team_stats"],
        "previously_reviewed_pilot_excluded": 1, "eligible_fixtures": eligible,
        "verified_full_size_pages": len(pages), "known_eligible_fixtures": len(known),
        "cached_stats_in_known_eligible_fixtures": len(checked),
        "known_unavailable_stats": len(known & absent),
        "known_deferred_stats": len(known & deferred),
        "missing_full_size_pages": pages_left,
        "remaining_stats_upper_bound": stats_left,
        "estimated_quota_probes": probes,
        "planned_calls_before_retries_upper_bound": pending + probes,
        "scope": ["finished_fixture_list", "team_stats"],
        "replan_after_full_list": bool(pages_left),
        "planned_data_calls_per_batch": PLANNED_BATCH_SIZE,
        "min_seconds_between_batches": MIN_SECONDS_BETWEEN_BATCHES,
        "provider_account_daily_limit_from_register": ACCOUNT_DAILY_LIMIT,
        "local_daily_limit": collector.CAP_DAY,
        "local_rolling_minute_limit": collector.CAP_MINUTE,
        "campaign_ceiling_from_r11d": CAMPAIGN_CEILING,
        "r11d_campaign_authorization_carries_over": False,
        "r11f_authorized_attempts": 0,
        "local_quota_snapshot": local_capacity(db, now),
    }
