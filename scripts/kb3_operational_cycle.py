"""Run from the repository root with python -m scripts.kb3_operational_cycle --help."""
import argparse
import sqlite3
from datetime import datetime, timezone, timedelta
import io
import json
import os
from pathlib import Path
import subprocess
import zipfile

from scripts.kb3_operational_inputs import snapshot
from scripts.kb3_operational_publication import add_markets, apply_reviewed_quotes, report, seal, unseal, xg_evidence
from scripts.kb3_operational_markets import packet, run as run_markets
from scripts.kb3_p2_source_audit import audit as p2_audit
from scripts.kb3_settle_snapshot import canonical, need, utc
from src.kb3_operational_registry import DEFAULT_POLICY, atomic_json, attach, evaluate, freeze, settle, switch, train, transaction
from src.kb3_p2_count_research import TARGETS
from src.kb3_xg_forward_research import _read_host_archive

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT = "KB3_OPERATIONAL_SHADOW_COMMITMENTS"


def stamp():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def revision(ref):
    return subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "--verify", ref + "^{commit}"], text=True).strip()


def attest_batch(state, forecasts, batch, artifact, token):
    now = utc(stamp())
    raw, evidence = _read_host_archive(artifact, token, now=now, deadline=now+timedelta(seconds=1),
                                       name=ARTIFACT, limit=2*1024*1024)
    expected = canonical(batch)
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        need(archive.namelist() == ["commitments.json"] and archive.infolist()[0].file_size == len(expected)
             and archive.read("commitments.json") == expected, "HOST_COMMITMENT_BYTES_DRIFT")
    attach(state, forecasts, batch, evidence)


