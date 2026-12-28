"""Use synthetic owner approvals and a deterministic, offline label gateway."""

from copy import deepcopy
from datetime import datetime, timedelta, timezone
import unittest
from unittest.mock import Mock

from cryptography.hazmat.primitives.asymmetric import rsa

from research.t16 import cohort_admission as gate
from research.t16 import forward_cohort_guard as cohort
from research.t16 import owner_attestation as attestation


START = datetime(2027, 1, 1, tzinfo=timezone.utc)
SHA = "a"*64


def match(native, *, kickoff=START + timedelta(days=4), capture=START - timedelta(hours=5), league="FRA"):
    fid = cohort.sha([league, native, kickoff.isoformat()])
    proof = {"forecast_id": fid, "original_forecast_sha256": fid, "model": cohort.MODEL,
             "source": "GITHUB_SERVER_ACTIONS_ARTIFACT_PLUS_EXACT_DB_BYTES",
             "github_server_event_utc": (capture + timedelta(hours=1)).isoformat(),
             "audit_utc": (capture + timedelta(hours=2)).isoformat()}
    return {"forecast_id": fid, "source": "PitchAPI", "league": league, "season": cohort.SEASON,
            "native_match_id": native, "kickoff_utc": kickoff.isoformat(), "captured_at_utc": capture.isoformat(),
            "proof": {**proof, "proof_id": cohort.sha(proof)}, "settled": False, "locked": False}


def roster(rows, phase):
    return [{k: r[k] for k in ("forecast_id", "source", "league", "season", "native_match_id", "kickoff_utc")}
            | {"role": phase} for r in rows]


def manifest(members, *, as_of=START, parent=None, candidates=None):
    at = as_of.isoformat()
    protected = {name: {"scope": "ENG_ONLY" if name == "ENG_TEST" else "M0",
                        "evidence_sha256": SHA, "coverage_verified": True,
                        "members": roster([match(f"m_{name}_{i}") for i in
                                           range({"FIT100": 100, "HOLDOUT50": 50}.get(name, 0))], "EXCLUDED")}
                 for name in gate.PROTECTED}
    return {"schema": gate.SCHEMA, "policy": gate.POLICY, "snapshot_sha256": SHA, "snapshot_as_of_utc": at,
            "previous_approval_sha256": parent, "members": members, "frozen_candidates": candidates or {},
            "approved_at_utc": at, "expires_at_utc": (START + timedelta(days=200)).isoformat(),
            "host_receipt": {"artifact_id": 123, "artifact_sha256": SHA, "published_at_utc": at,
                             "roster_sha256": cohort.sha(members)},
            "protected_exclusions": protected,
            "label_gates": {name: {"mode": "GATEWAY_ONLY_ACL_VERIFIED", "installed_at_utc": at,
                                   "inventory_as_of_utc": at, "acl_evidence_sha256": SHA,
                                   "entrypoint_sha256": cohort.sha(name), "inventory": [],
                                   "inventory_sha256": cohort.sha([])}
                            for name in gate.CONSUMERS | gate.PHASES}}


class CohortIsolationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.key = rsa.generate_private_key(public_exponent=65537, key_size=3072)
        cls.public = cls.key.public_key()

    def setUp(self):
        self.source = match("m_reserved")
        self.baseline = manifest(roster([self.source], "TRAIN80"))

    def sign(self, value):
        return attestation.sign(value, gate.DOMAIN, self.key, self.public)

    def open(self, value, rows, *, prior=(), now=START, head=None):
        return gate.open_admission(self.sign(value), rows, snapshot_sha256=SHA,
            snapshot_as_of=cohort.utc(value["snapshot_as_of_utc"]), now=now,
            current_head=head or (lambda: cohort.sha(value)),
            previous_approvals=[self.sign(p) for p in prior], public=self.public)

    def test_competing_alias_and_protected_holdout_are_blocked_before_loading(self):
        admission = self.open(self.baseline, [self.source])
        first = self.source | {"forecast_id": "e"*64}
        protected = self.baseline["protected_exclusions"]["HOLDOUT50"]["members"][0]
        callback = Mock()
        for request, error in ((first, "RESERVED_FIXTURE_CONFLICT"),
                               (protected | {"forecast_id": "d"*64}, "PROTECTED_OR_PREVIOUSLY_USED_MATCH"),
                               (match("m_unmapped"), "UNVERIFIED_LABEL_CROSSWALK")):
            with self.assertRaisesRegex(ValueError, error):
                admission.read("OPERATIONAL_REGISTRY_TRAIN", [request],
                    entrypoint_sha256=cohort.sha("OPERATIONAL_REGISTRY_TRAIN"), now=START, fetch_exact=callback)
        callback.assert_not_called()

    def test_train_requires_mature_exact_scope_and_no_response_overread(self):
        admission = self.open(self.baseline, [self.source])
        fetch = Mock(return_value={self.source["forecast_id"]: "X"})
        with self.assertRaisesRegex(ValueError, "COHORT_RESULT_NOT_MATURE"):
            admission.read("TRAIN80", [self.source], entrypoint_sha256=cohort.sha("TRAIN80"),
                           now=START, fetch_exact=fetch)
        fetch.assert_not_called()
        after = START + timedelta(days=5)
        with self.assertRaisesRegex(ValueError, "NOT_IN_REQUESTED_PHASE"):
            admission.read("EVAL100", [self.source], entrypoint_sha256=cohort.sha("EVAL100"),
                           now=after, fetch_exact=fetch)
        self.assertEqual(admission.read("TRAIN80", [self.source], entrypoint_sha256=cohort.sha("TRAIN80"),
                                      now=after, fetch_exact=fetch), fetch.return_value)
        fetch.assert_called_once_with((self.source["forecast_id"],))
        fetch.return_value["f"*64] = "2"
        with self.assertRaisesRegex(ValueError, "LABEL_RESPONSE_SCOPE_MISMATCH"):
            admission.read("TRAIN80", [self.source], entrypoint_sha256=cohort.sha("TRAIN80"),
                           now=after, fetch_exact=fetch)

    def test_registered_competitor_can_read_other_verified_fixtures_only(self):
        other = match("m_other")
        admission = self.open(self.baseline, [self.source, other])
        entry = cohort.sha("P0")
        fetch = Mock(return_value={other["forecast_id"]: "2"})
        with self.assertRaisesRegex(ValueError, "UNREGISTERED_LABEL_ENTRYPOINT"):
            admission.read("P0", [other], entrypoint_sha256=SHA, now=START, fetch_exact=fetch)
        fetch.assert_not_called()
        self.assertEqual(admission.read("P0", [other], entrypoint_sha256=entry, now=START,
                                       fetch_exact=fetch), fetch.return_value)

    def test_missing_gate_conflicting_prior_alias_and_late_install_fail(self):
        for mode, error in (("missing", "ISOLATION_CONSUMER_COVERAGE"),
                            ("conflict", "PRIOR_CONSUMER_OVERLAP"),
                            ("late", "ISOLATION_GATE_NOT_VERIFIED")):
            value = deepcopy(self.baseline)
            route = value["label_gates"]["R13"]
            if mode == "missing":
                del value["label_gates"]["R13"]
            elif mode == "conflict":
                route["inventory"] = [self.source | {"forecast_id": "f"*64}]
                route["inventory_sha256"] = cohort.sha(route["inventory"])
            else:
                route["installed_at_utc"] = (START + timedelta(seconds=1)).isoformat()
            with self.subTest(mode=mode), self.assertRaisesRegex(ValueError, error):
                self.open(value, [self.source])

    def test_rejects_protected_or_bad_proof_and_stale_gateway_head(self):
        for row, error in ((self.source | {"locked": True}, "COHORT_NOT_TIMELY_OR_PROTECTED"),
                           (self.source | {"proof": None}, "COHORT_NOT_TIMELY_OR_PROTECTED")):
            with self.assertRaisesRegex(ValueError, error):
                self.open(self.baseline, [row])
        head = Mock(return_value=cohort.sha(self.baseline))
        admission = self.open(self.baseline, [self.source], head=head)
        head.return_value = SHA
        fetch = Mock()
        with self.assertRaisesRegex(ValueError, "ISOLATION_HEAD_CHANGED"):
            admission.read("TRAIN80", [self.source], entrypoint_sha256=cohort.sha("TRAIN80"),
                           now=START, fetch_exact=fetch)
        fetch.assert_not_called()

    def test_rolling_eval_needs_signed_train_chain_and_reaches_100_in_seven_weeks(self):
        train = [match(f"m_train_{n}") for n in range(80)]
        genesis = manifest(roster(train, "TRAIN80"))
        freeze = START + timedelta(days=7)
        candidate = {"league": "FRA", "train_ids": [r["forecast_id"] for r in train],
                     "train_classes": {"1": 40, "X": 20, "2": 20},
                     "last_train_result_observed_at_utc": (freeze - timedelta(days=1)).isoformat(),
                     "train_result_receipts_sha256": SHA, "candidate_sha256": SHA,
                     "candidate_host_frozen_at_utc": freeze.isoformat(), "candidate_host_receipt_sha256": SHA}
        as_of = freeze + timedelta(days=1)
        ev = [match(f"m_eval_{n}", kickoff=as_of + timedelta(days=4 + n % 43),
                    capture=as_of - timedelta(hours=5)) for n in range(100)]
        settled = [row | {"settled": True} for row in train]
        earlier = manifest(roster(ev[:40], "EVAL100"), as_of=as_of,
                           parent=cohort.sha(genesis), candidates={"FRA": candidate})
        with self.assertRaisesRegex(ValueError, "PRIOR_RESERVATION_CHAIN_INVALID"):
            self.open(earlier, settled + ev[:40], now=as_of)
        weak = deepcopy(earlier)
        weak["frozen_candidates"]["FRA"]["train_classes"] = {"1": 41, "X": 19, "2": 20}
        with self.assertRaisesRegex(ValueError, "TRAIN80_SUPPORT_MISSING"):
            self.open(weak, settled + ev[:40], prior=[genesis], now=as_of)
        self.open(earlier, settled + ev[:40], prior=[genesis], now=as_of)
        later = as_of + timedelta(days=1)
        latest = manifest(roster(ev[40:], "EVAL100"), as_of=later,
                          parent=cohort.sha(earlier), candidates={"FRA": candidate})
        admission = self.open(latest, settled + ev, prior=[genesis, earlier], now=later)
        now = later + timedelta(days=60)
        pairs = [r | {"exact_candidate_pair_verified": True, "pair_receipt_sha256": SHA,
                      "observed_at_utc": now.isoformat(), "candidate_sha256": SHA} for r in ev]
        def signed_pairs(rows):
            receipt = {"schema": "KB3_T16_4_EXACT_EVAL_PAIRS_V1", "verified_at_utc": now.isoformat(),
                       "cohort_approval_sha256": cohort.sha(latest), "pairs": rows}
            return attestation.sign(receipt, gate.PAIR_DOMAIN, self.key, self.public)

        with self.assertRaisesRegex(ValueError, "OWNER_APPROVAL_REQUIRED"):
            gate.evaluation_support(admission, {"pairs": pairs}, now=now, public=self.public)
        fewer = gate.evaluation_support(admission, signed_pairs(pairs[:-1]), now=now, public=self.public)
        complete = gate.evaluation_support(admission, signed_pairs(pairs), now=now, public=self.public)
        self.assertFalse(fewer["FRA"]["minimum_met"])
        self.assertEqual(complete["FRA"],
                         {"pairs": 100, "iso_weeks": 7, "minimum_met": True})
        self.assertEqual(len(complete), 8)


if __name__ == "__main__":
    unittest.main()
