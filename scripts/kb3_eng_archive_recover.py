"""Recover the exact audited ENG scope from independently reviewed local metadata."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
from uuid import uuid4

from scripts import kb3_eng_archive_plan as plan
from scripts import kb3_soccer_data_schema as schema
from scripts.kb3_eng_archive_plan import (
    AUDIT_PACKAGES, CARDS, CORE, PROVIDERS, SEASONS, SHA256, Blocked,
    read_metadata, require, shape, token,
)

PRIVATE = Path.home() / "KB3/private"
PROOF_FILE = "scope-evidence.json"
MANIFEST_FILE = "manifest.candidate.json"
PROTECTED = "ENG_TEST_2026_27"


def encoded(value):
    return (json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def kickoff_in_season(value, season):
    year = int(season[:4])
    kickoff = schema.utc(value)
    require(schema.utc(f"{year}-07-01T00:00:00Z") <= kickoff
            < schema.utc(f"{year + 1}-07-01T00:00:00Z"), "KICKOFF_OUTSIDE_HISTORICAL_SEASON")
    return schema.stamp(kickoff.timestamp())


def batch_rows(doc, key):
    rows = doc[key]
    require(type(doc["schema"]) is int and doc["schema"] == 1 and doc["league"] == "ENG"
            and isinstance(rows, list), "INVALID_ENG_EXPORT")
    return rows


def recover(root, proof_sha):
    """The out-of-band pin authenticates the custodian's approved source list."""
    require(root.is_absolute() and ".." not in root.parts, "ROOT_MUST_BE_ABSOLUTE")
    require(proof_sha is not None, "REVIEWED_SCOPE_EVIDENCE_REQUIRED")
    try:
        proof = read_metadata(root, PROOF_FILE, proof_sha)
    except FileNotFoundError:
        raise Blocked("ENG_SCOPE_EVIDENCE_FILE_MISSING") from None
    shape(proof, "schema", "league", "seasons", "protected_scope", "review_reference",
          "method", "sources")
    require(type(proof["schema"]) is int and proof["schema"] == 1 and proof["league"] == "ENG"
            and proof["seasons"] == list(SEASONS) and proof["protected_scope"] == PROTECTED
            and proof["method"] == "CUSTODIAN_VERIFIED_RECORD_AND_NATIVE_ID_EXCLUSION",
            "DISJOINTNESS_EVIDENCE_REQUIRED")
    token(proof["review_reference"])
    sources = proof["sources"]
    require(isinstance(sources, list), "INVALID_APPROVED_SOURCE_LIST")
    seen = {PROOF_FILE, MANIFEST_FILE, "pilot-approval.json"}
    by_kind = {kind: [] for kind in ("audit", "fixtures", "archive", "soccer_catalog")}
    for entry in sources:
        shape(entry, "kind", "file", "sha256", "provenance", "record_disjoint")
        kind = entry["kind"]
        name = entry["file"]
        require(isinstance(kind, str) and kind in by_kind and isinstance(name, str)
                and name not in seen and entry["record_disjoint"] is True,
                "SOURCE_SCOPE_NOT_APPROVED")
        token(entry["provenance"])
        token(entry["sha256"], SHA256)
        seen.add(name)
        by_kind[kind].append(entry)

    def opened(entry):
        try:
            return read_metadata(root, entry["file"], entry["sha256"])
        except FileNotFoundError:
            raise Blocked("ENG_APPROVED_" + entry["kind"].upper() + "_FILE_MISSING") from None

    require(len(by_kind["audit"]) == 1, "EXACT_AUDIT_EXPORT_REQUIRED")
    require(len(by_kind["fixtures"]) == 1, "AUDITED_FIXTURE_INDEX_REQUIRED")
    require(len(by_kind["soccer_catalog"]) <= 1, "CONFLICTING_SOCCER_CATALOG")
    audit = opened(by_kind["audit"][0])
    shape(audit, "schema", "league", "audit_reference", "required_ids")
    token(audit["audit_reference"])
    keys = [token(key) for key in batch_rows(audit, "required_ids")]
    required = set(keys)
    require(len(keys) == len(required) == AUDIT_PACKAGES, "EXACT_911_AUDIT_KEYS_REQUIRED")

    index = opened(by_kind["fixtures"][0])
    shape(index, "schema", "league", "fixtures")
    fixtures = {}
    identities = set()
    for row in batch_rows(index, "fixtures"):
        shape(row, "id", "season", "kickoff_utc", "home", "away")
        key, home, away = (token(row[field]) for field in ("id", "home", "away"))
        season = row["season"]
        require(season in SEASONS and home != away, "FIXTURE_OUTSIDE_AUDITED_SCOPE")
        kickoff = kickoff_in_season(row["kickoff_utc"], season)
        identity = (season, kickoff, home, away)
        require(key not in fixtures and identity not in identities, "DUPLICATE_FIXTURE_IDENTITY")
        identities.add(identity)
        fixtures[key] = {**row, "kickoff_utc": kickoff, "required_by_audit": key in required,
                         "native_ids": {}}
    require(required <= fixtures.keys(), "AUDITED_FIXTURE_KEY_MISSING")
    require(all(n <= 380 for n in Counter(row["season"] for row in fixtures.values()).values()),
            "FIXTURE_COUNT_EXCEEDS_AUDITED_SCOPE")

    catalog = read_soccer_catalog(opened(by_kind["soccer_catalog"][0])) if by_kind["soccer_catalog"] else None
    packets = {}
    mappings = {}
    for entry in by_kind["archive"]:
        ingest_archive(opened(entry), fixtures, mappings, packets, catalog)
    packed = [
        {"provider": provider, "id": key, "payload_sha256": sha,
         "verified_90m": verified, "both_sides_fields": list(fields)}
        for (provider, key), copies in sorted(packets.items())
        for sha, verified, fields in sorted(copies)
    ]
    return {
        "schema": 1, "status": "CANDIDATE_REQUIRES_INDEPENDENT_ACCEPTANCE",
        "league": "ENG", "seasons": list(SEASONS), "protected_scope": PROTECTED,
        "disjoint_evidence_sha256": proof_sha, "review_reference": proof["review_reference"],
        "source_pins": sources, "audit_reference": audit["audit_reference"],
        "required_fixture_ids": sorted(required),
        "fixtures": [fixtures[key] for key in sorted(fixtures)],
        "packets": packed, "soccer_catalog": catalog,
    }


