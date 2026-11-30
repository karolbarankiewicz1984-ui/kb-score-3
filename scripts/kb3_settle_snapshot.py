"""Open the committed M0 settle ledger and its receipt in one read-only view."""
from __future__ import annotations

from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import subprocess
import tempfile

from src.kb3_pit_ledger import canonical

DB_PATH = "data/forward_m0_720_eight/kb3_forward_eight.sqlite"
RECEIPT_ROOT = "data/pit_sidecar/m0_720_eight"
RECEIPT_PATH = rf"{RECEIPT_ROOT}/\d{{4}}-\d{{2}}-\d{{2}}/{{mode}}-\d{{12}}/RECEIPT\.json"
SETTLE_RECEIPT = re.compile(RECEIPT_PATH.replace("{mode}", "settle"))
FORECAST_RECEIPT = re.compile(RECEIPT_PATH.replace("{mode}", "forecast"))
MODEL = "M0_ELO_POISSON_RESEARCH_720TRAIN_V1"
LEAGUES = frozenset(("BEL", "ESP", "FRA", "GER", "ITA", "NED", "POL", "TUR"))
HOST_PROOF_EVENT_PATTERNS = {
    "GITHUB_SERVER_PUSH_EVENT_PLUS_HISTORICAL_DB_BYTES": r"[0-9]+",
    "GITHUB_SERVER_ACTIONS_ARTIFACT_PLUS_EXACT_DB_BYTES": r"actions-artifact:[0-9]+",
}
MAIN = "refs/remotes/origin/main"


def need(ok, why):
    if not ok:
        raise ValueError(why)


def sha(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def utc(stamp):
    date = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    need(date.utcoffset() == timedelta(0), "UTC_REQUIRED")
    return date


def git(root, code, *args):
    try:
        return subprocess.run(
            ["git", "--no-replace-objects", "-C", str(root), *args],
            check=True, capture_output=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError) as exc:
        raise ValueError(code) from exc


def blob(root, revision, path, *, error):
    oid = git(root, error, "rev-parse", "--verify", f"{revision}:{path}").decode().strip()
    data = git(root, error, "cat-file", "blob", oid)
    # Verify the bytes against the tree's Git object ID, not a worktree copy.
    object_hash = hashlib.sha1 if len(oid) == 40 else hashlib.sha256
    need(object_hash(f"blob {len(data)}\0".encode() + data).hexdigest() == oid,
         "SETTLE_SNAPSHOT_GIT_BLOB_HASH_MISMATCH")
    return data, oid


@contextmanager
def readonly_sqlite(path, data):
    digest = hashlib.sha256(data).hexdigest()
    try:
        with path.open("xb") as out:
            out.write(data)
        db = sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)
    except (OSError, sqlite3.Error) as exc:
        raise ValueError("SETTLE_SNAPSHOT_READ_ONLY_OPEN_FAILED") from exc
    try:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        need(db.execute("PRAGMA integrity_check").fetchall() == [("ok",)],
             "SQLITE_INTEGRITY_FAIL")
        need(not db.execute("PRAGMA foreign_key_check").fetchall(), "SQLITE_FOREIGN_KEYS")
        yield db
    finally:
        db.close()
        need(hashlib.sha256(path.read_bytes()).hexdigest() == digest,
             "SETTLE_SNAPSHOT_CHANGED_DURING_READ")


def indexed_rows(db, query, key):
    data = db.execute(query)
    names = [item[0] for item in data.description]
    rows = [dict(zip(names, row)) for row in data]
    indexed = {row[key]: row for row in rows}
    need(len(indexed) == len(rows), "SETTLE_SNAPSHOT_DUPLICATE_" + key.upper())
    return indexed


def equal_ids(actual, expected, code):
    missing, extra = expected - actual, actual - expected
    if missing or extra:
        raise ValueError(f"{code}: missing_ids={sorted(missing)}; extra_ids={sorted(extra)}")


