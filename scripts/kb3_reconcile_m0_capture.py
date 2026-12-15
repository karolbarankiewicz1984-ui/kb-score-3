"""Reconcile the pinned Android recovery with the later three-league postmatch."""
from collections import Counter
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sqlite3
import tempfile
from zipfile import ZipFile

from scripts.kb3_catboost_v3_three_league_archive_preflight import read_member, require
from scripts.kb3_recover_m0_capture import BASE, DAY, LEDGER_SHA, ZIP_SHA
from scripts.step14_m0_postmatch_real import SCHEMA as POSTMATCH_SCHEMA, verify_original_forecasts
from src.kb3_m0_live_settlement_calibration import SCHEMA as SETTLEMENT_SCHEMA
from src.kb3_pit_ledger import canonical
from src.kb3_storage import checked_copy, file_hash, row_inventory, verify_database

POSTMATCH = Path("data/pit_sidecar/m0_postmatch/2026-12-15/run-161610766845")
MAIN_LEDGER_SHA = "8f28216dcba43b05118f57a9cf354e38f7a689527786eb8e56886b3fb817a3d9"
SETTLEMENTS = "m0_shadow_1x2_settlements"
FORECASTS = Path("data/forecasts/m0_shadow_1x2")
CAPTURE = Path("data/pit_sidecar/pitchapi_three_league_daily") / DAY
REPORT = "FROZEN_M0_SHADOW_1X2.json"
SOURCE_FILES = ("THREE_LEAGUE_DAILY_RECEIPT.json", "THREE_LEAGUE_DAILY_SOURCE.manifest.json",
                "THREE_LEAGUE_DAILY_SOURCE.enc")


def readonly(path):
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)


def postmatch_rows(main_db, evidence):
    path = evidence / "M0_POSTMATCH_AND_CALIBRATION_REVIEW.json"
    receipt = json.loads(path.read_bytes())
    claimed = receipt.pop("receipt_sha256")
    require(sha256(canonical(receipt)).hexdigest() == claimed
            and receipt["schema"] == POSTMATCH_SCHEMA
            and receipt["persistent_sqlite_after_sha256"] == file_hash(main_db) == MAIN_LEDGER_SHA
            and receipt["original_Premier_League_TEST_accessed"] is False
            and receipt["calibration_auto_activated"] is False, "POSTMATCH_RECEIPT_DRIFT")
    manifest = json.loads((evidence / "ORIGINAL_PITCHAPI_RESULTS.manifest.json").read_bytes())
    require(file_hash(evidence / "ORIGINAL_PITCHAPI_RESULTS.enc")
            == manifest["ciphertext_sha256"] == receipt["original_source_cipher_sha256"]
            and manifest["proof"]["final_chain_sha256"] == receipt["original_source_chain_sha256"],
            "POSTMATCH_SOURCE_DRIFT")
    result = receipt["settlement"]
    require(result["schema"] == SETTLEMENT_SCHEMA
            and result["newly_settled"] == len(result["new_settlements"]) == 3
            and result["total_settled"] == 169 and result["pending_unsettled"] == 0,
            "UNEXPECTED_POSTMATCH_DELTA")
    rows = []
    with closing(readonly(main_db)) as db:
        verify_database(db)
        for settlement in result["new_settlements"]:
            item = dict(settlement)
            sid = item.pop("settlement_sha256")
            require(item["schema"] == SETTLEMENT_SCHEMA
                    and sha256(canonical(item)).hexdigest() == sid, "SETTLEMENT_HASH_DRIFT")
            record = (sid, *(item[k] for k in (
                "forecast_id", "league_country", "provider_match_id", "frozen_kickoff_utc",
                "observed_at_utc", "source_sha256", "score_home", "score_away",
                "label_1x2", "log_loss", "brier_sum3")), sid)
            matches = db.execute(f"SELECT * FROM {SETTLEMENTS} WHERE settlement_id=?", (sid,))
            require(matches.fetchall() == [record], "SETTLEMENT_RECEIPT_ROW_DRIFT")
            forecast = db.execute(
                "SELECT prediction_payload_sha256 FROM m0_shadow_1x2_forecasts WHERE forecast_id=?",
                (item["forecast_id"],)).fetchone()
            require(forecast == (item["forecast_sha256"],), "SETTLEMENT_FORECAST_HASH_DRIFT")
            rows.append(record)
    require(len(set(rows)) == 3, "DUPLICATE_POSTMATCH_DELTA")
    return rows, file_hash(path)


