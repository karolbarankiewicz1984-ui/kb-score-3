"""Read-only viability check on owner-local Step17 cache. Uses no network."""
from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path

from scripts.kb3_p2_native_host_bridge import cached_source, now, source_records
from src.kb3_laliga_r13 import LEAD, LINES, chronological_index, history
from src.kb3_p2_native_forward import NativeResearch
from src.kb3_pit_ledger import as_utc


class MemoryProofs(dict):
    def add(self, proof):
        self[proof.reference] = proof
        return proof


def inspect_cache(cache, key, a7_report, *, at, loader=cached_source, reader=source_records):
    ids = sorted(int(path.stem) for path in cache.glob("*.json")
                 if path.stem.isascii() and path.stem.isdecimal()
                 and (cache / (path.stem + ".zip")).is_file())
    if not ids:
        return {"status": "BLOCKED_NO_LOCAL_STEP17_CACHE", "mode": "SHADOW"}

    # Same original archive verification and decoding as A8/A9. No persistent writes.
    proofs = MemoryProofs()
    results = []
    latest = None
    for aid in ids:
        raw, meta = loader(cache, aid)
        host = as_utc(meta["host_created_at_utc"])
        if host >= at:
            continue
        coverage = {}
        schedules, observations = reader(raw, meta, key, proofs, from_day="2025-01-01",
                                         coverage=coverage)
        if latest is None or (host, aid) > latest[0]:
            latest = ((host, aid), schedules, coverage)
        results.extend(item for item in observations if item.fixture.scope == "ESP")
    if latest is None:
        return {"status": "BLOCKED_NO_AVAILABLE_STEP17_ARCHIVE", "mode": "SHADOW"}

    probe = NativeResearch(json.loads(a7_report.read_bytes()), report_reference="",
                           resolve_proof=proofs.get)
    _, schedules, coverage = latest
    rows = chronological_index(row for (scope, _), row in coverage["fixtures"].items() if scope == "ESP")
    targets = [row for (scope, _), (row, _) in schedules.items()
               if scope == "ESP" and at < as_utc(row.kickoff_utc) - LEAD]
    counts = {field: Counter() for field in LINES}
    for target in targets:
        for field in LINES:
            _, reason = history(probe, target, probe.market(field, LINES[field]), rows, results, at)
            counts[field][reason or "COMPLETE_WINDOW"] += 1
    return {"status": ("WINDOWS_COMPLETE_FOR_SOME_MARKETS" if
                       any(c["COMPLETE_WINDOW"] for c in counts.values()) else "BLOCKED_NO_COMPLETE_WINDOWS"),
            "mode": "SHADOW", "targets_before_cutoff": len(targets), "esp_indexed_fixtures": len(rows),
            "esp_stats_fixture_ids": len({row.fixture.match_id for row in results}),
            "markets": {field: dict(c) for field, c in counts.items()}}


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--cache", required=True, type=Path)
    parser.add_argument("--key", required=True, type=Path)
    parser.add_argument("--a7-report", required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(inspect_cache(args.cache, args.key, args.a7_report, at=now()), sort_keys=True))


if __name__ == "__main__":
    main()