def forecast_identity(row, receipt):
    body = json.loads(row["payload_json"])
    capture, kick = utc(row["captured_at_utc"]), utc(row["kickoff_utc"])
    fixture = (row["league"], row["native_match_id"])
    need(fixture[0] in LEAGUES and row["model"] == body.get("model_version") == MODEL
         and row["params_sha256"] == body.get("params_sha256") == receipt["params_sha256"]
         and body.get("manifest_sha256") == receipt["manifest_sha256"]
         and body.get("phase") == "EARLY"
         and (body.get("league_country"), body.get("provider_match_id")) == fixture
         and body.get("home_team_id") == row["home_team_id"]
         and body.get("away_team_id") == row["away_team_id"]
         and body.get("source_chain_sha256") == row["source_chain_sha256"]
         and body.get("kickoff_utc") == row["kickoff_utc"]
         and body.get("generated_at_utc") == row["captured_at_utc"]
         and body.pop("forecast_sha256", None) == row["id"] == sha(body),
         "SETTLE_SNAPSHOT_FORECAST_HASH_OR_SCOPE_DRIFT")
    need(capture < kick - timedelta(minutes=90), "SETTLE_SNAPSHOT_FORECAST_CLOCK_DRIFT")
    return fixture, capture, kick


def verify_settlement_ledger(db, receipt):
    """Verify the settle revision's full 8-league ledger and receipt decisions."""
    as_of = utc(receipt["run_utc"])
    model_meta = db.execute("SELECT model,parameters_sha256,manifest_sha256 FROM model_meta").fetchall()
    need(model_meta == [(MODEL, receipt["params_sha256"], receipt["manifest_sha256"])],
         "SETTLE_SNAPSHOT_MODEL_SCOPE_DRIFT")
    forecasts = indexed_rows(db, "SELECT * FROM forecasts", "id")
    settlements = indexed_rows(db, "SELECT * FROM settlements", "forecast_id")
    proofs = indexed_rows(db, "SELECT * FROM m0720_github_push_proofs", "forecast_id")
    need((settlements.keys() | proofs.keys()) <= forecasts.keys(), "SETTLE_SNAPSHOT_ORPHAN_SETTLEMENT_OR_PROOF")
    need(len(settlements) == receipt["total_settlements"], "TOTAL_SETTLEMENT_COUNT_DRIFT")
    need(len(proofs) == receipt["publication_proof_audit"]["verified_forecast_rows_total"]
         == receipt["calibration_readiness"]["git_server_push_verified_forecasts"],
         "HOST_PROOF_COUNT_DRIFT")
    decisions = receipt.get("settlement_decisions")
    need(isinstance(decisions, list), "SETTLEMENT_DECISIONS_MISSING")
    decision_by_id = {row["forecast_id"]: row for row in decisions}
    need(len(decision_by_id) == len(decisions), "DUPLICATE_RECEIPT_FORECAST_ID")
    newly_settled = {fid for fid, row in settlements.items() if utc(row["observed_utc"]) == as_of}
    receipt_new = {fid for fid, row in decision_by_id.items() if row["reason"] == "SETTLED_NEW"}
    equal_ids(newly_settled, receipt_new, "NEW_SETTLEMENT_IDS_VS_RECEIPT_DRIFT")
    equal_ids(forecasts.keys() - settlements.keys(), decision_by_id.keys() - receipt_new,
              "PENDING_IDS_VS_RECEIPT_DRIFT")
    fixture_ids = set()
    for fid, row in forecasts.items():
        fixture, capture, kick = forecast_identity(row, receipt)
        need(fixture not in fixture_ids, "SETTLE_SNAPSHOT_FIXTURE_DRIFT")
        fixture_ids.add(fixture)
        need(capture <= as_of, "SETTLE_SNAPSHOT_FORECAST_CLOCK_DRIFT")
        decision = decision_by_id.get(fid)
        if decision is not None:
            need((decision["league"], decision["native_match_id"]) == fixture,
                 "SETTLE_SNAPSHOT_RECEIPT_FIXTURE_DRIFT")
        if fid in settlements:
            settle = settlements[fid].copy()
            stored_sha = settle.pop("settlement_sha256")
            settled_at = utc(settle.pop("settled_utc"))
            settle["source_chain_sha256"] = settle.pop("provider_source_chain_sha256")
            score_difference = settle["score_home"] - settle["score_away"]
            need((settle["league"], settle["native_match_id"]) == fixture
                 and all(type(settle[side]) is int and 0 <= settle[side] <= 30
                         for side in ("score_home", "score_away"))
                 and settle["outcome"] == ("1" if score_difference > 0 else "2" if score_difference < 0 else "X")
                 and kick + timedelta(hours=3) <= settled_at <= utc(settle["observed_utc"]) <= as_of
                 and (fid not in receipt_new or settle["source_chain_sha256"] == receipt["source_chain_sha256"])
                 and stored_sha == sha(settle), "SETTLE_SNAPSHOT_SETTLEMENT_HASH_OR_SCOPE_DRIFT")
        if fid in proofs:
            proof = proofs[fid].copy()
            proof_id = proof.pop("proof_id")
            host = utc(proof["github_server_event_utc"])
            need(proof_id == sha(proof) and proof["model"] == MODEL
                 and proof["original_forecast_sha256"] == fid
                 and proof["source"] in HOST_PROOF_EVENT_PATTERNS
                 and re.fullmatch(HOST_PROOF_EVENT_PATTERNS[proof["source"]], proof["github_event_id"])
                 and re.fullmatch(r"[a-f0-9]{40}", proof["github_commit_sha"])
                 and capture <= host <= kick - timedelta(minutes=90)
                 and host <= utc(proof["audit_utc"]) <= as_of,
                 "SETTLE_SNAPSHOT_HOST_PROOF_HASH_OR_CLOCK_DRIFT")
    return forecasts, settlements, proofs


