"""Offline copy of an idle owner state. Never copy credentials or resume a writer."""
from contextlib import closing
import json
from pathlib import Path
import re
import shutil
import sqlite3

from scripts.kb3_owner_native_panel import project
from scripts.kb3_owner_ui_bundle import private_path
from scripts.kb3_p2_native_host_bridge import ProofStore, cached_source
from src.kb3_p2_count_research import digest, require
from src.kb3_storage import checked_copy, file_hash

INVENTORY = ("model_pin", "frozen", "settled", "pending", "freeze_inventory_sha256",
             "settlement_inventory_sha256", "source_artifact_id", "source_host_utc")


def inventory(root):
    data = json.loads(project(root))
    require(data["frozen"] > 0, "EMPTY_HANDOFF")
    cached_source(root / "source-cache", data["source_artifact_id"])
    path = root / "models" / data["model_pin"]
    ProofStore(path / "proofs")
    with closing(sqlite3.connect((path / "native.sqlite").as_uri()+"?mode=ro", uri=True)) as db:
        require(db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
                and not db.execute("PRAGMA foreign_key_check").fetchone(), "INVALID_NATIVE_DB")
    return {key: data[key] for key in INVENTORY}


def files(root):
    result = {}
    for entry in root.rglob("*"):
        require(not entry.is_symlink(), "HANDOFF_SYMLINK")
        name = entry.relative_to(root).as_posix()
        if entry.is_file() and name != "handoff.json":
            result[name] = file_hash(entry)
    return result


def verify(root, expected):
    root = private_path(root)
    manifest = root / "handoff.json"
    require(not manifest.is_symlink() and file_hash(manifest) == expected, "HANDOFF_HASH_DRIFT")
    receipt = json.loads(manifest.read_bytes())
    require(receipt["files"] == files(root), "HANDOFF_FILE_DRIFT")
    require(receipt["inventory"] == inventory(root), "HANDOFF_INVENTORY_DRIFT")
    return receipt["inventory"]


def export_state(config, destination, lock):
    source, dest = map(private_path, (config["state"], destination))
    require(source.is_dir() and not dest.is_relative_to(source) and not dest.exists(),
            "NEW_SEPARATE_DESTINATION_REQUIRED")
    with lock(source / "worker"), lock(source):
        before = inventory(source)
        require(before["model_pin"] == digest(json.loads(private_path(config["a7_report"]).read_bytes())),
                "HANDOFF_A7_DRIFT")
        dest.mkdir(mode=0o700, parents=True, exist_ok=False)
        # No worker lease, timers, old publication marker, config, token or key.
        for item in source.rglob("*"):
            require(not item.is_symlink(), "HANDOFF_SYMLINK")
            if not item.is_file():
                continue
            name = item.relative_to(source).as_posix()
            db = re.fullmatch(r"models/[0-9a-f]{64}/native\.sqlite", name)
            if not (db or re.fullmatch(
                    r"latest-report\.json|last-attempt\.json|settlement-request|"
                    r"models/[0-9a-f]{64}/(?:proofs|candidates)/[0-9a-f]{64}\.json|"
                    r"source-cache/[0-9]+\.(?:json|zip)", name)):
                continue
            target = dest / name
            target.parent.mkdir(parents=True, exist_ok=True)
            if db:
                checked_copy(item, target, gate08=False)
            else:
                shutil.copyfile(item, target)
                require(file_hash(target) == file_hash(item), "HANDOFF_COPY_DRIFT")
        manifest = dest / "handoff.json"
        manifest.write_text(json.dumps({"inventory": before, "files": files(dest)},
                                       sort_keys=True, indent=2), encoding="utf-8")
        sha = file_hash(manifest)
        return dict(verify(dest, sha), handoff_sha256=sha)


def compare_backfill(baseline, expected, state, lock):
    """Measure an archive-only run before allowing new freezes on the target."""
    baseline, state = map(private_path, (baseline, state))
    require(baseline != state and state.is_dir(), "SEPARATE_BACKFILL_REQUIRED")
    before = verify(baseline, expected)
    with lock(state / "worker"), lock(state):
        after = inventory(state)
        require(all(before[field] == after[field] for field in
                    ("model_pin", "frozen", "freeze_inventory_sha256")), "BACKFILL_FREEZE_DRIFT")
        path = Path("models") / before["model_pin"] / "native.sqlite"
        def records(root, table):
            with closing(sqlite3.connect((root/path).as_uri()+"?mode=ro", uri=True)) as db:
                return set(db.execute("SELECT * FROM " + table))
        require(records(baseline, "freezes") == records(state, "freezes"),
                "BACKFILL_FREEZE_OR_HOST_CHANGED")
        require(records(baseline, "settlements") <= records(state, "settlements"),
                "BACKFILL_SETTLEMENT_CHANGED")
        from src.kb3_pit_ledger import as_utc
        require(as_utc(after["source_host_utc"]) >= as_utc(before["source_host_utc"]),
                "SOURCE_ARCHIVE_ROLLBACK")
        delta = after["settled"] - before["settled"]
        return dict(after, previously_settled=before["settled"], newly_settled=delta,
                    settlement_growth_observed=delta > 0)
