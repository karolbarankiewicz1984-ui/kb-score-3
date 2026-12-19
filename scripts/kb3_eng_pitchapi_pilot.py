"""One-shot, separately approved collection of four historical ENG counts."""

import argparse
import base64
import hashlib
import http.client
import json
import math
import os
import re
import subprocess
import tempfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path


COHORT_ID = "ENG_HIST_2023_2026_RETRO_V1"
PLAN_SHA = "2367e6bcd31a4cb4b7e8741bdfa9f60a5d5c99fba6f59cdd2b9936ed33ce425e"
REPO = "karolbarankiewicz1984-ui/kb-score-3"
OWNER = "karolbarankiewicz1984-ui"
MARKER = "refs/tags/kb3-eng-hist-2023-2026-retro-v1-reserved"
DIAGNOSTIC_MARKER = "refs/tags/kb3-eng-hist-2023-2026-retro-v1-shots-diagnostic-reserved"
DIAGNOSTIC_COUNT = 3
PRIOR_PILOT_RUN = 50545888491
COHORT_MATCHES_PER_SEASON = 380
PILOT_MATCHES_PER_SEASON = 6
MATCH_COUNT = 18
MAX_ATTEMPTS = 36
SEASONS = ("2023-24", "2024-25", "2025-26")
MATCH_ID = re.compile(r"m_[A-Za-z0-9]{6}")
TEAM_ID = re.compile(r"t_[A-Za-z0-9]{6}")
MATCH_FIELDS = {"match_id", "home_team_id", "away_team_id", "season", "kickoff_utc"}
PROVIDER_OPERATIONS = {
    "matches.stats": "stats",
    "stats": "stats",
    "match_stats": "stats",
    "get_match_stats": "stats",
    "get_match_stats_all": "stats",
    "matches.shots": "shots",
    "shots": "shots",
    "match_shots": "shots",
    "get_match_shots": "shots",
}
FIELDS = {
    "fouls": "fouls",
    "corners": "corners",
    "shots_total": "total_shots",
    "shots_on_target": "ShotsOnTarget",
}
OUTPUT = Path("eng-pitchapi-pilot.json.gpg")


class PilotError(ValueError):
    """Fixed diagnostic code suitable for a public Actions log."""


def require(condition, code):
    if not condition:
        raise PilotError(code)


def unique_object(items):
    obj = dict(items)
    require(len(obj) == len(items), "DUPLICATE_JSON_KEY")
    return obj


def kickoff(row):
    value = row.get("kickoff_utc")
    require(isinstance(value, str), "MATCH_KICKOFF_INVALID")
    try:
        timestamp = datetime.fromisoformat(value)
    except ValueError:
        raise PilotError("MATCH_KICKOFF_INVALID") from None
    require(timestamp.utcoffset() == timezone.utc.utcoffset(None), "MATCH_KICKOFF_INVALID")
    return timestamp


def match_index(rows, per_season):
    require(isinstance(rows, list) and len(rows) == per_season * len(SEASONS), "MATCH_COUNT_INVALID")
    by_id = {}
    for row in rows:
        require(isinstance(row, dict) and MATCH_FIELDS <= row.keys(), "MATCH_FIELDS_INVALID")
        match = row["match_id"]
        home, away = row["home_team_id"], row["away_team_id"]
        require(row["season"] in SEASONS and isinstance(match, str) and MATCH_ID.fullmatch(match)
                and isinstance(home, str) and TEAM_ID.fullmatch(home)
                and isinstance(away, str) and TEAM_ID.fullmatch(away) and home != away
                and match not in by_id, "MATCH_SCOPE_OR_IDENTITY")
        kickoff(row)
        by_id[match] = row
    require(Counter(row["season"] for row in rows) == dict.fromkeys(SEASONS, per_season),
            "MATCHES_PER_SEASON_INVALID")
    return by_id


