"""Reconcile R13 fixture occurrences using existing, verified identity metadata."""

import argparse
from collections import Counter, defaultdict
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
import sys

from research.t16 import forward_cohort_guard as cohort
from research.t16 import owner_attestation as attestation
from research.t16 import r13_retained_sources as retained
from research.t16 import userland_cohort_overlap as owner_export
from research.t16 import userland_inventory as inventory
from research.t16.shifted_kickoff_append import DB_PATH, REPLAY_SNAPSHOT_SHA256, ROOT
from src.kb3_pitch_native import MATCH_ID, TEAM_ID

XG_PATH = Path("data/forward_step17_xg_eight/observed_xg.sqlite")
XG_SHA256 = "e6304a35e474b0048e25465494a971e342902e631f9ef7c925854eb1aaf22ff2"
# The same canonical pin required by the existing R13 backfill intake.
A7_SHA256 = "361855c828310808854042e92f7f93861d9ed85b7498990fd0652934806c7e26"
BASELINE_OBSERVED_UTC = "2026-12-28T15:29:23.041762+00:00"
IDENTITY_FIELDS = ("league", "native_match_id", "home_team_id", "away_team_id", "kickoff_utc")
CONFIRMED = {"CONFIRMED_M0", "CONFIRMED_NATIVE_OUTSIDE_M0"}
BASELINE_BY_LEAGUE = {"ESP": (291, 267), "GER": (76, 48), "ITA": (62, 62)}


def fixture(league, native, home, away, kickoff):
    cohort.need(league in cohort.LEAGUES
                and MATCH_ID.fullmatch(native) and TEAM_ID.fullmatch(home)
                and TEAM_ID.fullmatch(away) and home != away, "R13_IDENTITY_SCOPE")
    return (league, native), (home, away, cohort.utc(kickoff))


def sqlite_metadata(path, pin, table, columns, *, where="", params=()):
    cohort.need(path.is_file() and not path.is_symlink() and cohort.hashfile(path) == pin,
                "R13_CATALOG_PIN")
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        db.set_authorizer(lambda action, name, column, _db, _source: sqlite3.SQLITE_OK
                          if action == sqlite3.SQLITE_SELECT or (
                              action == sqlite3.SQLITE_READ and name == table and column in columns)
                          else sqlite3.SQLITE_DENY)
        rows = db.execute(f"SELECT {','.join(columns)} FROM {table} {where}", params).fetchall()
    cohort.need(cohort.hashfile(path) == pin, "R13_CATALOG_CHANGED")
    return rows


def sqlite_identities(path, pin, table, columns):
    return [fixture(*row) for row in sqlite_metadata(path, pin, table, columns)]


def a7_identities(path):
    return a7_projection(attestation.read_json(path.read_bytes()))


def a7_projection(body):
    # Canonical serialization identical to the existing count ledger.
    cohort.need(cohort.sha(body) == A7_SHA256, "R13_A7_COHORT_PIN")
    rows = [fixture(*(r[k] for k in ("scope", "match_id", "home_id", "away_id", "kickoff_utc")))
            for partition in body["split"].values() for r in partition]
    cohort.need(len(rows) == len({key for key, _ in rows}) == 7329, "R13_A7_COHORT_SCOPE")
    return rows


def reconcile(records, catalogs, *, compare_leagues=False, verdicts=None):
    index = defaultdict(set)
    for source, rows in catalogs.items():
        for key, sides_clock in rows:
            index[key].add((source, sides_clock))
    observed = defaultdict(set)
    occurrences = []
    for row in records:
        key, identity = fixture(*(row[k] for k in IDENTITY_FIELDS))
        occurrences.append((row, key, identity))
        observed[key].add(identity)
    scopes = defaultdict(set)
    if compare_leagues:
        for league, native in index.keys() | observed.keys():
            scopes[native].add(league)
    totals, by_league, by_role = Counter(), defaultdict(Counter), defaultdict(Counter)
    distinct = defaultdict(set)
    m0_unresolved, corroborated_without_m0 = 0, 0
    for row, key, identity in occurrences:
        candidates = index.get(key, ())
        m0 = [candidate for source, candidate in candidates if source == "M0_720"]
        exact = any(candidate == identity for _, candidate in candidates)
        lacked_m0 = not any(candidate[:2] == identity[:2] for candidate in m0)
        m0_unresolved += lacked_m0
        sides_clock = observed[key] | {candidate for _, candidate in candidates}
        conflicts = set()
        if len(scopes[key[1]]) > 1:
            conflicts.add("LEAGUE_CONFLICT")
        if len({item[:2] for item in sides_clock}) > 1:
            conflicts.add("SIDE_CONFLICT")
        if len({item[2] for item in sides_clock}) > 1:
            conflicts.add("KICKOFF_REVIEW")
        if "LEAGUE_CONFLICT" in conflicts:
            status = "LEAGUE_CONFLICT"
        elif "SIDE_CONFLICT" in conflicts:
            status = "SIDE_CONFLICT"
        elif not exact:
            status = "KICKOFF_REVIEW" if candidates else "NO_EXISTING_METADATA"
        elif len(observed[key]) != 1 or any(candidate != identity for _, candidate in candidates):
            status = "KICKOFF_REVIEW"
        elif m0:
            status = "CONFIRMED_M0"
        else:
            status = "CONFIRMED_NATIVE_OUTSIDE_M0"
            corroborated_without_m0 += 1
        totals[status] += 1
        by_league[key[0]][status] += 1
        by_role[row["role"]][status] += 1
        distinct[status].add(key)
        if verdicts is not None:
            verdicts.append((key, status, conflicts))
    return {
        "occurrences": len(occurrences), "distinct_native_keys": len(observed),
        "status_counts": dict(totals), "distinct_keys_by_status": {k: len(v) for k, v in distinct.items()},
        "by_league": {k: dict(v) for k, v in by_league.items()},
        "by_role": {k: dict(v) for k, v in by_role.items()},
        "unresolved_by_previous_m0_identity_rule": m0_unresolved,
        "newly_corroborated_by_existing_native_metadata": corroborated_without_m0,
    }


