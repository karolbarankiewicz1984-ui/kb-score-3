"""ENG 1140 historical collection: six disjoint, separately reserved batches."""
from __future__ import annotations

import argparse
import base64
import gzip
import hashlib
import io
import json
import os
import re
import sys
import tempfile
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

# Isolated invocation (-I) loads only the adjacent, reviewed adapter.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import kb3_eng_pitchapi_pilot as pilot

COHORT_SHA = "5a07240802066391e82b6e9c15cbc1c7fb9f89d176afdec29b67d9ab20c15952"
DIAGNOSTIC_RUN = 50547124795
PILOT_RUN = 50545888491
TOTAL = 1140
REUSE = 3
CAP = TOTAL - REUSE
BATCH_SIZE = 190
BATCHES = 6
CHUNK_COUNT = 6
CHUNK_SIZE = 30000
INTERVAL = 0.5
BATCH_SECONDS = 8 * 60
FULL_MARKER_PREFIX = "refs/tags/kb3-eng-hist-2023-2026-retro-v1-full-stats-batch-"


def need(condition, reason):
    pilot.require(condition, reason)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def json_bytes(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def read_json(raw):
    return json.loads(raw, object_pairs_hook=pilot.unique_object)


def marker(batch):
    need(type(batch) is int and 0 <= batch < BATCHES, "FULL_BATCH_INVALID")
    return f"{FULL_MARKER_PREFIX}{batch:02d}-reserved"


def observed_time(row, fixture):
    observed = datetime.fromisoformat(row["observed_at_utc"])
    need(observed.utcoffset() == timedelta(0) and
         observed >= pilot.kickoff(fixture) + timedelta(hours=3),
         "FULL_OBSERVATION_CLOCK_INVALID")
    return observed


def valid_fields(fields):
    need(isinstance(fields, dict) and set(fields) <= set(pilot.FIELDS), "FULL_FIELDS_INVALID")
    for pair in fields.values():
        need(isinstance(pair, dict) and set(pair) == {"home", "away"} and all(
            type(n) is int and 0 <= n <= 999999 for n in pair.values()), "FULL_COUNT_INVALID")
    if "shots_total" in fields and "shots_on_target" in fields:
        need(all(fields["shots_on_target"][s] <= fields["shots_total"][s] for s in ("home", "away")),
             "FULL_SHOTS_CONTRADICTION")
    return fields


def inputs(plan_raw, cohort_raw, reuse_raw):
    plan, fixtures = pilot.parse_plan(plan_raw)
    need(digest(cohort_raw) == COHORT_SHA, "FULL_COHORT_PIN_MISMATCH")
    pilot.verify_cohort(plan, cohort_raw)
    cohort = read_json(cohort_raw)
    need(isinstance(cohort, dict) and cohort.get("cohort_id") == pilot.COHORT_ID
         and cohort["match_count"] == TOTAL, "FULL_COHORT_SCOPE_INVALID")
    by_id = pilot.match_index(cohort["matches"], pilot.COHORT_MATCHES_PER_SEASON)
    expected = [min((row for row in fixtures if row["season"] == season),
                    key=lambda row: row["chronological_rank_in_season"]) for season in pilot.SEASONS]
    reuse = read_json(reuse_raw)
    need(reuse["phase"] == "shots_diagnostic" and reuse["plan_id"] == pilot.COHORT_ID
         and reuse["plan_sha256"] == pilot.PLAN_SHA and reuse["expected_matches"] == REUSE
         and reuse["attempted_http_requests"] == REUSE and reuse["validated_responses"] == REUSE
         and reuse["complete_all_four"] == REUSE and
         reuse["complete_both_sides_by_field"] == dict.fromkeys(pilot.FIELDS, REUSE),
         "FULL_REUSE_REPORT_INVALID")
    rows = reuse["fixtures"]
    need(isinstance(rows, list) and len(rows) == REUSE and
         [row["fixture"] for row in rows] == [row["match_id"] for row in expected],
         "FULL_REUSE_SCOPE_MISMATCH")
    reused = {}
    for row in rows:
        fixture = by_id[row["fixture"]]
        need(row["season"] == fixture["season"] and row["state"] == "observed"
             and row["http_status"] == 200 and set(valid_fields(row["fields"])) == set(pilot.FIELDS),
             "FULL_REUSE_ROW_INVALID")
        observed_time(row, fixture)
        # Bind the original diagnostic receipt, without inventing a raw-payload digest.
        reused[row["fixture"]] = {**row, "source": "reused_shots_diagnostic",
                                  "diagnostic_run_id": DIAGNOSTIC_RUN}
    remaining = sorted((row for mid, row in by_id.items() if mid not in reused),
                       key=lambda row: (row["season"], pilot.kickoff(row), row["match_id"]))
    batches = [remaining[i:i+BATCH_SIZE] for i in range(0, len(remaining), BATCH_SIZE)]
    need(len(remaining) == CAP and len(batches) == BATCHES, "FULL_REMAINING_SCOPE_INVALID")
    return by_id, reused, batches


def encode_input(cohort_raw, reuse_raw):
    payload = json_bytes({"cohort": base64.b64encode(cohort_raw).decode(),
                          "reuse": base64.b64encode(reuse_raw).decode()})
    return gzip.compress(payload, mtime=0)


def decode_input(packed):
    need(len(packed) <= CHUNK_SIZE * CHUNK_COUNT, "FULL_PACK_TOO_LARGE")
    with gzip.GzipFile(fileobj=io.BytesIO(packed)) as stream:
        raw = stream.read(2_000_001)
    need(len(raw) <= 2_000_000, "FULL_INPUT_TOO_LARGE")
    data = read_json(raw)
    need(set(data) == {"cohort", "reuse"}, "FULL_PACK_SCHEMA_INVALID")
    return tuple(base64.b64decode(data[k], validate=True) for k in ("cohort", "reuse"))


def approval_for(packed, cohort_raw, reuse_raw, fingerprint, now):
    need(re.fullmatch(r"[A-F0-9]{40}|[A-F0-9]{64}", fingerprint), "FULL_RECIPIENT_INVALID")
    return {
        "route": "GET_ENG_HIST_STATS_REMAINING",
        "plan_sha256": pilot.PLAN_SHA, "cohort_sha256": digest(cohort_raw),
        "reuse_report_sha256": digest(reuse_raw), "packed_sha256": digest(packed),
        "prior_pilot_run_id": PILOT_RUN, "diagnostic_run_id": DIAGNOSTIC_RUN,
        "max_additional_http_attempts": CAP, "reused_complete": REUSE, "batch_count": BATCHES,
        "cost_policy": "owner_accepts_possible_cost",
        "expires_utc": (now + timedelta(hours=3)).isoformat(),
        "recipient_fingerprint": fingerprint,
    }


def verify_approval(raw, packed, cohort_raw, reuse_raw, now):
    a = read_json(raw)
    expected = approval_for(packed, cohort_raw, reuse_raw, a["recipient_fingerprint"], now)
    need(set(a) == set(expected), "FULL_APPROVAL_FIELDS_INVALID")
    for key, value in expected.items():
        if key != "expires_utc":
            need(type(a[key]) is type(value) and a[key] == value, "FULL_APPROVAL_SCOPE_INVALID")
    expiry = datetime.fromisoformat(a["expires_utc"])
    need(expiry.utcoffset() == timedelta(0) and now < expiry
         and expiry <= now + timedelta(hours=3), "FULL_APPROVAL_EXPIRED_OR_INVALID")
    return a


def prepare(plan, cohort, reuse, fingerprint, out):
    plan_raw, cohort_raw, reuse_raw = [p.read_bytes() for p in (plan, cohort, reuse)]
    _, _, batches = inputs(plan_raw, cohort_raw, reuse_raw)
    packed = encode_input(cohort_raw, reuse_raw)
    encoded = base64.b64encode(packed).decode()
    need(len(encoded) <= CHUNK_COUNT * CHUNK_SIZE, "FULL_SECRET_CHUNK_LIMIT")
    approval = approval_for(packed, cohort_raw, reuse_raw, fingerprint, datetime.now(timezone.utc))
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    for i in range(CHUNK_COUNT):
        (out / f"ENG_FULL_INPUT_{i:02d}").write_text(encoded[i*CHUNK_SIZE:(i+1)*CHUNK_SIZE] or ".")
    (out / "ENG_FULL_APPROVAL").write_bytes(json_bytes(approval))
    print("FULL_INPUT_READY", TOTAL, "reused", REUSE, "remaining", CAP,
          "batches", [len(b) for b in batches])


def status_ref(token, ref, send):
    status, _ = send("api.github.com", "GET", f"/repos/{pilot.REPO}/git/ref/{ref.removeprefix('refs/')}", {
        "Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
        "User-Agent": "kb3-eng-full-stats",
    })
    return status


def collect_batch(fixtures, key, send, now, deadline, wait=time.sleep, monotonic=time.monotonic):
    rows = []
    attempts = 0
    stop = monotonic() + BATCH_SECONDS
    for fixture in fixtures:
        if now() + timedelta(seconds=30) >= deadline or monotonic() + 30 >= stop:
            break
        if attempts:
            wait(INTERVAL)
        attempts += 1
        row = {"fixture": fixture["match_id"], "season": fixture["season"],
               "state": "unavailable_or_invalid", "source": "pitchapi_stats"}
        rows.append(row)
        try:
            status, body = send("api.pitchapi.dev", "GET",
                f"/v1/matches/{fixture['match_id']}/stats", {
                    "X-API-KEY": key, "Accept": "application/json", "User-Agent": "kb3-eng-full-stats",
                })
            row["http_status"] = status
            row["observed_at_utc"] = now().isoformat()
            if status != 200:
                row["state"] = "http_error"
                break
            observed_time(row, fixture)
            diag = {}
            row["fields"] = valid_fields(pilot.parse_counts(body, fixture, diag))
            row["diagnostic"] = diag
            row["stats_payload_sha256"] = digest(body)
            row["state"] = "observed"
        except (OSError, pilot.http.client.HTTPException, ValueError, TypeError, KeyError, AttributeError):
            break
    return rows, attempts


def launch(batch, env, send, recipient_factory, now, output, wait=time.sleep):
    marker(batch)
    need(env["GITHUB_REPOSITORY"] == pilot.REPO and env["GITHUB_REF"] == "refs/heads/main"
         and env["GITHUB_EVENT_NAME"] == "workflow_dispatch" and env["GITHUB_RUN_ATTEMPT"] == "1"
         and env.get("GITHUB_ACTOR") == pilot.OWNER and env.get("GITHUB_TRIGGERING_ACTOR") == pilot.OWNER
         and re.fullmatch(r"[a-f0-9]{40}", env["GITHUB_SHA"]), "FULL_WORKFLOW_CONTEXT_INVALID")
    token, key = env["GH_TOKEN"], env["PITCHAPI_API_KEY"]
    need(bool(token) and re.fullmatch(r"[!-~]{1,512}", key), "FULL_CREDENTIAL_MISSING")
    chunks = [env[f"ENG_FULL_INPUT_{i:02d}"] for i in range(CHUNK_COUNT)]
    need(all(x == "." or 0 < len(x) <= CHUNK_SIZE for x in chunks), "FULL_CHUNK_INVALID")
    packed = base64.b64decode("".join(x for x in chunks if x != "."), validate=True)
    cohort_raw, reuse_raw = decode_input(packed)
    plan_raw = base64.b64decode(env["ENG_PILOT_PLAN_B64"], validate=True)
    _, reused, batches = inputs(plan_raw, cohort_raw, reuse_raw)
    a = verify_approval(env["ENG_FULL_APPROVAL"], packed, cohort_raw, reuse_raw, now())
    fixtures = batches[batch]
    need(not output.exists(), "FULL_OUTPUT_EXISTS")
    with tempfile.TemporaryDirectory(prefix="eng-full-") as directory:
        recipient = recipient_factory(directory, env["ENG_PILOT_RECIPIENT"].encode(),
                                      a["recipient_fingerprint"])
        verify_approval(env["ENG_FULL_APPROVAL"], packed, cohort_raw, reuse_raw, now())
        for ref in (pilot.MARKER, pilot.DIAGNOSTIC_MARKER, *(marker(i) for i in range(batch))):
            need(status_ref(token, ref, send) == 200, "FULL_PRIOR_RESERVATION_MISSING")
        need(status_ref(token, marker(batch), send) == 404, "FULL_BATCH_ALREADY_RESERVED")
        pilot.reserve_once(token, env["GITHUB_SHA"], send, marker(batch))
        rows, attempts = collect_batch(fixtures, key, send, now,
            datetime.fromisoformat(a["expires_utc"]), wait)
        observed = [row for row in rows if row["state"] == "observed"]
        report = {"schema": "eng-full-count-batch-v1", "batch": batch,
                  "cohort_sha256": COHORT_SHA, "plan_sha256": pilot.PLAN_SHA,
                  "reuse_report_sha256": digest(reuse_raw), "expected_matches": len(fixtures),
                  "attempted_http_requests": attempts, "validated_responses": len(observed),
                  "complete_both_sides_by_field": {f: sum(f in r["fields"] for r in observed) for f in pilot.FIELDS},
                  "complete_all_four": sum(set(r["fields"]) == set(pilot.FIELDS) for r in observed),
                  "fixtures": rows, "reused": list(reused.values()) if batch == 0 else []}
        ciphertext = recipient.encrypt(json_bytes(report))
        need(bool(ciphertext), "FULL_CIPHERTEXT_EMPTY")
        with tempfile.NamedTemporaryFile(dir=output.parent) as spool:
            spool.write(ciphertext)
            spool.flush()
            os.link(spool.name, output)
    return len(observed) == len(fixtures)


def combine(plan, cohort, reuse, reports, output):
    cohort_raw, reuse_raw = cohort.read_bytes(), reuse.read_bytes()
    by_id, reused, batches = inputs(plan.read_bytes(), cohort_raw, reuse_raw)
    accepted = dict(reused)
    seen = set()
    attempted = 0
    for path in sorted(reports.glob("eng-full-batch-*.json")):
        r = read_json(path.read_bytes())
        i = r["batch"]
        marker(i)
        need(i not in seen and r["schema"] == "eng-full-count-batch-v1"
             and r["cohort_sha256"] == COHORT_SHA and r["plan_sha256"] == pilot.PLAN_SHA
             and r["reuse_report_sha256"] == digest(reuse_raw)
             and r["expected_matches"] == len(batches[i]), "FULL_BATCH_REPORT_SCOPE_INVALID")
        seen.add(i)
        rows = r["fixtures"]
        need(type(r["attempted_http_requests"]) is int and r["attempted_http_requests"] == len(rows)
             and len(rows) <= len(batches[i]) and
             [x["fixture"] for x in rows] == [x["match_id"] for x in batches[i][:len(rows)]],
             "FULL_BATCH_REPORT_ORDER_INVALID")
        attempted += len(rows)
        if i == 0:
            need(r["reused"] == list(reused.values()), "FULL_REUSE_EVIDENCE_CHANGED")
        else:
            need(r["reused"] == [], "FULL_REUSE_DUPLICATED")
        observed = 0
        for row in rows:
            if row["state"] != "observed":
                continue
            mid = row["fixture"]
            need(mid not in accepted and row["season"] == by_id[mid]["season"]
                 and row["source"] == "pitchapi_stats" and row["http_status"] == 200
                 and re.fullmatch(r"[a-f0-9]{64}", row["stats_payload_sha256"]),
                 "FULL_OBSERVATION_PROVENANCE_INVALID")
            observed_time(row, by_id[mid])
            valid_fields(row["fields"])
            accepted[mid] = row
            observed += 1
        need(r["validated_responses"] == observed, "FULL_BATCH_RESPONSE_COUNT_INVALID")
    need(attempted <= CAP, "FULL_TOTAL_CAP_EXCEEDED")
    complete = sum(set(x["fields"]) == set(pilot.FIELDS) for x in accepted.values())
    result = {"schema": "eng-historical-full-counts-v1", "cohort_sha256": COHORT_SHA,
              "research_only": True, "training_allowed": False,
              "native_all_period": True, "ninety_minute_independent_evidence": False,
              "expected_matches": TOTAL, "reused_complete": REUSE,
              "additional_attempts": attempted, "observed_matches": len(accepted),
              "complete_both_sides_by_field": {f: sum(f in x["fields"] for x in accepted.values()) for f in pilot.FIELDS},
              "complete_all_four": complete, "batches_received": sorted(seen),
              "rows": [dict(row, identity=by_id[mid]) for mid, row in sorted(accepted.items())]}
    with output.open("xb") as f:
        f.write(json_bytes(result))
    print(json.dumps({k:v for k,v in result.items() if k != "rows"}, indent=2))
    print("FULL_COUNTS_READY_FOR_REVIEW" if len(accepted) == TOTAL else "FULL_COUNTS_PARTIAL_REVIEW")


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    p = sub.add_parser("prepare")
    for name in ("plan", "cohort", "reuse", "out"):
        p.add_argument("--"+name, type=Path, required=True)
    p.add_argument("--fingerprint", required=True)
    p = sub.add_parser("collect")
    p.add_argument("--batch", required=True, type=int)
    p = sub.add_parser("combine")
    for name in ("plan", "cohort", "reuse", "reports", "output"):
        p.add_argument("--"+name, type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.action == "prepare":
            prepare(args.plan, args.cohort, args.reuse, args.fingerprint, args.out)
            return 0
        if args.action == "combine":
            combine(args.plan, args.cohort, args.reuse, args.reports, args.output)
            return 0
        marker(args.batch)
        output = Path(f"eng-full-batch-{args.batch:02d}.json.gpg")
        done = launch(args.batch, os.environ, pilot.request, pilot.Recipient,
                      lambda: datetime.now(timezone.utc), output)
        print("FULL_BATCH_SEALED" if done else "FULL_BATCH_PARTIAL_SEALED")
        return 0 if done else 1
    except pilot.PilotError as error:
        print(str(error))
        return 1
    except Exception:
        print("FULL_PREFLIGHT_OR_EXECUTION_FAILED")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
