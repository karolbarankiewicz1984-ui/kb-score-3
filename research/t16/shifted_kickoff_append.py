"""Verify the three historical T16.4 cases and stage them in a research-only ledger."""

import argparse
from contextlib import closing
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import tempfile

from cryptography.hazmat.primitives import serialization

from research.t16 import forward_cohort_guard as cohort
from research.t16 import owner_attestation as attestation
from research.t16 import shifted_kickoff_owner_readonly as owner
from scripts.kb3_settle_snapshot import DB_PATH, HOST_PROOF_EVENT_PATTERNS, MAIN, blob, git


ROOT = Path(__file__).resolve().parents[2]
PLAN = Path("research/t16/evidence/shifted-kickoff-owner-plan-2026-12-28.json")
REVIEW = Path("data/audits/KB3_SHIFTED_KICKOFF_OWNER_OFFICIAL_REVIEW_2026-12-28.json")
REVIEW_GIT_BLOB = "b2956fd5a59b4248d0957662dddef8687538b3fe"
CROSSCHECK = Path("data/audits/KB3_SHIFTED_KICKOFF_EXTERNAL_CROSSCHECK_2026-11-24.json")
CROSSCHECK_GIT_BLOB = "a40484caa0c93455b9ca916c30e8af8ed0a060e1"
CAPTURE_INDEX = Path("data/audits/KB3_T16_4_SHIFTED_OFFLINE_PREFLIGHT_2026-12-28.json")
CAPTURE_INDEX_SHA256 = "6f367be05c222a25ef195449c70fbf5eb59ccfd25ea3be7ac069139f3ce7bbec"
REPLAY_SNAPSHOT_SHA256 = "7338dcde5134bce1fe83657be4417db02efcfa8c510015e4cf98a1ee5c1f08e0"
REPLAY_SNAPSHOT_UTC = "2026-12-28T02:23:07Z"
CASES = {"m_1ronn6", "m_264TKg", "m_4dpQ5H"}
COMPETITION = {"FRA": "Ligue 1", "POL": "Ekstraklasa"}
RESULT_SOURCE = {
    "FRA": "https://ligue1.com/en/articles/l1_article_6054-j10-les-enseignements-du-week-end-ligue-1-2026-2027",
    "POL": "https://ekstraklasa.org/mecz/3141ed0a-7da2-482a-8126-065afd29c91d/radomiak-radom-wisla-krakow/relacja/",
}
SCHEMA = "KB3_T16_4_SHIFTED_OFFICIAL_REVIEW_V2"
SIGNATURE_DOMAIN = "T16.4/shifted-official-review/v2"
DESTINATION = "RESEARCH_JOURNAL_ONLY_EXCLUDED_FROM_TRAIN_EVAL"
CAPTURE_METHOD = "PUBLIC_WEB_TOOL_RENDERED_EXTRACT_NORMALIZED_FACTS"
CAPTURE_FIELDS = ("source_url", "native_match_id", "competition", "provider_teams_by_side", "kickoff_utc",
                  "score_home", "score_away", "period", "result_status", "capture_started_at_utc",
                  "observed_at_utc", "source_published_at_utc")
JOURNAL_SUFFIX = ".t16-4-research.sqlite"
JOURNAL_DDL = (
    """CREATE TABLE research_settlement (
        forecast_id TEXT NOT NULL PRIMARY KEY, source TEXT NOT NULL, league TEXT NOT NULL,
        season TEXT NOT NULL, native_match_id TEXT NOT NULL, event_sha256 TEXT NOT NULL UNIQUE,
        event_json TEXT NOT NULL, staged_at_utc TEXT NOT NULL,
        UNIQUE (source, league, season, native_match_id)
    )""",
    """CREATE TRIGGER research_no_update BEFORE UPDATE ON research_settlement
       BEGIN SELECT RAISE(ABORT, 'research settlement is append-only'); END""",
    """CREATE TRIGGER research_no_delete BEFORE DELETE ON research_settlement
       BEGIN SELECT RAISE(ABORT, 'research settlement is append-only'); END""",
    """CREATE TRIGGER research_no_replace BEFORE INSERT ON research_settlement
       WHEN EXISTS (SELECT 1 FROM research_settlement WHERE forecast_id = NEW.forecast_id
           OR event_sha256 = NEW.event_sha256 OR (source, league, season, native_match_id)
              = (NEW.source, NEW.league, NEW.season, NEW.native_match_id))
       BEGIN SELECT RAISE(ABORT, 'research settlement already exists'); END""",
)