def parse_plan(raw):
    require(hashlib.sha256(raw).hexdigest() == PLAN_SHA, "PLAN_DIGEST_MISMATCH")
    plan = json.loads(raw, object_pairs_hook=unique_object)
    require(isinstance(plan, dict) and plan.get("cohort_id") == COHORT_ID
            and all(isinstance(plan.get(field), str) and re.fullmatch(r"[a-f0-9]{64}", plan[field])
                    for field in ("cohort_sha256", "stage_receipt_sha256")),
            "PLAN_SCOPE_MISMATCH")
    per_season = plan.get("matches_per_season")
    require(type(plan.get("match_count")) is int and plan["match_count"] == MATCH_COUNT
            and ((type(per_season) is int and per_season == PILOT_MATCHES_PER_SEASON)
                 or (isinstance(per_season, dict) and set(per_season) == set(SEASONS)
                     and all(type(count) is int and count == PILOT_MATCHES_PER_SEASON
                             for count in per_season.values()))),
            "PLAN_MATCH_COUNT")
    by_id = match_index(plan.get("matches"), PILOT_MATCHES_PER_SEASON)
    season_ranks = set()
    for row in by_id.values():
        rank = row.get("chronological_rank_in_season")
        rank_key = (row["season"], rank)
        stratum = row.get("season_stratum")
        require(type(rank) is int and 1 <= rank <= COHORT_MATCHES_PER_SEASON and rank_key not in season_ranks
                and (type(stratum) is int or (isinstance(stratum, str) and bool(stratum.strip()))),
                "PLAN_MATCH_SELECTION_INVALID")
        season_ranks.add(rank_key)
    slot_limit = plan.get("http_attempt_limit_per_slot")
    require(type(plan.get("http_attempt_limit_total")) is int and plan["http_attempt_limit_total"] == MAX_ATTEMPTS
            and type(slot_limit) is int and 1 <= slot_limit <= 2
            and type(plan.get("http_attempts_executed")) is int and plan["http_attempts_executed"] == 0
            and all(plan.get(field) is False for field in (
                "automatic_retries_enabled", "http_redirects_enabled", "additional_cards_fetch_enabled"
            )), "PLAN_HTTP_POLICY_INVALID")
    # The byte pin binds the source metadata. Runtime also stops on every non-200 response.
    require(all(plan.get(field) for field in ("schema", "status", "selection_rule", "stop_on_http_status")),
            "PLAN_METADATA_MISSING")
    return plan, approved_stats(plan.get("planned_http_attempts"), by_id, slot_limit)


def approved_stats(attempts, by_id, slot_limit):
    require(isinstance(attempts, list) and len(attempts) == MAX_ATTEMPTS, "PLAN_HTTP_ATTEMPT_COUNT")
    slots = Counter()
    operations = set()
    stats = []
    for attempt in attempts:
        require(isinstance(attempt, dict)
                and set(attempt) == {"match_id", "method", "provider_operation", "slot"},
                "PLAN_HTTP_ATTEMPT_INVALID")
        match, provider_operation, slot = attempt["match_id"], attempt["provider_operation"], attempt["slot"]
        require(isinstance(match, str) and match in by_id and attempt["method"] == "GET"
                and isinstance(provider_operation, str)
                and (type(slot) is int or (isinstance(slot, str) and bool(slot.strip()))),
                "PLAN_HTTP_ATTEMPT_INVALID")
        operation = PROVIDER_OPERATIONS.get(provider_operation.lower())
        require(operation is not None, "PLAN_HTTP_ATTEMPT_INVALID")
        require(slots[match, slot] < slot_limit and (match, operation) not in operations,
                "PLAN_HTTP_ATTEMPT_DUPLICATE")
        slots[match, slot] += 1
        operations.add((match, operation))
        if operation == "stats":
            stats.append(by_id[match])
    require(len(stats) == MATCH_COUNT, "PLAN_STATS_COVERAGE_INVALID")
    return stats


def verify_cohort(plan, raw):
    require(hashlib.sha256(raw).hexdigest() == plan["cohort_sha256"], "COHORT_DIGEST_MISMATCH")
    cohort = json.loads(raw, object_pairs_hook=unique_object)
    if isinstance(cohort, dict):
        require(cohort.get("cohort_id") == COHORT_ID, "COHORT_ID_MISMATCH")
        cohort = cohort.get("matches")
    by_id = match_index(cohort, COHORT_MATCHES_PER_SEASON)
    season_times = {season: [] for season in SEASONS}
    for row in by_id.values():
        season_times[row["season"]].append(kickoff(row))
    for match in plan["matches"]:
        match_id = match["match_id"]
        member = by_id.get(match_id)
        timestamp = kickoff(match)
        require(member is not None
                and all(match[field] == member[field] for field in MATCH_FIELDS - {"kickoff_utc"})
                and timestamp == kickoff(member),
                "COHORT_MATCH_MISMATCH")
        # A simultaneous kickoff can occupy any rank in the tied group.
        times = season_times[match["season"]]
        rank = match["chronological_rank_in_season"]
        require(sum(time < timestamp for time in times) < rank <= sum(time <= timestamp for time in times),
                "COHORT_MATCH_RANK_MISMATCH")


