"""Assemble, verify or locally sign a T16.4 public result observation."""

import argparse
from datetime import datetime, timezone
from getpass import getpass
import hashlib
import json
import os
from pathlib import Path
import sys

from cryptography.hazmat.primitives import serialization

from research.t16 import owner_attestation as attestation
from research.t16 import shifted_kickoff_append as prior
from research.t16.shifted_kickoff_owner_readonly import canon, need, utc

ROOT = prior.ROOT
DOMAIN = "T16.4/public-result-observation/v1"
SCHEMA = "KB3_T16_4_PUBLIC_RESULT_OBSERVATION_V1"
READING_SCHEMA = "KB3_T16_4_PUBLIC_PAGE_READING_V1"
CONFIRMATION = "PODPISUJĘ WYŁĄCZNIE NOWĄ OBSERWACJĘ T16.4"
MANIFEST = "public-observation-manifest.json"
LAST_PRIOR_CHECK = utc("2026-12-28T09:50:53Z")
AUXERRE, PSG, RADOM = "m_1ronn6", "m_264TKg", "m_4dpQ5H"
SOURCES = {
    "fra-results.json": (prior.RESULT_SOURCE["FRA"], "result", (AUXERRE, PSG)),
    "fra-kickoffs.json": ("https://ligue1.com/fr/articles/l1_article_6040-", "kickoff", (AUXERRE, PSG)),
    "pol-match.json": (prior.RESULT_SOURCE["POL"], "match", (RADOM,)),
    "pol-report.json": (
        "https://ekstraklasa.org/aktualnosci/skrot-radomiak-radom-00-wisla-krakow-okazji-nie-brakowalo/",
        "report", (RADOM,),
    ),
}
METHODS = {"PUBLIC_PAGE_RENDER_FACTS", "PUBLIC_WEB_READER_RENDER_FACTS"}


def raw_sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def read_file(path):
    need(path.is_file() and not path.is_symlink(), f"MISSING_REGULAR_FILE: {path.name}")
    with path.open("rb") as source:
        raw = source.read(65537)
    need(0 < len(raw) <= 65536, f"FILE_SIZE: {path.name}")
    return raw


def historical_context(root):
    audit = prior.capture_index(root)
    review = prior.pinned_review(root)
    scores = {
        row["native_match_id"]: row["external_candidate_final_score_90min"]
        for row in prior.read_pinned_json(root / prior.CROSSCHECK, prior.CROSSCHECK_GIT_BLOB)["entries"]
    }
    return audit, review, scores


def verified_reading(raw, filename, audit, review, scores, now):
    url, kind, expected_cases = SOURCES[filename]
    reading = attestation.read_json(raw)
    need(isinstance(reading, dict) and set(reading) == {
        "schema", "method", "source_url", "started_at_utc", "observed_at_utc", "facts",
    } and reading["schema"] == READING_SCHEMA and reading["method"] in METHODS
         and reading["source_url"] == url, f"PUBLIC_SOURCE: {filename}")
    start, observed = utc(reading["started_at_utc"]), utc(reading["observed_at_utc"])
    facts = reading["facts"]
    need(isinstance(facts, dict) and set(facts) == set(expected_cases), f"PUBLIC_CASE_SET: {filename}")
    for native, fact in facts.items():
        historical = audit[native]
        expected = review[native]
        kickoff = utc(expected["provider_revised_kickoff_utc"])
        need(max(LAST_PRIOR_CHECK, utc(historical["observed_at_utc"])) < start <= observed <= now
             and start >= utc(historical["maturity_utc"]), f"PUBLIC_OBSERVATION_CLOCK: {native}")
        # Pages describe the scheduled revised kickoff for FRA and match time for POL.
        core = {
            "competition": prior.COMPETITION[expected["league"]], "season": "2026/2027",
            "home": expected["owner_reported_home_name"], "away": expected["owner_reported_away_name"],
            "match_date": kickoff.date().isoformat(),
        }
        if kind in {"result", "match", "report"}:
            core.update(score_home=scores[native]["home"], score_away=scores[native]["away"],
                        period="REGULATION_90_PLUS_STOPPAGE", status="FINAL_ON_PAGE")
            need(type(fact.get("score_home")) is int and type(fact.get("score_away")) is int,
                 f"PUBLIC_SCORE_TYPE: {native}")
        if kind in {"kickoff", "match"}:
            core["revised_kickoff_utc"] = kickoff.strftime("%Y-%m-%dT%H:%M:%SZ")
        need(fact == core, f"PUBLIC_RESULT_OR_IDENTITY_CONFLICT: {native}")
    return reading


