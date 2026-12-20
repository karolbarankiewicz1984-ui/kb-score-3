"""One-off R13 receipt reconciliation: Step17 snapshot vs existing host-bound A7.
No data collection, forecast, fit or evaluation. IDs stay local.
"""
from argparse import ArgumentParser
from datetime import timedelta
import hashlib
import json
from pathlib import Path
import re

from scripts.kb3_r13_multileague_preflight import CANDIDATES, MemoryProofs, LEAD
from src.kb3_p2_count_research import checked_fixture, digest, fixture_identity
from src.kb3_pit_ledger import as_utc

CACHE_PIN = "2b91a14e2823fbec4296f20f817c6020a3534f82b6753ba87c8490e704953372"
AS_OF = "2026-12-19T23:39:46.957505+00:00"
MISSING = {"ESP": 94, "GER": 55, "FRA": 0, "ITA": 81}
TARGETS = {"ESP": 6, "GER": 3, "FRA": 0, "ITA": 5}
MATCH_ID = re.compile(r"m_[A-Za-z0-9]{6}")


def need(condition, reason):
    if not condition:
        raise ValueError(reason)


def receipt_parts(report):
    s, p = report["summary"], report["private_missing_and_settlement_ids"]
    need(s["schema"] == "kb3-r13-multileague-feasibility-v1"
         and s["status"] == "FEASIBILITY_ONLY_REVIEW_REQUIRED"
         and s["cache_commitment_sha256"] == CACHE_PIN and s["as_of_utc"] == AS_OF
         and s["verified_cached_archives"] == 15
         and s["provider_api_calls"] == s["new_calls_authorized"] == 0
         and s["protected_eng_test_accessed"] is False
         and s["production_changes"] is False and s["fit_or_freeze_executed"] is False,
         "R13_ORIGINAL_RECEIPT_REQUIRED")
    need(set(p) == set(CANDIDATES), "R13_SCOPE_MISMATCH")
    seen = set()
    for scope, body in p.items():
        missing, future = body["missing_predecessor_ids"], body["future_settlement_ids"]
        need(isinstance(missing, list) and isinstance(future, list)
             and len(missing) == len(set(missing)) == MISSING[scope]
             and len(future) == len(set(future)) == TARGETS[scope]
             and all(isinstance(x, str) and MATCH_ID.fullmatch(x) for x in missing+future)
             and not (set(missing) & set(future))
             and not (seen & set(missing+future))
             and not body["unverified_predecessor_ids"],
             "R13_RECEIPT_ID_OR_COUNT_MISMATCH")
        seen.update(missing+future)
        need(s["leagues"][scope]["distinct_mature_predecessors_missing_stats"] == len(missing)
             and s["leagues"][scope]["distinct_visible_future_settlements"] == len(future),
             "R13_RECEIPT_AGGREGATE_MISMATCH")
    need(len(seen) == 244, "R13_RECEIPT_UNION_MISMATCH")
    return s, p


def original_index(cache, key, summary):
    from scripts.kb3_p2_native_host_bridge import cached_source, source_records
    from src.kb3_p2_source_contract import SCOPES
    need("ENG" not in SCOPES, "R13_STEP17_SCOPE_GUARD_CHANGED")
    at = as_utc(summary["as_of_utc"])
    commitments, candidates = [], []
    ids = sorted(int(p.stem) for p in cache.glob("*.json")
                 if p.stem.isascii() and p.stem.isdecimal()
                 and p.with_suffix(".zip").is_file())
    # Check earlier commitments without decrypting the whole history again.
    for aid in ids:
        meta = json.loads((cache / (str(aid)+".json")).read_bytes())
        host = as_utc(meta["host_created_at_utc"])
        if host >= at:
            continue
        need(meta["artifact_id"] == aid, "R13_CACHE_ARTIFACT_ID")
        commitments.append((aid, meta["artifact_sha256"], meta["host_created_at_utc"]))
        candidates.append((host, aid))
    need(len(commitments) == 15 and digest(commitments) == CACHE_PIN,
         "R13_ORIGINAL_CACHE_METADATA_CHANGED")
    host, aid = max(candidates)
    need(host == as_utc(summary["latest_index_host_utc"]), "R13_INDEX_HOST_DRIFT")
    # Verify and decode only exact latest original Step17 archive.
    raw, meta = cached_source(cache, aid)
    need(as_utc(meta["host_created_at_utc"]) == host
         and meta["artifact_sha256"] == next(c[1] for c in commitments if c[0] == aid),
         "R13_INDEX_ARTIFACT_DRIFT")
    coverage = {}
    schedules, observations = source_records(raw, meta, key, MemoryProofs(),
                                               from_day="2025-01-01", coverage=coverage)
    index = coverage["fixtures"]
    need(all(s in SCOPES for s, _ in index)
         and all(o.fixture.scope in SCOPES for o in observations), "R13_SOURCE_SCOPE_EXCLUDED")
    return index, schedules


