import base64
import hashlib
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from scripts import kb3_eng_pitchapi_pilot as pilot


NOW = datetime(2026, 12, 19, 12, tzinfo=timezone.utc)
# Keep the UserLAnd input format independent of the validator's allowlists.
USERLAND_SEASONS = ("2023-24", "2024-25", "2025-26")


def json_bytes(value):
    return json.dumps(value).encode()


COHORT = {"cohort_id": pilot.COHORT_ID, "matches": [
    {"match_id": f"m_{season_index * 380 + index:06}", "season": season,
     "home_team_id": "t_111111", "away_team_id": "t_222222",
     "kickoff_utc": (datetime(2023 + season_index, 8, 1, tzinfo=timezone.utc)
                     + timedelta(hours=index)).isoformat()}
    for season_index, season in enumerate(USERLAND_SEASONS)
    for index in range(380)
]}
FIXTURES = [
    dict(COHORT["matches"][offset + index], chronological_rank_in_season=index + 1,
         season_stratum=stratum)
    for offset in range(0, 1140, 380)
    for index, stratum in ((0, "early"), (1, "early"), (189, "middle"), (190, "middle"),
                           (378, "late"), (379, "late"))
]
PLAN = {
    "cohort_id": pilot.COHORT_ID, "cohort_sha256": hashlib.sha256(json_bytes(COHORT)).hexdigest(),
    "match_count": 18, "matches": FIXTURES, "matches_per_season": dict.fromkeys(USERLAND_SEASONS, 6),
    "http_attempt_limit_total": 36, "http_attempt_limit_per_slot": 1, "http_attempts_executed": 0,
    "planned_http_attempts": [
        {"match_id": row["match_id"], "method": "GET", "provider_operation": operation, "slot": slot}
        for row in reversed(FIXTURES)
        for slot, operation in enumerate(("matches.stats", "matches.shots"), start=1)
    ],
    "automatic_retries_enabled": False, "http_redirects_enabled": False, "additional_cards_fetch_enabled": False,
    "stage_receipt_sha256": "a" * 64, "status": "planned", "schema": 1,
    "selection_rule": "six in each historical season", "stop_on_http_status": [401, 403, 429],
}
APPROVAL = {
    "route": "GET_MATCH_STATS_ALL", "used_http_attempts": 0, "max_http_attempts": 36,
    "max_additional_eur": 0, "pitchapi_included_without_overage": True,
    "github_runner_and_artifact_at_zero_cost": True, "expires_utc": "2026-12-19T13:00:00Z",
    "recipient_fingerprint": "A" * 40, "cohort_sha256": PLAN["cohort_sha256"],
}


def encoded(plan):
    raw = json_bytes(plan)
    return base64.b64encode(raw).decode(), hashlib.sha256(raw).hexdigest()


def stats(match_id, items=None, home_id="t_111111"):
    if items is None:
        items = [{"key": key, "home": 0, "away": "4"} for key in pilot.FIELDS.values()]
    return json.dumps({"data": {
        "match_id": match_id, "home_team": {"id": home_id}, "away_team": {"id": "t_222222"},
        "periods": [{"period": "All", "groups": [{"items": items}]}],
    }}).encode()


