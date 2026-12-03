"""Targeted A5/A6 period evidence from the existing private A5 index.
No provider calls, no repeat card audit, no market approvals.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import timedelta
import json
from pathlib import Path
import re

from scripts.kb3_p2_source_audit import ROOT, ARCHIVES, fixture_catalog, file_sha, read_json, verify_archive
from scripts.kb3_p2_source_value_review import pair, outside, write
from src.kb3_p2_source_contract import Source, fixture_check, native_periods, select_period, source_check
from src.kb3_pitch_uefa_evidence import restore
from src.kb3_pit_ledger import as_utc

FIELDS = ("corners", "total_shots", "fouls", "ShotsOnTarget")
# Reveal only short descriptive period labels, not arbitrary provider text or IDs.
LABEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9 _.-]{0,39}")


def safe_label(value):
    return value if LABEL.fullmatch(value) else "REDACTED_INVALID_LABEL"


def period_review(periods, row):
    field = row["field"]
    labels = [p["period"] for p in periods]
    all_period, error = select_period(periods, "All")
    if error:
        return error.reason, None
    all_values, reason, formats = pair(all_period, field)
    if all_values is None:
        return reason, None
    if all_values != (row["home"], row["away"]) or list(formats) != row["format"]:
        return "A5_INDEX_VALUES_OR_FORMAT_MISMATCH", None
    others = sorted(label for label in labels if label != "All")
    if len(others) != 2 or len(set(others)) != 2:
        return "NOT_EXACTLY_TWO_DISTINCT_OTHER_PERIODS", None
    if any(safe_label(label) != label for label in others):
        return "UNSAFE_PERIOD_LABEL", None
    values = [pair(select_period(periods, label)[0], field) for label in others]
    if any(value[0] is None for value in values):
        return "OTHER_PERIOD_VALUE_MISSING_OR_INVALID", tuple(others)
    if any(value[2] != formats for value in values):
        return "OTHER_PERIOD_FORMAT_DIFFERS", tuple(others)
    combined = tuple(sum(value[0][i] for value in values) for i in range(2))
    return ("TWO_OTHER_PERIODS_SUM_EQUALS_ALL" if combined == all_values
            else "TWO_OTHER_PERIODS_SUM_DIFFERS_FROM_ALL"), tuple(others)


def collect(index):
    if index.get("schema") != "kb3-private-unapproved-a5-index-v1":
        raise ValueError("A5_INDEX_SCHEMA_MISMATCH")
    grouped = defaultdict(dict)
    seen = set()
    for row in index["rows"]:
        if row["field"] not in FIELDS:
            continue
        if row["approval"] is not False:
            raise ValueError("A5_INDEX_NOT_DIAGNOSTIC")
        key = (row["scope"], row["match_id"], row["field"])
        if key in seen:
            raise ValueError("A5_INDEX_DUPLICATE")
        seen.add(key)
        archive = row["archive"]
        parts = Path(archive).parts
        if (len(parts) != 6 or parts[:3] != ("data", "pit_sidecar", "historical_multistat")
                or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", parts[3])
                or not re.fullmatch(r"run-[A-Za-z0-9-]+", parts[4])
                or parts[5] != "HISTORICAL_SOURCE.enc"):
            raise ValueError("A5_INDEX_ARCHIVE_PATH_INVALID")
        group = grouped[archive]
        group.setdefault(row["payload_sha256"], []).append(row)
    if not seen:
        raise ValueError("A5_INDEX_EMPTY")
    return grouped, len(seen)


def review(root, owner_key, index, *, progress=lambda a,b: None, row_observer=None):
    grouped, expected = collect(index)
    labels, configurations = Counter(), Counter()
    fields = {field: Counter() for field in FIELDS}
    per_scope = defaultdict(lambda: {field: Counter() for field in FIELDS})
    by_pair = defaultdict(lambda: {field: Counter() for field in FIELDS})
    processed = 0
    source_name, report_name, cipher_field = ARCHIVES["historical_multistat"]
    for number, (relative, requested) in enumerate(sorted(grouped.items()), 1):
        cipher = root / relative
        if not cipher.resolve().is_relative_to((root / "data/pit_sidecar/historical_multistat").resolve()):
            raise ValueError("ARCHIVE_OUTSIDE_HISTORY")
        manifest = cipher.with_name(source_name + ".manifest.json")
        report = cipher.with_name(report_name + ".json")
        digest, _ = verify_archive(cipher, read_json(manifest), read_json(report), cipher_field)
        receipts = restore(cipher, manifest, owner_key, include_receipts=True)["receipts"]
        fixtures = fixture_catalog(receipts)
        found = set()
        for receipt in receipts:
            if not receipt["resource"].startswith("pitchapi:history:stats:"):
                continue
            sha = receipt["payload_sha256"]
            if sha not in requested:
                continue
            if sha in found:
                raise ValueError("DUPLICATE_REQUESTED_RECEIPT")
            found.add(sha)
            fixture = fixtures.get(receipt["resource"].rsplit(":", 1)[1])
            if fixture is None or fixture_check(fixture):
                raise ValueError("A5_INDEX_FIXTURE_UNVERIFIED")
            source = Source(receipt["payload"], receipt["completed_at_utc"], sha)
            data, error = source_check(source, fixture, None)
            if error or as_utc(source.observed_at_utc) < as_utc(fixture.kickoff_utc) + timedelta(hours=3):
                raise ValueError("A5_INDEX_SOURCE_UNVERIFIED")
            periods, error = native_periods(data)
            if error:
                raise ValueError("NATIVE_PERIODS_INVALID")
            raw_labels = [safe_label(p["period"]) for p in periods]
            labels.update(raw_labels)
            configurations[json.dumps(sorted(raw_labels), ensure_ascii=True)] += 1
            for row in requested[sha]:
                if (row["ciphertext_sha256"] != digest or row["scope"] != fixture.scope
                        or row["match_id"] != fixture.match_id or row["home_id"] != fixture.home_id
                        or row["away_id"] != fixture.away_id or row["kickoff_utc"] != fixture.kickoff_utc
                        or row["observed_at_utc"] != source.observed_at_utc):
                    raise ValueError("A5_INDEX_SOURCE_BINDING_MISMATCH")
                status, other_pair = period_review(periods, row)
                if row_observer is not None:
                    row_observer(row, status, other_pair)
                fields[row["field"]][status] += 1
                per_scope[fixture.scope][row["field"]][status] += 1
                if other_pair:
                    by_pair[json.dumps(other_pair)][row["field"]][status] += 1
                processed += 1
        if found != set(requested):
            raise ValueError("A5_INDEX_RECEIPT_NOT_FOUND")
        progress(number, len(grouped))
    if processed != expected:
        raise ValueError("A5_INDEX_INCOMPLETE")
    return {"schema": "kb3-owner-a6-period-evidence-v1",
            "archives_processed": len(grouped), "index_rows_expected": expected,
            "index_rows_reviewed": processed, "native_period_labels": labels,
            "period_configurations": configurations, "fields": fields,
            "by_exact_other_label_pair": by_pair, "per_scope": per_scope,
            "regular_time_semantics_proven": False, "bookmaker_compatibility_proven": False,
            "independent_host_attestation_verified": False, "training_authorized": False,
            "settlement_eligible": False, "provider_api_calls": 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--owner-key", required=True, type=Path)
    parser.add_argument("--private-index", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    try:
        outside(args.out, args.owner_key)
        if args.out.resolve() == args.private_index.resolve():
            raise ValueError("OUTPUT_COLLISION")
        print("A6: reading private A5 index", flush=True)
        index = read_json(args.private_index)
        digest = file_sha(args.private_index)
        def progress(done, total):
            print(f"A6: archives {done}/{total} ({100*done/total:.1f}%)", flush=True)
        result = review(ROOT, args.owner_key, index, progress=progress)
        result["private_index_sha256"] = digest
        write(args.out, result)
    except Exception as error:
        code = str(error)
        if not (isinstance(error, ValueError) and re.fullmatch(r"[A-Z0-9_]{1,100}", code)):
            code = "A6_PERIOD_REVIEW_FAILED"
        raise SystemExit(code) from None
    print("A6_PERIOD_REVIEW_COMPLETED_SHARE_ONLY_AGGREGATE", flush=True)


if __name__ == "__main__":
    main()
