"""Read-only inventory of explicitly approved ENG historical archive metadata."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
from collections import Counter
from contextlib import ExitStack, contextmanager
from math import ceil
from pathlib import Path

SEASONS = ("2023/24", "2024/25", "2025/26")
PROVIDERS = ("pitchapi", "soccer-data")
CORE = ("fouls", "corners", "shots_total", "shots_on_target")
CARDS = ("yellow_cards", "red_cards")
AUDIT_FIXTURES = 1140
AUDIT_PACKAGES = 911
BATCH_CAP = 20
PILOT_CAP = 9
MAX_METADATA_BYTES = 4 * 1024 * 1024
TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}")
SHA256 = re.compile(r"[a-f0-9]{64}")


class Blocked(ValueError):
    pass


def require(condition, reason):
    if not condition:
        raise Blocked(reason)


def token(value, pattern=TOKEN):
    require(isinstance(value, str) and pattern.fullmatch(value), "INVALID_METADATA_TOKEN")
    return value


def shape(obj, *keys):
    require(isinstance(obj, dict) and obj.keys() == set(keys), "INVALID_METADATA_SCHEMA")
    return obj


def unique_pairs(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "DUPLICATE_JSON_KEY")
    return result


@contextmanager
def metadata_directory(root, subdirectories=()):
    require(root.is_absolute() and ".." not in root.parts, "ROOT_MUST_BE_ABSOLUTE")
    with ExitStack() as stack:
        directory = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
        stack.callback(os.close, directory)
        for part in (*root.parts[1:], *subdirectories):
            directory = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                                dir_fd=directory)
            stack.callback(os.close, directory)
        yield directory


def read_metadata(root, name, sha):
    """Pin each metadata file and use directory descriptors to refuse symlinks."""
    token(sha, SHA256)
    require(isinstance(name, str) and name.endswith(".json"), "INVALID_METADATA_PATH")
    parts = name.split("/")
    require(all(re.fullmatch(r"[a-zA-Z0-9_-][a-zA-Z0-9_.-]*", part) for part in parts),
            "INVALID_METADATA_PATH")
    with metadata_directory(root, parts[:-1]) as directory:
        fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1
                    and info.st_size <= MAX_METADATA_BYTES, "UNSAFE_METADATA_FILE")
            raw = stream.read(MAX_METADATA_BYTES + 1)
    require(len(raw) <= MAX_METADATA_BYTES and hashlib.sha256(raw).hexdigest() == sha,
            "METADATA_SHA_MISMATCH")
    return json.loads(raw, object_pairs_hook=unique_pairs)

def verified_scope(root, approval):
    shape(approval, "schema", "league", "seasons", "disjoint_evidence_sha256",
          "fixture_index", "archives")
    evidence = token(approval["disjoint_evidence_sha256"], SHA256)
    require(approval["schema"] == 1 and approval["league"] == "ENG"
            and approval["seasons"] == list(SEASONS), "SCOPE_NOT_APPROVED")
    entry = shape(approval["fixture_index"], "file", "sha256")
    index = read_metadata(root, entry["file"], entry["sha256"])
    shape(index, "schema", "disjoint_evidence_sha256", "fixtures")
    require(index["schema"] == 1 and index["disjoint_evidence_sha256"] == evidence
            and isinstance(index["fixtures"], list), "INDEX_SCOPE_MISMATCH")
    fixtures = {}
    native = {provider: {} for provider in PROVIDERS}
    for row in index["fixtures"]:
        shape(row, "id", "season", "required_by_audit", "native_ids")
        key = token(row["id"])
        require(row["season"] in SEASONS and type(row["required_by_audit"]) is bool
                and key not in fixtures, "INVALID_OR_DUPLICATE_FIXTURE")
        mapped = row["native_ids"]
        require(isinstance(mapped, dict) and set(mapped) <= set(PROVIDERS), "UNKNOWN_PROVIDER")
        for provider, value in mapped.items():
            value = token(value)
            require(value not in native[provider], "AMBIGUOUS_NATIVE_MAPPING")
            native[provider][value] = key
        fixtures[key] = row
    return fixtures, native


def coverage(root, approval, fixtures, native):
    require(isinstance(approval["archives"], list), "INVALID_ARCHIVE_ALLOWLIST")
    entries = {}
    seen = {approval["fixture_index"]["file"]}
    for entry in approval["archives"]:
        shape(entry, "file", "sha256", "provider", "season")
        provider, season, name = entry["provider"], entry["season"], entry["file"]
        require(provider in PROVIDERS and season in SEASONS and isinstance(name, str)
                and name not in seen, "INVALID_ARCHIVE_ALLOWLIST")
        seen.add(name)
        manifest = read_metadata(root, name, entry["sha256"])
        shape(manifest, "schema", "provider", "league", "season",
              "disjoint_evidence_sha256", "packets")
        require(manifest["schema"] == 1 and manifest["provider"] == provider
                and manifest["league"] == "ENG" and manifest["season"] == season
                and manifest["disjoint_evidence_sha256"] == approval["disjoint_evidence_sha256"]
                and isinstance(manifest["packets"], list), "ARCHIVE_SCOPE_MISMATCH")
        for row in manifest["packets"]:
            shape(row, "native_id", "payload_sha256", "verified_90m", "both_sides_fields")
            key = native[provider].get(token(row["native_id"]))
            require(key is not None and fixtures[key]["season"] == season,
                    "PACKET_OUTSIDE_APPROVED_SCOPE")
            fields = row["both_sides_fields"]
            require(isinstance(fields, list) and all(f in CORE + CARDS for f in fields)
                    and len(fields) == len(set(fields)) and type(row["verified_90m"]) is bool,
                    "INVALID_PACKET_METADATA")
            receipt = (token(row["payload_sha256"], SHA256), row["verified_90m"],
                       tuple(sorted(fields)))
            entries.setdefault((provider, key), set()).add(receipt)
    return entries


def soccer_data_cost(stats, pages=0):
    """Fresh campaign estimate if the three pilot packets are among the misses."""
    pilot_stats = min(stats, len(SEASONS))
    discovery = 2 if stats else 0  # exact competition lookup and coverage
    details = pilot_stats
    probes = int(bool(stats)) + int(bool(pages)) + ceil((stats - pilot_stats) / BATCH_CAP)
    return {"stats": stats, "optional_index_pages": pages, "catalog_and_coverage": discovery,
            "pilot_details": details, "quota_probes": probes,
            "calls_before_failures": stats + pages + discovery + details + probes}


def report_provider(provider, fixtures, entries, show_gaps):
    per_season = {}
    missing_audit = []
    missing_all = []
    conflict = False
    for season in SEASONS:
        counts = Counter({field: 0 for field in CORE + CARDS})
        missing_season = []
        mapped = 0
        complete_audit = 0
        available = 0
        conflicts = 0
        for key, fixture in sorted(fixtures.items()):
            if fixture["season"] != season:
                continue
            mapped += provider in fixture["native_ids"]
            copies = entries.get((provider, key), set())
            fields = ()
            if len(copies) > 1:
                conflicts += 1
                conflict = True
            elif copies:
                _, verified, recorded = next(iter(copies))
                if verified:
                    fields = recorded
            counts.update(fields)
            if set(CORE).issubset(fields):
                available += 1
                complete_audit += fixture["required_by_audit"]
            else:
                missing_season.append(key)
                if fixture["required_by_audit"]:
                    missing_audit.append(key)
        missing_all.extend(missing_season)
        per_season[season] = {"mapped_fixtures": mapped, "both_sides_90m_by_field": dict(counts),
                              "complete_core": available, "complete_audit_core": complete_audit,
                              "missing_core_in_reviewed_index": len(missing_season),
                              "conflicting_packets": conflicts}
    stats = sum(item["complete_core"] for item in per_season.values())
    audit_stats = sum(item["complete_audit_core"] for item in per_season.values())
    result = {"seasons": per_season, "conflicts_require_review": conflict,
              "uncovered_vs_audit_911": AUDIT_PACKAGES - audit_stats,
              "uncovered_vs_full_1140": AUDIT_FIXTURES - stats}
    if show_gaps:
        result.update(missing_audit_fixture_keys=missing_audit, missing_fixture_keys=missing_all)
    return result


def build_report(root, approval, show_gaps=False):
    fixtures, native = verified_scope(root, approval)
    require(sum(row["required_by_audit"] for row in fixtures.values()) <= AUDIT_PACKAGES
            and all(sum(row["season"] == season for row in fixtures.values()) <= 380
                    for season in SEASONS), "FIXTURE_COUNT_EXCEEDS_AUDITED_SCOPE")
    entries = coverage(root, approval, fixtures, native)
    return summarize(fixtures, entries, show_gaps)


def summarize(fixtures, entries, show_gaps=False):
    providers = {p: report_provider(p, fixtures, entries, show_gaps) for p in PROVIDERS}
    pitch = providers["pitchapi"]
    soccer = providers["soccer-data"]
    candidate = next((p for p in PROVIDERS if providers[p]["uncovered_vs_audit_911"] == 0
                      and not providers[p]["conflicts_require_review"]), None)
    pilot_ids = {}
    for season in SEASONS:
        candidates = sorted(
            (key, meta["native_ids"]["soccer-data"]) for key, meta in fixtures.items()
            if meta["required_by_audit"] and meta["season"] == season
            and re.fullmatch(r"match_[A-Za-z0-9]{1,48}", meta["native_ids"].get("soccer-data", ""))
        )
        if candidates:
            pilot_ids[season] = candidates[0][1]
    if show_gaps and len(pilot_ids) == len(SEASONS):
        soccer["pilot_native_ids_local_only"] = pilot_ids
    return {
        "status": "CANDIDATE_FOR_READ_ONLY_PREFLIGHT" if candidate else "BLOCKED_STATS_UNVERIFIED",
        "mode": "OFFLINE_METADATA_ONLY", "provider_api_calls": 0, "authorized_attempts": 0,
        "reviewed_fixture_keys": len(fixtures),
        "reviewed_audit_fixture_keys": sum(row["required_by_audit"] for row in fixtures.values()),
        "providers": providers, "candidate_provider": candidate,
        "pitchapi_cost_stats_only": {"audit": pitch["uncovered_vs_audit_911"],
                                     "full": pitch["uncovered_vs_full_1140"],
                                     "current_account_quota": None},
        "soccer_data_estimates": {
            "audit": soccer_data_cost(soccer["uncovered_vs_audit_911"]),
            "full": soccer_data_cost(soccer["uncovered_vs_full_1140"]),
            "pilot_ceiling": PILOT_CAP, "pilot_seasons_mapped": len(pilot_ids),
            "pilot_scope_review_possible": candidate is None and not soccer["conflicts_require_review"]
            and len(pilot_ids) == len(SEASONS),
            "current_account_quota": None,
        },
        "cards_modeling": "BLOCKED_DEFINITIONS_UNVERIFIED",
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.home() / "KB3/private/eng-archive-metadata")
    parser.add_argument("--allowlist-sha256", help="Digest from independent local scope review")
    parser.add_argument("--show-gaps", action="store_true", help="Include private local fixture keys")
    args = parser.parse_args(argv)
    try:
        require(args.root.is_absolute() and ".." not in args.root.parts, "ROOT_MUST_BE_ABSOLUTE")
        require(args.allowlist_sha256 is not None, "REVIEWED_ALLOWLIST_REQUIRED")
        approval = read_metadata(args.root, "allowlist.json", args.allowlist_sha256)
        report = build_report(args.root, approval, args.show_gaps)
        code = 0
    except Blocked as exc:
        report = {"status": str(exc)}
        code = 1
    except (OSError, ValueError, TypeError):
        report = {"status": "LOCAL_METADATA_UNAVAILABLE_OR_INVALID"}
        code = 1
    report.update(provider_api_calls=0, authorized_attempts=0)
    print(json.dumps(report, indent=2, sort_keys=True))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
