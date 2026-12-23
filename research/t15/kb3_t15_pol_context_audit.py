"""T15: read-only aggregate audit of existing R11d POL history, no provider calls.

Run alongside the pinned, unmodified R11d kb3_soccer_data_schema.py.
No actual historical pre-match publication is certified by this program.
"""
import argparse
from collections import Counter, defaultdict
from datetime import timedelta
import hashlib
import json
from pathlib import Path
import sqlite3
from urllib.parse import urlencode

import kb3_soccer_data_schema as schema

SEASONS = (*schema.BASE_SEASONS, schema.SHARED_SEASON)


def receipt(db, endpoint):
    row = db.execute(
        """SELECT r.endpoint,r.sha,r.raw_sha,b.body,r.recorded_utc,
                  r.observed_utc,r.origin,r.status,r.decision,c.normalized
           FROM checkpoints c JOIN receipts r ON r.id=c.receipt_id
           JOIN raw b ON b.sha=r.raw_sha WHERE c.endpoint=?""",
        (endpoint,),
    ).fetchone()
    if row is None:
        # A broken receipt join is a corruption, not missing coverage.
        schema.require(db.execute("SELECT 1 FROM checkpoints WHERE endpoint=?",
                                  (endpoint,)).fetchone() is None, "RECEIPT_JOIN_FAILED")
        return None
    ep, sha, rawsha, raw, recorded, observed, origin, status, decision, normalized = row
    schema.require(ep == endpoint and decision == "ACCEPTED", "RECEIPT_NOT_ACCEPTED")
    schema.require(isinstance(raw, bytes) and hashlib.sha256(raw).hexdigest() == sha == rawsha,
                   "RAW_HASH_MISMATCH")
    stamp = schema.utc(recorded)
    if origin == "LIVE_GET":
        schema.require(status == 200 and schema.utc(observed) <= stamp, "LIVE_CLOCK_INVALID")
    else:
        schema.require(origin == "LEGACY_LOCAL_FILE" and observed is None, "ORIGIN_UNKNOWN")
    return schema.obj(schema.decode(raw)), schema.decode(normalized), stamp, observed


def list_endpoint(season_id, page=None):
    if page is None:
        qs = {"season_id": season_id, "status": "finished", "per_page": 1}
    else:
        qs = {"competition_id": schema.COMPETITION, "season_id": season_id,
              "status": "finished", "page": page, "per_page": 100}
    return "/v1/matches?" + urlencode(qs)


def scoped_fixtures(db, season, meta):
    fixtures = {}
    listed_refs = defaultdict(set)
    listed_shapes = defaultdict(set)
    seen_pages = 0
    total = (meta["finished"] + 99) // 100
    canonical_ids = set()
    for page in [None, *range(1, total + 1)]:
        saved = receipt(db, list_endpoint(meta["id"], page))
        if saved is None:
            continue
        payload, normalized, stamp, _ = saved
        raw_rows = schema.rows(payload.get("data"))
        raw_meta = schema.obj(payload.get("meta"))
        expected_page = 1 if page is None else page
        schema.require(raw_meta.get("current_page", raw_meta.get("page")) == expected_page,
                       "PAGE_MISMATCH")
        if page is not None:
            schema.require(raw_meta.get("total_pages") == total and
                           len(raw_rows) == min(100, meta["finished"] - (page - 1)*100),
                           "PAGE_COVERAGE_CONFLICT")
            seen_pages += 1
        else:
            schema.require(len(raw_rows) == 1, "PILOT_LIST_INVALID")
        matches = [schema.fixture(row, season, meta["id"], stamp.timestamp()) for row in raw_rows]
        ids = {x["id"] for x in matches}
        schema.require(len(ids) == len(matches) and normalized["ids"] == sorted(ids) and
                       normalized["fixtures"] == matches, "LIST_NORMALIZED_MISMATCH")
        if page is not None:
            schema.require(not (ids & canonical_ids), "DUPLICATE_ACROSS_PAGES")
            canonical_ids.update(ids)
        for raw_match, match in zip(raw_rows, matches):
            schema.require(fixtures.get(match["id"], match) == match, "LIST_CONFLICT")
            stored = db.execute("SELECT normalized FROM fixtures WHERE match_id=?",
                                (match["id"],)).fetchone()
            schema.require(stored is not None and schema.decode(stored[0]) == match,
                           "FIXTURE_IDENTITY_DRIFT")
            fixtures[match["id"]] = match
            shape, ref = referee_shape(raw_match)
            listed_shapes[match["id"]].add(shape)
            if ref is not None:
                listed_refs[match["id"]].add(ref)
    schema.require(len(fixtures) <= meta["finished"], "COVERAGE_COUNT_CONFLICT")
    return fixtures, seen_pages, total, listed_refs, listed_shapes


