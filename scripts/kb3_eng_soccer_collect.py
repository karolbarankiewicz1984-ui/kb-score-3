"""Plan an ENG pilot offline, or run its separately approved bounded batch."""
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import json
import sqlite3
import time
from pathlib import Path

from scripts import kb3_eng_archive_recover as recovery
from scripts import kb3_soccer_data_autorun as auto
from scripts import kb3_soccer_data_collector as c
from scripts.kb3_eng_archive_plan import (
    CORE, PILOT_CAP, SEASONS, SHA256, Blocked, read_metadata, shape, token,
)
from scripts.kb3_eng_soccer_pilot import Fixture, validate_detail, validate_stats

PHASE = "eng-pilot-v1"
APPROVAL_FILE = "pilot-approval.json"
REVIEW_FIELDS = ("terms_reviewed", "pro_account_verified", "exclusive_account_use",
                 "wire_contract_reviewed", "userland_offline_reviewed")
SQL = """
CREATE TABLE IF NOT EXISTS eng_pilot_approval (
    id INTEGER PRIMARY KEY CHECK(id=1), sha TEXT NOT NULL, plan_sha TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS eng_pilot_calls (
    probe_id INTEGER UNIQUE REFERENCES auto_probes(id),
    attempt_id INTEGER UNIQUE REFERENCES attempts(id),
    CHECK ((probe_id IS NULL) != (attempt_id IS NULL))
);
"""


@dataclass(frozen=True)
class Request:
    kind: str
    fixture: Fixture

    @property
    def endpoint(self):
        return c.Request(self.kind, match_id=self.fixture.match_id).endpoint

    @property
    def checkpoint_key(self):
        return f"soccer-data:ENG:{self.fixture.season}:{self.endpoint}"


def reviewed_manifest(root, proof_sha, manifest_sha):
    c.require(manifest_sha is not None, "REVIEWED_ENG_MANIFEST_REQUIRED")
    manifest = recovery.recover(root, proof_sha)
    c.require(recovery.sha256(recovery.encoded(manifest)) == manifest_sha,
              "MANIFEST_SCOPE_OR_SOURCE_CHANGED")
    c.require(read_metadata(root, recovery.MANIFEST_FILE, manifest_sha) == manifest,
              "MANIFEST_SCOPE_OR_SOURCE_CHANGED")
    return manifest


def make_plan(manifest, manifest_sha):
    coverage = recovery.coverage_report(manifest, show_gaps=True)
    c.require(coverage["candidate_provider"] is None, "ARCHIVE_PREFLIGHT_HAS_PRIORITY")
    soccer = coverage["providers"]["soccer-data"]
    c.require(not soccer["conflicts_require_review"], "SOCCER_ARCHIVE_CONFLICT_REVIEW_REQUIRED")
    catalog = manifest["soccer_catalog"]
    c.require(catalog is not None, "REVIEWED_SOCCER_CATALOG_REQUIRED")
    gaps = set(soccer["missing_audit_fixture_keys"])
    fixtures = []
    for season in SEASONS:
        c.require(catalog["coverage"][season]["covered_team_stats"] > 0,
                  "SOCCER_HISTORICAL_COVERAGE_UNVERIFIED")
        row = next((row for row in manifest["fixtures"]
                    if row["season"] == season and row["id"] in gaps and "soccer_wire" in row), None)
        c.require(row is not None, "PILOT_AUDITED_MATCH_MAPPING_MISSING")
        wire = row["soccer_wire"]
        fixtures.append(Fixture(season, wire["competition_id"], wire["season_id"],
                                row["native_ids"]["soccer-data"], wire["home_team_id"],
                                wire["away_team_id"], row["kickoff_utc"]))
    requests = [Request(kind, fixture) for fixture in fixtures for kind in ("details", "stats")]
    plan = {"phase": PHASE, "proof_sha256": manifest["disjoint_evidence_sha256"],
            "manifest_sha256": manifest_sha, "probe": auto.PROBE_ENDPOINT,
            "requests": [{"fixture": asdict(request.fixture), "endpoint": request.endpoint}
                         for request in requests], "attempt_ceiling": PILOT_CAP}
    return requests, recovery.sha256(recovery.encoded(plan))