def read_soccer_catalog(doc):
    shape(doc, "schema", "league", "competition_id", "coverage")
    competition = schema.native(doc["competition_id"], "competition")
    require(competition != schema.COMPETITION, "FOREIGN_COMPETITION")
    coverage = {}
    ids = set()
    for row in batch_rows(doc, "coverage"):
        shape(row, "season", "season_id", "covered_team_stats")
        season = row["season"]
        native = schema.native(row["season_id"], "season")
        require(season in SEASONS and season not in coverage and native not in ids,
                "CONFLICTING_SOCCER_CATALOG")
        ids.add(native)
        coverage[season] = {"season_id": native,
                            "covered_team_stats": schema.integer(row["covered_team_stats"], 0, 380)}
    require(set(coverage) == set(SEASONS), "SOCCER_CATALOG_SEASON_MISSING")
    return {"competition_id": competition, "coverage": coverage}


def ingest_archive(doc, fixtures, mappings, packets, catalog):
    shape(doc, "schema", "league", "provider", "season", "mappings", "packets")
    provider, season = doc["provider"], doc["season"]
    require(provider in PROVIDERS and season in SEASONS, "ARCHIVE_OUTSIDE_AUDITED_SCOPE")
    local = {}
    for row in batch_rows(doc, "mappings"):
        extra = ("competition_id", "season_id", "home_team_id", "away_team_id") if provider == "soccer-data" else ()
        shape(row, "id", "native_id", "kickoff_utc", "home", "away", *extra)
        key, native = token(row["id"]), token(row["native_id"])
        fixture = fixtures.get(key)
        require(fixture is not None and fixture["season"] == season
                and kickoff_in_season(row["kickoff_utc"], season) == fixture["kickoff_utc"]
                and (row["home"], row["away"]) == (fixture["home"], fixture["away"]),
                "ARCHIVE_FIXTURE_IDENTITY_MISMATCH")
        mapped = fixture["native_ids"].get(provider)
        require(native not in local and (mapped is None or mapped == native)
                and mappings.setdefault((provider, native), key) == key,
                "AMBIGUOUS_ARCHIVE_MAPPING")
        if extra:
            schema.native(native, "match")
            competition = schema.native(row["competition_id"], "competition")
            native_season = schema.native(row["season_id"], "season")
            home = schema.native(row["home_team_id"], "team")
            away = schema.native(row["away_team_id"], "team")
            require(home != away and competition != schema.COMPETITION and (catalog is None or
                    (competition == catalog["competition_id"] and
                     native_season == catalog["coverage"][season]["season_id"])),
                    "SOCCER_CROSSWALK_MISMATCH")
            wire = {name: row[name] for name in extra}
            require(fixture.setdefault("soccer_wire", wire) == wire, "SOCCER_CROSSWALK_MISMATCH")
        fixture["native_ids"][provider] = native
        local[native] = key

    for row in batch_rows(doc, "packets"):
        shape(row, "native_id", "payload_sha256", "verified_90m", "both_sides_fields")
        key = local.get(token(row["native_id"]))
        require(key is not None, "PACKET_OUTSIDE_APPROVED_ARCHIVE_MAPPING")
        fields = row["both_sides_fields"]
        require(type(row["verified_90m"]) is bool and isinstance(fields, list)
                and all(field in CORE + CARDS for field in fields)
                and len(set(fields)) == len(fields), "INVALID_PACKET_METADATA")
        packets.setdefault((provider, key), set()).add((
            token(row["payload_sha256"], SHA256), row["verified_90m"], tuple(sorted(fields)),
        ))


