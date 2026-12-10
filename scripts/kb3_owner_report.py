"""Materialize the latest private report from the two KB3 branches on an owner's machine."""
import argparse
import hashlib
import json
import os
import re
import tarfile
from pathlib import Path
import subprocess
import tempfile
import time

from scripts.kb3_operational_cycle import ROOT, evidence, stamp
from scripts.kb3_operational_inputs import snapshot
from scripts.kb3_owner_history import history, pending_history, settlement_review
from scripts.kb3_operational_markets import packet, run as run_markets
from scripts.kb3_operational_publication import add_markets, apply_reviewed_quotes, report
from scripts.kb3_settle_snapshot import need
from src.kb3_operational_registry import atomic_json, transaction

STATE = "kb3-operational-state"


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args])


def publish(destination, market_inbox=None, market_state=None):
    # Fetch both heads together. A local report generation never changes either ref upstream.
    git("fetch", "--atomic", "origin", "refs/heads/main:refs/remotes/origin/main",
        f"refs/heads/{STATE}:refs/remotes/origin/{STATE}")
    main = git("rev-parse", "origin/main").decode().strip()
    registry = git("rev-parse", "origin/" + STATE).decode().strip()
    forecasts, observed, proofs, _, provenance = snapshot(ROOT, main)
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp)
        raw = git("show", registry + ":ledger/registry.json")
        (directory/"registry.json").write_bytes(raw)
        for version in json.loads(raw)["models"]:
            need(re.fullmatch("[0-9a-f]{64}", version), "INVALID_MODEL_PIN")
            name = version + ".json"
            (directory/name).write_bytes(git("show", registry + ":ledger/" + name))
        at = stamp()
        evidence_root = directory / "inputs"
        evidence_root.mkdir()
        sources = ["data/pit_sidecar/step17_native_xg_eight", "data/pit_sidecar/historical_multistat",
                   "data/pit_sidecar/historical_issue_rechecks", "data/research/historical_multistat/issue_rechecks.sqlite"]
        with subprocess.Popen(["git", "-C", str(ROOT), "archive", main, "--", *sources], stdout=subprocess.PIPE) as proc:
            with tarfile.open(fileobj=proc.stdout, mode="r|") as archive:
                for item in archive:
                    need((item.isdir() or item.isfile()) and not Path(item.name).is_absolute()
                         and ".." not in Path(item.name).parts, "INVALID_ARCHIVE_MEMBER")
                    archive.extract(item, evidence_root, filter="data")
            need(proc.wait() == 0, "MARKET_SNAPSHOT_UNAVAILABLE")
        targets, xg, p2 = evidence(at, evidence_root)
        with transaction(directory) as state:
            value = report(directory, state, forecasts, observed, proofs, provenance, at, targets, xg, p2)
            value["registry_revision"] = registry
            value["history"] = history(forecasts, observed, proofs, provenance, at)
            source_receipt = git("show", provenance["settle_revision"] + ":" + provenance["receipt_path"])
            need(hashlib.sha256(source_receipt).hexdigest() == provenance["receipt_file_sha256"],
                 "OWNER_SETTLEMENT_RECEIPT_DRIFT")
            receipt = json.loads(source_receipt)
            value["pending_history"] = pending_history(forecasts, observed, receipt)
            value["m0_settlement_audit"] = settlement_review(receipt)
            approvals = json.loads(git("show", main + ":config/kb3_operational_market_pins.json"))
            add_markets(value, run_markets(approvals["entries"], market_inbox, market_state, targets, xg,
                                           code=git("rev-parse", "HEAD").decode().strip(), token=os.getenv("GH_TOKEN")))
            if approvals.get("owner_quote_packet_pin"):
                try:
                    apply_reviewed_quotes(value, packet(market_inbox, approvals["owner_quote_packet_pin"]))
                except (OSError, KeyError, TypeError, ValueError):
                    value["price_reason"] = "PRIVATE_QUOTE_PACKET_QUARANTINED"
            atomic_json(destination, value)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--follow", action="store_true", help="refresh this private file every 30 minutes")
    parser.add_argument("--market-inbox", type=Path)
    parser.add_argument("--market-state", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    need(not args.out.resolve().is_relative_to(ROOT), "OWNER_OUTPUT_OUTSIDE_CODE_REPOSITORY_REQUIRED")
    args.out.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    while True:
        try:
            publish(args.out, args.market_inbox, args.market_state)
        except (OSError, ValueError, subprocess.CalledProcessError) as exc:
            if not args.follow:
                raise
            print("Previous dated report retained:", type(exc).__name__, flush=True)
        if not args.follow:
            return
        time.sleep(1800)


if __name__ == "__main__":
    main()
