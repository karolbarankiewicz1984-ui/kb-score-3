"""PrivateArchiveStore adapter for the two existing three-league writers.

The manifest is the only mutable pointer. Creating it for the first time is
a separate owner migration. A missing credential never means 'start empty'.
"""
import argparse
import json
import os
from pathlib import Path
import tempfile

from src.kb3_private_archive_store import PrivateArchiveStore
from src.kb3_storage import file_hash
from scripts.kb3_recover_m0_capture import BASE, LEDGER_SHA, verify_extension
from scripts.step14_m0_postmatch_real import verify_original_forecasts

POINTER = BASE.with_suffix(".manifest.json")
FORECASTS = Path("data/forecasts/m0_shadow_1x2")


def stage(store, database, pointer, operation, forecasts=FORECASTS, *, reconciliation=None):
    meta = json.loads(pointer.read_bytes()) if pointer.exists() else None
    if operation == "prepare":
        if meta is None:
            raise ValueError("MISSING_SQLITE_POINTER")
        with tempfile.TemporaryDirectory(dir=database.parent) as tmp:
            candidate = Path(tmp) / "materialized.sqlite"
            store.restore_sqlite(meta, candidate)
            verify_original_forecasts(candidate, forecasts)
            os.replace(candidate, database)
        return
    if (operation == "seed") != (meta is None):
        raise ValueError("UNEXPECTED_SQLITE_POINTER")
    verify_original_forecasts(database, forecasts)
    with tempfile.TemporaryDirectory(dir=pointer.parent) as tmp:
        if meta:
            previous = Path(tmp) / "previous.sqlite"
            store.restore_sqlite(meta, previous)
            verify_extension(previous, database)
        else:
            verify_extension(BASE, database)
        updated = store.write_sqlite(database, storage_authorized=True)
        if file_hash(database) != updated["sha256"]:
            raise ValueError("SQLITE_CHANGED_DURING_READBACK")
        provenance = meta.get("reconciliation") if meta else reconciliation
        if provenance is not None:
            updated["reconciliation"] = provenance
        new = Path(tmp) / "manifest.json"
        new.write_text(json.dumps(updated, sort_keys=True, indent=2) + "\n")
        os.replace(new, pointer)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("seed", "prepare", "save"))
    parser.add_argument("--recovered", type=Path)
    parser.add_argument("--capture-zip", type=Path, help="already downloaded ZIP, used only to verify and preserve evidence")
    parser.add_argument("--reconcile-only", action="store_true", help="verify the two states offline before seed")
    args = parser.parse_args()
    if (args.capture_zip and args.operation != "seed") or (args.reconcile_only and not args.capture_zip):
        parser.error("Capture reconciliation requires seed and the local ZIP")
    if not args.reconcile_only and os.getenv("KB3_M0_PRIVATE_STORAGE_AUTHORIZED") != "true":
        parser.error("PRIVATE_ARCHIVE_STORAGE_NOT_AUTHORIZED")
    if (args.operation == "seed") != bool(args.recovered):
        parser.error("Only seed requires --recovered")
    if args.recovered and file_hash(args.recovered) != LEDGER_SHA:
        parser.error("EXPECTED_ORIGINAL_RECOVERED_SQLITE")
    store = None if args.reconcile_only else PrivateArchiveStore(os.getenv("KB3_M0_PRIVATE_TOKEN"))
    if args.capture_zip:
        from scripts.kb3_reconcile_m0_capture import reconcile
        if POINTER.exists():
            parser.error("UNEXPECTED_SQLITE_POINTER")
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            merged = directory / "reconciled.sqlite"
            provenance = reconcile(args.recovered, args.capture_zip, merged)
            sha = file_hash(merged)
            if args.reconcile_only:
                print(json.dumps({**provenance, "sha256": sha, "status": "RECONCILE_PASS"}, sort_keys=True))
                return
            stage(store, merged, POINTER, "seed", reconciliation=provenance)
            # write_sqlite already verified the full remote readback. The
            # activation runner separately exercises the normal prepare path.
            print(json.dumps({**provenance, "sha256": sha, "status": "SEED_READBACK_PASS"}, sort_keys=True))
        return
    stage(store, args.recovered or BASE, POINTER, args.operation)


if __name__ == "__main__":
    main()