def parse_approval(raw, now, cohort_sha256, diagnostic=False):
    approval = json.loads(raw, object_pairs_hook=unique_object)
    require(approval["plan_sha256"] == PLAN_SHA and approval.get("cohort_sha256") == cohort_sha256
            and approval["route"] == ("GET_MATCH_STATS_DIAGNOSTIC" if diagnostic else "GET_MATCH_STATS_ALL")
            and type(approval["used_http_attempts"]) is int and approval["used_http_attempts"] == 0
            and type(approval.get("max_http_attempts")) is int,
            "APPROVAL_SCOPE_MISMATCH")
    # The original frozen plan contains 36 slots, but this adapter only executes its 18 stats slots.
    # An explicit owner cost acceptance does not assert that provider or GitHub charges are zero.
    if diagnostic:
        require(approval.get("prior_pilot_run_id") == PRIOR_PILOT_RUN and
                approval.get("cost_policy") == "owner_accepts_possible_cost", "DIAGNOSTIC_APPROVAL_MISSING")
    if approval.get("cost_policy") == "owner_accepts_possible_cost":
        require(approval["max_http_attempts"] == (DIAGNOSTIC_COUNT if diagnostic else MATCH_COUNT)
                and all(field not in approval for field in ("max_additional_eur",
                    "pitchapi_included_without_overage", "github_runner_and_artifact_at_zero_cost")),
                "APPROVAL_COST_POLICY_INVALID")
    else:
        require("cost_policy" not in approval and approval["max_http_attempts"] == MAX_ATTEMPTS
                and type(approval.get("max_additional_eur")) is int and approval["max_additional_eur"] == 0
                and approval.get("pitchapi_included_without_overage") is True
                and approval.get("github_runner_and_artifact_at_zero_cost") is True,
                "APPROVAL_SCOPE_OR_ZERO_COST_MISSING")
    expiry = datetime.fromisoformat(approval["expires_utc"])
    require(expiry.utcoffset() == timezone.utc.utcoffset(now) and now < expiry, "APPROVAL_EXPIRED")
    fingerprint = approval["recipient_fingerprint"]
    require(re.fullmatch(r"[A-F0-9]{40}|[A-F0-9]{64}", fingerprint), "RECIPIENT_FINGERPRINT_INVALID")
    return fingerprint


def request(host, method, path, headers, body=None):
    # One direct HTTPS request. HTTPConnection has no redirect or retry logic.
    connection = http.client.HTTPSConnection(host, timeout=12)
    try:
        connection.request(method, path, body=body, headers=headers)
        with connection.getresponse() as response:
            if host == "api.pitchapi.dev" and response.status == 200:
                limit = 512 * 1024
                payload = response.read(limit + 1)
                require(len(payload) <= limit, "PITCHAPI_RESPONSE_TOO_LARGE")
                return response.status, payload
            return response.status, b""
    finally:
        connection.close()


def reserve_once(token, sha, send, marker=MARKER):
    # POST for a new ref is atomic. Every response other than 201, including
    # an ambiguous timeout after a successful creation, denies collection.
    status, _ = send("api.github.com", "POST", f"/repos/{REPO}/git/refs", {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "Content-Type": "application/json",
        "User-Agent": "kb3-eng-pilot",
    }, json.dumps({"ref": marker, "sha": sha}).encode())
    require(status == 201, "PILOT_RESERVATION_DENIED_OR_ALREADY_EXISTS")


def parse_count(value):
    """Match the historical count parser: integral decimals and agreeing duplicates only."""
    if type(value) is int:
        n = value
    elif type(value) is float and math.isfinite(value) and value.is_integer():
        n = int(value)
    elif type(value) is str and re.fullmatch(r"(?:[0-9]+(?:\.0*)?|\.0+)", value.strip()):
        integer = value.strip().split(".", 1)[0].lstrip("0") or "0"
        if len(integer) > 6:
            return None
        n = int(integer)
    else:
        return None
    return n if 0 <= n <= 999999 else None


