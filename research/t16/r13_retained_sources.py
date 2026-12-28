"""Identity projections of the owner-local R13 receipt, T04 and Step17 caches."""

from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
import io
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import zipfile

from cryptography.exceptions import InvalidTag

from research.t16 import forward_cohort_guard as cohort
from research.t16 import owner_attestation as attestation
from research.t16.userland_inventory import local_path

T04_SHA256 = "57e56e854adc16414ad1e01643619fa9357f11f78ab24b9e37f916b4a2ad5c1d"
A7_REPORT_SHA256 = "b196948ba89841802b017cb1700aadded53c63797144f242e6f9b047b115760a"
T04_COLUMNS = ("scope", "match_id", "home_team_id", "away_team_id", "kickoff_utc")
SOURCE_ERRORS = (ValueError, KeyError, TypeError, OSError, zipfile.BadZipFile, InvalidTag,
                 EOFError, AttributeError, IndexError, OverflowError)


def configured_path(config, key, private):
    # A89 config may refer to another private directory under the same KB3 tree.
    return local_path(Path(config[key]).expanduser(), private.parent)


def receipt_file(private, directory, name):
    paths = [p for p in private.rglob(name) if p.parent.match(directory)]
    cohort.need(len(paths) == 1, "R13_RECEIPT_MISSING_OR_AMBIGUOUS")
    path = local_path(paths[0], private)
    cohort.need(path.is_file(), "R13_RECEIPT_NOT_REGULAR")
    return path


def verified_a7(private, config, pin):
    raw = configured_path(config, "private_cohort", private).read_bytes()
    body = attestation.read_json(raw)
    cohort.need(cohort.sha(body) == pin, "R13_A7_COHORT_PIN")
    report_bytes = configured_path(config, "a7_report", private).read_bytes()
    cohort.need(sha256(report_bytes).hexdigest() == A7_REPORT_SHA256, "R13_A7_REPORT_PIN")
    report = attestation.read_json(report_bytes)
    receipt = attestation.read_json(configured_path(config, "cohort_report", private).read_bytes())
    cohort.need(report["cohort_sha256"] == receipt["private_cohort_canonical_sha256"] == pin
                and receipt["schema"] == "kb3-p2-host-bound-candidate-report-v1"
                and receipt["eligible_candidate_fixtures"] == 7329
                and body["schema"] == "kb3-private-p2-host-bound-candidate-v1",
                "R13_A7_RECEIPT_PIN")
    return raw, body


def archive_identities(private, a7_raw, fixture):
    from scripts import kb3_r13_backfill_once as backfill
    from scripts import kb3_r13_received_review as review

    preflight = receipt_file(private, "r13-review.*", "r13-report.json")
    reuse = receipt_file(private, "r13-reuse.*", "r13-reuse.json")
    report = receipt_file(private, "r13-result.*", "report.json")
    ciphertext = local_path(report.with_name("r13-predecessors.json.gpg"), private)
    archive = receipt_file(private, "r13-verified.*", "receipt.zip")
    cipher_sha = review.verify_archive(archive, ciphertext)
    plan = backfill.prepare_plan(preflight.read_bytes(), reuse.read_bytes(), a7_raw)
    matches = [fixture(f.scope, f.match_id, f.home_id, f.away_id, f.kickoff_utc)
               for f in (entry.fixture for entry in review.replay(plan, report.read_bytes()))]
    counts = Counter(key[0] for key, _ in matches)
    cohort.need(len({key for key, _ in matches}) == len(matches) == 173
                and counts == backfill.COUNTS, "R13_ARCHIVE_IDENTITY_COUNT")
    return matches, {"run_id": review.RUN, "artifact_id": review.ARTIFACT,
                     "zip_sha256": review.ZIP_SHA, "ciphertext_sha256": cipher_sha,
                     "report_sha256": review.REPORT_SHA, "plan_sha256": review.PLAN_SHA,
                     "verified_matches_by_league": dict(counts)}


def cache_dirs(private, config):
    state = Path(config["state"]).expanduser()
    candidates = (private / "r13-shadow-v1/source-cache", state / "source-cache")
    return [local_path(p, private.parent) for p in dict.fromkeys(candidates) if p.is_dir()]