def verify_forecast_append(db, previous, receipt, *, previous_as_of):
    """Match each added row to an exact native fixture from the same revision's receipt."""
    old_forecasts, old_settlements, old_proofs = previous
    forecasts = indexed_rows(db, "SELECT * FROM forecasts", "id")
    settlements = indexed_rows(db, "SELECT * FROM settlements", "forecast_id")
    proofs = indexed_rows(db, "SELECT * FROM m0720_github_push_proofs", "forecast_id")
    equal_ids(forecasts.keys() & old_forecasts.keys(), old_forecasts.keys(), "MAIN_FORECASTS_LOST_AFTER_SETTLE")
    need(all(forecasts[key] == row for key, row in old_forecasts.items()),
         "MAIN_FROZEN_FORECAST_CHANGED_AFTER_SETTLE")
    need(settlements == old_settlements and proofs == old_proofs,
         "MAIN_SETTLEMENT_OR_HOST_PROOF_CHANGED_WITHOUT_RECEIPT")
    need(len({(row["league"], row["native_match_id"]) for row in forecasts.values()}) == len(forecasts),
         "MAIN_FORECAST_APPEND_DUPLICATE_FIXTURE")
    added = sorted(forecasts.keys() - old_forecasts.keys())
    diag = receipt["forecast_selection_diagnostics"]
    selected = [(row["league"], row["native_match_id"], row["kickoff_utc"])
                for row in diag["upcoming_decisions"] if row["reason"] == "NEW_FORECAST_SELECTED"]
    late = {(row["league"], row["native_match_id"]) for row in diag.get("too_late_before_sqlite_publish", [])}
    need(len(set(selected)) == len(selected) and late <= {row[:2] for row in selected},
         "FORECAST_RECEIPT_DUPLICATE_OR_UNKNOWN_FIXTURE")
    expected = {row for row in selected if row[:2] not in late}
    actual = set()
    as_of = utc(receipt["run_utc"])
    need(previous_as_of < as_of, "FORECAST_RECEIPT_NOT_AFTER_PREVIOUS_REVISION")
    for fid in added:
        row = forecasts[fid]
        fixture, capture, _ = forecast_identity(row, receipt)
        need(capture == as_of, "MAIN_FORECAST_APPEND_CLOCK_DRIFT")
        actual.add((*fixture, row["kickoff_utc"]))
    equal_ids(actual, expected, "FORECAST_APPEND_IDS_VS_RECEIPT_DRIFT")
    need(len(added) == len(expected) == receipt["new_forecasts"]
         and len(forecasts) == receipt["total_forecasts"]
         and dict(Counter(forecasts[fid]["league"] for fid in added)) == receipt["coverage"],
         "FORECAST_APPEND_COUNT_VS_RECEIPT_DRIFT")
    return (forecasts, settlements, proofs), added, as_of