def reconcile(private, index, schedules, a7_rows, at):
    """Reuse only A7 rows verified in advance by the existing checked_cohort.
    Exact current identity and source/host clock checks are additional guards.
    """
    historical = {(r["scope"], r["match_id"]): r for r in a7_rows if r["scope"] in CANDIDATES}
    totals, out = {}, {}
    for scope, body in private.items():
        need(scope in CANDIDATES, "R13_SCOPE_EXCLUDED")
        recovered, missing, review = [], [], []
        for mid in body["missing_predecessor_ids"]:
            f = index.get((scope, mid))
            need(f is not None, "R13_PREDECESSOR_NOT_IN_PINNED_INDEX")
            checked_fixture(f)
            need(f.scope == scope and f.match_id == mid and f.status == "finished"
                 and as_utc(f.kickoff_utc)+timedelta(hours=3) < at,
                 "R13_PREDECESSOR_NOT_MATURE")
            identity = fixture_identity(f)
            old = historical.get((scope, mid))
            if old is None:
                missing.append(identity)
                continue
            if (any(identity[k] != old.get(k) for k in ("scope","match_id","home_id","away_id"))
                    or as_utc(f.kickoff_utc) != as_utc(old["kickoff_utc"])):
                review.append({"fixture": identity, "reason": "A7_IDENTITY_MISMATCH"})
                continue
            observed = as_utc(old["observed_at_utc"])
            host = as_utc(old["host"]["created_at_utc"])
            if not (as_utc(f.kickoff_utc)+timedelta(hours=3) <= observed <= host < at):
                review.append({"fixture": identity, "reason": "A7_CLOCK_UNAVAILABLE"})
                continue
            recovered.append(identity)
        future = []
        for mid in body["future_settlement_ids"]:
            f = index.get((scope, mid))
            pair = schedules.get((scope, mid))
            need(f is not None and pair is not None and pair[0] == f and f.status == "scheduled"
                 and at < as_utc(f.kickoff_utc)-LEAD, "R13_TARGET_DRIFT")
            future.append(fixture_identity(f))
        totals[scope] = {"a7_exact_identity_clock_matches": len(recovered),
                         "missing_in_step17_and_a7": len(missing),
                         "a7_overlap_requires_review": len(review),
                         "original_future_settlements_not_authorized": len(future)}
        out[scope] = {"a7_reusable_candidate_identities": recovered,
                      "uncovered_candidate_identities": missing,
                      "identity_or_clock_review": review, "original_future_settlements": future}
    return totals, out


def main():
    parser = ArgumentParser(description=__doc__)
    for name in ("config","preflight","a7-cohort","a7-receipt","output"):
        parser.add_argument("--"+name, required=True,type=Path)
    args = parser.parse_args()
    from scripts.kb3_p2_native_retro_train import checked_cohort
    cfg = json.loads(args.config.read_bytes())
    raw = args.preflight.read_bytes()
    summary, private = receipt_parts(json.loads(raw))
    cohort = json.loads(args.a7_cohort.read_bytes())
    receipt = json.loads(args.a7_receipt.read_bytes())
    split = checked_cohort(cohort, receipt)
    a7_pin = digest(cohort)
    fit = json.loads(Path(cfg["a7_report"]).read_bytes())
    need(fit.get("cohort_sha256") == a7_pin, "R13_A7_FIT_COHORT_PIN_MISMATCH")
    index, schedules = original_index(Path(cfg["state"])/"source-cache", Path(cfg["owner_key"]), summary)
    counts, ids = reconcile(private,index,schedules,[r for rows in split.values() for r in rows],
                            as_utc(summary["as_of_utc"]))
    out = {"schema": "kb3-r13-existing-data-reuse-v1", "status": "REUSE_PLAN_REVIEW_REQUIRED",
           "source_receipt_sha256": hashlib.sha256(raw).hexdigest(),
           "snapshot_as_of_utc": summary["as_of_utc"], "a7_cohort_sha256": a7_pin,
           "leagues": counts, "a7_exact_identity_clock_matches": sum(
               x["a7_exact_identity_clock_matches"] for x in counts.values()),
           "missing_in_step17_and_a7": sum(x["missing_in_step17_and_a7"] for x in counts.values()),
           "a7_overlap_requires_review": sum(x["a7_overlap_requires_review"] for x in counts.values()),
           "original_future_settlements_not_authorized": 14,
           "provider_api_calls": 0, "new_calls_authorized": 0,
           "protected_eng_test_accessed": False, "production_changes": False,
           "fit_or_freeze_executed": False}
    need(out["a7_exact_identity_clock_matches"]+out["missing_in_step17_and_a7"]
         +out["a7_overlap_requires_review"] == 230, "R13_RECONCILIATION_SUM_DRIFT")
    with args.output.open("x", encoding="utf-8") as handle:
        json.dump({"summary":out, "private_candidates":ids},handle,indent=2,sort_keys=True)
        handle.write("\n")
    print(json.dumps(out,indent=2,sort_keys=True))
    print("R13_REUSE_PLAN_REVIEW_READY")


if __name__=="__main__":
    main()