class OfflinePilotTest(unittest.TestCase):
    def setUp(self):
        network = patch("socket.getaddrinfo", side_effect=AssertionError("network prohibited"))
        network.start()
        self.addCleanup(network.stop)
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.output = Path(directory.name) / "result.gpg"
        self.plan, digest = encoded(PLAN)
        plan_hash = patch.object(pilot, "PLAN_SHA", digest)
        plan_hash.start()
        self.addCleanup(plan_hash.stop)
        self.approval = dict(APPROVAL, plan_sha256=digest)
        self.env = {
            "GITHUB_REPOSITORY": pilot.REPO, "GITHUB_REF": "refs/heads/main", "GITHUB_SHA": "a" * 40,
            "GITHUB_EVENT_NAME": "workflow_dispatch", "GITHUB_RUN_ATTEMPT": "1",
            "GITHUB_ACTOR": pilot.OWNER, "GITHUB_TRIGGERING_ACTOR": pilot.OWNER,
            "PITCHAPI_API_KEY": "fake-pitchapi-key", "GH_TOKEN": "fake-github-token",
            "ENG_PILOT_PLAN_B64": self.plan, "ENG_PILOT_APPROVAL": json.dumps(self.approval),
            "ENG_PILOT_RECIPIENT": "fake-public-key",
        }
        self.reserved = False
        self.calls = []
        self.http_status = 200
        self.report = None

    def send(self, host, method, path, headers, body=None):
        self.calls.append((host, method, path))
        if host == "api.github.com":
            self.assertEqual(headers["Authorization"], "Bearer fake-github-token")
            self.assertEqual(json.loads(body), {"ref": pilot.MARKER, "sha": "a" * 40})
            if self.reserved:
                return 422, b""
            self.reserved = True
            return 201, b""
        self.assertTrue(self.reserved)
        self.assertEqual(host, "api.pitchapi.dev")
        self.assertEqual(method, "GET")
        self.assertEqual(headers["X-API-KEY"], "fake-pitchapi-key")
        self.assertNotIn("Authorization", headers)
        self.assertRegex(path, r"^/v1/matches/m_[0-9]{6}/stats$")
        return self.http_status, stats(path.split("/")[3])

    def recipient(self, directory, key, fingerprint):
        self.assertEqual((key, fingerprint), (b"fake-public-key", "A" * 40))
        return self

    def encrypt(self, raw):
        self.report = json.loads(raw)
        return b"ciphertext discriminator"

    def launch(self):
        return pilot.launch(self.env, self.send, self.recipient, lambda: NOW, self.output)

    def test_exactly_one_stats_get_per_approved_fixture(self):
        self.assertTrue(self.launch())
        calls = self.calls[1:]
        self.assertEqual(len(calls), 18)
        self.assertEqual(calls, [
            ("api.pitchapi.dev", "GET", f"/v1/matches/{row['match_id']}/stats")
            for row in reversed(FIXTURES)
        ])
        self.assertEqual(self.report["attempted_http_requests"], 18)
        self.assertEqual(self.report["complete_all_four"], 18)
        self.assertEqual(set(self.report["complete_both_sides_by_field"].values()), {18})
        self.assertNotIn("fake-pitchapi-key", json.dumps(self.report))
        self.assertEqual(self.output.read_bytes(), b"ciphertext discriminator")

    def test_new_dispatch_cannot_redownload_even_without_artifact(self):
        self.assertTrue(self.launch())
        self.output.unlink()
        previous_calls = len(self.calls)
        with self.assertRaisesRegex(pilot.PilotError, "RESERVATION_DENIED"):
            self.launch()
        self.assertEqual(self.calls[previous_calls:], [("api.github.com", "POST", f"/repos/{pilot.REPO}/git/refs")])

    def test_only_repo_owner_can_dispatch_or_trigger(self):
        for field in ("GITHUB_ACTOR", "GITHUB_TRIGGERING_ACTOR"):
            with self.subTest(field=field):
                original = self.env[field]
                for invalid in ("another-user", "", None):
                    if invalid is None:
                        self.env.pop(field, None)
                    else:
                        self.env[field] = invalid
                    with self.assertRaisesRegex(pilot.PilotError, "UNAPPROVED_WORKFLOW"):
                        self.launch()
                    self.assertEqual(self.calls, [])
                    self.assertFalse(self.output.exists())
                self.env[field] = original

    def test_github_rerun_is_rejected_before_reservation(self):
        self.env["GITHUB_RUN_ATTEMPT"] = "2"
        with self.assertRaisesRegex(pilot.PilotError, "UNAPPROVED_WORKFLOW"):
            self.launch()
        self.assertEqual(self.calls, [])

    def test_failed_or_ambiguous_reservation_never_contacts_pitchapi(self):
        with patch.object(self, "send", side_effect=TimeoutError) as send:
            with self.assertRaises(TimeoutError):
                self.launch()
        self.assertEqual(send.call_count, 1)
        self.assertEqual(send.call_args.args[0], "api.github.com")
        self.assertFalse(self.output.exists())

    def test_redirect_rate_limit_and_authorization_failures_do_not_retry(self):
        for status in (302, 401, 403, 429, 500):
            with self.subTest(status=status):
                self.http_status = status
                self.assertFalse(self.launch())
                self.assertEqual(self.report["attempted_http_requests"], 1)
                self.assertEqual(self.report["validated_responses"], 0)
                self.assertEqual(self.report["fixtures"][1]["state"], "not_attempted")
                self.assertEqual(len(self.calls), 2)
                self.output.unlink()
                self.reserved = False
                self.calls.clear()

    def test_budget_and_expiry_must_be_separately_approved(self):
        for key, value in (("max_additional_eur", 1), ("used_http_attempts", 1),
                           ("cohort_sha256", "0" * 64),
                           ("pitchapi_included_without_overage", False),
                           ("github_runner_and_artifact_at_zero_cost", False),
                           ("expires_utc", NOW.isoformat()), ("route", "GET_CARDS")):
            with self.subTest(key=key):
                self.env["ENG_PILOT_APPROVAL"] = json.dumps(dict(self.approval, **{key: value}))
                with self.assertRaises(pilot.PilotError):
                    self.launch()
        self.assertEqual(self.calls, [])

    def owner_cost_approval(self):
        approval = dict(self.approval)
        for field in ("max_additional_eur", "pitchapi_included_without_overage",
                      "github_runner_and_artifact_at_zero_cost"):
            approval.pop(field)
        return dict(approval, cost_policy="owner_accepts_possible_cost", max_http_attempts=18)

    def test_owner_cost_acceptance_is_scoped_to_18_stats(self):
        self.env["ENG_PILOT_APPROVAL"] = json.dumps(self.owner_cost_approval())
        self.assertTrue(self.launch())
        self.assertEqual(self.report["attempted_http_requests"], 18)
        self.assertEqual(len(self.calls), 19)
        self.assertEqual(self.report["complete_all_four"], 18)
        self.output.unlink()
        with self.assertRaisesRegex(pilot.PilotError, "RESERVATION_DENIED"):
            self.launch()

    def test_owner_cost_acceptance_rejects_modified_scope_or_expired_approval(self):
        for key, value in (("cost_policy", "unknown"), ("max_http_attempts", 36),
                           ("max_http_attempts", 19), ("max_http_attempts", True),
                           ("used_http_attempts", 1), ("max_additional_eur", 0),
                           ("pitchapi_included_without_overage", True),
                           ("github_runner_and_artifact_at_zero_cost", True),
                           ("cohort_sha256", "0" * 64), ("plan_sha256", "0" * 64),
                           ("expires_utc", NOW.isoformat()), ("route", "GET_CARDS")):
            with self.subTest(key=key):
                self.env["ENG_PILOT_APPROVAL"] = json.dumps(dict(self.owner_cost_approval(), **{key: value}))
                with self.assertRaises(pilot.PilotError):
                    self.launch()
                self.assertEqual(self.calls, [])
                self.assertFalse(self.output.exists())

    def test_plan_bytes_must_match(self):
        self.env["ENG_PILOT_PLAN_B64"] = base64.b64encode(base64.b64decode(self.plan) + b"\n").decode()
        with self.assertRaisesRegex(pilot.PilotError, "PLAN_DIGEST_MISMATCH"):
            self.launch()
        self.assertEqual(self.calls, [])

    def test_rejects_protected_season_duplicate_match_and_out_of_scope_ids(self):
        for invalid in (dict(FIXTURES[0], season="2026-27"), dict(FIXTURES[0], season="2026/27"),
                        FIXTURES[1], dict(FIXTURES[0], away_team_id=FIXTURES[0]["home_team_id"]),
                        dict(FIXTURES[0], match_id="m_000000/extra")):
            with self.subTest(invalid=invalid):
                self.assert_rejects_plan(dict(PLAN, matches=[invalid, *FIXTURES[1:]]), "MATCH_SCOPE_OR_IDENTITY")

    def assert_rejects_plan(self, plan, code):
        blob, digest = encoded(plan)
        self.env["ENG_PILOT_PLAN_B64"] = blob
        self.env["ENG_PILOT_APPROVAL"] = json.dumps(dict(self.approval, plan_sha256=digest))
        with patch.object(pilot, "PLAN_SHA", digest):
            with self.assertRaisesRegex(pilot.PilotError, code):
                self.launch()
        self.assertEqual(self.calls, [])

    def test_requires_six_real_rows_in_each_historical_season(self):
        invalid = dict(FIXTURES[0], season="2024-25")
        self.assert_rejects_plan(dict(PLAN, matches=[invalid, *FIXTURES[1:]]), "MATCHES_PER_SEASON_INVALID")

    def test_rejects_unapproved_request_plan_before_reservation(self):
        for field, value, code in (
            ("method", "POST", "PLAN_HTTP_ATTEMPT_INVALID"),
            ("match_id", "m_999999", "PLAN_HTTP_ATTEMPT_INVALID"),
            ("provider_operation", "matches.cards", "PLAN_HTTP_ATTEMPT_INVALID"),
            ("provider_operation", "matches.shots", "PLAN_HTTP_ATTEMPT_DUPLICATE"),
            ("provider_operation", "shots", "PLAN_HTTP_ATTEMPT_DUPLICATE"),
            ("slot", 2, "PLAN_HTTP_ATTEMPT_DUPLICATE"),
        ):
            with self.subTest(field=field, value=value):
                attempts = PLAN["planned_http_attempts"]
                changed = dict(attempts[0], **{field: value})
                self.assert_rejects_plan(dict(PLAN, planned_http_attempts=[changed, *attempts[1:]]), code)
        self.assert_rejects_plan(dict(PLAN, planned_http_attempts=[]), "PLAN_HTTP_ATTEMPT_COUNT")

    def test_rejects_unsafe_request_policy_before_reservation(self):
        for field, value in (
            ("http_attempt_limit_total", 37), ("http_attempt_limit_per_slot", 0),
            ("http_attempts_executed", 1), ("automatic_retries_enabled", True),
            ("http_redirects_enabled", True), ("additional_cards_fetch_enabled", True),
        ):
            with self.subTest(field=field):
                self.assert_rejects_plan(dict(PLAN, **{field: value}), "PLAN_HTTP_POLICY_INVALID")

    def test_checks_original_cohort_bytes_and_all_pilot_members(self):
        plan, _ = pilot.parse_plan(base64.b64decode(self.plan))
        cohort_bytes = json_bytes(COHORT)
        pilot.verify_cohort(plan, cohort_bytes)
        with self.assertRaisesRegex(pilot.PilotError, "COHORT_DIGEST_MISMATCH"):
            pilot.verify_cohort(plan, cohort_bytes + b"\n")
        for field, value, code in (
            ("match_id", "m_999999", "COHORT_MATCH_MISMATCH"),
            ("home_team_id", "t_333333", "COHORT_MATCH_MISMATCH"),
            ("chronological_rank_in_season", 3, "COHORT_MATCH_RANK_MISMATCH"),
        ):
            with self.subTest(field=field):
                changed = deepcopy(plan)
                changed["matches"][0][field] = value
                with self.assertRaisesRegex(pilot.PilotError, code):
                    pilot.verify_cohort(changed, cohort_bytes)

    def test_verifies_cohort_from_local_files_without_contacting_providers(self):
        plan_path = self.output.with_name("plan.json")
        cohort_path = self.output.with_name("cohort.json")
        plan_bytes = base64.b64decode(self.plan)
        cohort_bytes = json_bytes(COHORT)
        plan_path.write_bytes(plan_bytes)
        cohort_path.write_bytes(cohort_bytes)
        args = ["pilot", "--verify-cohort", str(plan_path), str(cohort_path)]
        stdout = io.StringIO()
        with (patch("sys.argv", args), patch.object(pilot, "launch") as launch,
              patch.object(pilot, "request") as request, redirect_stdout(stdout)):
            self.assertEqual(pilot.main(), 0, stdout.getvalue())
        launch.assert_not_called()
        request.assert_not_called()
        self.assertEqual(stdout.getvalue(), "PILOT_COHORT_VERIFIED\n")
        self.assertEqual(plan_path.read_bytes(), plan_bytes)
        self.assertEqual(cohort_path.read_bytes(), cohort_bytes)

    def test_requires_the_full_cohort_and_checks_its_season_counts(self):
        changed_season = dict(COHORT["matches"][0], season="2024-25")
        protected = dict(COHORT["matches"][0], season="2026-27")
        for matches, code in (
            (COHORT["matches"][1:], "MATCH_COUNT_INVALID"),
            ([changed_season, *COHORT["matches"][1:]], "MATCHES_PER_SEASON_INVALID"),
            ([protected, *COHORT["matches"][1:]], "MATCH_SCOPE_OR_IDENTITY"),
        ):
            with self.subTest(code=code):
                raw = json_bytes(dict(COHORT, matches=matches))
                plan = dict(PLAN, cohort_sha256=hashlib.sha256(raw).hexdigest())
                with self.assertRaisesRegex(pilot.PilotError, code):
                    pilot.verify_cohort(plan, raw)

    def test_field_completeness_excludes_missing_conflicting_and_card_values(self):
        items = [{"key": "fouls", "home": 0, "away": "4"},
                 {"key": "corners", "home": 2},
                 {"key": "total_shots", "home": 12, "away": 9},
                 {"key": "total_shots", "home": 2, "away": 9},
                 {"key": "ShotsOnTarget", "home": False, "away": 5},
                 {"key": "yellow_cards", "home": 8, "away": 7}]
        result = pilot.parse_counts(stats("m_000000", items), FIXTURES[0])
        self.assertEqual(result, {"fouls": {"home": 0, "away": 4}})
        with self.assertRaisesRegex(pilot.PilotError, "IDENTITY_MISMATCH"):
            pilot.parse_counts(stats("m_000000", items, home_id="t_999999"), FIXTURES[0])

    def test_counts_accept_agreeing_repeated_integral_decimal_values(self):
        items = [{"key": "total_shots", "home": 12.0, "away": "9.0"},
                 {"key": "total_shots", "home": "12.000", "away": 9},
                 {"key": "ShotsOnTarget", "home": " 5.0 ", "away": 4.0},
                 {"key": "ShotsOnTarget", "home": 5, "away": "4"},
                 {"key": "yellow_cards", "home": 2, "away": 3}]
        evidence = {}
        result = pilot.parse_counts(stats("m_000000", items), FIXTURES[0], evidence)
        self.assertEqual(result, {"shots_total": {"home": 12, "away": 9},
                                  "shots_on_target": {"home": 5, "away": 4}})
        self.assertEqual(evidence["stat_key_occurrences"]["total_shots"], 2)
        self.assertEqual(evidence["field_status"]["shots_total"], "COMPLETE")
        self.assertEqual(len(evidence["native_candidates"]["shots_total"]), 2)
        self.assertNotIn("yellow_cards", evidence["native_candidates"])

    def test_inconsistent_shots_and_nonintegral_values_are_rejected(self):
        items = [{"key": "total_shots", "home": 4, "away": 9},
                 {"key": "ShotsOnTarget", "home": 5, "away": 4}]
        evidence = {}
        self.assertEqual(pilot.parse_counts(stats("m_000000", items), FIXTURES[0], evidence), {})
        self.assertEqual(evidence["field_status"]["shots_total"], "SHOTS_SUBCATEGORY_CONTRADICTION")
        for value in (True, None, -1, 1.5, "3.1", "nan", float("inf"), 1000000):
            with self.subTest(value=value):
                self.assertIsNone(pilot.parse_count(value))
        items[0]["home"] = 12
        items.append({"key": "total_shots", "home": 12, "away": "9.1"})
        evidence = {}
        self.assertNotIn("shots_total", pilot.parse_counts(stats("m_000000", items), FIXTURES[0], evidence))
        self.assertEqual(evidence["field_status"]["shots_total"], "VALUE_UNAVAILABLE")

    def diagnostic_approval(self):
        return dict(self.owner_cost_approval(), route="GET_MATCH_STATS_DIAGNOSTIC",
                    max_http_attempts=3, prior_pilot_run_id=pilot.PRIOR_PILOT_RUN)

    def test_diagnostic_is_separate_one_shot_one_match_per_season(self):
        self.env["ENG_PILOT_APPROVAL"] = json.dumps(self.diagnostic_approval())

        def send(host, method, path, headers, body=None):
            if host != "api.github.com":
                return self.send(host, method, path, headers, body)
            self.calls.append((host, method, path))
            if method == "GET":
                self.assertEqual(path, f"/repos/{pilot.REPO}/git/ref/{pilot.MARKER.removeprefix('refs/')}")
                return 200, b""
            self.assertEqual(json.loads(body), {"ref": pilot.DIAGNOSTIC_MARKER, "sha": "a" * 40})
            if self.reserved:
                return 422, b""
            self.reserved = True
            return 201, b""

        self.assertTrue(pilot.launch(self.env, send, self.recipient, lambda: NOW, self.output, True))
        selected = [min((row for row in FIXTURES if row["season"] == season),
                        key=lambda row: row["chronological_rank_in_season"]) for season in pilot.SEASONS]
        self.assertEqual(self.calls[2:], [
            ("api.pitchapi.dev", "GET", f"/v1/matches/{row['match_id']}/stats") for row in selected])
        self.assertEqual(self.report["attempted_http_requests"], 3)
        self.assertEqual(self.report["phase"], "shots_diagnostic")
        self.assertTrue(all("diagnostic" in x for x in self.report["fixtures"]))
        self.output.unlink()
        with self.assertRaisesRegex(pilot.PilotError, "RESERVATION_DENIED"):
            pilot.launch(self.env, send, self.recipient, lambda: NOW, self.output, True)
        self.assertEqual(len(self.calls), 7)

    def test_diagnostic_requires_prior_pilot_and_distinct_approval(self):
        self.env["ENG_PILOT_APPROVAL"] = json.dumps(self.diagnostic_approval())
        with patch.object(self, "send", return_value=(404, b"")) as send:
            with self.assertRaisesRegex(pilot.PilotError, "PRIOR_PILOT_NOT_RESERVED"):
                pilot.launch(self.env, self.send, self.recipient, lambda: NOW, self.output, True)
            self.assertEqual(send.call_count, 1)
            self.assertEqual(send.call_args.args[1], "GET")
        for key, value in (("route", "GET_MATCH_STATS_ALL"), ("max_http_attempts", 18),
                           ("prior_pilot_run_id", 0), ("cost_policy", "unknown")):
            with self.subTest(key=key):
                self.env["ENG_PILOT_APPROVAL"] = json.dumps(dict(self.diagnostic_approval(), **{key: value}))
                with self.assertRaises(pilot.PilotError):
                    pilot.launch(self.env, self.send, self.recipient, lambda: NOW, self.output, True)
                self.assertEqual(self.calls, [])
        self.env["ENG_PILOT_APPROVAL"] = json.dumps(self.diagnostic_approval())
        with self.assertRaisesRegex(pilot.PilotError, "APPROVAL_SCOPE_MISMATCH"):
            self.launch()
        self.assertEqual(self.calls, [])

    def test_recipient_failure_leaves_the_reservation_unused(self):
        with patch.object(self, "recipient", side_effect=pilot.PilotError("BAD_KEY")):
            with self.assertRaisesRegex(pilot.PilotError, "BAD_KEY"):
                self.launch()
        self.assertEqual(self.calls, [])

    @unittest.skipUnless(shutil.which("gpg"), "GnuPG unavailable")
    def test_real_gpg_roundtrip_to_userland_recipient(self):
        with tempfile.TemporaryDirectory() as userland, tempfile.TemporaryDirectory() as runner:
            command = ["gpg", "--no-options", "--homedir", userland, "--batch", "--no-tty"]

            def gpg(*args, data=None):
                return subprocess.run(command + list(args), input=data, capture_output=True,
                                      check=True, env={"PATH": os.defpath}, timeout=15).stdout

            gpg("--pinentry-mode", "loopback", "--passphrase", "", "--quick-generate-key",
                "Offline UserLAnd", "future-default", "default", "1d")
            listing = gpg("--with-colons", "--list-keys")
            fingerprint = next(line.split(b":")[9].decode() for line in listing.splitlines()
                               if line.startswith(b"fpr:"))
            public = gpg("--armor", "--export", fingerprint)
            with self.assertRaisesRegex(pilot.PilotError, "PUBLIC_KEY_MISMATCH"):
                pilot.Recipient(runner, public, "F" * 40)
            recipient = pilot.Recipient(runner, public, fingerprint)
            sample = b'{"complete_all_four": 18}'
            ciphertext = recipient.encrypt(sample)
            self.assertNotIn(sample, ciphertext)
            self.assertEqual(gpg("--decrypt", data=ciphertext), sample)


if __name__ == "__main__":
    unittest.main()
