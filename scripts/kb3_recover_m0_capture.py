"""Verify the original failed run offline. No production writes or provider calls."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
import subprocess
import tempfile
from zipfile import ZipFile

from scripts.audit_kb3_step01_encrypted_backup import PUBLIC, seal_sqlite
from scripts.kb3_catboost_v3_three_league_archive_preflight import (
    SQLITE_MEMBER, inspect_archive, require,
)
from scripts.step14_m0_postmatch_real import verify_original_forecasts
from src.kb3_storage import checked_copy, file_hash, row_inventory, verify_database

DAY = "2026-12-15"
ZIP_SHA = "71c0cb1f901664b59a57fed2587a6d035e1ed5dc7857424ca382a3828e18e0d4"
BASE_SHA = "04625af866bf3ec973c84c96931c0612f53c68f07f3cff4fd54af908578b1483"
BASE = Path("data") / SQLITE_MEMBER
RUN_HEAD = "e555ddcc3a613e0f5a9ef2d5abb99b201d97eab8"
LEDGER_SHA = "a404b59e348a613e11dacf784796232e15f4da8caa8b85aec537f627ac427a75"


def verify_extension(base, recovered):
    from collections import Counter
    with closing(sqlite3.connect(base.resolve().as_uri() + "?mode=ro", uri=True)) as old, \
         closing(sqlite3.connect(recovered.resolve().as_uri() + "?mode=ro", uri=True)) as new:
        verify_database(old)
        verify_database(new)
        schema, before = row_inventory(old)
        current, after = row_inventory(new)
        require(schema == current, "M0_SCHEMA_DRIFT")
        for table, rows in before.items():
            if table != "sqlite_sequence":
                require(not (Counter(rows) - Counter(after[table])), "M0_PRIOR_ROWS_CHANGED")
        require(not after["predictions"], "UNEXPECTED_PREDICTIONS")
        return {k: len(after[k]) for k in (
            "m0_forward_feature_records", "m0_shadow_1x2_forecasts", "m0_shadow_1x2_settlements")}


def recover(archive, directory, sealed=None, base=BASE):
    require(file_hash(archive) == ZIP_SHA and file_hash(base) == BASE_SHA, "RECOVERY_PIN_DRIFT")
    proof = inspect_archive(
        archive.read_bytes(), artifact_id=16833475351, artifact_created_at_utc="2026-12-15T01:40:42Z",
        artifact_sha256="sha256:" + ZIP_SHA, day=DAY,
        contract=json.loads(Path("contracts/kb3_catboost_asof_v3.json").read_bytes()))
    directory.mkdir(mode=0o700, exist_ok=False)
    recovered = directory / "kb3_forward_m0.sqlite"
    forecasts = directory / "forecasts"
    with ZipFile(archive) as z:
        require(z.testzip() is None, "ZIP_CRC_FAILURE")
        recovered.write_bytes(z.read(SQLITE_MEMBER))
        require(file_hash(recovered) == LEDGER_SHA, "RECOVERED_LEDGER_DRIFT")
        # Retain exactly the existing capture evidence for offline reconciliation.
        day = directory / DAY
        day.mkdir()
        for filename in ("THREE_LEAGUE_DAILY_SOURCE.enc", "THREE_LEAGUE_DAILY_SOURCE.manifest.json",
                         "THREE_LEAGUE_DAILY_RECEIPT.json", "M0_CAPTURE_LEDGER.sqlite"):
            member = f"pit_sidecar/pitchapi_three_league_daily/{DAY}/{filename}"
            if filename == "M0_CAPTURE_LEDGER.sqlite" and member not in z.namelist():
                require(proof["sqlite_ledger_sha256_verified"], "CAPTURE_DIGEST_UNAVAILABLE")
                continue
            (day / filename).write_bytes(z.read(member))
        for name in z.namelist():
            if re.fullmatch(r"forecasts/m0_shadow_1x2/\d{4}-\d\d-\d\d/FROZEN_M0_SHADOW_1X2.json", name):
                path = forecasts / Path(name).parent.name / Path(name).name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(z.read(name))
    counts = verify_extension(base, recovered)
    verify_original_forecasts(recovered, forecasts)
    compact = directory / "compact.sqlite"
    restored = directory / "restore.sqlite"
    checked_copy(recovered, compact, compact=True)
    checked_copy(recovered, restored)
    with closing(sqlite3.connect(restored)) as db:
        try:
            db.execute("UPDATE m0_shadow_1x2_forecasts SET forecast_id=forecast_id")
        except sqlite3.IntegrityError:
            db.rollback()
        else:
            raise ValueError("IMMUTABILITY_NOT_ENFORCED")
    if sealed:
        seal_sqlite(recovered, sealed, PUBLIC, SQLITE_MEMBER, "M0_3L_16833475351")
    return dict(counts, sha256=file_hash(recovered), original=recovered.stat().st_size,
                compact=compact.stat().st_size, day_rows=proof["sample_payload_sha256_verified"],
                restore_verified=True, previous_rows_preserved=True, switched=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--sealed", type=Path)
    parser.add_argument("--keep-private", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        target = args.keep_private or Path(tmp) / "recovery"
        require(not target.resolve().is_relative_to(Path(__file__).resolve().parents[1]),
                "RECOVERY_OUTSIDE_REPO_REQUIRED")
        base = BASE
        if not base.exists() or file_hash(base) != BASE_SHA:
            base = Path(tmp) / "pinned.sqlite"
            with base.open("xb") as stream:
                subprocess.run(["git", "show", RUN_HEAD + ":" + BASE.as_posix()],
                               stdout=stream, check=True)
        print(json.dumps(recover(args.archive, target, args.sealed, base), sort_keys=True))