def cache_sources(private, config, wanted, fixture):
    """Verify local ZIP receipts and restore each distinct capture at most once."""
    from scripts.kb3_p2_native_host_bridge import SOURCE_MEMBER
    from src.kb3_pitch_uefa_evidence import restore

    dirs = cache_dirs(private, config)
    available = Counter()
    matches, verified_archives, verified_members = set(), {}, {}
    now = datetime.now(timezone.utc)
    if not dirs:
        return matches, {"status": "NO_LOCAL_CACHE"}
    key = configured_path(config, "owner_key", private)
    for directory in dirs:
        for path in sorted(directory.glob("*.json")):
            if not re.fullmatch(r"[0-9]+", path.stem) or not path.with_suffix(".zip").is_file():
                continue
            try:
                meta = attestation.read_json(local_path(path, private.parent).read_bytes())
                archive = local_path(path.with_suffix(".zip"), private.parent)
                pin = meta["artifact_sha256"]
                host = cohort.utc(meta["host_created_at_utc"])
                cohort.need(cohort.digest(pin) and int(path.stem) == meta["artifact_id"]
                            and host <= now and archive.stat().st_size <= 256 * 1024 * 1024,
                            "R13_CACHE_RECEIPT")
                info = (meta["artifact_id"], pin, host)
                stat = archive.stat()
                inode = (stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)
                if verified_archives.get(info) == inode:
                    available["duplicate_archive_copies_skipped"] += 1
                    continue
                raw = archive.read_bytes()
                cohort.need(sha256(raw).hexdigest() == pin, "R13_CACHE_ZIP_SHA")
                if info not in verified_archives:
                    rows, skipped = cache_identities(raw, key, host, wanted, fixture,
                                                     restore, verified_members, SOURCE_MEMBER)
                    matches.update(rows)
                    available["duplicate_capture_members_skipped"] += skipped
                    available["verified_archives"] += 1
                else:
                    available["duplicate_archive_copies_skipped"] += 1
                verified_archives[info] = inode
            except SOURCE_ERRORS:
                available["archives_rejected"] += 1
    return matches, {"status": ("PARTIAL_CACHE" if available["archives_rejected"] else
                                "VERIFIED_CACHE" if verified_archives else "NO_LOCAL_CACHE"),
                     **available}


def cache_identities(raw, key, host, wanted, fixture, restore, verified_members, member_pattern):
    from src.kb3_p2_source_contract import SCOPES

    matches = set()
    skipped = 0
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        names = archive.namelist()
        parts = [(m[1], name) for name in names if (m := member_pattern.search(name))]
        cohort.need(parts and len(names) == len(set(names))
                    and len(parts) == len({day for day, _ in parts}), "R13_CACHE_ZIP_INVENTORY")
        for _, name in parts:
            manifest_name = name.removesuffix(".enc") + ".manifest.json"
            cohort.need(0 < archive.getinfo(name).file_size <= 80 * 1024 * 1024
                        and 0 < archive.getinfo(manifest_name).file_size <= 1024 * 1024,
                        "R13_CACHE_MEMBER_SIZE")
            cipher, manifest = archive.read(name), archive.read(manifest_name)
            member = (sha256(cipher).digest(), sha256(manifest).digest())
            if member in verified_members:
                last, rows = verified_members[member]
                skipped += 1
            else:
                # The original verifier accepts paths. Only sealed bytes and the
                # manifest are copied to scratch, with decrypted receipts in memory.
                with TemporaryDirectory(prefix="t16-r13-cache-") as tmp:
                    encrypted, receipt = (Path(tmp) / n for n in ("source.enc", "manifest.json"))
                    encrypted.write_bytes(cipher)
                    receipt.write_bytes(manifest)
                    captures = restore(encrypted, receipt, key, include_receipts=True)["receipts"]
                last = max(cohort.utc(item["completed_at_utc"]) for item in captures)
                rows = set()
                for item in captures:
                    resource = item["resource"].split(":")
                    cohort.need(resource[:2] == ["pitchapi", "step17xg"],
                                "R13_CACHE_RESOURCE_SCOPE")
                    if resource[2:3] != ["fixtures"]:
                        continue
                    cohort.need(len(resource) == 5 and resource[3] in SCOPES
                                and resource[4] in ("2025/2026", "2026/2027"),
                                "R13_CACHE_FIXTURE_SCOPE")
                    for m in item["payload"]["matches"]:
                        if m["id"] in wanted:
                            rows.add(fixture(resource[3], m["id"], m["home_team"]["id"],
                                             m["away_team"]["id"], m["time_utc"]))
                verified_members[member] = last, rows
            cohort.need(last <= host, "R13_CACHE_RECEIPT_AFTER_HOST")
            matches.update(rows)
    return matches, skipped
