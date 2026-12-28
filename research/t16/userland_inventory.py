"""Export an ID-only projection of the already deployed P0 and R13 local stores."""

import argparse
from collections import Counter
from contextlib import closing
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import sqlite3
import sys

from research.t16 import forward_cohort_guard as cohort
from research.t16 import owner_attestation as attestation
from research.t16.shifted_kickoff_append import DB_PATH, ROOT
from src.kb3_p2_count_ledger import APPLICATION_ID
from src.kb3_p2_count_research import digest as count_digest
from src.kb3_p2_native_forward import ORIGIN


def local_path(path, root):
    resolved = path.resolve(strict=True)
    cohort.need(resolved.is_relative_to(root) and resolved == path, "PRIVATE_INVENTORY_PATH")
    return resolved


def identity(row, role, freeze_id, anchor=None):
    league, native = row["scope"], row["match_id"]
    cohort.need(league in cohort.LEAGUES and isinstance(native, str) and native.startswith("m_")
                and all(isinstance(row[k], str) and row[k].startswith("t_") for k in ("home_id", "away_id"))
                and row["home_id"] != row["away_id"], "INVENTORY_FIXTURE_SCOPE")
    cohort.utc(row["kickoff_utc"])
    cohort.need(cohort.digest(freeze_id) and (anchor is None or cohort.digest(anchor)), "INVENTORY_PROVENANCE_PIN")
    return {"league": league, "native_match_id": native, "home_team_id": row["home_id"],
            "away_team_id": row["away_id"], "kickoff_utc": row["kickoff_utc"],
            "role": role, "freeze_sha256": freeze_id, "scope_sha256": anchor}


def p0_projection(private, *, allow_configured_p0_state=False):
    # The owner config is still read only from the canonical private root.
    # An external P0 state is allowed only with an explicit opt-in, under the
    # standard KB3 root, and only at the exact absolute configured path.
    config_path = local_path(private / "A89_P0_CONFIG.json", private)
    config_raw = config_path.read_bytes()
    config = attestation.read_json(config_raw)
    configured = Path(config["state"]).expanduser()
    cohort.need(configured.is_absolute(), "P0_STATE_ABSOLUTE_REQUIRED")
    scope = private
    if not configured.is_relative_to(private):
        kb3 = private.parent
        cohort.need(allow_configured_p0_state and private.name == "private"
                    and kb3.name == "KB3", "PRIVATE_INVENTORY_PATH")
        scope = kb3
    state = local_path(configured, scope)
    cohort.need(state != scope and state != private and state.is_dir()
                and not state.is_relative_to(ROOT.resolve()), "P0_STATE_SCOPE")
    # Descendant reads are limited to this state, never the wider KB3 root.
    models = local_path(state / "models", state)
    cohort.need(models.is_dir(), "P0_STATE_SCOPE")
    dbs = tuple(sorted(models.glob("*/native.sqlite")))
    cohort.need(bool(dbs), "P0_LEDGER_MISSING")
    records = []
    for path in dbs:
        db_path = local_path(path, models)
        cohort.need(db_path.is_file(), "P0_LEDGER_SCOPE")
        model = db_path.parent.name
        cohort.need(cohort.digest(model), "P0_LEDGER_MODEL_PIN")
        # A normal read-only SQLite transaction sees the live WAL when present.
        with closing(sqlite3.connect(db_path.as_uri() + "?mode=ro", uri=True, timeout=1)) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("BEGIN")
            cohort.need(db.execute("PRAGMA application_id").fetchone()[0] == APPLICATION_ID and
                        db.execute("SELECT origin FROM ledger_metadata").fetchall() == [(ORIGIN,)],
                        "P0_LEDGER_SCOPE")
            safe = {"freezes": {"sha256", "body"}, "settlements": {"freeze_sha256"}}
            def authorize(action, table, column, _db, _source):
                allowed = action == sqlite3.SQLITE_SELECT or (
                    action == sqlite3.SQLITE_READ and column in safe.get(table, ())
                )
                return sqlite3.SQLITE_OK if allowed else sqlite3.SQLITE_DENY

            db.set_authorizer(authorize)
            freezes = db.execute("SELECT sha256,body FROM freezes ORDER BY sha256").fetchall()
            settled = {row[0] for row in db.execute("SELECT freeze_sha256 FROM settlements")}
            cohort.need(settled <= {row[0] for row in freezes}, "P0_ORPHAN_SETTLEMENT")
        for pin, raw in freezes:
            body = attestation.read_json(raw)
            cohort.need(body["schema"] == "kb3-p2-count-freeze-v1" and body["origin"] == ORIGIN
                        and body["research_only"] is True and body["market"]["market_version"] == model
                        and body["freeze_sha256"] == pin == count_digest({
                            k: v for k, v in body.items() if k != "freeze_sha256"}),
                        "P0_FREEZE_INVENTORY_DRIFT")
            role = "SETTLED" if pin in settled else "FROZEN"
            records.append(identity(body["fixture"], role, pin, body["training_input_sha256"]))
    cohort.need(local_path(private / "A89_P0_CONFIG.json", private) == config_path
                and config_path.read_bytes() == config_raw
                and local_path(state, scope) == state
                and local_path(state / "models", state) == models
                and tuple(sorted(models.glob("*/native.sqlite"))) == dbs,
                "P0_INVENTORY_CHANGED_RETRY")
    return records