def read_receipt(root, revision, path, *, mode):
    receipt_bytes, receipt_oid = blob(root, revision, path, error="SETTLE_SNAPSHOT_RECEIPT_BLOB_MISSING")
    receipt = json.loads(receipt_bytes)
    report_sha = receipt.get("report_sha256")
    need(report_sha == sha({key: value for key, value in receipt.items() if key != "report_sha256"}),
         "SETTLE_SNAPSHOT_RECEIPT_HASH_MISMATCH")
    attempt = utc(receipt["attempt_started_utc"])
    as_of = utc(receipt["run_utc"])
    need(path == f"{RECEIPT_ROOT}/{attempt:%Y-%m-%d}/{mode}-{attempt:%H%M%S%f}/RECEIPT.json"
         and attempt <= as_of and receipt["mode"] == mode
         and receipt["schema"] == "kb3-step16-8league-M0-720-TRAIN-forward-v1"
         and receipt["model_version"] == MODEL
         and receipt["production_approved"] is False
         and receipt["original_2026_27_Premier_League_TEST_accessed"] is False
         and receipt["existing_three_league_shadow_database_modified"] is False
         and len(set(receipt["countries"])) == len(receipt["countries"]) == receipt["league_count"]
         and set(receipt["countries"]) <= LEAGUES, "SETTLE_SNAPSHOT_RECEIPT_SCOPE_OR_CLOCK_DRIFT")
    return receipt, receipt_bytes, receipt_oid


def forecast_revisions(root, tmp, *, settle_revision, main_revision, as_of, audited, receipt, db_oid):
    revisions = git(root, "MAIN_SQLITE_HISTORY_UNAVAILABLE", "log", "--first-parent", "--reverse",
                    "--format=%H", f"{settle_revision}..{main_revision}", "--", DB_PATH).decode().splitlines()
    running = audited
    all_added = []
    append_receipts = []
    for index, revision in enumerate(revisions):
        paths = git(root, "MAIN_SQLITE_REVISION_WITHOUT_FORECAST_RECEIPT", "diff", "--name-only", "-z",
                    "--diff-filter=A", revision + "^1", revision, "--", RECEIPT_ROOT).decode().split("\0")
        paths = [path for path in paths if FORECAST_RECEIPT.fullmatch(path)]
        need(len(paths) == 1, "MAIN_SQLITE_REVISION_WITHOUT_EXACT_FORECAST_RECEIPT")
        forecast, _, _ = read_receipt(root, revision, paths[0], mode="forecast")
        need(all(forecast[key] == receipt[key] for key in ("params_sha256", "manifest_sha256")),
             "MAIN_FORECAST_APPEND_MODEL_CHANGED")
        data, db_oid = blob(root, revision, DB_PATH, error="MAIN_SQLITE_BLOB_MISSING")
        with readonly_sqlite(tmp / f"forecast-{index}.sqlite", data) as db:
            running, added, as_of = verify_forecast_append(db, running, forecast, previous_as_of=as_of)
        all_added.extend(added)
        append_receipts.append({"revision": revision, "receipt_path": paths[0],
                                "receipt_report_sha256": forecast["report_sha256"],
                                "appended_forecasts": len(added)})
    return db_oid, sorted(all_added), append_receipts