def referee_shape(data):
    """Only explicit native ref IDs are usable for identity; names are counts only."""
    ref = data.get("referee")
    scalar = data.get("referee_id")
    expanded = ref.get("id") if isinstance(ref, dict) else None
    if scalar is not None and expanded is not None:
        schema.require(scalar == expanded, "REFEREE_ID_CONFLICT")
    candidate = scalar if scalar is not None else expanded
    if candidate is not None:
        try:
            return "ID", schema.native(candidate, "referee")
        except schema.Stop:
            return "OTHER_ID_SHAPE", None
    if isinstance(ref, str) and ref.strip():
        try:
            return "ID", schema.native(ref, "referee")
        except schema.Stop:
            return "NAME_OR_TEXT_ONLY", None
    if isinstance(ref, dict) and isinstance(ref.get("name"), str) and ref["name"].strip():
        return "NAME_OR_TEXT_ONLY", None
    return ("MISSING" if ref is None else "OTHER_SHAPE"), None


def subresource_identity(payload, item, match, season_id):
    for parent in (payload, item):
        parents = [parent]
        if "event" in parent:
            event = schema.obj(parent["event"])
            if "id" in event:
                schema.require(event["id"] == match["id"], "MATCH_ID_CONFLICT")
            parents.append(event)
        for p in parents:
            for key, expected in (("match_id", match["id"]), ("competition_id", schema.COMPETITION),
                                  ("season_id", season_id), ("home_team_id", match["home"]),
                                  ("away_team_id", match["away"])):
                if key in p:
                    schema.require(p[key] == expected, "SUBRESOURCE_IDENTITY_CONFLICT")