need = cohort.need
utc = cohort.utc


def read_pinned_json(path, expected_blob):
    raw = path.read_bytes()
    git_blob = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
    need(git_blob == expected_blob, "OFFICIAL_REVIEW_GIT_PIN")
    return json.loads(raw)


def pinned_review(root):
    review = read_pinned_json(root / REVIEW, REVIEW_GIT_BLOB)
    need(review["source_plan_sha256"] == owner.PIN and review["approval_for_write"] is False,
         "OFFICIAL_REVIEW_SCOPE")
    return {r["native_match_id"]: r for r in review["cases"] if r["native_match_id"] in CASES}


def capture_index(root):
    raw = (root / CAPTURE_INDEX).read_bytes()
    need(hashlib.sha256(raw).hexdigest() == CAPTURE_INDEX_SHA256, "CAPTURE_INDEX_PIN")
    entries = attestation.read_json(raw)["cases"]
    need(set(entries) == CASES, "CAPTURE_INDEX_CASES")
    return entries


def source_capture(directory, native, index):
    entry = index[native]
    pin = entry["normalized_public_capture_sha256"]
    need(cohort.digest(pin), "RESULT_CONTENT_PIN")
    path = directory / f"{pin}.capture"
    need(path.is_file() and not path.is_symlink(), "RESULT_CONTENT_MISSING")
    with path.open("rb") as source:
        raw = source.read(16385)
    need(0 < len(raw) <= 16384 and hashlib.sha256(raw).hexdigest() == pin, "RESULT_CONTENT_PIN")
    capture = attestation.read_json(raw)
    need(type(capture) is dict and set(capture) == {*CAPTURE_FIELDS, "method"}
         and capture["method"] == CAPTURE_METHOD, "RESULT_CONTENT_SCHEMA")
    need(capture["native_match_id"] == native and capture["source_url"] == entry["official_result_source"],
         "RESULT_CONTENT_IDENTITY")
    need(all(capture[k] == entry[k] for k in ("capture_started_at_utc", "observed_at_utc"))
         and capture["source_published_at_utc"] is None, "RESULT_CONTENT_CLOCK")
    need(all(type(capture[k]) is int and 0 <= capture[k] <= 30
             for k in ("score_home", "score_away")), "RESULT_CONTENT_SCORE")
    return {k: capture[k] for k in CAPTURE_FIELDS} | {"content_sha256": pin}


