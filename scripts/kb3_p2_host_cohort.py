"""Build the private, host-bound candidate cohort from already reviewed A5/A6 evidence.

This is not a source approval, historical PIT certificate, fit, or market activation.
The archive inventory is pinned to independently downloaded, checked GitHub ZIP bytes.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

from scripts.kb3_p2_source_audit import ROOT, audit_archives, file_sha, read_json
from scripts.kb3_p2_period_evidence import FIELDS, review
from scripts.kb3_p2_source_value_review import outside, write
from src.kb3_pit_ledger import as_utc, canonical

HOST = {
    "artifact_id": 15022277301,
    "workflow_run_id": 45616577224,
    "created_at_utc": "2026-11-25T12:48:12Z",
    "artifact_sha256": "d9ca9db6e43369edd94650047dc94a0ee72cd7a3fb0d12b30e83751afe52a6e3",
    "inventory_sha256": "4d9ae2452eb32cf85759d6005d2c5c0b8b5a0cc91ee67fc060606793d181e76c",
}
INDEX_SHA = "a8f8ec4eb8a2e359a98fa3844f53df2f15cc75da70f4e3f9e8eb00e8bf99b696"
EQUAL = "TWO_OTHER_PERIODS_SUM_EQUALS_ALL"
HALVES = ("FirstHalf", "SecondHalf")


def bind(row, host=HOST):
    if as_utc(row["observed_at_utc"]) > as_utc(host["created_at_utc"]):
        raise ValueError("OBSERVATION_AFTER_ARCHIVE_HOST")
    return {"reference": f"github-artifact:{host['artifact_id']}:{row['ciphertext_sha256']}:{row['payload_sha256']}",
            "created_at_utc": host["created_at_utc"], "payload_sha256": row["payload_sha256"]}


def chronological_groups(rows):
    """Keep simultaneous kickoffs together; use retrospective split labels only."""
    ordered = sorted(rows, key=lambda x: (as_utc(x["kickoff_utc"]), x["scope"], x["match_id"]))
    n = len(ordered)
    boundaries = [int(n*0.70), int(n*0.85)]
    for i, cut in enumerate(boundaries):
        while 0 < cut < n and as_utc(ordered[cut-1]["kickoff_utc"]) == as_utc(ordered[cut]["kickoff_utc"]):
            cut += 1
        boundaries[i] = cut
    boundaries[1] = max(boundaries)
    parts = (ordered[:boundaries[0]], ordered[boundaries[0]:boundaries[1]], ordered[boundaries[1]:])
    return {name: part for name, part in zip(("RETRO_TRAIN", "RETRO_VALIDATION", "RETRO_EVALUATION"), parts)}


class Cohort:
    def __init__(self):
        self.rows = defaultdict(dict)

    def observe(self, row, status, other_pair):
        key = (row["scope"], row["match_id"])
        if row["field"] in self.rows[key]:
            raise ValueError("DUPLICATE_COHORT_FIELD")
        self.rows[key][row["field"]] = (row, status, other_pair)

    def finish(self):
        accepted = []
        rejected = Counter()
        for key, fields in sorted(self.rows.items()):
            if set(fields) != set(FIELDS):
                rejected["MISSING_FIELD"] += 1
                continue
            if any(status != EQUAL or labels != HALVES for _, status, labels in fields.values()):
                rejected["PERIOD_NOT_EXACT_REGULATION_CANDIDATE"] += 1
                continue
            items = [fields[field][0] for field in FIELDS]
            first = items[0]
            identity_fields = ("scope", "match_id", "home_id", "away_id", "kickoff_utc",
                               "observed_at_utc", "archive", "ciphertext_sha256", "payload_sha256")
            if any(any(row[k] != first[k] for k in identity_fields) for row in items):
                rejected["SOURCE_IDENTITY_OR_RECEIPT_CONFLICT"] += 1
                continue
            try:
                proof = bind(first)
            except ValueError:
                rejected["OBSERVATION_AFTER_ARCHIVE_HOST"] += 1
                continue
            accepted.append({**{k: first[k] for k in identity_fields},
                             "host": proof,
                             "values": {row["field"]: {"home":row["home"],"away":row["away"],
                                                       "format":row["format"]} for row in items},
                             "approval": False})
        return accepted, rejected


def build(root, key, index_path, *, progress=lambda a,b: None):
    if file_sha(index_path) != INDEX_SHA:
        raise ValueError("PRIVATE_A5_INDEX_SHA_MISMATCH")
    index = read_json(index_path)
    if file_sha(index_path) != INDEX_SHA:
        raise ValueError("PRIVATE_A5_INDEX_CHANGED")
    # Verify exact original bytes against the already independently checked artifact.
    inventory = audit_archives(root, None)
    if inventory["archive_inventory_sha256"] != HOST["inventory_sha256"]:
        raise ValueError("ARCHIVE_INVENTORY_NOT_HOST_BOUND")
    collector = Cohort()
    diagnostics = review(root, key, index, progress=progress, row_observer=collector.observe)
    if audit_archives(root, None)["archive_inventory_sha256"] != HOST["inventory_sha256"]:
        raise ValueError("ARCHIVE_INVENTORY_CHANGED")
    rows, rejected = collector.finish()
    if len(rows) + sum(rejected.values()) != 7335 or len(rows) != 7329:
        raise ValueError("CANDIDATE_COHORT_COUNT_DRIFT")
    split = chronological_groups(rows)
    cohort = {"schema": "kb3-private-p2-host-bound-candidate-v1", "host_evidence": HOST,
              "index_sha256": INDEX_SHA, "split": split, "training_authorized": False,
              "bookmaker_compatibility_proven": False, "historical_pit_proven": False,
              "settlement_eligible": False}
    report = {"schema":"kb3-p2-host-bound-candidate-report-v1",
              "host_evidence": HOST, "index_sha256": INDEX_SHA,
              "private_cohort_canonical_sha256": sha256(canonical(cohort)).hexdigest(),
              "eligible_candidate_fixtures":len(rows), "excluded_fixtures":rejected,
              "archive_host_attested_candidate_payloads":len({row["payload_sha256"] for row in rows}),
              "per_scope":Counter(row["scope"] for row in rows),
              "split": {name: {"fixtures":len(part),
                               "first_kickoff":part[0]["kickoff_utc"] if part else None,
                               "last_kickoff":part[-1]["kickoff_utc"] if part else None}
                        for name,part in split.items()},
              "index_rows_reviewed":diagnostics["index_rows_reviewed"],
              "training_authorized":False,"bookmaker_compatibility_proven":False,
              "historical_pit_proven":False,"settlement_eligible":False,"provider_api_calls":0}
    return report, cohort


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--owner-key",required=True,type=Path)
    parser.add_argument("--private-index",required=True,type=Path)
    parser.add_argument("--private-cohort",required=True,type=Path)
    parser.add_argument("--out",required=True,type=Path)
    args = parser.parse_args()
    try:
        for output in (args.out,args.private_cohort):
            outside(output,args.owner_key)
        if len({p.resolve() for p in (args.out,args.private_cohort,args.private_index)}) != 3:
            raise ValueError("OUTPUT_COLLISION")
        print("Checking exact archive inventory against host evidence",flush=True)
        report, cohort = build(ROOT,args.owner_key,args.private_index,
                               progress=lambda a,b:print(f"Candidate sources {a}/{b} ({100*a/b:.1f}%)",flush=True))
        write(args.private_cohort,cohort)
        write(args.out,report)
    except Exception as exc:
        # Never disclose arbitrary restored source values or local paths.
        import re
        code = str(exc)
        if not (isinstance(exc,ValueError) and re.fullmatch(r"[A-Z0-9_]{1,100}",code)):
            code = "P2_HOST_COHORT_FAILED"
        raise SystemExit(code) from None
    print("CANDIDATE_COHORT_COMPLETE_SHARE_ONLY_AGGREGATE",flush=True)


if __name__ == "__main__":
    main()