def inspect(db):
    cov = receipt(db, "/v1/coverage/leagues/" + schema.COMPETITION)
    schema.require(cov is not None, "POL_COVERAGE_REQUIRED")
    catalog = schema.coverage(cov[0])
    schema.require(catalog == cov[1] and set(catalog) == set(SEASONS), "COVERAGE_DRIFT")
    output = {}
    all_ids = set()
    for season in SEASONS:
        meta = catalog[season]
        matches, pages, total_pages, listed_refs, listed_shapes = scoped_fixtures(db, season, meta)
        schema.require(not (all_ids & set(matches)), "CROSS_SEASON_ID_CONFLICT")
        all_ids.update(matches)
        n = Counter({k: 0 for k in (
            "detail_receipt", "detail_no_receipt", "referee_id", "referee_name_or_text_only",
            "referee_other_id_shape", "referee_missing", "referee_other_shape",
            "lineup_played", "lineup_no_receipt", "detail_observed_late", "detail_clock_unknown",
            "detail_early_finished_conflict", "lineup_observed_late", "lineup_clock_unknown",
            "lineup_early_played_conflict", "referee_id_with_both_fouls_and_yellows",
            "list_referee_id", "list_referee_name_or_text_only", "list_referee_id_conflict",
            "list_detail_referee_id_conflict", "list_referee_id_without_detail",
        )})
        refs = set()
        for mid, match in sorted(matches.items()):
            ko = schema.utc(match["kickoff_utc"])
            cutoff = ko - timedelta(minutes=90)
            ep = "/v1/matches/" + mid
            detail = receipt(db, ep)
            listed = listed_refs[mid]
            if len(listed) > 1:
                n["list_referee_id_conflict"] += 1
            elif len(listed) == 1:
                n["list_referee_id"] += 1
                if detail is None:
                    n["list_referee_id_without_detail"] += 1
            elif "NAME_OR_TEXT_ONLY" in listed_shapes[mid]:
                n["list_referee_name_or_text_only"] += 1
            if detail is None:
                n["detail_no_receipt"] += 1
            else:
                payload, normalized, stamp, observed = detail
                item = schema.obj(payload["data"])
                schema.require(schema.fixture(item, season, meta["id"], stamp.timestamp()) == match and
                               normalized == {"fixture": match}, "DETAIL_IDENTITY_DRIFT")
                n["detail_receipt"] += 1
                shape, ref = referee_shape(item)
                n["referee_" + shape.lower()] += 1
                if observed is None:
                    n["detail_clock_unknown"] += 1
                elif schema.utc(observed) > cutoff:
                    n["detail_observed_late"] += 1
                else:
                    n["detail_early_finished_conflict"] += 1
                if ref is not None:
                    refs.add(ref)
                    if listed and listed != {ref}:
                        n["list_detail_referee_id_conflict"] += 1
                    stats = receipt(db, ep + "/stats")
                    if stats is not None:
                        sp, sn, _, _ = stats
                        si = schema.obj(sp["data"])
                        subresource_identity(sp, si, match, meta["id"])
                        values = schema.stats(si)
                        schema.require(values == sn, "STATS_NORMALIZED_DRIFT")
                        if all(type(values[s][k]) is int for s in schema.SIDES
                               for k in ("fouls", "yellow_cards")):
                            n["referee_id_with_both_fouls_and_yellows"] += 1
            lineup = receipt(db, ep + "/lineups")
            if lineup is None:
                n["lineup_no_receipt"] += 1
            else:
                payload, normalized, _, observed = lineup
                item = schema.obj(payload["data"])
                subresource_identity(payload, item, match, meta["id"])
                schema.require(schema.lineups(item, match) == normalized, "LINEUP_NORMALIZED_DRIFT")
                n["lineup_played"] += 1
                if observed is None:
                    n["lineup_clock_unknown"] += 1
                elif schema.utc(observed) > cutoff:
                    n["lineup_observed_late"] += 1
                else:
                    n["lineup_early_played_conflict"] += 1
        output[season] = {"catalog_finished": meta["finished"], "verified_list_fixtures": len(matches),
                          "verified_canonical_pages": pages, "expected_canonical_pages": total_pages,
                          "distinct_native_referee_ids": len(refs), **dict(n)}
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path,
                        default=Path.home() / "KB3/private/soccer-data/history.sqlite")
    args = parser.parse_args()
    try:
        schema.require(args.db.is_file() and not args.db.is_symlink(), "PRIVATE_DB_REQUIRED")
        with sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("BEGIN")
            result = inspect(db)
        for season, counts in result.items():
            print("T15_POL", season, json.dumps(counts, sort_keys=True))
        print("T15_PREMATCH_REFEREE_CERTIFIED 0")
        print("T15_PREMATCH_LINEUP_CERTIFIED 0")
        print("T15_ABSENCE_HISTORY NOT_AUDITED_NO_SUPPORTED_COLLECTOR_ENDPOINT")
        print("T15_POL_CONTEXT_READ_ONLY_PASS NO_PROVIDER_CALLS NO_TRAINING NO_PIT_CERTIFICATION")
    except schema.Stop as exc:
        print("T15_BLOCKED", str(exc))
        raise SystemExit(1) from None
    except (OSError, sqlite3.Error, ValueError, TypeError, KeyError, AttributeError):
        print("T15_BLOCKED SOURCE_OR_SCHEMA_ERROR")
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