def r13_files(state):
    files = sorted((state / "frozen").glob("*.json")) + sorted((state / "settled").glob("*.json"))
    seen = {}
    for path in files:
        s = local_path(path, state).stat()
        seen[path] = (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns)
    return seen


def r13_projection(private):
    state = local_path(private / "r13-shadow-v1", private)
    for folder in ("frozen", "settled"):
        cohort.need(local_path(state / folder, state).is_dir(), "R13_INVENTORY_PATH")
    first = r13_files(state)
    frozen = [p for p in first if p.parent.name == "frozen"]
    settled = {p.stem for p in first if p.parent.name == "settled"}
    cohort.need(bool(frozen) and settled <= {p.stem for p in frozen}, "R13_INVENTORY_CHANGED_RETRY")
    records = []
    for path in frozen:
        row = attestation.read_json(path.read_bytes())
        body = row["snapshot"]
        pin = row["snapshot_sha256"]
        fixture = body["fixture"]
        slot = count_digest([fixture["scope"], fixture["match_id"], body["market"]["target"]])
        captured, hosted, kickoff = map(cohort.utc,
            (body["captured_at_utc"], row["host"]["created_at_utc"], fixture["kickoff_utc"]))
        cohort.need(body["schema"] == "kb3-r13-shadow-freeze-v1" and body["research_only"] is True
                    and pin == count_digest(body) == row["host"]["payload_sha256"]
                    and path.stem == slot and captured <= hosted < kickoff - timedelta(minutes=90),
                    "R13_FREEZE_INVENTORY_DRIFT")
        role = "SETTLED" if path.stem in settled else "FROZEN"
        records.append(identity(fixture, role, pin, body["train_ids_sha256"]))
        for team in body["history"]:
            for item in team:
                records.append(identity(item["fixture"], "HISTORY_FEATURE", pin, body["train_ids_sha256"]))
    cohort.need(first == r13_files(state), "R13_INVENTORY_CHANGED_RETRY")
    return records


def match_m0(records, rows):
    lookup = {(r["league"], r["native_match_id"]): r for r in rows}
    for record in records:
        row = lookup.get((record["league"], record["native_match_id"]))
        equal = row and all(record[k] == row[k] for k in ("home_team_id", "away_team_id"))
        record["canonical_m0"] = ({k: row[k] for k in ("source", "league", "season",
                                  "native_match_id", "forecast_id")} if equal else None)
        record["crosswalk"] = ("UNRESOLVED" if not equal else "EXACT"
                               if cohort.utc(record["kickoff_utc"]) == cohort.utc(row["kickoff_utc"])
                               else "EXACT_ID_SIDES_KICKOFF_DRIFT")
    return sorted(records, key=cohort.sha)


def report(private, m0_db, *, allow_configured_p0_state=False):
    started = datetime.now(timezone.utc)
    pin = cohort.hashfile(m0_db)
    with closing(sqlite3.connect(m0_db.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        rows = cohort.read_rows(db)
    cohort.need(pin == cohort.hashfile(m0_db), "M0_INVENTORY_SNAPSHOT_CHANGED")
    entries = {}
    for consumer, project in (("P0", lambda p: p0_projection(
            p, allow_configured_p0_state=allow_configured_p0_state)), ("R13", r13_projection)):
        try:
            records = match_m0(project(private), rows)
            entries[consumer] = {"status": "OBSERVED_ID_ONLY", "records": records,
                                 "by_role": dict(Counter(r["role"] for r in records)),
                                 "by_crosswalk": dict(Counter(r["crosswalk"] for r in records))}
        except (ValueError, KeyError, TypeError, OSError, sqlite3.Error) as exc:
            reason = str(exc)
            entries[consumer] = {"status": "UNAVAILABLE", "reason": (
                reason if reason.isascii() and reason.replace("_", "").isalpha() and reason.isupper()
                else type(exc).__name__)}
    return {"schema": "KB3_T16_4_USERLAND_INVENTORY_V1", "started_at_utc": started.isoformat(),
            "observed_at_utc": datetime.now(timezone.utc).isoformat(), "m0_snapshot_sha256": pin,
            "consumers": entries, "complete_consumer_coverage": False, "admission_proof": False}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private-root", type=Path, default=Path.home() / "KB3/private")
    parser.add_argument("--m0-db", type=Path, default=ROOT / DB_PATH)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--allow-configured-p0-state", action="store_true",
                        help="Allow only the exact P0 state from owner config under KB3, outside private")
    args = parser.parse_args(argv)
    try:
        private = args.private_root.resolve(strict=True)
        output = args.output.resolve()
        cohort.need(output.parent == private and not args.output.is_symlink()
                    and output.name.startswith("t16-4-inventory-") and output.suffix == ".json",
                    "INVENTORY_OUTPUT_SCOPE")
        result = report(private, args.m0_db,
                        allow_configured_p0_state=args.allow_configured_p0_state)
        with os.fdopen(os.open(output, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as out:
            json.dump(result, out, sort_keys=True, indent=2)
            out.write("\n")
        print(json.dumps({name: {k: v for k, v in item.items() if k != "records"}
                          for name, item in result["consumers"].items()}, sort_keys=True))
        return 0 if all(item["status"] == "OBSERVED_ID_ONLY" for item in result["consumers"].values()) else 2
    except (ValueError, KeyError, TypeError, OSError, sqlite3.Error):
        print("USERLAND_INVENTORY_BLOCKED", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