def recorded_inventory(private, m0, saved=None):
    """Reuse the original ID-only export when it is still the latest local export."""
    if saved is None:
        try:
            saved = owner_export.latest_inventory(private)
        except ValueError as exc:
            if str(exc) != "INVENTORY_MISSING":
                raise
            return None
    if saved.get("observed_at_utc") != BASELINE_OBSERVED_UTC:
        return None
    entry = saved["consumers"]["R13"]
    records = entry["records"]
    cohort.need(saved["schema"] == "KB3_T16_4_USERLAND_INVENTORY_V1"
                and saved["m0_snapshot_sha256"] == REPLAY_SNAPSHOT_SHA256
                and saved["admission_proof"] is False
                and entry["status"] == "OBSERVED_ID_ONLY" and len(records) == 806
                and len({(r["league"], r["native_match_id"]) for r in records}) == 302,
                "R13_RECORDED_INVENTORY_SCOPE")
    unresolved = set()
    index = dict(m0)
    for position, row in enumerate(records):
        key, value = fixture(*(row[k] for k in IDENTITY_FIELDS))
        cohort.need(set(row) == owner_export.FIELDS and row["role"] in owner_export.ROLES
                    and cohort.digest(row["freeze_sha256"]) and (row["scope_sha256"] is None
                                                                 or cohort.digest(row["scope_sha256"])),
                    "R13_RECORDED_INVENTORY_ROW")
        original = index.get(key)
        expected = ("UNRESOLVED" if not original or original[:2] != value[:2]
                    else "EXACT" if original == value else "EXACT_ID_SIDES_KICKOFF_DRIFT")
        cohort.need(row["crosswalk"] == expected, "R13_RECORDED_INVENTORY_DRIFT")
        if expected == "UNRESOLVED":
            cohort.need(row["canonical_m0"] is None, "R13_RECORDED_INVENTORY_ROW")
            unresolved.add(position)
    cohort.need(len(unresolved) == 456, "R13_RECORDED_COUNT_DRIFT")
    return records, [row for pos, row in enumerate(records) if pos in unresolved]


def retained_export(private):
    """Find the exact retained observation even when a newer export exists."""
    saved = None
    for path in sorted(private.glob("t16-4-inventory-20261228T*Z.json")):
        if not owner_export.NAME.fullmatch(path.name):
            continue
        cohort.need(inventory.local_path(path, private).is_file()
                    and path.stat().st_mode & 0o077 == 0
                    and 0 < path.stat().st_size <= 16 * 1024 * 1024, "R13_RETAINED_EXPORT_SCOPE")
        raw = path.read_bytes()
        entry = attestation.read_json(raw)
        if entry.get("observed_at_utc") == BASELINE_OBSERVED_UTC:
            cohort.need(raw == path.read_bytes() and (saved is None or entry == saved),
                        "R13_RETAINED_EXPORT_CHANGED_OR_AMBIGUOUS")
            saved = entry
    cohort.need(saved is not None, "R13_RETAINED_EXPORT_MISSING")
    return saved


