"""Offline tests for the separate T16.4 public evidence package."""

from copy import deepcopy
from datetime import datetime, timedelta, timezone
from io import StringIO
import json
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from research.t16 import owner_attestation as attestation
from research.t16 import public_result_observation as evidence

PACKET = Path(__file__).parent / "evidence/public-observation-2026-12-28T181732Z"
NOW = datetime(2026, 12, 28, 19, tzinfo=timezone.utc)


class PublicObservationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.key = rsa.generate_private_key(public_exponent=65537, key_size=3072)
        cls.public = cls.key.public_key()

    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.directory = Path(work.name) / "packet"
        copytree(PACKET, self.directory)

    def verify(self):
        return evidence.verify_packet(self.directory, now=NOW)

    def edit(self, name, mutate):
        path = self.directory / name
        reading = json.loads(path.read_bytes())
        mutate(reading)
        path.write_bytes(evidence.canon(reading) + b"\n")

    def test_real_unsigned_packet_matches_audit_and_exact_case_count(self):
        manifest, pin = self.verify()
        self.assertEqual(len(manifest["cases"]), 3)
        self.assertEqual(len(manifest["sources"]), 4)
        self.assertEqual(manifest["cases"][evidence.RADOM]["score_home"], 0)
        self.assertEqual(manifest["prior_audit"]["sha256"], evidence.prior.CAPTURE_INDEX_SHA256)
        self.assertEqual(len(pin), 64)

    def test_manifest_binds_exact_source_bytes_and_prior_audit(self):
        self.edit(evidence.MANIFEST, lambda item: item["prior_audit"].update(sha256="0" * 64))
        with self.assertRaisesRegex(ValueError, "MANIFEST_BYTES_MISMATCH"):
            self.verify()
        copytree(PACKET, self.directory, dirs_exist_ok=True)
        path = self.directory / "fra-results.json"
        path.write_bytes(path.read_bytes() + b" ")
        with self.assertRaisesRegex(ValueError, "MANIFEST_BYTES_MISMATCH"):
            self.verify()

    def test_rejects_reused_or_future_clock(self):
        for start, end in (
            ("2026-12-28T09:47:14Z", "2026-12-28T09:47:15Z"),
            ("2026-12-28T18:17:33Z", "2026-12-28T18:17:32Z"),
            ("2026-12-28T18:17:32Z", "2026-12-28T19:00:01Z"),
        ):
            with self.subTest(start=start, end=end):
                self.edit("pol-match.json", lambda item: item.update(started_at_utc=start, observed_at_utc=end))
                with self.assertRaisesRegex(ValueError, "PUBLIC_OBSERVATION_CLOCK"):
                    self.verify()

    def test_rejects_unofficial_or_wrong_document(self):
        for url in ("https://ligue1.com.example.org", evidence.SOURCES["fra-kickoffs.json"][0]):
            with self.subTest(url=url):
                self.edit("fra-results.json", lambda item: item.update(source_url=url))
                with self.assertRaisesRegex(ValueError, "PUBLIC_SOURCE"):
                    self.verify()

    def test_rejects_case_set_change_swapped_sides_scores_and_non_regulation(self):
        for updates in (
            {"home": "Troyes", "away": "Paris Saint-Germain"}, {"score_home": 2},
            {"score_home": True}, {"period": "EXTRA_TIME"}, {"status": "LIVE"},
        ):
            copytree(PACKET, self.directory, dirs_exist_ok=True)
            self.edit("fra-results.json", lambda item: item["facts"][evidence.PSG].update(updates))
            with self.subTest(updates=updates), self.assertRaisesRegex(ValueError, "PUBLIC_SCORE_TYPE|PUBLIC_RESULT"):
                self.verify()
        self.edit("fra-results.json", lambda item: item["facts"].pop(evidence.PSG))
        with self.assertRaisesRegex(ValueError, "PUBLIC_CASE_SET"):
            self.verify()

    def test_rejects_symlink_and_duplicate_json_fields(self):
        path = self.directory / "fra-results.json"
        path.unlink()
        path.symlink_to(PACKET / path.name)
        with self.assertRaisesRegex(ValueError, "MISSING_REGULAR_FILE"):
            self.verify()
        path.unlink()
        raw = (PACKET / path.name).read_bytes()
        path.write_bytes(b'{"schema":"repeated",' + raw[1:])
        with self.assertRaisesRegex(ValueError, "JSON_DUPLICATE_FIELD"):
            self.verify()

    def test_owner_signature_uses_new_domain_exact_manifest_and_review_clock(self):
        manifest, pin = self.verify()
        good = evidence.owner_payload(pin, NOW)
        for payload, domain, error in (
            (good, evidence.DOMAIN, None),
            (good, evidence.prior.SIGNATURE_DOMAIN, "OWNER_SIGNATURE_INVALID"),
            (good | {"manifest_sha256": "0"*64}, evidence.DOMAIN, "PUBLIC_OWNER_SCOPE_OR_CLOCK"),
            (evidence.owner_payload(pin, NOW - timedelta(hours=1)), evidence.DOMAIN, "PUBLIC_OWNER_SCOPE_OR_CLOCK"),
            (evidence.owner_payload(pin, NOW + timedelta(seconds=1)), evidence.DOMAIN, "PUBLIC_OWNER_SCOPE_OR_CLOCK"),
            (good | {"scope": "SETTLE"}, evidence.DOMAIN, "PUBLIC_OWNER_SCOPE_OR_CLOCK"),
        ):
            with self.subTest(payload=payload, domain=domain):
                envelope = attestation.sign(deepcopy(payload), domain, self.key, self.public)
                raw = evidence.canon(envelope)
                if error:
                    with self.assertRaisesRegex(ValueError, error):
                        evidence.verify_signature(raw, manifest, pin, now=NOW, public=self.public)
                else:
                    evidence.verify_signature(raw, manifest, pin, now=NOW, public=self.public)
                    with self.assertRaisesRegex(ValueError, "OWNER_APPROVAL_REQUIRED"):
                        evidence.verify_signature(raw, manifest, pin, now=NOW, public=attestation.trusted_key())


    def test_interactive_signature_requires_confirmation_and_preserves_existing_file(self):
        manifest, pin = self.verify()
        key_path = self.directory / "synthetic.pem"
        key_path.write_bytes(self.key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                                    serialization.NoEncryption()))
        out = self.directory / "owner-signature.json"
        args = SimpleNamespace(owner_key=key_path, signature=out)

        class Terminal(StringIO):
            def isatty(self):
                return True

        with patch("sys.stdin", Terminal()), patch("sys.stderr", Terminal()) as terminal, \
                patch.object(attestation, "trusted_key", return_value=self.public):
            with patch("builtins.input", return_value=""):
                with self.assertRaisesRegex(ValueError, "OWNER_NOT_CONFIRMED"):
                    evidence.sign_locally(args, manifest, pin)
                self.assertFalse(out.exists())
            with patch("builtins.input", return_value=evidence.CONFIRMATION):
                evidence.sign_locally(args, manifest, pin)
                previous = out.read_bytes()
                with self.assertRaises(FileExistsError):
                    evidence.sign_locally(args, manifest, pin)
                self.assertEqual(out.read_bytes(), previous)
            self.assertIn(pin, terminal.getvalue())
        self.assertEqual(out.stat().st_mode & 0o777, 0o600)


if __name__ == "__main__":
    unittest.main()