def preflight(root, snapshot, snapshot_sha, snapshot_as_of):
    """Check current ledger metadata and the pinned original/revised receipt chain."""
    plan = owner.load_plan(root / PLAN)
    manifests = owner.inventory(plan, root)
    official = pinned_review(root)
    as_of = utc(snapshot_as_of)
    revised_source = plan["sources"][plan["revised"]]
    need(utc(revised_source["run_utc"]) <= as_of <= datetime.now(timezone.utc), "SNAPSHOT_CLOCK")
    need(cohort.digest(snapshot_sha) and cohort.hashfile(snapshot) == snapshot_sha, "SNAPSHOT_SHA256")
    with closing(sqlite3.connect(snapshot.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        rows = cohort.read_rows(db)
        settled = set(map(tuple, db.execute("SELECT league,native_match_id FROM settlements")))
    need(cohort.hashfile(snapshot) == snapshot_sha, "SNAPSHOT_CHANGED")
    by_id = {r["forecast_id"]: r for r in rows}
    need(len(by_id) == len(rows) == len({cohort.fixture(r) for r in rows}), "SNAPSHOT_DUPLICATE_FIXTURE")
    ready = {}
    for case in plan["cases"]:
        native = case["native_match_id"]
        if native not in CASES:
            continue
        fid, league = case["forecast_id"], case["league"]
        row = by_id.get(fid)
        need(row and row["native_match_id"] == native and row["league"] == league
             and row["home_team_id"] == case["frozen_home_team_id"]
             and row["away_team_id"] == case["frozen_away_team_id"]
             and row["captured_at_utc"] == case["frozen_capture_utc"]
             and row["kickoff_utc"] == case["original_frozen_kickoff_utc"]
             and row["source_chain_sha256"] == case["frozen_source_chain_sha256"],
             "FROZEN_IDENTITY_OR_CHAIN_DRIFT")
        need(not row["settled"] and (league, native) not in settled, "ALREADY_SETTLED_IN_SOURCE")
        need(not row["locked"], "PROTECTED_FIT_OR_HOLDOUT")
        revised = utc(case["provider_revised_kickoff_utc"])
        cutoff = min(utc(row["kickoff_utc"]), revised) - timedelta(minutes=90)
        maturity = revised + timedelta(hours=3)
        proof = row["proof"]
        need(cohort.proof_status(row, as_of) == "HOST_PROOF_VERIFIED_IN_SNAPSHOT"
             and re.fullmatch(HOST_PROOF_EVENT_PATTERNS[proof["source"]], proof["github_event_id"])
             and re.fullmatch(r"[a-f0-9]{40}", proof["github_commit_sha"])
             and proof["github_server_event_utc"] == case["host_publication_utc"]
             and utc(row["captured_at_utc"]) < cutoff
             and utc(proof["github_server_event_utc"]) <= cutoff, "EARLIEST_CUTOFF_OR_PROOF")
        need(maturity <= as_of, "REVISED_NOT_MATURE")
        ref = official[native]
        need(ref["forecast_id"] == fid and ref["league"] == league
             and ref["public_official_played_result_corroborated"] is True
             and RESULT_SOURCE[league] in ref["public_official_sources"], "OFFICIAL_SOURCE_SCOPE")
        ready[native] = {
            **case, "cutoff_utc": cutoff.isoformat(), "maturity_utc": maturity.isoformat(),
            "host_proof_id": proof["proof_id"], "host_event_id": proof["github_event_id"],
            "host_proof_commit": proof["github_commit_sha"],
            "original_receipt_sha256": plan["sources"][case["frozen_bundle"]]["report_sha256"],
            "revised_receipt_sha256": revised_source["report_sha256"],
            "revised_source_chain_sha256": revised_source["source_chain_sha256"],
        }
    need(set(ready) == CASES, "HISTORICAL_CASE_SCOPE")
    return plan, manifests, official, ready


def validate_review(packet, capture_dir, index, snapshot_sha, snapshot_as_of, official, cases,
                    crosscheck, now):
    """Bind authenticated facts to the exact archived captures and native cases."""
    reviewed = utc(packet["reviewed_at_utc"])
    need(packet["schema"] == SCHEMA and packet["source_plan_sha256"] == owner.PIN
         and packet["snapshot_sha256"] == snapshot_sha
         and utc(packet["snapshot_as_of_utc"]) == utc(snapshot_as_of)
         and utc(snapshot_as_of) <= reviewed <= now
         and packet["reviewer"] == "KB3_PINNED_OWNER_KEY", "REVIEW_PACKET_SCOPE")
    need(packet["eng_test_scope"] == "ENG_ONLY_IDENTITY_CHECKED"
         and packet["destination"] == DESTINATION,
         "REVIEW_PACKET_PROTECTED_SCOPE")
    results = {r["native_match_id"]: r for r in packet["results"]}
    need(set(results) == set(cases) and len(results) == len(packet["results"]), "REVIEW_RESULT_CASES")
    mapping = packet["native_mapping"]
    mapped = {r["native_match_id"]: r for r in mapping}
    need(set(mapped) == set(cases) and len(mapped) == len(mapping), "REVIEW_NATIVE_MAPPING_CASES")
    events = []
    for native, case in sorted(cases.items()):
        r, m, ref = results[native], mapped[native], official[native]
        capture = source_capture(capture_dir, native, index)
        need(all(type(r[k]) is type(value) and r[k] == value for k, value in capture.items()),
             "RESULT_CONTENT_PACKET_MISMATCH")
        league = case["league"]
        teams = {"home": ref["owner_reported_home_name"], "away": ref["owner_reported_away_name"]}
        need(m["league"] == league and m["original_and_revised_identity_verified"] is True
             and m["provider_teams_by_side"] == teams == r["provider_teams_by_side"]
             and utc(m["revised_kickoff_utc"]) == utc(case["provider_revised_kickoff_utc"])
             and r["forecast_id"] == case["forecast_id"] and r["competition"] == COMPETITION[league]
             and utc(r["kickoff_utc"]) == utc(case["provider_revised_kickoff_utc"]), "RESULT_IDENTITY")
        need(r["source_url"] == RESULT_SOURCE[league] and r["period"] == "REGULATION_90_PLUS_STOPPAGE"
             and r["result_status"] == "PLAYED_FINAL"
             and r["administrative_override_check"] == "NO_SUPERSEDING_DECISION_FOUND"
             and r["consumer_overlap_review"].strip(), "RESULT_SOURCE_OR_STATUS")
        started, observed = utc(r["capture_started_at_utc"]), utc(r["observed_at_utc"])
        need(utc(case["maturity_utc"]) <= started <= observed <= reviewed, "RESULT_OBSERVATION_CLOCK")
        home, away = r["score_home"], r["score_away"]
        need({"home": home, "away": away} == crosscheck[native], "HISTORICAL_RESULT_CONFLICT")
        outcome = "1" if home > away else "2" if home < away else "X"
        events.append({**case, "source": "PitchAPI", "season": cohort.SEASON, "market": "1X2_90MIN",
                       "outcome": outcome, "result_receipt": r, "review_packet_sha256": owner.sha(packet),
                       "reviewed_at_utc": packet["reviewed_at_utc"], "snapshot_sha256": snapshot_sha,
                       "snapshot_as_of_utc": snapshot_as_of, "source_plan_sha256": owner.PIN,
                       "official_review_git_blob": REVIEW_GIT_BLOB,
                       "historical_crosscheck_git_blob": CROSSCHECK_GIT_BLOB, "eligible_for_train_eval": False,
                       "production_approved": False})
    return events


def verified_events(envelope, public, capture_dir, index, snapshot_sha, snapshot_as_of,
                    official, cases, crosscheck, now):
    packet = attestation.verify(envelope, SIGNATURE_DOMAIN, public)
    events = validate_review(packet, capture_dir, index, snapshot_sha, snapshot_as_of,
                             official, cases, crosscheck, now)
    # Pin approvals by canonical signed payload, so re-signing with random PSS salt
    # does not create a different settlement for the same reviewed evidence.
    return [{**event, "owner_signer_sha256": attestation.fingerprint(public)} for event in events]


def write_private_approval(path, envelope):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as receipt:
        tmp = Path(receipt.name)
        try:
            receipt.write(owner.canon(envelope) + b"\n")
            receipt.flush()
            os.fsync(receipt.fileno())
            os.link(tmp, path)
        finally:
            tmp.unlink()


def build_owner_review(capture_dir, index, snapshot_sha, snapshot_as_of, cases, mapping, reviewed):
    results = []
    for native, case in sorted(cases.items()):
        capture = source_capture(capture_dir, native, index)
        results.append({**capture, "forecast_id": case["forecast_id"],
                        "administrative_override_check": "NO_SUPERSEDING_DECISION_FOUND",
                        "consumer_overlap_review": "Previous public review; excluded from independent TRAIN/EVAL."})
    return {"schema": SCHEMA, "source_plan_sha256": owner.PIN, "snapshot_sha256": snapshot_sha,
            "snapshot_as_of_utc": snapshot_as_of, "reviewed_at_utc": reviewed.isoformat(),
            "reviewer": "KB3_PINNED_OWNER_KEY", "eng_test_scope": "ENG_ONLY_IDENTITY_CHECKED",
            "destination": DESTINATION, "native_mapping": mapping, "results": results}


def confirm_review(results):
    need(sys.stdin.isatty() and sys.stderr.isatty(), "OWNER_INTERACTIVE_CONFIRMATION_REQUIRED")
    for row in results:
        teams = row["provider_teams_by_side"]
        print(f'{row["native_match_id"]} {row["competition"]}: {teams["home"]} – {teams["away"]} '
              f'{row["score_home"]}:{row["score_away"]}, kickoff {row["kickoff_utc"]}, '
              f'odczyt {row["observed_at_utc"]}', file=sys.stderr)
        print(row["source_url"], file=sys.stderr)
    print("Jeżeli zweryfikowałeś wyniki regulaminowe i brak decyzji zmieniającej rezultat, "
          "wpisz ZATWIERDZAM T16.4 WYŁĄCZNIE BADAWCZO", file=sys.stderr, flush=True)
    need(input().strip() == "ZATWIERDZAM T16.4 WYŁĄCZNIE BADAWCZO", "OWNER_NOT_CONFIRMED")


def append_research(journal, events, now):
    """Atomically append the batch. An exact replay is a no-op; a conflict rolls back."""
    need(journal.name.endswith(JOURNAL_SUFFIX) and not journal.is_symlink(), "RESEARCH_JOURNAL_PATH")
    need(not journal.exists() or journal.stat().st_nlink == 1, "RESEARCH_JOURNAL_ALIAS")
    need(bool(events) and all(e["production_approved"] is False and e["eligible_for_train_eval"] is False
                             for e in events), "RESEARCH_EVENT_SCOPE")
    with closing(sqlite3.connect(journal, isolation_level=None)) as db:
        db.execute("BEGIN IMMEDIATE")
        try:
            schema = {sql for (sql,) in db.execute("SELECT sql FROM sqlite_master WHERE sql IS NOT NULL")}
            if not schema:
                for sql in JOURNAL_DDL:
                    db.execute(sql)
            else:
                need(schema == set(JOURNAL_DDL), "RESEARCH_JOURNAL_SCHEMA")
            added = 0
            for event in events:
                identity = cohort.fixture(event)
                fid = event["forecast_id"]
                raw, pin = owner.canon(event).decode(), owner.sha(event)
                existing = db.execute(
                    """SELECT event_sha256,event_json FROM research_settlement
                       WHERE forecast_id=? OR (source,league,season,native_match_id)=(?,?,?,?)""",
                    (fid, *identity),
                ).fetchall()
                if existing:
                    need(existing == [(pin, raw)], "RESEARCH_SETTLEMENT_CONFLICT")
                    continue
                db.execute("INSERT INTO research_settlement VALUES(?,?,?,?,?,?,?,?)",
                           (fid, *identity, pin, raw, now.isoformat()))
                added += 1
            db.execute("COMMIT")
        except BaseException:
            db.execute("ROLLBACK")
            raise
    return added


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=ROOT / DB_PATH, help="Verified M0 snapshot copy")
    parser.add_argument("--db-sha256", default=REPLAY_SNAPSHOT_SHA256)
    parser.add_argument("--snapshot-as-of", default=REPLAY_SNAPSHOT_UTC)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--approve-review-dir", type=Path, help="Local directory with pinned captures")
    action.add_argument("--review-packet", type=Path, help="Verify a signed owner-review.json")
    keys = parser.add_mutually_exclusive_group()
    keys.add_argument("--owner-key", type=Path, help="Only on the owner's machine")
    keys.add_argument("--key-directory", type=Path, help="Search an explicit private directory for the owner key")
    parser.add_argument("--stage-research-journal", type=Path)
    parser.add_argument("--current-main-revision", help="Required with staging; freshly fetched main SHA")
    args = parser.parse_args(argv)
    try:
        plan, manifests, official, cases = preflight(ROOT, args.db, args.db_sha256, args.snapshot_as_of)
        if not any((args.approve_review_dir, args.review_packet, args.stage_research_journal,
                    args.current_main_revision, args.owner_key, args.key_directory)):
            print(json.dumps({"status": "PREFLIGHT_ONLY", "cases": cases,
                              "remaining": ["LOCAL_NATIVE_MAPPING", "AUTHENTICATED_OFFICIAL_REVIEW"],
                              "production_writes": 0}, sort_keys=True))
            return 0
        need(args.approve_review_dir or args.review_packet, "SIGNED_OWNER_PACKET_REQUIRED")
        public = attestation.trusted_key(ROOT)
        need(attestation.fingerprint(public) == next(iter(manifests.values()))["recipient_fingerprint_sha256"],
             "OWNER_ANCHOR_SOURCE_MISMATCH")
        index = capture_index(ROOT)
        earlier = read_pinned_json(ROOT / CROSSCHECK, CROSSCHECK_GIT_BLOB)
        crosscheck = {r["native_match_id"]: r["external_candidate_final_score_90min"] for r in earlier["entries"]}
        now = datetime.now(timezone.utc)
        if args.approve_review_dir:
            need(not args.stage_research_journal and not args.current_main_revision, "APPROVAL_MUST_BE_READ_ONLY")
            directory = args.approve_review_dir.resolve(strict=True)
            need(not directory.is_relative_to(ROOT.resolve()), "OWNER_REVIEW_DIRECTORY_MUST_BE_PRIVATE")
            path = directory / "owner-review.json"
            if not path.exists():
                need(args.owner_key or args.key_directory, "OWNER_LOCAL_KEY_REQUIRED")
                key = args.owner_key or owner.find_local_key(args.key_directory, attestation.fingerprint(public))
                need(owner.key_fingerprint(key) == attestation.fingerprint(public), "OWNER_KEY_FINGERPRINT_MISMATCH")
                mapping = [r for r in owner.review(plan, ROOT, key) if r["native_match_id"] in cases]
                packet = build_owner_review(directory, index, args.db_sha256, args.snapshot_as_of, cases, mapping, now)
                validate_review(packet, directory, index, args.db_sha256,
                                args.snapshot_as_of, official, cases, crosscheck, now)
                confirm_review(packet["results"])
                now = datetime.now(timezone.utc)
                packet["reviewed_at_utc"] = now.isoformat()
                private = serialization.load_pem_private_key(key.read_bytes(), password=None)
                envelope = attestation.sign(packet, SIGNATURE_DOMAIN, private, public)
                verified_events(envelope, public, directory, index, args.db_sha256,
                                args.snapshot_as_of, official, cases, crosscheck, now)
                write_private_approval(path, envelope)
        else:
            need(not args.owner_key and not args.key_directory, "VERIFICATION_USES_PUBLIC_KEY_ONLY")
            path = args.review_packet
        need(path.is_file() and not path.is_symlink(), "SIGNED_OWNER_PACKET_REQUIRED")
        envelope = attestation.read_json(path.read_bytes())
        events = verified_events(envelope, public, path.parent, index, args.db_sha256,
                                 args.snapshot_as_of, official, cases, crosscheck, now)
        added = 0
        if args.stage_research_journal:
            need(args.stage_research_journal.resolve() != args.db.resolve()
                 and cohort.hashfile(args.db) == args.db_sha256, "SOURCE_PIN_OR_JOURNAL_PATH")
            verify_current_main(ROOT, args.current_main_revision, args.db_sha256)
            added = append_research(args.stage_research_journal, events, now)
        print(json.dumps({"status": "RESEARCH_REVIEW_PASS", "event_sha256": [owner.sha(e) for e in events],
                          "research_appends": added, "production_writes": 0}, sort_keys=True))
        return 0
    except (ValueError, KeyError, TypeError, AttributeError, EOFError, OSError, sqlite3.Error) as error:
        # Exceptions from input parsing can quote paths, scores, or key bytes.
        message = str(error)
        code = message if message.isascii() and message.replace("_", "").isupper() \
            and message.replace("_", "").isalpha() else "INVALID_INPUT_OR_LEDGER"
        print("SHIFTED_SETTLEMENT_BLOCKED", code, file=sys.stderr)
        return 2


def verify_current_main(root, expected_revision, snapshot_sha):
    """Confirm the staging source against the owner's freshly fetched main ref."""
    need(isinstance(expected_revision, str) and re.fullmatch(r"[a-f0-9]{40}", expected_revision),
         "CURRENT_MAIN_REVISION_REQUIRED")
    current = git(root, "CURRENT_MAIN_UNAVAILABLE", "rev-parse", "--verify", MAIN).decode().strip()
    need(current == expected_revision, "CURRENT_MAIN_REVISION_DRIFT")
    db_bytes, _ = blob(root, current, DB_PATH, error="CURRENT_MAIN_LEDGER_UNAVAILABLE")
    need(hashlib.sha256(db_bytes).hexdigest() == snapshot_sha, "CURRENT_MAIN_LEDGER_DRIFT")


if __name__ == "__main__":
    raise SystemExit(main())