def coverage_report(manifest, show_gaps=False):
    fixtures = {row["id"]: row for row in manifest["fixtures"]}
    entries = {}
    for row in manifest["packets"]:
        entries.setdefault((row["provider"], row["id"]), set()).add(
            (row["payload_sha256"], row["verified_90m"], tuple(row["both_sides_fields"])))
    return plan.summarize(fixtures, entries, show_gaps)


def save_candidate(root, raw):
    """Publish a complete file without following links or overwriting an earlier run."""
    require(len(raw) <= plan.MAX_METADATA_BYTES, "ENG_CANDIDATE_TOO_LARGE")
    require(all(not ((parent / ".git").is_file() or (parent / ".git/HEAD").exists())
                for parent in (root, *root.parents)),
            "PRIVATE_OUTPUT_DIRECTORY_REQUIRED")
    with plan.metadata_directory(root) as directory:
        info = os.fstat(directory)
        require(info.st_uid == os.getuid() and info.st_mode & 0o077 == 0,
                "PRIVATE_OUTPUT_DIRECTORY_REQUIRED")
        temporary = ".candidate-" + uuid4().hex
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=directory)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            try:
                os.link(temporary, MANIFEST_FILE, src_dir_fd=directory, dst_dir_fd=directory)
            except FileExistsError:
                read_metadata(root, MANIFEST_FILE, sha256(raw))
        finally:
            os.unlink(temporary, dir_fd=directory)
        os.fsync(directory)

def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=PRIVATE / "eng-archive-intake")
    cli.add_argument("--proof-sha256", help="Independent pin of the scope evidence")
    cli.add_argument("--write-candidate", action="store_true")
    args = cli.parse_args(argv)
    code = 1
    try:
        manifest = recover(args.root, args.proof_sha256)
        raw = encoded(manifest)
        if args.write_candidate:
            save_candidate(args.root, raw)
        report = coverage_report(manifest)
        report.update(manifest_status=manifest["status"], candidate_sha256=sha256(raw),
                      candidate_written=args.write_candidate)
        code = 0
    except (Blocked, schema.Stop) as exc:
        report = {"status": str(exc)}
    except FileNotFoundError:
        report = {"status": "APPROVED_ENG_INPUT_MISSING"}
    except (OSError, ValueError, TypeError, RecursionError):
        report = {"status": "APPROVED_ENG_INPUT_INVALID_OR_UNAVAILABLE"}
    print(json.dumps({**report, "authorized_attempts": 0, "provider_api_calls": 0}, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