def build_manifest(directory, *, now, root=ROOT):
    audit, review, scores = historical_context(root)
    sources = {}
    results = {}
    for filename, (_, kind, _) in SOURCES.items():
        raw = read_file(directory / filename)
        reading = verified_reading(raw, filename, audit, review, scores, now)
        sources[filename] = {key: reading[key] for key in (
            "source_url", "method", "started_at_utc", "observed_at_utc"
        )} | {"sha256": raw_sha256(raw), "size_bytes": len(raw)}
        for native, fact in reading["facts"].items():
            historical = audit[native]
            case = results.setdefault(native, {
                "forecast_id": historical["forecast_id"], "league": historical["league"],
                "sources": [], "first_result_publication_utc": None,
            })
            case["sources"].append(filename)
            case.update(fact)
    return {
        "schema": SCHEMA, "scope": "PUBLIC_CORROBORATION_ONLY",
        "prior_audit": {
            "repository_path": prior.CAPTURE_INDEX.as_posix(),
            "sha256": prior.CAPTURE_INDEX_SHA256,
            "source_plan_sha256": prior.owner.PIN,
            "historical_capture_status": "UNAVAILABLE",
        },
        "sources": sources, "cases": results,
    }


def manifest_bytes(manifest):
    return (json.dumps(manifest, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode()


def verify_packet(directory, *, now, root=ROOT):
    expected = build_manifest(directory, now=now, root=root)
    path = directory / MANIFEST
    raw = read_file(path)
    need(raw == manifest_bytes(expected), "PUBLIC_MANIFEST_BYTES_MISMATCH")
    return expected, raw_sha256(raw)


def owner_payload(manifest_sha256, reviewed):
    return {"schema": SCHEMA, "scope": "OWNER_REVIEW_OF_PUBLIC_OBSERVATION_ONLY",
            "manifest_sha256": manifest_sha256, "reviewed_at_utc": reviewed.isoformat()}


def verify_signature(raw, manifest, pin, *, now, public):
    payload = attestation.verify(attestation.read_json(raw), DOMAIN, public)
    reviewed = utc(payload["reviewed_at_utc"])
    latest = max(utc(source["observed_at_utc"]) for source in manifest["sources"].values())
    need(latest <= reviewed <= now and payload == owner_payload(pin, reviewed),
         "PUBLIC_OWNER_SCOPE_OR_CLOCK")


def sign_locally(args, manifest, pin):
    need(sys.stdin.isatty() and sys.stderr.isatty(), "OWNER_INTERACTIVE_CONFIRMATION_REQUIRED")
    for native, case in manifest["cases"].items():
        print(f'{native}: {case["home"]} – {case["away"]} {case["score_home"]}:{case["score_away"]}'
              f' ({case["revised_kickoff_utc"]})', file=sys.stderr)
        for filename in case["sources"]:
            source = manifest["sources"][filename]
            print(f'  {source["observed_at_utc"]} {source["source_url"]}', file=sys.stderr)
    print(f"Manifest SHA256 {pin}", file=sys.stderr)
    print(f"Po weryfikacji stron wpisz {CONFIRMATION}", file=sys.stderr, flush=True)
    need(input().strip() == CONFIRMATION, "OWNER_NOT_CONFIRMED")
    public = attestation.trusted_key()
    key_bytes = args.owner_key.read_bytes()
    try:
        private = serialization.load_pem_private_key(key_bytes, password=None)
    except TypeError:
        private = serialization.load_pem_private_key(key_bytes, password=getpass("Hasło klucza PEM: ").encode())
    reviewed = datetime.now(timezone.utc)
    payload = owner_payload(pin, reviewed)
    envelope = attestation.sign(payload, DOMAIN, private, public)
    raw = canon(envelope) + b"\n"
    verify_signature(raw, manifest, pin, now=reviewed, public=public)
    # Exclusive creation preserves any earlier signature and never follows a symlink.
    with open(args.signature, "xb", opener=private_output) as output:
        output.write(raw)


def private_output(path, flags):
    return os.open(path, flags, 0o600)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for name in ("assemble", "verify", "sign"):
        command = commands.add_parser(name)
        command.add_argument("directory", type=Path)
        if name != "assemble":
            command.add_argument("--signature", type=Path, required=name == "sign")
        if name == "sign":
            command.add_argument("--owner-key", type=Path, required=True)
    args = parser.parse_args(argv)
    now = datetime.now(timezone.utc)
    try:
        if args.action == "assemble":
            manifest = build_manifest(args.directory, now=now)
            with (args.directory / MANIFEST).open("xb") as output:
                output.write(manifest_bytes(manifest))
        manifest, pin = verify_packet(args.directory, now=now)
        status = "CONTENT_VERIFIED_OWNER_SIGNATURE_PENDING"
        if args.action == "sign":
            sign_locally(args, manifest, pin)
            status = "OWNER_PUBLIC_OBSERVATION_SIGNED"
        elif args.action == "verify" and args.signature:
            verify_signature(read_file(args.signature), manifest, pin, now=now, public=attestation.trusted_key())
            status = "OWNER_PUBLIC_OBSERVATION_SIGNATURE_VERIFIED"
        print(f"{status} cases={len(manifest['cases'])} manifest_sha256={pin}")
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        print(f"T16.4: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
