"""Read-only local R13 continuity check. Run from the installed cycle-code directory.
No provider requests, no GitHub dispatch, no persisted model changes.
"""
from collections import Counter
from datetime import timedelta
import fcntl
from pathlib import Path
import subprocess

from scripts import kb3_r13_shadow_cycle as cycle
from src.kb3_pit_ledger import as_utc


def loop_count():
    try:
        p = subprocess.run(["ps", "-eo", "args"], check=True, capture_output=True, text=True)
    except (OSError, subprocess.SubprocessError):
        return "UNKNOWN"
    return sum(len(parts := row.split()) >= 2
               and parts[-2].endswith("/kb3_r13_shadow_cycle_userland.sh")
               and parts[-1] == "loop"
               for row in p.stdout.splitlines())


def inspect(private):
    from scripts.kb3_p2_native_host_bridge import ProofStore, cached_source
    state = private / "r13-shadow-v1"
    print("R13_LOOP_PROCESSES", loop_count(), flush=True)
    paths = sorted(private.glob("r13-protocol.*/r13-protocol-inputs.json"))
    cycle.NEED(len(paths) == 1, "R13_DIAG_INPUT_NOT_UNIQUE")
    with (state / "lock").open("rb") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            print("R13_DIAG_CYCLE_BUSY_RETRY_LATER")
            return
        at = cycle.shadow.now()
        inputs = cycle.shadow.load_input(paths[0])
        store = ProofStore(state / "proofs")
        manifest, proof = cycle.verified_protocol(state, inputs, store)
        frozen = cycle.audit_frozen(state, manifest, proof, store)
        fixtures = {(v["snapshot"]["fixture"]["scope"], v["snapshot"]["fixture"]["match_id"]):
                    as_utc(v["snapshot"]["fixture"]["kickoff_utc"]) + cycle.MATURITY
                    for v in frozen.values()}
        print("R13_DIAG_ASOF_UTC", at.isoformat())
        print("R13_FROZEN_VERIFIED", len(frozen), "MATCHES", len(fixtures))
        print("R13_MATURE_MATCHES", sum(at > t for t in fixtures.values()), "FIRST_MATURITY_UTC", min(fixtures.values()).isoformat())
        cycle.NEED(len(frozen) >= 26 and len(fixtures) >= 12, "R13_DIAG_FREEZE_COUNT_REGRESSION")
        cache = state / "source-cache"
        meta = []
        for p in cache.glob("*.json"):
            if p.stem.isascii() and p.stem.isdecimal():
                _, obj = cached_source(cache, int(p.stem))
                meta.append((as_utc(obj["host_created_at_utc"]), int(p.stem)))
        cycle.NEED(len(meta) >= 15, "R13_DIAG_ARCHIVE_COUNT_REGRESSION")
        host, aid = max(meta)
        print("R13_ARCHIVES_VERIFIED", len(meta), "LATEST_ARTIFACT", aid, "HOST_UTC", host.isoformat(),
              "AGE_HOURS", round((at-host)/timedelta(hours=1), 2))
        stored = list((state / "settled").glob("*.json"))
        if any(at > t for t in fixtures.values()) or stored:
            config = cycle.r.read((private / "A89_P0_CONFIG.json").read_bytes())
            probe, obs, current, _ = cycle.load_observations({**config, "state": str(state)}, at)
            staged = set()
            def dry_write(path, _):
                cycle.NEED(path.parent == state / "settled" and not path.exists()
                           and path not in staged, "R13_DIAG_UNEXPECTED_WRITE")
                staged.add(path)
            counts, _, missing, new = cycle.reconcile(state, frozen, manifest, obs, current, probe, at, dry_write)
            cycle.NEED(new == len(staged), "R13_DIAG_DRY_RUN_DRIFT")
            counts = Counter(counts)
            counts["SETTLED"] -= new
            if new:
                counts["ELIGIBLE_NOT_YET_PERSISTED"] += new
            print("R13_SETTLEMENT_STATUS", dict(sorted((k,v) for k,v in counts.items() if v)))
            print("R13_DISTINCT_MATURE_MISSING", len(missing))
        else:
            print("R13_SETTLEMENT_STATUS", {"NOT_MATURE": len(frozen)})
            print("R13_DISTINCT_MATURE_MISSING", 0)
        print("R13_STORED_SETTLEMENT_ROWS", len(stored))
        print("R13_STEP01_DIAGNOSTIC_READY READ_ONLY NO_PROVIDER_CALLS NO_METRICS")


if __name__ == "__main__":
    inspect(Path.home() / "KB3/private")
