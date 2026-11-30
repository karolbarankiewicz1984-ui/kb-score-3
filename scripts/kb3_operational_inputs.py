"""Read the same verified eight-league settlement snapshot and later forecast appends."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.kb3_settle_snapshot import DB_PATH, MODEL, blob, readonly_sqlite, settle_snapshot, sha, need, utc
from src.kb3_step16_m0_720_calibration import eligible_settlements


def protected(db):
    result = set()
    candidate = None
    for table, field, pin, size in (
        ("m0720_calibrators", "training_forecast_ids", "candidate_sha256", 100),
        ("m0720_holdout_reviews", "holdout_forecast_ids", "review_sha256", 50),
    ):
        rows = db.execute(f"SELECT {pin}, payload_json FROM {table}").fetchall()
        need(len(rows) == 1, "LOCKED_COHORT_MISSING")
        digest, raw = rows[0]
        body = json.loads(raw)
        ids = set(body[field])
        need(sha(body) == digest and body["model"] == MODEL and len(body[field]) == len(ids) == size
             and not ids.intersection(result), "LOCKED_COHORT_DRIFT")
        if candidate is not None:
            need(body["candidate_sha256"] == candidate, "HOLDOUT_PARENT_DRIFT")
        candidate = digest
        result.update(ids)
    return result


def snapshot(root, revision):
    with settle_snapshot(root, main_revision=revision) as (db, receipt, provenance):
        locked = protected(db)
        eligible = eligible_settlements(db, at=utc(receipt["run_utc"]))
        proofs = {fid: dict(proof=proof, host=host, audited=audit) for fid, proof, host, audit in
                  db.execute("SELECT forecast_id,proof_id,github_server_event_utc,audit_utc FROM m0720_github_push_proofs")}
        settlements = {fid: (pin, home, away) for fid, pin, home, away in db.execute(
            "SELECT forecast_id,settlement_sha256,score_home,score_away FROM settlements")}
        observed = {r["fid"]: {**r, **proofs[r["fid"]], "settlement": settlements[r["fid"]][0],
                              "score": settlements[r["fid"]][1:]} for r in eligible}
        need(len(observed) == receipt["calibration_readiness"]["eligible_settled_unique"]
             and locked <= observed.keys(), "SETTLE_RECEIPT_DRIFT")
    data, oid = blob(root, revision, DB_PATH, error="CURRENT_FORECAST_BYTES_REQUIRED")
    need(oid == provenance["main_ledger_git_blob"], "FORECAST_BLOB_DRIFT")
    with TemporaryDirectory() as tmp, readonly_sqlite(Path(tmp) / "current.sqlite", data) as db:
        forecasts = {fid: json.loads(raw) for fid, raw in db.execute("SELECT id,payload_json FROM forecasts")}
    need(len(forecasts) == receipt["total_settlements"] + receipt["not_yet_settled"] + provenance["main_forecasts_appended_after_settle"],
         "FORECAST_COUNT_DRIFT")
    return forecasts, observed, proofs, locked, provenance
