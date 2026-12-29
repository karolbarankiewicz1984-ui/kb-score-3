"""Read-only R13 launcher, saved cycle log and existing lock receipt."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys

from research.t16 import p0_r13_live_access as access


LAUNCHER = "kb3_r13_shadow_cycle_userland.sh"
WORKER = "kb3_r13_shadow_cycle.py"
LAUNCHER_PIN = "d2d19237b0457a3cb09229158138452a2e2faf87122e25b42d73e80beb54b2a6"
WORKER_PIN = "a28e027f00eb8546403f862132237593d88bb5fdc427df4ffb4b823ef937e85f"
LOG_LIMIT = 256 * 1024
ERROR_CODES = {
    "R13_CYCLE_INPUT_NOT_UNIQUE", "R13_CYCLE_STATE_REQUIRED", "R13_CYCLE_STOPPED",
    "R13_CYCLE_PROOF_REFERENCE", "R13_CYCLE_HOST_ARCHIVE_DRIFT", "R13_CYCLE_HOST_PIN",
    "R13_CYCLE_PROTOCOL_DRIFT", "R13_CYCLE_PROTOCOL_HOST", "R13_CYCLE_SNAPSHOT_SCOPE",
    "R13_CYCLE_MARKET_SCOPE", "R13_CYCLE_MARKET_DRIFT", "R13_CYCLE_CAPTURE_CLOCK",
    "R13_CYCLE_SOURCE_CLOCK", "R13_CYCLE_HISTORY", "R13_CYCLE_FORECAST_DRIFT",
    "R13_CYCLE_FREEZE_ATTESTATION", "R13_CYCLE_NO_FROZEN_ROWS", "R13_CYCLE_CACHE_DRIFT",
    "R13_CYCLE_SOURCE_SCOPE", "R13_CYCLE_NO_SOURCE_ARCHIVE", "R13_CYCLE_A7_REPORT_PIN",
    "R13_CYCLE_RESULT_COUNT", "R13_CYCLE_RESULT_LINE", "R13_CYCLE_ORPHAN_SETTLEMENT",
    "R13_CYCLE_SETTLEMENT_DRIFT", "R13_FRESH_INDEX_REQUIRED", "R13_CYCLE_SUPPLEMENT_SCOPE",
}
PROGRESS_CODES = {
    "R13_FROZEN_VERIFIED", "R13_EXISTING_SOURCE_REFRESHED",
    "R13_EXISTING_SOURCE_NOT_AVAILABLE_USING_CACHE", "R13_SOURCE_INDEX_HOST",
    "R13_SETTLEMENT_NEW", "R13_FROZEN_NEW", "R13_NEXT_FREEZE_DEFERRED_STALE_INDEX",
}
READY_CODES = {"R13_CYCLE_READY", "R13_NEXT_CYCLE_IN_3600_SECONDS"}
LOG_STAMP = re.compile(
    r"(?P<stamp>[0-9]{4}-[0-9]{2}-[0-9]{2}[T ][0-9]{2}:[0-9]{2}:[0-9]{2}"
    r"(?:[.,][0-9]{1,6})?(?:Z|[+-][0-9]{2}:[0-9]{2}))[ \t]+"
)


def local_path(path, root):
    protected = ("holdout", "eng_test", "eng-test", "train80", "eval100")
    if (path == root or not path.is_relative_to(root) or path.resolve(strict=True) != path
            or any(part.lower() == "eng" or any(word in part.lower() for word in protected)
                   for part in path.relative_to(root).parts)):
        raise ValueError("R13_PATH_SCOPE")
    return path


def check_file(info):
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
            or info.st_mode & 0o022 or info.st_nlink != 1):
        raise ValueError("R13_FILE_PERMISSIONS")


def same_file(stream, path, original):
    stamp = access.file_stamp(original)
    if stamp != access.file_stamp(os.fstat(stream.fileno())) or stamp != access.file_stamp(path.lstat()):
        raise ValueError("R13_FILE_CHANGED")


def installed_code(path, root, expected):
    try:
        local_path(path, root)
        with os.fdopen(os.open(path, access.READ_FLAGS), "rb") as stream:
            original = os.fstat(stream.fileno())
            check_file(original)
            raw = stream.read(LOG_LIMIT + 1)
            if len(raw) > LOG_LIMIT:
                raise ValueError("R13_FILE_LIMIT")
            same_file(stream, path, original)
        return "REFERENCE_MATCH" if hashlib.sha256(raw).hexdigest() == expected else "REFERENCE_DIFFERS"
    except FileNotFoundError:
        return "NOT_FOUND"
    except access.ERRORS:
        return "UNVERIFIED"


def existing_lock(path, root, proc):
    try:
        local_path(path, root)
        original = path.lstat()
        check_file(original)
    except FileNotFoundError:
        return "LOCK_FILE_MISSING"
    except access.ERRORS:
        return "LOCK_UNVERIFIED"
    try:
        table = access.read_bounded(proc / "locks", 512 * 1024)
        if access.file_stamp(original) != access.file_stamp(path.lstat()):
            return "LOCK_UNVERIFIED"
        identity = os.major(original.st_dev), os.minor(original.st_dev), original.st_ino
        kinds = set()
        for line in table.splitlines():
            fields = line.split()
            if len(fields) != 8 or fields[1:3] != [b"FLOCK", b"ADVISORY"]:
                continue  # Waiting entries contain an additional arrow.
            major, minor, inode = fields[5].split(b":")
            if (int(major, 16), int(minor, 16), int(inode)) == identity:
                kinds.add(fields[3])
        if b"WRITE" in kinds:
            return "EXCLUSIVE_FLOCK_OBSERVED"
        if b"READ" in kinds:
            return "SHARED_FLOCK_OBSERVED"
        return "NO_MATCHING_FLOCK_VISIBLE"
    except access.ERRORS:
        return "LOCK_TABLE_UNAVAILABLE"


def log_events(raw, *, starts_mid_file):
    lines = raw.decode("utf-8", errors="replace").split("\n")
    # Ignore a potentially partial line at each edge of the snapshot.
    counts = {}
    last = last_ready = last_error = None
    for line in lines[int(starts_mid_file):-1]:
        line = line.strip()
        timestamp = None
        match = LOG_STAMP.match(line)
        if match:
            try:
                logged = datetime.fromisoformat(match["stamp"].replace("Z", "+00:00"))
                timestamp = logged.astimezone(timezone.utc).isoformat()
            except (ValueError, OverflowError):
                pass
            line = line[match.end():]
        words = line.split(maxsplit=1)
        if not words:
            continue
        code = words[0]
        if code in ERROR_CODES and len(words) == 1:
            last_error = last = {"code": code, "logged_utc": timestamp}
        elif code in PROGRESS_CODES or code in READY_CODES:
            last = {"code": code, "logged_utc": timestamp}
            if code in READY_CODES:
                last_ready = last
        elif line == "Traceback (most recent call last):":
            code = "PYTHON_TRACEBACK_HEADER"
            last_error = last = {"code": code, "logged_utc": timestamp}
        else:
            continue
        counts[code] = counts.get(code, 0) + 1
    return {"marker_counts": counts, "last_marker": last,
            "last_ready_or_sleep": last_ready, "last_error": last_error}


def cycle_log(kb3, state, selected):
    try:
        if selected is None:
            expected = (state / "cycle.log", state / "r13-cycle.log", kb3 / "private/r13-cycle.log")
            found = [path for path in expected if path.exists() or path.is_symlink()]
            if len(found) != 1:
                return {"status": "LOG_AMBIGUOUS" if found else "LOG_NOT_FOUND"}
            selected = found[0]
        path = local_path(selected.expanduser(), kb3)
        if path.suffix.lower() not in {".log", ".txt", ".out"}:
            raise ValueError("R13_LOG_TYPE")
        with os.fdopen(os.open(path, access.READ_FLAGS), "rb") as stream:
            original = os.fstat(stream.fileno())
            check_file(original)
            start = max(0, original.st_size - LOG_LIMIT)
            stream.seek(start)
            raw = stream.read(LOG_LIMIT)
            same_file(stream, path, original)
        return {"status": "SAVED_LOG_TAIL_READ", "file_mtime_utc": datetime.fromtimestamp(
                    original.st_mtime, timezone.utc).isoformat(), "tail_only": bool(start),
                **log_events(raw, starts_mid_file=bool(start))}
    except FileNotFoundError:
        return {"status": "LOG_NOT_FOUND"}
    except access.ERRORS:
        return {"status": "LOG_UNVERIFIED"}


def proc_sample(proc, kb3):
    try:
        nodes, roots, _, unseen = access.discover(
            proc, kb3 / "private/A89_P0_CONFIG.json", {"R13": set(), "P0": set()}
        )
    except access.ERRORS:
        return {"status": "PROC_UNAVAILABLE"}
    counts = {name: sum(nodes[pid][2].name == name for pid in roots["R13"])
              for name in (LAUNCHER, WORKER)}
    return {"status": "PROC_SAMPLE", "launcher_roots": counts[LAUNCHER], "worker_roots": counts[WORKER],
            "unobserved_proc_entries": unseen}


def explain(process, lock, log):
    if process.get("launcher_roots") or process.get("worker_roots"):
        return "R13_PROCESS_VISIBLE_AT_SAMPLE"
    if lock == "EXCLUSIVE_FLOCK_OBSERVED":
        return "LOCK_BUSY_HOLDER_UNATTRIBUTED"
    marker = (log.get("last_marker") or {}).get("code")
    if marker in {"R13_CYCLE_INPUT_NOT_UNIQUE", "R13_CYCLE_STATE_REQUIRED"}:
        return "LAST_LOG_MARKER_EXPLICIT_PREFLIGHT_FAILURE"
    if marker in ERROR_CODES or marker == "PYTHON_TRACEBACK_HEADER":
        return "LAST_LOG_MARKER_CYCLE_FAILURE"
    if marker in READY_CODES:
        return "LAST_LOG_MARKER_READY_OR_SLEEP_LATER_EXIT_CAUSE_UNKNOWN"
    if marker in PROGRESS_CODES:
        return "LAST_LOG_MARKER_INCOMPLETE_CYCLE_CAUSE_UNKNOWN"
    return "INSUFFICIENT_EVIDENCE_FOR_EXIT_CAUSE"


def report(kb3, proc, selected_log=None):
    state = kb3 / "private/r13-shadow-v1"
    scripts = state / "cycle-code/scripts"
    process = proc_sample(proc, kb3)
    lock = existing_lock(state / "lock", kb3, proc)
    log = cycle_log(kb3, state, selected_log)
    return {
        "schema": "KB3_R13_PHONE_DIAGNOSE_V1",
        "observed_at_utc": datetime.now(timezone.utc).isoformat(),
        "process": process, "existing_lock": lock, "cycle_log": log,
        "launcher_reference": installed_code(scripts / LAUNCHER, kb3, LAUNCHER_PIN),
        "worker_reference": installed_code(scripts / WORKER, kb3, WORKER_PIN),
        "finding": explain(process, lock, log),
        "admission_proof": False, "reservation_activation": False,
    }


def main(argv=None):
    parser = access.RedactedParser(description=__doc__)
    parser.add_argument("--code-ref", required=True)
    parser.add_argument("--cycle-log", type=Path)
    args = parser.parse_args(argv)
    if not access.HEX_SHA.fullmatch(args.code_ref):
        print("T16_INPUT_INVALID")
        return 2
    sys.addaudithook(access.offline)
    snapshot = report(Path.home() / "KB3", Path("/proc"), args.cycle_log) | {"runner_ref": args.code_ref}
    print(json.dumps(snapshot | {"snapshot_sha256": access.digest(snapshot)}, sort_keys=True))
    return 3


if __name__ == "__main__":
    raise SystemExit(main())