def parse_counts(raw, fixture, diagnostic=None):
    outer = json.loads(raw, object_pairs_hook=unique_object)
    require(not outer.get("error") and not outer.get("errors"), "PITCHAPI_REPORTED_ERROR")
    stats = outer.get("data", outer)
    require(stats["match_id"] == fixture["match_id"]
            and stats["home_team"]["id"] == fixture["home_team_id"]
            and stats["away_team"]["id"] == fixture["away_team_id"], "STATS_FIXTURE_IDENTITY_MISMATCH")
    periods = [p for p in stats["periods"] if p["period"] == "All"]
    require(len(periods) == 1, "STATS_FULL_MATCH_PERIOD_NOT_UNIQUE")
    provider_items = {key: [] for key in FIELDS.values()}
    inventory = Counter()
    for group in periods[0]["groups"]:
        for item in group["items"]:
            key = item.get("key")
            if isinstance(key, str) and 0 < len(key) <= 120:
                inventory[key] += 1
                if key in provider_items:
                    provider_items[key].append(item)
    counts = {}
    status = {}
    for field, key in FIELDS.items():
        rows = provider_items[key]
        if not rows:
            status[field] = "FIELD_MISSING"
            continue
        pair = {}
        for side in ("home", "away"):
            values = [parse_count(row.get(side)) for row in rows]
            if any(value is None for value in values):
                status[field] = "VALUE_UNAVAILABLE"
                break
            if len(set(values)) != 1:
                status[field] = "CONFLICTING_DUPLICATE"
                break
            pair[side] = values[0]
        if len(pair) == 2:
            counts[field] = pair
            status[field] = "COMPLETE"
    if "shots_total" in counts and "shots_on_target" in counts:
        if any(counts["shots_on_target"][side] > counts["shots_total"][side] for side in ("home", "away")):
            for field in ("shots_total", "shots_on_target"):
                counts.pop(field)
                status[field] = "SHOTS_SUBCATEGORY_CONTRADICTION"
    if diagnostic is not None:
        def scalar(value):
            if value is None or type(value) in (bool, int, float):
                return value if type(value) is not float or math.isfinite(value) else None
            return value[:100] if type(value) is str else None

        diagnostic.update({
            "stat_key_occurrences": dict(inventory),
            "field_status": status,
            "native_candidates": {
                field: [{"home": scalar(row.get("home")), "away": scalar(row.get("away")),
                         "home_type": type(row.get("home")).__name__,
                         "away_type": type(row.get("away")).__name__}
                        for row in provider_items[key]]
                for field, key in FIELDS.items()
            },
        })
    return counts


def collect(fixtures, key, send, now, diagnostic=False):
    cap = DIAGNOSTIC_COUNT if diagnostic else MATCH_COUNT
    require(len(fixtures) == cap, "COLLECTION_SCOPE_MISMATCH")
    results = [{"fixture": row["match_id"], "season": row["season"], "state": "not_attempted"}
               for row in fixtures]
    attempts = 0
    for fixture, result in zip(fixtures, results):
        require(attempts < cap, "HTTP_ATTEMPT_CAP")
        attempts += 1
        try:
            status, body = send("api.pitchapi.dev", "GET", f"/v1/matches/{fixture['match_id']}/stats", {
                "X-API-KEY": key, "Accept": "application/json", "User-Agent": "kb3-eng-pilot",
            })
            result["http_status"] = status
            result["observed_at_utc"] = now().isoformat()
            if status != 200:
                result["state"] = "http_error"
                break
            observation = {} if diagnostic else None
            result["fields"] = parse_counts(body, fixture, observation)
            if diagnostic:
                result["diagnostic"] = observation
            result["state"] = "observed"
        except (OSError, http.client.HTTPException, ValueError, TypeError, KeyError, AttributeError):
            result["state"] = "unavailable_or_invalid"
            break
    observed = [row["fields"] for row in results if row["state"] == "observed"]
    return {
        "plan_id": COHORT_ID,
        "plan_sha256": PLAN_SHA,
        "expected_matches": cap,
        "phase": "shots_diagnostic" if diagnostic else "pilot",
        "attempted_http_requests": attempts,
        "validated_responses": len(observed),
        "complete_both_sides_by_field": {field: sum(field in row for row in observed) for field in FIELDS},
        "complete_all_four": sum(len(row) == len(FIELDS) for row in observed),
        "fixtures": results,
    }