def evidence(at, root=ROOT):
    try:
        targets, xg = xg_evidence(root, utc(at))
    except (OSError, sqlite3.Error, KeyError, TypeError, ValueError) as exc:
        targets, xg = {}, {"reason": "XG_ARCHIVE_UNAVAILABLE", "error_type": type(exc).__name__}
    try:
        p2 = p2_audit(root)
    except (OSError, sqlite3.Error, KeyError, TypeError, ValueError) as exc:
        p2 = {"targets": {t: {"reason": "P2_ARCHIVE_UNAVAILABLE"} for t in TARGETS}, "error_type": type(exc).__name__}
    return targets, xg, p2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("train", "refresh", "attest", "approve", "rollback", "decrypt"))
    parser.add_argument("--registry", type=Path, default=Path("operational-state"))
    parser.add_argument("--output", type=Path)
    parser.add_argument("--snapshot", default="origin/main")
    parser.add_argument("--min-new", type=int, default=DEFAULT_POLICY["min_new"])
    parser.add_argument("--min-pairs", type=int, default=DEFAULT_POLICY["min_pairs"])
    parser.add_argument("--min-coverage", type=float, default=DEFAULT_POLICY["min_coverage"])
    parser.add_argument("--loss-margin", type=float, default=DEFAULT_POLICY["loss_margin"])
    parser.add_argument("--artifact-id", type=int)
    parser.add_argument("--market-inbox", type=Path)
    parser.add_argument("--market-state", type=Path)
    parser.add_argument("--private-key", type=Path)
    parser.add_argument("--encrypted", type=Path)
    parser.add_argument("--target")
    parser.add_argument("--expected-active")
    parser.add_argument("--actor")
    parser.add_argument("--reason")
    args = parser.parse_args()
    os.umask(0o077)
    at = stamp()
    if args.action == "decrypt":
        need(args.private_key and args.encrypted and args.output, "INPUT_KEY_OUTPUT_REQUIRED")
        value = unseal(args.encrypted.read_bytes(), args.private_key)
        with args.output.open("x") as out:
            json.dump(value, out, indent=2)
        return
    if args.action in ("approve", "rollback"):
        need(all((args.target, args.expected_active, args.actor, args.reason)), "CONTROL_ARGUMENTS_REQUIRED")
        with transaction(args.registry) as state:
            if args.action == "approve":
                forecasts, observed, _, _, _ = snapshot(ROOT, revision("origin/main"))
                settle(args.registry, state, forecasts, observed, at)
                evaluate(args.registry, state, forecasts, observed)
            switch(args.registry, state, args.target, args.expected_active, actor=args.actor,
                   reason=args.reason, rollback=args.action == "rollback", at=at)
        return
    need(args.output, "OUTPUT_DIRECTORY_REQUIRED")
    args.output.mkdir(mode=0o700, parents=True, exist_ok=True)
    inputs = snapshot(ROOT, revision(args.snapshot))
    forecasts, observed, proofs, locked, provenance = inputs
    need(utc(provenance["as_of_utc"]) <= utc(at), "FUTURE_SOURCE")
    batch_path = args.output / "commitments.json"
    if args.action == "attest":
        with transaction(args.registry) as state:
            attest_batch(state, forecasts, json.loads(batch_path.read_bytes()), args.artifact_id, os.getenv("GH_TOKEN"))
            receipt_path = args.output / "receipt.json"
            receipt = json.loads(receipt_path.read_text())
            for version, model in state["models"].items():
                receipt["versions"][version]["verified"] = sum(bool(i["proof"]) for i in model["freezes"].values())
            receipt["host_artifact_id"] = args.artifact_id
            atomic_json(receipt_path, receipt)
        return
    targets, xg, p2 = evidence(at)
    with transaction(args.registry) as state:
        trained = None
        if args.action == "train":
            policy = {k: getattr(args, k) for k in DEFAULT_POLICY}
            trained = train(args.registry, state, observed, locked, provenance, at=stamp(), code_sha=revision("HEAD"), policy=policy)
        at = stamp()
        batch = freeze(args.registry, state, forecasts, at)
        # Re-submit unattested, still timely commitments on retry after an interrupted upload.
        for model in state["models"].values():
            batch.extend(item["pin"] for fid, item in model["freezes"].items()
                         if not item["proof"] and utc(forecasts[fid]["kickoff_utc"]) - timedelta(minutes=90) > utc(at))
        batch = sorted(set(batch))
        settle(args.registry, state, forecasts, observed, at)
        evaluate(args.registry, state, forecasts, observed)
        publication = report(args.registry, state, forecasts, observed, proofs, provenance, at, targets, xg, p2)
        approvals = json.loads((ROOT / "config/kb3_operational_market_pins.json").read_text())
        results = run_markets(approvals["entries"], args.market_inbox, args.market_state, targets, xg,
                              code=revision("HEAD"), token=os.getenv("GH_TOKEN"))
        add_markets(publication, results)
        if approvals.get("owner_quote_packet_pin"):
            try:
                quotes = packet(args.market_inbox, approvals["owner_quote_packet_pin"])
                apply_reviewed_quotes(publication, quotes)
            except (OSError, KeyError, TypeError, ValueError):
                publication["price_reason"] = "PRIVATE_QUOTE_PACKET_QUARANTINED"
        reports = {v: {"state": m["status"], "frozen": len(m["freezes"]),
                       "verified": sum(x["proof"] is not None for x in m["freezes"].values()),
                       "settled": len(m["settlements"]), "review": m["review"]} for v, m in state["models"].items()}
        summary = {"as_of": at, "source_revision": provenance["main_revision"], "train": trained,
                   "counts": publication["source_counts"], "excluded_fit_holdout": len(locked),
                   "future_fixtures": publication["future_fixtures"], "rows": publication["row_count"],
                   "xg": xg, "count_market_status": publication["count_markets"], "active": state["active"], "versions": reports}
        atomic_json(args.output / "owner-report.json", publication)
        (args.output / "owner-report.jwe").write_bytes(seal(publication, ROOT/"config/step11_archive_recipient_public.pem"))
        batch_path.write_bytes(canonical(batch))
        atomic_json(args.output / "receipt.json", summary)
    print(json.dumps({k: summary[k] for k in ("train", "counts", "future_fixtures", "rows", "active")}))


if __name__ == "__main__":
    main()