def approval(root, sha, plan_sha, manifest_sha, now):
    c.require(sha is not None, "SEPARATE_ENG_PILOT_APPROVAL_REQUIRED")
    data = read_metadata(root, APPROVAL_FILE, sha)
    shape(data, "schema", "phase", "plan_sha256", "manifest_sha256", "account_key_sha256",
          "max_attempts", "expires_utc", *REVIEW_FIELDS)
    c.require(type(data["schema"]) is int and data["schema"] == 1 and data["phase"] == PHASE
              and data["plan_sha256"] == plan_sha and data["manifest_sha256"] == manifest_sha
              and all(data[field] is True for field in REVIEW_FIELDS), "ENG_APPROVAL_SCOPE_MISMATCH")
    token(data["account_key_sha256"], SHA256)
    c.integer(data["max_attempts"], 7, PILOT_CAP)
    expires = c.schema.utc(data["expires_utc"]).timestamp()
    c.require(now < expires, "ENG_PILOT_APPROVAL_EXPIRED")
    return data, expires


def checkpoint(db, request):
    row = db.execute("""
        SELECT b.body,b.sha,r.sha,r.endpoint,r.observed_utc,r.quota,
               r.decision,r.status,a.endpoint,eng.attempt_id,cp.normalized
        FROM checkpoints cp LEFT JOIN receipts r ON r.id=cp.receipt_id
        LEFT JOIN raw b ON b.sha=r.raw_sha LEFT JOIN attempts a ON a.id=r.request_id
        LEFT JOIN eng_pilot_calls eng ON eng.attempt_id=a.id
        WHERE cp.endpoint=?
    """, (request.checkpoint_key,)).fetchone()
    if row is None:
        return None
    raw, sha, receipt_sha, endpoint, observed, quota, decision, status, reserved, call, normalized = row
    c.require(raw is not None and c.digest(raw) == sha == receipt_sha
              and endpoint == reserved == request.checkpoint_key and call is not None
              and quota is not None and (decision, status) == ("ACCEPTED", 200),
              "ENG_CHECKPOINT_INTEGRITY_FAILURE")
    now = c.schema.utc(observed).timestamp()
    c.quota_snapshot(json.loads(quota), now)
    c.require(c.json_text(validate(db, request, raw, now)) == normalized,
              "ENG_CHECKPOINT_INTEGRITY_FAILURE")
    return raw


def validate(db, request, raw, now):
    fixture = request.fixture
    body = c.schema.decode(raw)
    c.schema.check_private_payload(body, competition_id=fixture.competition_id,
                                   season_id=fixture.season_id)
    if request.kind == "details":
        return validate_detail(c.schema, fixture, raw, observed_utc=c.schema.stamp(now))
    detail = checkpoint(db, Request("details", fixture))
    c.require(detail is not None, "ENG_VERIFIED_DETAIL_REQUIRED")
    result = validate_stats(c.schema, fixture, detail, raw, observed_utc=c.schema.stamp(now))
    c.require(result["complete_core"], "ENG_PILOT_INCOMPLETE_CORE")
    return result


