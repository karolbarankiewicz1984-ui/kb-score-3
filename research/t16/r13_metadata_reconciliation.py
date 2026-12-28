"""Reconcile R13 fixture occurrences using existing, verified identity metadata."""

import argparse
from collections import Counter, defaultdict
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3

from research.t16 import forward_cohort_guard as cohort
from research.t16 import owner_attestation as attestation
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


def fixture(league, native, home, away, kickoff):
    cohort.need(league in cohort.LEAGUES
                and MATCH_ID.fullmatch(native) and TEAM_ID.fullmatch(home)
                and TEAM_ID.fullmatch(away) and home != away, "R13_IDENTITY_SCOPE")
    return (league, native), (home, away, cohort.utc(kickoff))


def sqlite_identities(path, pin, table, columns):
    cohort.need(path.is_file() and not path.is_symlink() and cohort.hashfile(path) == pin,
                "R13_CATALOG_PIN")
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        db.set_authorizer(lambda action, name, column, _db, _source: sqlite3.SQLITE_OK
                          if action == sqlite3.SQLITE_SELECT or (
                              action == sqlite3.SQLITE_READ and name == table and column in columns)
                          else sqlite3.SQLITE_DENY)
        rows = [fixture(*row) for row in db.execute(f"SELECT {','.join(columns)} FROM {table}")]
    cohort.need(cohort.hashfile(path) == pin, "R13_CATALOG_CHANGED")
    return rows


def a7_identities(path):
    body = attestation.read_json(path.read_bytes())
    # Canonical serialization identical to the existing count ledger.
    cohort.need(cohort.sha(body) == A7_SHA256, "R13_A7_COHORT_PIN")
    rows = [fixture(*(r[k] for k in ("scope", "match_id", "home_id", "away_id", "kickoff_utc")))
            for partition in body["split"].values() for r in partition]
    cohort.need(len(rows) == len({key for key, _ in rows}) == 7329, "R13_A7_COHORT_SCOPE")
    return rows


def reconcile(records, catalogs):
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
    totals, by_league, by_role = Counter(), defaultdict(Counter), defaultdict(Counter)
    distinct = defaultdict(set)
    m0_unresolved, corroborated_without_m0 = 0, 0
    for row, key, identity in occurrences:
        candidates = index.get(key, ())
        m0 = [candidate for source, candidate in candidates if source == "M0_720"]
        exact = any(candidate == identity for _, candidate in candidates)
        lacked_m0 = not any(candidate[:2] == identity[:2] for candidate in m0)
        m0_unresolved += lacked_m0
        if any(candidate[:2] != identity[:2] for candidate in observed[key]) or any(
                candidate[:2] != identity[:2] for _, candidate in candidates):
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
    return {
        "occurrences": len(occurrences), "distinct_native_keys": len(observed),
        "status_counts": dict(totals), "distinct_keys_by_status": {k: len(v) for k, v in distinct.items()},
        "by_league": {k: dict(v) for k, v in by_league.items()},
        "by_role": {k: dict(v) for k, v in by_role.items()},
        "unresolved_by_previous_m0_identity_rule": m0_unresolved,
        "newly_corroborated_by_existing_native_metadata": corroborated_without_m0,
    }


def recorded_inventory(private, m0):
    """Reuse the original ID-only export when it is still the latest local export."""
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


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private-root", type=Path, default=Path.home() / "KB3/private")
    parser.add_argument("--a7-cohort", type=Path, help="Existing exact R13 A7 input below private root")
    args = parser.parse_args(argv)
    try:
        private = args.private_root.resolve(strict=True)
        cohort.need(private == args.private_root and private.name == "private"
                    and private.parent.name == "KB3", "R13_PRIVATE_ROOT")
        catalogs = {
            "M0_720": sqlite_identities(ROOT / DB_PATH, REPLAY_SNAPSHOT_SHA256, "forecasts",
                                       IDENTITY_FIELDS),
            "STEP17_XG": sqlite_identities(ROOT / XG_PATH, XG_SHA256, "observed_native_xg",
                                         ("country", "provider_match_id", "home_team_id",
                                          "away_team_id", "kickoff_utc")),
        }
        pins = {"M0_720": REPLAY_SNAPSHOT_SHA256, "STEP17_XG": XG_SHA256}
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
    except (ValueError, KeyError, TypeError, OSError, sqlite3.Error) as exc:
        reason = str(exc)
        code = reason if re.fullmatch(r"[A-Z][A-Z0-9_]{2,80}", reason) else type(exc).__name__
        print("R13_METADATA_RECONCILIATION_BLOCKED", code)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
