"""Smoke test existing committed source ledger, without exporting private rows."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
from scripts.kb3_operational_inputs import snapshot
from scripts.kb3_owner_history import history, pending_history, settlement_review
from scripts.kb3_settle_snapshot import need

ROOT=Path(__file__).resolve().parents[1]

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--main-revision",required=True)
    args=p.parse_args()
    forecasts,observed,proofs,_,provenance=snapshot(ROOT,args.main_revision)
    result=history(forecasts,observed,proofs,provenance,provenance["as_of_utc"])
    need(result["row_count"]==len(observed)>0,"REAL_HISTORY_EMPTY_OR_DRIFT")
    need(result["source_receipt"]==provenance["receipt_path"],"HISTORY_RECEIPT_DRIFT")
    raw = subprocess.check_output(["git", "show",
        provenance["settle_revision"] + ":" + provenance["receipt_path"]], cwd=ROOT)
    need(hashlib.sha256(raw).hexdigest() == provenance["receipt_file_sha256"], "SETTLE_RECEIPT_DRIFT")
    receipt = json.loads(raw)
    unresolved = pending_history(forecasts, observed, receipt)
    need(len(unresolved["rows"]) <= unresolved["count"], "PENDING_RECEIPT_COUNT_DRIFT")
    review = settlement_review(receipt)
    if review:
        need(review["overall"]["n"] == len(observed), "M0_REVIEW_COUNT_DRIFT")
    print("REAL_EXISTING_LEDGER_HISTORY_PASS", "verified_settled=",result["row_count"],
          "pending_decisions=",len(unresolved["rows"]),
          "source_revision=",provenance["main_revision"])

if __name__=="__main__":
    main()