def coverage_delta(baseline, latest):
    """Aggregate transitions both by occurrence and by native key, without IDs."""
    by_league, keys = defaultdict(Counter), defaultdict(lambda: defaultdict(set))
    for (key, old, _), (current_key, new, conflicts) in zip(baseline, latest, strict=True):
        cohort.need(key == current_key, "R13_VERDICT_KEY_DRIFT")
        before, after = old in CONFIRMED, new in CONFIRMED
        categories = {"baseline_confirmed" if before else "baseline_unresolved",
                      "confirmed" if after else "unresolved", *conflicts}
        if before != after:
            categories.add("lost_to_conflict" if before else "newly_confirmed")
        if new == "NO_EXISTING_METADATA":
            categories.add("no_existing_metadata")
        for scope in (key[0], "ALL"):
            by_league[scope].update(categories)
            for category in categories:
                keys[scope][category].add(key)
    output = {}
    for scope, totals in by_league.items():
        counts = {category: len(group) for category, group in keys[scope].items()}
        for category in ("baseline_confirmed", "baseline_unresolved", "confirmed", "unresolved",
                         "newly_confirmed", "lost_to_conflict", "no_existing_metadata",
                         "LEAGUE_CONFLICT", "SIDE_CONFLICT", "KICKOFF_REVIEW"):
            totals.setdefault(category, 0)
            counts.setdefault(category, 0)
        for tally in (totals, counts):
            tally["net_confirmed"] = tally["newly_confirmed"] - tally["lost_to_conflict"]
        output[scope] = {"occurrences": dict(totals), "unique_matches": counts}
    return output


def t04_identities(path, wanted):
    pin = retained.T04_SHA256
    tables = ("finished_fixture_index", "observations")
    columns = retained.T04_COLUMNS
    cohort.need(path.is_file() and not path.is_symlink() and cohort.hashfile(path) == pin,
                "R13_T04_CATALOG_PIN")
    args = sorted(cohort.LEAGUES) + sorted(wanted)
    marks = lambda n: ",".join("?" for _ in range(n))
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        db.set_authorizer(lambda action, name, column, _db, _source: sqlite3.SQLITE_OK
                          if action == sqlite3.SQLITE_SELECT or (
                              action == sqlite3.SQLITE_READ and name in tables and column in columns)
                          else sqlite3.SQLITE_DENY)
        rows = {fixture(*row) for table in tables for row in db.execute(
            f"SELECT {','.join(columns)} FROM {table} "
            f"WHERE scope IN ({marks(len(cohort.LEAGUES))}) AND match_id IN ({marks(len(wanted))})",
            args)}
    cohort.need(cohort.hashfile(path) == pin, "R13_T04_CATALOG_CHANGED")
    return rows


def add_witnesses(catalogs, name, rows, wanted):
    known = {row for catalog in catalogs.values() for row in catalog}
    fresh = {row for row in rows if row[0][1] in wanted} - known
    catalogs[name] = fresh
    return len(fresh)


def retained_report(private, catalogs, pins, *, review_input=None):
    config = attestation.read_json(inventory.local_path(private / "A89_P0_CONFIG.json",
                                                        private).read_bytes())
    records, _ = recorded_inventory(private, catalogs["M0_720"], retained_export(private))
    a7_raw, a7 = retained.verified_a7(private, config, A7_SHA256)
    original, step17, baseline = [], [], []
    reconcile(records, {"M0_720": catalogs["M0_720"]}, verdicts=original)
    reconcile(records, catalogs, verdicts=step17)
    catalogs["A7_R13"] = a7_projection(a7)
    pins["A7_R13"] = A7_SHA256
    reconcile(records, catalogs, verdicts=baseline)
    initial = coverage_delta(original, baseline)
    step = coverage_delta(original, step17)["ALL"]["occurrences"]
    total = initial["ALL"]
    cohort.need((total["occurrences"]["baseline_confirmed"], step["confirmed"],
                 total["occurrences"]["confirmed"], total["unique_matches"]["unresolved"],
                 total["unique_matches"]["newly_confirmed"]) == (350, 361, 429, 141, 29)
                and {s: (v["occurrences"]["confirmed"], v["occurrences"]["unresolved"])
                     for s, v in initial.items() if s != "ALL"} == BASELINE_BY_LEAGUE,
                "R13_RETAINED_429_BASELINE_DRIFT")
    wanted = {key[1] for key, _, _ in baseline}
    if review_input is None:
        archive, receipt = retained.archive_identities(private, a7_raw, fixture)
    else:
        archive, receipt = retained.archive_identities(private, a7_raw, fixture,
                                                        evidence=review_input["archive"])
        review_input["catalogs"] = dict(catalogs, R13_249=archive)
    sources = {"R13_249": dict(receipt, status="VERIFIED",
                               new_witnesses=add_witnesses(catalogs, "R13_249", archive, wanted))}
    path = private / "laliga-counts-source-v1.sqlite"
    if path.exists() or path.is_symlink():
        try:
            rows = t04_identities(path, wanted)
        except (ValueError, sqlite3.Error, OSError):
            sources["T04"] = {"status": "REJECTED_LOCAL_SNAPSHOT"}
        else:
            pins["T04"] = retained.T04_SHA256
            if review_input is not None:
                review_input["catalogs"]["T04"] = rows
            sources["T04"] = {"status": "VERIFIED",
                              "new_witnesses": add_witnesses(catalogs, "T04", rows, wanted)}
    else:
        sources["T04"] = {"status": "NO_LOCAL_SNAPSHOT"}
    try:
        if review_input is None:
            rows, cache = retained.cache_sources(private, config, wanted, fixture)
        else:
            rows, cache = retained.cache_sources(private, config, wanted, fixture,
                                                  evidence=review_input["cache"],
                                                  before=review_input["cache_before"])
            review_input["catalogs"]["STEP17_R13_CACHE"] = rows
    except retained.SOURCE_ERRORS:
        sources["STEP17_R13_CACHE"] = {"status": "LOCAL_CACHE_INPUT_UNAVAILABLE_OR_INVALID"}
    else:
        sources["STEP17_R13_CACHE"] = dict(
            cache, new_witnesses=add_witnesses(catalogs, "STEP17_R13_CACHE", rows, wanted))
    latest = []
    report = reconcile(records, catalogs, compare_leagues=True, verdicts=latest)
    if review_input is not None:
        review_input["records"] = [row for row, (_, status, _) in zip(records, latest, strict=True)
                                   if status == "KICKOFF_REVIEW"]
        review_input["a7"] = a7
    return {"schema": "KB3_T16_4_R13_METADATA_RECONCILIATION_V2",
            "mode": "RETAINED_OWNER_EXPORT", "owner_observed_at_utc": BASELINE_OBSERVED_UTC,
            "catalog_pins": pins, "sources": sources, "a7_reuse_recounted": 0,
            "delta_against_429_377": coverage_delta(baseline, latest),
            "complete_consumer_coverage": False, **report}