class Recipient:
    def __init__(self, directory, public_key, fingerprint):
        self.command = ["gpg", "--no-options", "--homedir", directory, "--batch", "--no-tty"]
        self.fingerprint = fingerprint
        listing = self.run(["--with-colons", "--import-options", "show-only", "--dry-run", "--import"], public_key)
        entries = [line.split(b":") for line in listing.splitlines()]
        require(sum(entry[0] == b"pub" for entry in entries) == 1
                and not any(entry[0] in (b"sec", b"ssb") for entry in entries)
                and next((entry[9] for entry in entries if entry[0] == b"fpr"), b"") == fingerprint.encode(),
                "RECIPIENT_PUBLIC_KEY_MISMATCH")
        self.run(["--import"], public_key)
        self.encrypt(b"ENG pilot recipient preflight")

    def run(self, args, data):
        completed = subprocess.run(self.command + args, input=data, stdout=subprocess.PIPE,
                                   stderr=subprocess.DEVNULL, env={"PATH": os.defpath}, timeout=15)
        require(completed.returncode == 0, "RECIPIENT_GPG_ERROR")
        return completed.stdout

    def encrypt(self, raw):
        return self.run(["--trust-model", "always", "--recipient", self.fingerprint, "--encrypt"], raw)


def launch(env, send, recipient_factory, now, output, diagnostic=False):
    require(env["GITHUB_REPOSITORY"] == REPO and env["GITHUB_REF"] == "refs/heads/main"
            and env["GITHUB_EVENT_NAME"] == "workflow_dispatch" and env["GITHUB_RUN_ATTEMPT"] == "1"
            and env.get("GITHUB_ACTOR") == OWNER and env.get("GITHUB_TRIGGERING_ACTOR") == OWNER
            and re.fullmatch(r"[a-f0-9]{40}", env["GITHUB_SHA"]), "UNAPPROVED_WORKFLOW_CONTEXT")
    key, token = env["PITCHAPI_API_KEY"], env["GH_TOKEN"]
    require(re.fullmatch(r"[!-~]{1,512}", key) and bool(token), "CREDENTIAL_MISSING_OR_INVALID")
    plan, fixtures = parse_plan(base64.b64decode(env["ENG_PILOT_PLAN_B64"], validate=True))
    if diagnostic:
        fixtures = [min((row for row in fixtures if row["season"] == season),
                        key=lambda row: row["chronological_rank_in_season"]) for season in SEASONS]
    fingerprint = parse_approval(env["ENG_PILOT_APPROVAL"], now(), plan["cohort_sha256"], diagnostic)
    require(not output.exists(), "PILOT_OUTPUT_ALREADY_EXISTS")
    with tempfile.TemporaryDirectory(prefix="eng-pilot-") as directory:
        recipient = recipient_factory(directory, env["ENG_PILOT_RECIPIENT"].encode(), fingerprint)
        parse_approval(env["ENG_PILOT_APPROVAL"], now(), plan["cohort_sha256"], diagnostic)
        if diagnostic:
            status, _ = send("api.github.com", "GET", f"/repos/{REPO}/git/ref/{MARKER.removeprefix('refs/')}", {
                "Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                "User-Agent": "kb3-eng-pilot",
            })
            require(status == 200, "PRIOR_PILOT_NOT_RESERVED")
        reserve_once(token, env["GITHUB_SHA"], send, DIAGNOSTIC_MARKER if diagnostic else MARKER)
        report = collect(fixtures, key, send, now, diagnostic)
        ciphertext = recipient.encrypt(json.dumps(report, sort_keys=True).encode())
        require(bool(ciphertext), "PILOT_CIPHERTEXT_EMPTY")
        # Publish only a complete ciphertext file. The temporary file is not an artifact candidate.
        with tempfile.NamedTemporaryFile(dir=output.parent) as spool:
            spool.write(ciphertext)
            spool.flush()
            os.link(spool.name, output)
    return report["validated_responses"] == (DIAGNOSTIC_COUNT if diagnostic else MATCH_COUNT)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-cohort", nargs=2, type=Path, metavar=("PLAN", "COHORT"),
                        help="verify the original files offline, without credentials or network")
    parser.add_argument("--diagnostic", action="store_true", help="one-shot three-match shots diagnostic")
    args = parser.parse_args()
    try:
        if args.verify_cohort:
            plan_path, cohort_path = args.verify_cohort
            plan, _ = parse_plan(plan_path.read_bytes())
            verify_cohort(plan, cohort_path.read_bytes())
            print("PILOT_COHORT_VERIFIED")
            return 0
        complete = launch(os.environ, request, Recipient, lambda: datetime.now(timezone.utc), OUTPUT, args.diagnostic)
    except PilotError as error:
        print(str(error))
        return 1
    except Exception:
        print("PILOT_PREFLIGHT_OR_EXECUTION_FAILED")
        return 1
    print("PILOT_SEALED" if complete else "PILOT_PARTIAL_RESULT_SEALED")
    return 0 if complete else 1


if __name__ == "__main__":
    raise SystemExit(main())
