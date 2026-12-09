"""Smoke test existing committed source ledger, without exporting private rows."""
import argparse
from pathlib import Path
from scripts.kb3_operational_inputs import snapshot
from scripts.kb3_owner_history import history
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
    print("REAL_EXISTING_LEDGER_HISTORY_PASS", "verified_settled=",result["row_count"],
          "source_revision=",provenance["main_revision"])

if __name__=="__main__":
    main()