def setup(db, approval_sha, plan_sha):
    auto.setup_ledger(db)
    auto.check_history(db)
    db.executescript(SQL)
    for table in ("eng_pilot_approval", "eng_pilot_calls"):
        for action in ("UPDATE", "DELETE"):
            db.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_no_{action}
                           BEFORE {action} ON {table}
                           BEGIN SELECT RAISE(ABORT, 'IMMUTABLE_HISTORY'); END""")
    existing = db.execute("SELECT sha,plan_sha FROM eng_pilot_approval WHERE id=1").fetchone()
    c.require(existing is None or existing == (approval_sha, plan_sha),
              "ENG_PILOT_APPROVAL_ALREADY_BOUND")
    unresolved = db.execute("""
        SELECT 1 FROM eng_pilot_calls e
        LEFT JOIN receipts r ON r.request_id=e.attempt_id
        LEFT JOIN auto_probe_results p ON p.probe_id=e.probe_id
        WHERE (e.attempt_id IS NOT NULL AND
               (r.status IS NOT 200 OR r.decision IS NOT 'ACCEPTED' OR r.quota IS NULL))
           OR (e.probe_id IS NOT NULL AND
               (p.status IS NOT 200 OR p.decision IS NOT 'ACCEPTED' OR p.quota IS NULL))
    """).fetchone()
    c.require(unresolved is None, "ENG_PILOT_ATTEMPT_REVIEW_REQUIRED")
    with db:
        db.execute("INSERT OR IGNORE INTO eng_pilot_approval VALUES (1,?,?)",
                   (approval_sha, plan_sha))


def prior_batch(db, now):
    latest = db.execute("""
        SELECT MAX(started) FROM (
            SELECT started FROM attempts UNION ALL SELECT started FROM auto_probes
        )
    """).fetchone()[0]
    if latest is None:
        return c.day_window(now)[1], c.WINDOWS["day"] - 1
    observed, quota = auto.latest_evidence(db)
    boundary = max(latest, observed)
    c.require(now >= boundary, "CLOCK_MOVED_BACKWARDS")
    c.require(now >= boundary + auto.WAIT_SECONDS, "ENG_BATCH_WAIT_61_SECONDS")
    daily = quota["day"]
    remaining = daily["remaining"] - c.reservation_count(db, observed)
    if daily["reset"] > now:
        c.require(remaining > c.WINDOWS["day"] - c.CAP_DAY, "LOCAL_DAILY_LIMIT")
    return daily["reset"], remaining - 1


def run(db, requests, plan_sha, approval_sha, config, expires, *, key, send, clock):
    """Use one R11f-style batch on the locked R11d store and ledger."""
    def check_expiry(now):
        c.require(now < expires, "ENG_PILOT_APPROVAL_EXPIRED")

    check_expiry(clock())
    c.require(c.digest(key) == config["account_key_sha256"], "ENG_APPROVED_ACCOUNT_MISMATCH")
    setup(db, approval_sha, plan_sha)
    pending = [request for request in requests if checkpoint(db, request) is None]
    for request in pending:
        exists = db.execute("SELECT 1 FROM attempts WHERE endpoint=?",
                            (request.checkpoint_key,)).fetchone()
        c.require(exists is None, "ENG_CHECKPOINT_OR_ATTEMPT_REVIEW_REQUIRED")
    spent = db.execute("SELECT COUNT(*) FROM eng_pilot_calls").fetchone()[0]
    if not pending:
        return {"status": "ENG_PILOT_COMPLETE", "attempts": 0, "total_reservations": spent}
    cap = config["max_attempts"]
    c.require(spent + 1 + len(pending) <= cap, "ENG_PILOT_CALL_LIMIT")
    now = clock()
    daily_ceiling = prior_batch(db, now)
    check_expiry(now)
    _, observed, quota = auto.probe(
        db, key.decode("ascii"), send=send, clock=clock, emit=lambda _: None,
        max_daily_remaining=daily_ceiling,
        on_reserve=lambda rid: db.execute("INSERT INTO eng_pilot_calls(probe_id) VALUES (?)", (rid,)),
    )
    now = clock()
    start, end = c.day_window(now)
    budget = min(auto.BATCH_CAP, cap - spent - 1,
                 c.CAP_DAY - c.reservation_count(db, start, end, include_start=True),
                 c.CAP_MINUTE - c.reservation_count(db, now - 60),
                 quota["day"]["remaining"] - (c.WINDOWS["day"] - c.CAP_DAY),
                 quota["minute"]["remaining"])
    if budget <= 0:
        return {"status": "LOCAL_OR_PROVIDER_LIMIT", "attempts": 1, "total_reservations": spent + 1}

    day_reset = quota["day"]["reset"]
    batch_config = {"phase": "stats", "seed": (observed, quota),
                    "first_pilot_reviewed": True, "max_attempts": cap}

    def before_reserve(now):
        check_expiry(now)
        c.require(c.day_window(now)[1] == day_reset, "ENG_UTC_RESET_REQUIRES_NEW_PROBE")
        daily = c.available_quota(db, batch_config, now)["day"]["remaining"]
        c.require(daily > c.WINDOWS["day"] - c.CAP_DAY, "PROVIDER_QUOTA_STOP")

    batch = iter(pending[:budget])
    result = c.collect_batch(
        db, approval_sha, batch_config, lambda: next(batch, None), key=key, send=send, clock=clock,
        strict_quota=True, validate=validate, before_reserve=before_reserve,
        on_reserve=lambda rid: db.execute("INSERT INTO eng_pilot_calls(attempt_id) VALUES (?)", (rid,)),
    )
    attempts = result["attempts"] + 1
    status = result["status"]
    if status in ("PHASE_COMPLETE", "PHASE_COMPLETE_WITH_DEFERRED_STATS"):
        status = "ENG_PILOT_COMPLETE" if len(pending) <= budget else "ENG_PILOT_RESUME_REQUIRED"
    return {"status": status, "attempts": attempts, "total_reservations": spent + attempts}


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("plan", "run"))
    cli.add_argument("--root", type=Path, default=recovery.PRIVATE / "eng-archive-intake")
    cli.add_argument("--proof-sha256")
    cli.add_argument("--manifest-sha256")
    cli.add_argument("--approval-sha256")
    cli.add_argument("--show-requests", action="store_true", help="Display private local endpoints")
    args = cli.parse_args(argv)
    code = 1
    try:
        manifest = reviewed_manifest(args.root, args.proof_sha256, args.manifest_sha256)
        requests, plan_sha = make_plan(manifest, args.manifest_sha256)
        if args.phase == "plan":
            report = {"status": "ENG_PILOT_PLAN_READY", "plan_sha256": plan_sha,
                      "provider_api_calls": 0, "authorized_attempts": 0,
                      "matches": len(requests) // 2, "data_requests": len(requests),
                      "first_batch_attempts": len(requests) + 1, "attempt_ceiling": PILOT_CAP}
            if args.show_requests:
                report["requests_local_only"] = [auto.PROBE_ENDPOINT, *(r.endpoint for r in requests)]
            code = 0
        else:
            config, expires = approval(args.root, args.approval_sha256, plan_sha,
                                       args.manifest_sha256, time.time())
            raw_key, _ = c.private_file(c.KEY)
            c.require(c.digest(raw_key.strip()) == config["account_key_sha256"],
                      "ENG_APPROVED_ACCOUNT_MISMATCH")
            with c.archive(c.DEFAULT_STORE, write=True) as db:
                key = c.account_key(db, bind=True)
                report = run(db, requests, plan_sha, args.approval_sha256, config, expires,
                             key=key, send=c.transport, clock=time.time)
            code = 0 if report["status"] in ("ENG_PILOT_COMPLETE", "ENG_PILOT_RESUME_REQUIRED") else 1
    except (Blocked, c.Stop) as exc:
        report = {"status": str(exc)}
    except FileNotFoundError:
        report = {"status": "APPROVED_ENG_INPUT_MISSING"}
    except (OSError, sqlite3.Error, ValueError, TypeError, RecursionError):
        report = {"status": "ENG_INPUT_OR_LEDGER_UNAVAILABLE"}
    if args.phase == "plan":
        report.update(provider_api_calls=0, authorized_attempts=0)
    print(json.dumps(report, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
