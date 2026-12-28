"""Verify the three historical T16.4 cases and stage them in a research-only ledger."""

import argparse
from contextlib import closing
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import sys

from research.t16 import forward_cohort_guard as cohort
from research.t16 import shifted_kickoff_owner_readonly as owner
from scripts.kb3_settle_snapshot import DB_PATH, HOST_PROOF_EVENT_PATTERNS, MAIN, blob, git


ROOT = Path(__file__).resolve().parents[2]
PLAN = Path("research/t16/evidence/shifted-kickoff-owner-plan-2026-12-28.json")
REVIEW = Path("data/audits/KB3_SHIFTED_KICKOFF_OWNER_OFFICIAL_REVIEW_2026-12-28.json")
REVIEW_GIT_BLOB = "b2956fd5a59b4248d0957662dddef8687538b3fe"
CROSSCHECK = Path("data/audits/KB3_SHIFTED_KICKOFF_EXTERNAL_CROSSCHECK_2026-11-24.json")
CROSSCHECK_GIT_BLOB = "a40484caa0c93455b9ca916c30e8af8ed0a060e1"
CASES = {"m_1ronn6", "m_264TKg", "m_4dpQ5H"}
COMPETITION = {"FRA": "Ligue 1", "POL": "Ekstraklasa"}
RESULT_SOURCE = {
    "FRA": "https://ligue1.com/en/articles/l1_article_6054-j10-les-enseignements-du-week-end-ligue-1-2026-2027",
    "POL": "https://ekstraklasa.org/mecz/3141ed0a-7da2-482a-8126-065afd29c91d/radomiak-radom-wisla-krakow/relacja/",
}
SCHEMA = "KB3_T16_4_SHIFTED_OFFICIAL_REVIEW_V1"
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


def unique_json_fields(pairs):
    fields = dict(pairs)
    need(len(fields) == len(pairs), "REVIEW_PACKET_DUPLICATE_FIELD")
    return fields


def pinned_review(root):
    review = read_pinned_json(root / REVIEW, REVIEW_GIT_BLOB)
    need(review["source_plan_sha256"] == owner.PIN and review["approval_for_write"] is False,
         "OFFICIAL_REVIEW_SCOPE")
    return {r["native_match_id"]: r for r in review["cases"] if r["native_match_id"] in CASES}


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


