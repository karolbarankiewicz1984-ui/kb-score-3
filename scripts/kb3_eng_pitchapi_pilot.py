"""One-shot, separately approved collection of four historical ENG counts."""

import base64
import hashlib
import http.client
import json
import os
import re
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path


PLAN_ID = "ENG_HIST_2023_2026_RETRO_V1"
PLAN_SHA = "2367e6bcd31a4cb4b7e8741bdfa9f60a5d5c99fba6f59cdd2b9936ed33ce425e"
REPO = "karolbarankiewicz1984-ui/kb-score-3"
MARKER = "refs/tags/kb3-eng-hist-2023-2026-retro-v1-reserved"
MATCH_COUNT = 18
MAX_ATTEMPTS = 36
SEASONS = ("2023/24", "2024/25", "2025/26")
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


def parse_plan(encoded):
    raw = base64.b64decode(encoded, validate=True)
    require(hashlib.sha256(raw).hexdigest() == PLAN_SHA, "PLAN_DIGEST_MISMATCH")
    plan = json.loads(raw, object_pairs_hook=unique_object)
    require(plan["plan_id"] == PLAN_ID and plan["league"] == "ENG"
            and type(plan["max_http_attempts"]) is int and plan["max_http_attempts"] == MAX_ATTEMPTS,
            "PLAN_SCOPE_MISMATCH")
    fixtures = plan["fixtures"]
    require(isinstance(fixtures, list) and len(fixtures) == MATCH_COUNT, "PLAN_MATCH_COUNT")
    seen = set()
    for row in fixtures:
        match = row["match_id"]
        home, away = row["home_team_id"], row["away_team_id"]
        require(row["season"] in SEASONS and re.fullmatch(r"m_[A-Za-z0-9]{6}", match)
                and re.fullmatch(r"t_[A-Za-z0-9]{6}", home)
                and re.fullmatch(r"t_[A-Za-z0-9]{6}", away) and home != away
                and match not in seen, "PLAN_FIXTURE_SCOPE_OR_IDENTITY")
        seen.add(match)
    return fixtures


def parse_approval(raw, now):
    approval = json.loads(raw, object_pairs_hook=unique_object)
    require(approval["plan_sha256"] == PLAN_SHA and approval["route"] == "GET_MATCH_STATS_ALL"
            and type(approval["used_http_attempts"]) is int and approval["used_http_attempts"] == 0
            and type(approval["max_http_attempts"]) is int and approval["max_http_attempts"] == MAX_ATTEMPTS
            and type(approval["max_additional_eur"]) is int and approval["max_additional_eur"] == 0
            and approval["pitchapi_included_without_overage"] is True
            and approval["github_runner_and_artifact_at_zero_cost"] is True,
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


def reserve_once(token, sha, send):
    # POST for a new ref is atomic. Every response other than 201, including
    # an ambiguous timeout after a successful creation, denies collection.
    status, _ = send("api.github.com", "POST", f"/repos/{REPO}/git/refs", {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "Content-Type": "application/json",
        "User-Agent": "kb3-eng-pilot",
    }, json.dumps({"ref": MARKER, "sha": sha}).encode())
    require(status == 201, "PILOT_RESERVATION_DENIED_OR_ALREADY_EXISTS")


def parse_counts(raw, fixture):
    outer = json.loads(raw, object_pairs_hook=unique_object)
    require(not outer.get("error") and not outer.get("errors"), "PITCHAPI_REPORTED_ERROR")
    stats = outer.get("data", outer)
    require(stats["match_id"] == fixture["match_id"]
            and stats["home_team"]["id"] == fixture["home_team_id"]
            and stats["away_team"]["id"] == fixture["away_team_id"], "STATS_FIXTURE_IDENTITY_MISMATCH")
    periods = [p for p in stats["periods"] if p["period"] == "All"]
    require(len(periods) == 1, "STATS_FULL_MATCH_PERIOD_NOT_UNIQUE")
    provider_items = {key: [] for key in FIELDS.values()}
    for group in periods[0]["groups"]:
        for item in group["items"]:
            if item.get("key") in provider_items:
                provider_items[item["key"]].append(item)
    counts = {}
    for field, key in FIELDS.items():
        rows = provider_items[key]
        if len(rows) == 1:
            pair = {side: rows[0].get(side) for side in ("home", "away")}
            if all(type(v) in (str, int) and re.fullmatch(r"[0-9]{1,6}", str(v)) for v in pair.values()):
                counts[field] = {side: int(value) for side, value in pair.items()}
    return counts


def collect(fixtures, key, send, now):
    results = [{"fixture": row["match_id"], "season": row["season"], "state": "not_attempted"}
               for row in fixtures]
    attempts = 0
    for fixture, result in zip(fixtures, results):
        require(attempts < MAX_ATTEMPTS, "HTTP_ATTEMPT_CAP")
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
            result["fields"] = parse_counts(body, fixture)
            result["state"] = "observed"
        except (OSError, http.client.HTTPException, ValueError, TypeError, KeyError, AttributeError):
            result["state"] = "unavailable_or_invalid"
            break
    observed = [row["fields"] for row in results if row["state"] == "observed"]
    return {
        "plan_id": PLAN_ID,
        "plan_sha256": PLAN_SHA,
        "expected_matches": MATCH_COUNT,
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


def launch(env, send, recipient_factory, now, output):
    require(env["GITHUB_REPOSITORY"] == REPO and env["GITHUB_REF"] == "refs/heads/main"
            and env["GITHUB_EVENT_NAME"] == "workflow_dispatch" and env["GITHUB_RUN_ATTEMPT"] == "1"
            and re.fullmatch(r"[a-f0-9]{40}", env["GITHUB_SHA"]), "UNAPPROVED_WORKFLOW_CONTEXT")
    key, token = env["PITCHAPI_API_KEY"], env["GH_TOKEN"]
    require(re.fullmatch(r"[!-~]{1,512}", key) and bool(token), "CREDENTIAL_MISSING_OR_INVALID")
    fixtures = parse_plan(env["ENG_PILOT_PLAN_B64"])
    fingerprint = parse_approval(env["ENG_PILOT_APPROVAL"], now())
    require(not output.exists(), "PILOT_OUTPUT_ALREADY_EXISTS")
    with tempfile.TemporaryDirectory(prefix="eng-pilot-") as directory:
        recipient = recipient_factory(directory, env["ENG_PILOT_RECIPIENT"].encode(), fingerprint)
        parse_approval(env["ENG_PILOT_APPROVAL"], now())
        reserve_once(token, env["GITHUB_SHA"], send)
        report = collect(fixtures, key, send, now)
        ciphertext = recipient.encrypt(json.dumps(report, sort_keys=True).encode())
        require(bool(ciphertext), "PILOT_CIPHERTEXT_EMPTY")
        # Publish only a complete ciphertext file. The temporary file is not an artifact candidate.
        with tempfile.NamedTemporaryFile(dir=output.parent) as spool:
            spool.write(ciphertext)
            spool.flush()
            os.link(spool.name, output)
    return report["validated_responses"] == MATCH_COUNT


def main():
    try:
        complete = launch(os.environ, request, Recipient, lambda: datetime.now(timezone.utc), OUTPUT)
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
