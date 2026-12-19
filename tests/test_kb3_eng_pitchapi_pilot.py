import base64
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from scripts import kb3_eng_pitchapi_pilot as pilot


NOW = datetime(2026, 12, 19, 12, tzinfo=timezone.utc)
FIXTURES = [
    {"match_id": f"m_{index:06}", "season": pilot.SEASONS[index % 3],
     "home_team_id": "t_111111", "away_team_id": "t_222222"}
    for index in range(18)
]
PLAN = {"plan_id": pilot.PLAN_ID, "league": "ENG", "max_http_attempts": 36, "fixtures": FIXTURES}
APPROVAL = {
    "route": "GET_MATCH_STATS_ALL", "used_http_attempts": 0, "max_http_attempts": 36,
    "max_additional_eur": 0, "pitchapi_included_without_overage": True,
    "github_runner_and_artifact_at_zero_cost": True, "expires_utc": "2026-12-19T13:00:00Z",
    "recipient_fingerprint": "A" * 40,
}


def encoded(plan):
    raw = json.dumps(plan).encode()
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
        self.assertEqual(len(set(calls)), 18)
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
                           ("pitchapi_included_without_overage", False),
                           ("github_runner_and_artifact_at_zero_cost", False),
                           ("expires_utc", NOW.isoformat()), ("route", "GET_CARDS")):
            with self.subTest(key=key):
                self.env["ENG_PILOT_APPROVAL"] = json.dumps(dict(self.approval, **{key: value}))
                with self.assertRaises(pilot.PilotError):
                    self.launch()
        self.assertEqual(self.calls, [])

    def test_plan_bytes_must_match(self):
        self.env["ENG_PILOT_PLAN_B64"] = base64.b64encode(base64.b64decode(self.plan) + b"\n").decode()
        with self.assertRaisesRegex(pilot.PilotError, "PLAN_DIGEST_MISMATCH"):
            self.launch()
        self.assertEqual(self.calls, [])

    def test_rejects_protected_season_duplicate_match_and_out_of_scope_ids(self):
        for invalid in (dict(FIXTURES[0], season="2026/27"), FIXTURES[1],
                        dict(FIXTURES[0], match_id="m_000000/extra")):
            with self.subTest(invalid=invalid):
                plan, digest = encoded(dict(PLAN, fixtures=[invalid, *FIXTURES[1:]]))
                with patch.object(pilot, "PLAN_SHA", digest):
                    with self.assertRaisesRegex(pilot.PilotError, "PLAN_FIXTURE_SCOPE_OR_IDENTITY"):
                        pilot.parse_plan(plan)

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