def verified_events(packet_path, packet_sha, snapshot_sha, snapshot_as_of, official, cases,
                    mapping, crosscheck, now):
    """Bind the owner-reviewed packet to the actual archived excerpts and source scope."""
    raw = packet_path.read_bytes()
    need(cohort.digest(packet_sha) and hashlib.sha256(raw).hexdigest() == packet_sha, "REVIEW_PACKET_SHA256")
    packet = json.loads(raw, object_pairs_hook=unique_json_fields)
    reviewed = utc(packet["reviewed_at_utc"])
    need(packet["schema"] == SCHEMA and packet["source_plan_sha256"] == owner.PIN
         and packet["snapshot_sha256"] == snapshot_sha
         and utc(packet["snapshot_as_of_utc"]) == utc(snapshot_as_of)
         and utc(snapshot_as_of) <= reviewed <= now and packet["reviewer"].strip(), "REVIEW_PACKET_SCOPE")
    need(packet["eng_test_scope"] == "ENG_ONLY_IDENTITY_CHECKED"
         and packet["destination"] == "RESEARCH_JOURNAL_ONLY_EXCLUDED_FROM_TRAIN_EVAL",
         "REVIEW_PACKET_PROTECTED_SCOPE")
    results = {r["native_match_id"]: r for r in packet["results"]}
    need(set(results) == set(cases) and len(results) == len(packet["results"]), "REVIEW_RESULT_CASES")
    mapped = {r["native_match_id"]: r for r in mapping}
    events = []
    for native, case in sorted(cases.items()):
        r, m, ref = results[native], mapped[native], official[native]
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
        if r.get("source_published_at_utc") is not None:
            need(utc(case["provider_revised_kickoff_utc"]) < utc(r["source_published_at_utc"]) <= observed,
                 "RESULT_PUBLICATION_CLOCK")
        content_sha = r["content_sha256"]
        need(cohort.digest(content_sha), "RESULT_CONTENT_PIN")
        content_path = packet_path.parent / f"{content_sha}.capture"
        need(content_path.is_file() and not content_path.is_symlink() and content_path.stat().st_size > 0
             and cohort.hashfile(content_path) == content_sha, "RESULT_CONTENT_PIN")
        home, away = r["score_home"], r["score_away"]
        need(all(type(n) is int and 0 <= n <= 30 for n in (home, away)), "RESULT_SCORE")
        need({"home": home, "away": away} == crosscheck[native], "HISTORICAL_RESULT_CONFLICT")
        outcome = "1" if home > away else "2" if home < away else "X"
        events.append({**case, "source": "PitchAPI", "season": cohort.SEASON, "market": "1X2_90MIN",
                       "outcome": outcome, "result_receipt": r, "review_packet_sha256": packet_sha,
                       "reviewed_at_utc": packet["reviewed_at_utc"], "snapshot_sha256": snapshot_sha,
                       "snapshot_as_of_utc": snapshot_as_of, "source_plan_sha256": owner.PIN,
                       "official_review_git_blob": REVIEW_GIT_BLOB,
                       "historical_crosscheck_git_blob": CROSSCHECK_GIT_BLOB, "eligible_for_train_eval": False,
                       "production_approved": False})
    return events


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
    parser.add_argument("--db", type=Path, required=True, help="Verified M0 snapshot copy")
    parser.add_argument("--db-sha256", required=True)
    parser.add_argument("--snapshot-as-of", required=True)
    parser.add_argument("--owner-key", type=Path, help="Only on the owner's machine")
    parser.add_argument("--review-packet", type=Path)
    parser.add_argument("--review-packet-sha256", help="Independently authenticated packet byte hash")
    parser.add_argument("--stage-research-journal", type=Path)
    parser.add_argument("--current-main-revision", help="Required with staging; freshly fetched main SHA")
    args = parser.parse_args(argv)
    try:
        plan, manifests, official, cases = preflight(ROOT, args.db, args.db_sha256, args.snapshot_as_of)
        credentials = (args.owner_key, args.review_packet, args.review_packet_sha256)
        if not any(credentials) and not args.stage_research_journal and not args.current_main_revision:
            print(json.dumps({"status": "PREFLIGHT_ONLY", "cases": cases,
                              "remaining": ["LOCAL_NATIVE_MAPPING", "AUTHENTICATED_OFFICIAL_REVIEW"],
                              "production_writes": 0}, sort_keys=True))
            return 0
        need(all(credentials), "OWNER_KEY_AND_AUTHENTICATED_PACKET_REQUIRED")
        fingerprint = next(iter(manifests.values()))["recipient_fingerprint_sha256"]
        need(owner.key_fingerprint(args.owner_key) == fingerprint, "OWNER_KEY_FINGERPRINT_MISMATCH")
        mapping = owner.review(plan, ROOT, args.owner_key)
        earlier = read_pinned_json(ROOT / CROSSCHECK, CROSSCHECK_GIT_BLOB)
        crosscheck = {r["native_match_id"]: r["external_candidate_final_score_90min"] for r in earlier["entries"]}
        now = datetime.now(timezone.utc)
        events = verified_events(args.review_packet, args.review_packet_sha256, args.db_sha256,
                                 args.snapshot_as_of, official, cases, mapping, crosscheck, now)
        added = 0
        if args.stage_research_journal:
            need(args.stage_research_journal.resolve() != args.db.resolve()
                 and cohort.hashfile(args.db) == args.db_sha256, "SOURCE_PIN_OR_JOURNAL_PATH")
            verify_current_main(ROOT, args.current_main_revision, args.db_sha256)
            added = append_research(args.stage_research_journal, events, now)
        print(json.dumps({"status": "RESEARCH_REVIEW_PASS", "event_sha256": [owner.sha(e) for e in events],
                          "research_appends": added, "production_writes": 0}, sort_keys=True))
        return 0
    except (ValueError, KeyError, TypeError, AttributeError, OSError, sqlite3.Error) as error:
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