def offline_audit(event, _args):
    if event.startswith("socket.") or event in {"subprocess.Popen", "os.system", "os.exec",
                                                 "os.posix_spawn"}:
        raise ValueError("R13_OFFLINE_ONLY")


def pinned_catalogs():
    return ({
            "M0_720": sqlite_identities(ROOT / DB_PATH, REPLAY_SNAPSHOT_SHA256, "forecasts",
                                       IDENTITY_FIELDS),
            "STEP17_XG": sqlite_identities(ROOT / XG_PATH, XG_SHA256, "observed_native_xg",
                                         ("country", "provider_match_id", "home_team_id",
                                          "away_team_id", "kickoff_utc")),
        }, {"M0_720": REPLAY_SNAPSHOT_SHA256, "STEP17_XG": XG_SHA256})


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private-root", type=Path, default=Path.home() / "KB3/private")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--retained-806", action="store_true", help="Replay the exact owner baseline")
    mode.add_argument("--a7-cohort", type=Path, help="Legacy projection with an explicit input path")
    args = parser.parse_args(argv)
    try:
        private = args.private_root.resolve(strict=True)
        cohort.need(private == args.private_root and private.name == "private"
                    and private.parent.name == "KB3", "R13_PRIVATE_ROOT")
        catalogs, pins = pinned_catalogs()
        if args.retained_806:
            sys.addaudithook(offline_audit)
            print(json.dumps(retained_report(private, catalogs, pins), sort_keys=True))
            return 0
        if args.a7_cohort:
            path = inventory.local_path(args.a7_cohort, private)
            catalogs["A7_R13"] = a7_identities(path)
            pins["A7_R13"] = A7_SHA256
        baseline = recorded_inventory(private, catalogs["M0_720"])
        if baseline:
            records, unresolved = baseline
            original_456 = reconcile(unresolved, catalogs)
            mode = "RETAINED_OWNER_EXPORT"
        else:
            records = inventory.r13_projection(private)
            original_456 = None
            mode = "CURRENT_R13_PROJECTION"
        print(json.dumps({"schema": "KB3_T16_4_R13_METADATA_RECONCILIATION_V1",
                          "mode": mode, "original_456": original_456,
                          "snapshot_sha256": cohort.sha(records), "catalog_pins": pins,
                          "catalog_sizes": {k: len(v) for k, v in catalogs.items()},
                          "complete_consumer_coverage": False, "admission_proof": False,
                          **reconcile(records, catalogs)}, sort_keys=True))
    except (*retained.SOURCE_ERRORS, sqlite3.Error, ImportError) as exc:
        reason = str(exc)
        code = reason if re.fullmatch(r"[A-Z][A-Z0-9_]{2,80}", reason) else type(exc).__name__
        print("R13_METADATA_RECONCILIATION_BLOCKED", code)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