@contextmanager
def settle_snapshot(root, *, main_revision=None):
    """Pin upstream main and extract the SQLite and receipt of one settle commit.

    GitHub host attestations already saved in that DB are checked for integrity and
    timing. This audit does not fetch GitHub events, reauthenticate host artifacts,
    call a provider, read worktree ledger files, or write back to the repository.
    """
    shallow = git(root, "SETTLE_SNAPSHOT_REPOSITORY_UNAVAILABLE", "rev-parse", "--is-shallow-repository")
    need(shallow == b"false\n", "SETTLE_SNAPSHOT_GIT_HISTORY_SHALLOW_FETCH_FULL_HISTORY")
    main_tip = git(root, "SETTLE_SNAPSHOT_ORIGIN_MAIN_UNAVAILABLE", "rev-parse", "--verify",
                   MAIN + "^{commit}").decode().strip()
    revision = main_tip
    if main_revision is not None:
        revision = git(root, "SETTLE_SNAPSHOT_MAIN_REVISION_UNAVAILABLE", "rev-parse", "--verify",
                       "--end-of-options", main_revision + "^{commit}").decode().strip()
        main_history = git(root, "SETTLE_SNAPSHOT_MAIN_HISTORY_UNAVAILABLE", "rev-list",
                           "--first-parent", main_tip).decode().splitlines()
        need(revision in main_history, "SETTLE_SNAPSHOT_REVISION_NOT_ON_MAIN")
    receipt_changes = git(root, "SETTLE_SNAPSHOT_RECEIPT_HISTORY_UNAVAILABLE", "log", "--first-parent", "-1",
                          "--diff-merges=first-parent", "--diff-filter=DMRT", "--format=%H", revision, "--",
                          f":(glob){RECEIPT_ROOT}/*/settle-*/RECEIPT.json",
                          f":(glob){RECEIPT_ROOT}/*/forecast-*/RECEIPT.json")
    need(not receipt_changes, "SETTLE_SNAPSHOT_RECEIPT_HISTORY_NOT_IMMUTABLE")
    tracked = git(root, "SETTLE_SNAPSHOT_TREE_UNAVAILABLE", "ls-tree", "-r", "-z", "--name-only",
                  revision, "--", RECEIPT_ROOT).decode().split("\0")
    receipts = [path for path in tracked if SETTLE_RECEIPT.fullmatch(path)]
    need(bool(receipts), "M0_RECEIPT_MISSING")
    path = max(receipts)
    history = git(root, "SETTLE_SNAPSHOT_RECEIPT_HISTORY_UNAVAILABLE", "log", "--first-parent",
                  "--format=%H", revision, "--", path).decode().splitlines()
    need(len(history) == 1, "SETTLE_SNAPSHOT_RECEIPT_HISTORY_NOT_IMMUTABLE")
    settle_revision = history[0]
    receipt, receipt_bytes, receipt_oid = read_receipt(root, settle_revision, path, mode="settle")
    as_of = utc(receipt["run_utc"])
    data, db_oid = blob(root, settle_revision, DB_PATH, error="SETTLE_SNAPSHOT_SQLITE_BLOB_MISSING")
    comparison_oid = git(root, "MAIN_SQLITE_BLOB_MISSING", "rev-parse", "--verify",
                         f"{revision}:{DB_PATH}").decode().strip()
    db_tip_date = git(root, "MAIN_SQLITE_HISTORY_UNAVAILABLE", "log", "--first-parent", "-1",
                      "--format=%cI", revision, "--", DB_PATH).decode().strip()
    tip_date = git(root, "MAIN_COMMIT_UNAVAILABLE", "show", "-s", "--format=%cI", revision).decode().strip()
    comparison_ledger_at = datetime.fromisoformat(db_tip_date).astimezone(timezone.utc)
    comparison_commit_at = datetime.fromisoformat(tip_date).astimezone(timezone.utc)
    with tempfile.TemporaryDirectory(prefix="kb3-settle-snapshot-") as tmp:
        with readonly_sqlite(Path(tmp) / "settle.sqlite", data) as db:
            audited = verify_settlement_ledger(db, receipt)
            checked_oid, later, append_receipts = forecast_revisions(
                root, Path(tmp), settle_revision=settle_revision, main_revision=revision,
                as_of=as_of, audited=audited, receipt=receipt, db_oid=db_oid,
            )
            need(checked_oid == comparison_oid, "MAIN_SQLITE_REVISION_CHAIN_MISMATCH")
            yield db, receipt, {
                "receipt_path": path,
                "settle_revision": settle_revision,
                "as_of_utc": receipt["run_utc"],
                "sqlite_git_blob": db_oid,
                "sqlite_sha256": hashlib.sha256(data).hexdigest(),
                "receipt_git_blob": receipt_oid,
                "receipt_file_sha256": hashlib.sha256(receipt_bytes).hexdigest(),
                "receipt_report_sha256": receipt["report_sha256"],
                "host_proof_rows_verified": len(audited[2]),
                "host_evidence_validation": "STORED_ATTESTATION_HASH_SCOPE_AND_CLOCK",
                "main_revision": revision,
                "origin_main_revision_at_start": main_tip,
                "main_commit_at_utc": comparison_commit_at.isoformat(),
                "main_ledger_commit_at_utc": comparison_ledger_at.isoformat(),
                "main_ledger_git_blob": comparison_oid,
                "main_ledger_changed_after_settle": comparison_oid != db_oid,
                "as_of_to_main_commit_seconds": (comparison_commit_at - as_of).total_seconds(),
                "as_of_to_main_ledger_commit_seconds": (comparison_ledger_at - as_of).total_seconds(),
                "main_forecasts_appended_after_settle": len(later),
                "main_appended_forecast_ids_sha256": sha(later),
                "main_forecast_append_receipts": append_receipts,
            }
