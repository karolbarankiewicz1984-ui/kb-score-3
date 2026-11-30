"""Isolated SYNTHETIC acceptance. No provider, production pointer or TEST fixtures."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from functools import partial
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from scripts import kb3_operational_cycle as cycle
from scripts.kb3_operational_markets import run as markets
from scripts.kb3_operational_publication import apply_reviewed_quotes, report, seal, unseal
from src.kb3_operational_registry import (DEFAULT_POLICY, MODEL, attach, evaluate, freeze, manifest,
                                          settle, sha, switch, train, transaction)
from src.kb3_p2_count_research import TARGETS

NOW = datetime(2026, 10, 1, tzinfo=timezone.utc)
P = {"1": 0.55, "X": 0.25, "2": 0.20}
POLICY = {**DEFAULT_POLICY, "min_new": 10, "min_pairs": 10}


def stamp(t):
    return t.isoformat().replace("+00:00", "Z")


def outcome(i, kickoff):
    return {"fid": sha(i), "league": "POL", "kick": stamp(kickoff), "captured": stamp(kickoff-timedelta(hours=4)),
            "settled": stamp(kickoff+timedelta(hours=3)), "audited": stamp(kickoff+timedelta(hours=4)),
            "host": stamp(kickoff-timedelta(hours=3)), "proof": sha(["proof", i]),
            "settlement": sha(["settled", i]), "y": "1", "p": P, "score": (1, 0)}


def parent(i, r):
    return {"provider_match_id": str(i), "league_country": r["league"], "model_version": MODEL,
            "phase": "EARLY", "generated_at_utc": r["captured"], "kickoff_utc": r["kick"], "p_1x2": P,
            "home_team_id": "home", "away_team_id": "away"}


class Lifecycle(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        rows = [outcome(i, NOW-timedelta(days=20, hours=i)) for i in range(12)]
        self.rows = {r["fid"]: r for r in rows}
        self.provenance = {"as_of_utc": stamp(NOW-timedelta(days=1))}
        self.fit = partial(train, self.directory, observed=self.rows, locked={sha(0)}, provenance=self.provenance,
                           code_sha="a"*40, policy=POLICY, at=stamp(NOW), kind="SYNTHETIC")

    def fit_once(self):
        with transaction(self.directory) as state:
            return self.fit(state)

    def test_embargo_late_proof_locked_cohort_and_concurrent_retry(self):
        self.rows[sha(1)]["audited"] = stamp(NOW)
        with ThreadPoolExecutor(max_workers=2) as pool:
            result = list(pool.map(lambda _: self.fit_once(), range(2)))
        self.assertEqual(sorted(r["status"] for r in result), ["NO_NEW_DATA", "STAGED"])
        version = result[0]["version"]
        model = manifest(self.directory, version)
        self.assertEqual(len(model["members"]), 10)
        self.assertTrue({sha(0), sha(1)}.isdisjoint(model["members"]))
        original = (self.directory / (version + ".json")).read_bytes()
        self.rows[sha(1)]["audited"] = self.rows[sha(2)]["audited"]
        self.assertEqual(self.fit_once()["status"], "INSUFFICIENT_DATA")
        self.assertEqual((self.directory / (version + ".json")).read_bytes(), original)
        (self.directory / (version + ".json")).write_bytes(original.replace(b'RESEARCH_TRAIN_ONLY', b'TAMPERED'))
        with self.assertRaisesRegex(ValueError, "MANIFEST_DRIFT"):
            self.fit_once()

    def test_scope_and_leakage(self):
        self.rows[sha(2)]["league"] = "ENG"
        with self.assertRaisesRegex(ValueError, "INELIGIBLE_SOURCE"):
            self.fit_once()
        self.rows[sha(2)]["league"] = "POL"
        self.rows[sha(2)]["host"] = self.rows[sha(2)]["kick"]
        with self.assertRaisesRegex(ValueError, "INELIGIBLE_SOURCE"):
            self.fit_once()

    def test_independent_shadow_settlement_evaluation_approval_and_rollback(self):
        version = self.fit_once()["version"]
        parents, later = {}, {}
        with transaction(self.directory) as state:
            for i in range(12):
                kickoff = NOW+timedelta(weeks=i, days=1)
                row = outcome(i+100, kickoff)
                fid = row["fid"]
                parents[fid] = parent(i+100, row)
                frozen_at = stamp(kickoff-timedelta(hours=3))
                pins = freeze(self.directory, state, parents, frozen_at)
                self.assertEqual(len(pins), 1)
                self.assertEqual(freeze(self.directory, state, parents, frozen_at), [])
                proof = {"artifact_id": i+1, "artifact_sha256": sha(i), "host_created_at_utc": frozen_at}
                if i == 0:
                    with self.assertRaisesRegex(ValueError, "DUPLICATE_HOST_MEMBER"):
                        attach(state, parents, pins+pins, proof)
                    attach(state, parents, pins, {**proof, "host_created_at_utc": row["kick"]})
                    self.assertIsNone(state["models"][version]["freezes"][fid]["proof"])
                attach(state, parents, pins, proof)
                later[fid] = row
            settle(self.directory, state, parents, later, stamp(NOW+timedelta(days=100)))
            settle(self.directory, state, parents, later, stamp(NOW+timedelta(days=100)))
            evaluate(self.directory, state, parents, later)
            self.assertEqual(state["models"][version]["review"]["paired"], 12)
            self.assertEqual(state["models"][version]["status"], "ELIGIBLE")
            self.assertEqual(state["active"], MODEL)
            kw = dict(actor="synthetic-owner", reason="isolated acceptance", at=stamp(NOW+timedelta(days=100)))
            switch(self.directory, state, version, MODEL, **kw)
            with self.assertRaisesRegex(ValueError, "CAS"):
                switch(self.directory, state, MODEL, MODEL, rollback=True, **kw)
            switch(self.directory, state, MODEL, version, rollback=True, **kw)
            self.assertEqual(len(state["audit"]), 2)
            self.assertEqual(state["active"], MODEL)

    def test_empty_incomplete_report_and_owner_only_envelope(self):
        future = outcome(100, NOW+timedelta(days=1))
        p = parent(100, future)
        p["generated_at_utc"] = stamp(NOW)
        kw = {"directory": self.directory, "state": {"active": MODEL, "models": {}}, "observed": {}, "proofs": {},
              "provenance": self.provenance, "at": stamp(NOW), "xg": {}, "xg_receipt": {},
              "p2": {"targets": {t: {"reason": "UNKNOWN"} for t in TARGETS}}}
        self.assertTrue(report(forecasts={}, **kw)["empty_reason"])
        value = report(forecasts={"f": p}, **kw)
        self.assertEqual(value["row_count"], 1)
        self.assertIsNone(value["rows"][0]["odds"])
        key = rsa.generate_private_key(public_exponent=65537, key_size=3072)
        public, private = self.directory/"public", self.directory/"private"
        public.write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
        private.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
        encrypted = seal(value, public)
        self.assertEqual(unseal(encrypted, private), value)
        p["generated_at_utc"] = future["kick"]
        with self.assertRaisesRegex(ValueError, "FUTURE_SOURCE"):
            report(forecasts={"f": p}, **kw)

    def test_reviewed_exact_price_floor(self):
        quote = {"market": "1X2", "selection": "1", "country": "POL", "native_match_id": "m",
                 "fixture_provider": "PitchAPI", "bookmaker": "synthetic", "line": None, "price_decimal": "1.20",
                 "captured_at_utc": stamp(NOW-timedelta(hours=1)), "kickoff_utc": stamp(NOW+timedelta(days=1)),
                 "source_sha256": sha("s")}
        row = {"league": "POL", "fixture": "m", "kickoff": quote["kickoff_utc"], "market": "1X2_90MIN",
               "selection": "1", "line": None}
        for price, expected in (("1.19", 0), ("1.20", 1)):
            quote["price_decimal"] = price
            publication = {"updated": stamp(NOW), "rows": [dict(row)]}
            apply_reviewed_quotes(publication, [{"quote": quote, "host_created_utc": stamp(NOW),
                "period": "REGULATION_90", "host_payload_sha256": sha(quote)}])
            self.assertEqual(publication["row_count"], expected)
            if expected:
                self.assertEqual(publication["rows"][0]["odds"], "1.2")

    def test_host_archive_and_independent_market_quarantine(self):
        raw = io.BytesIO()
        with zipfile.ZipFile(raw, "w") as archive:
            archive.writestr("commitments.json", b'["changed"]')
        with patch.object(cycle, "_read_host_archive", return_value=(raw.getvalue(), {})):
            with self.assertRaisesRegex(ValueError, "BYTES_DRIFT"):
                cycle.attest_batch({}, {}, ["frozen"], 1, "synthetic")
        entries = [{"engine": t, "job_pin": sha(t)} for t in TARGETS]
        result = markets(entries, self.directory, self.directory, {}, {}, code="a"*40)
        self.assertEqual([r["engine"] for r in result], list(TARGETS))
        self.assertTrue(all(r["value"] is None for r in result))