def merge_settlements(recovered, main_db, output, rows):
    """Apply the exact receipt delta under the original constraints and triggers."""
    checked_copy(recovered, output)
    try:
        with closing(readonly(recovered)) as source, closing(readonly(main_db)) as main, \
             closing(sqlite3.connect(output)) as merged:
            merged.execute("PRAGMA foreign_keys=ON")
            schema, original = row_inventory(source)
            require(row_inventory(merged) == (schema, original), "RECOVERED_COPY_DRIFT")
            main_schema, current = row_inventory(main)
            require(main_schema == schema, "M0_SCHEMA_DRIFT")
            expected = dict(original)
            with merged:
                for row in rows:
                    merged.execute(f"INSERT INTO {SETTLEMENTS} VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", row)
                verify_database(merged)
                after_schema, after = row_inventory(merged)
                expected[SETTLEMENTS] = sorted(
                    original[SETTLEMENTS] + [sha256(repr(row).encode("utf-8")).digest() for row in rows])
                require(after_schema == schema and after == expected, "M0_UNEXPECTED_MERGE_CHANGE")
                for name, inventory in current.items():
                    if name != "sqlite_sequence":
                        require(not (Counter(inventory) - Counter(after[name])), "MAIN_ROWS_MISSING")
                require(not after["predictions"], "UNEXPECTED_PREDICTIONS")
                features = len(after["m0_forward_feature_records"])
                forecasts = len(after["m0_shadow_1x2_forecasts"])
                settled = len(after[SETTLEMENTS])
        return features, forecasts, settled
    except BaseException:
        output.unlink(missing_ok=True)
        raise


def capture_evidence(archive):
    """Read only the four small evidence files already present in the phone ZIP."""
    require(file_hash(archive) == ZIP_SHA, "CAPTURE_ZIP_PIN_DRIFT")
    with ZipFile(archive) as blob:
        names = blob.namelist()
        require(len(names) == len(set(names)), "DUPLICATE_ZIP_MEMBER")
        paths = {CAPTURE / name: read_member(blob, (CAPTURE / name).relative_to("data").as_posix())
                 for name in SOURCE_FILES}
        forecast = FORECASTS / DAY / REPORT
        paths[forecast] = read_member(blob, forecast.relative_to("data").as_posix())
    capture = json.loads(paths[CAPTURE / SOURCE_FILES[0]])
    manifest = json.loads(paths[CAPTURE / SOURCE_FILES[1]])
    require(capture["utc_day"] == DAY and manifest["proof"]["final_chain_sha256"]
            == capture["source_chain_sha256"] and capture["source_ciphertext_sha256"]
            == manifest["ciphertext_sha256"] == sha256(paths[CAPTURE / SOURCE_FILES[2]]).hexdigest(),
            "CAPTURE_EVIDENCE_DRIFT")
    return paths


def reconcile(recovered, archive, output):
    for database in (BASE, recovered):
        require(not any(Path(str(database) + suffix).exists() for suffix in ("-wal", "-journal")),
                "SQLITE_INPUT_NOT_QUIESCENT")
    require(file_hash(recovered) == LEDGER_SHA, "EXPECTED_ORIGINAL_RECOVERED_SQLITE")
    rows, receipt_sha = postmatch_rows(BASE, POSTMATCH)
    evidence = capture_evidence(archive)
    # Caller uses an isolated checkout. Retrying may encounter identical files.
    for path, data in evidence.items():
        require(not path.exists() or path.read_bytes() == data, "EXISTING_CAPTURE_EVIDENCE_CONFLICT")
    if not (FORECASTS / DAY / REPORT).exists():
        verify_original_forecasts(BASE, FORECASTS)
    counts = merge_settlements(recovered, BASE, output, rows)
    require(counts == (450, 172, 169) and file_hash(recovered) == LEDGER_SHA
            and file_hash(BASE) == MAIN_LEDGER_SHA, "M0_RECONCILIATION_DRIFT")
    with tempfile.TemporaryDirectory() as tmp:
        forecasts = Path(tmp) / "forecasts"
        shutil.copytree(FORECASTS, forecasts)
        latest = forecasts / DAY / REPORT
        latest.parent.mkdir(exist_ok=True)
        latest.write_bytes(evidence[FORECASTS / DAY / REPORT])
        verify_original_forecasts(output, forecasts)
    for path, data in evidence.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            with path.open("xb") as stream:
                stream.write(data)
    return {
        "recovered_sha256": LEDGER_SHA, "main_sqlite_sha256": MAIN_LEDGER_SHA,
        "capture_artifact_id": 16833475351, "capture_zip_sha256": ZIP_SHA,
        "postmatch_receipt_sha256": receipt_sha, "added_settlement_sha256": sorted(row[0] for row in rows),
        "features": counts[0], "forecasts": counts[1], "settled": counts[2], "pending": counts[1] - counts[2],
    }
