"""Fail-closed label admission for an isolated, prospective T16.4 research service."""

from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta
from types import MappingProxyType
from typing import Callable

from research.t16 import forward_cohort_guard as cohort
from research.t16 import owner_attestation as attestation


SCHEMA = "KB3_T16_4_COHORT_ADMISSION_V1"
DOMAIN = "T16.4/prospective-cohort-admission/v1"
PAIR_DOMAIN = "T16.4/exact-evaluation-pairs/v1"
CONSUMERS = frozenset((*cohort.CONSUMERS, "M0_LEGACY", "STEP17_NATIVE_XG", "P1_SHADOW", "V3R_SHADOW", "P0", "R13"))
PROTECTED = {"FIT100", "HOLDOUT50", "ENG_TEST", "PRIOR_RESEARCH"}
PHASES = {"TRAIN80", "EVAL100"}
CLASSES = {"1", "X", "2"}
POLICY = cohort.POLICY


def index(rows):
    by_id, by_fixture = {}, set()
    for row in rows:
        key, fid = cohort.fixture(row), row["forecast_id"]
        cohort.need(cohort.digest(fid) and fid not in by_id and key not in by_fixture, "COHORT_DUPLICATE_MATCH")
        by_id[fid] = row
        by_fixture.add(key)
    return by_id, by_fixture


def train_evidence(batch, candidate, published):
    """Verify that the authenticated freeze refers to eligible earlier TRAIN."""
    league = candidate["league"]
    training = [r for r in batch if r["role"] == "TRAIN80" and r["league"] == league]
    source_ids = candidate["train_ids"]
    by_id = {r["forecast_id"]: r for r in training}
    classes = candidate["train_classes"]
    cohort.need(isinstance(source_ids, list) and len(source_ids) == len(set(source_ids))
                and set(source_ids) <= set(by_id) and len(source_ids) >= POLICY["train_min_per_league"]
                and set(classes) == CLASSES
                and all(type(n) is int and n >= POLICY["train_min_per_class"] for n in classes.values())
                and sum(classes.values()) == len(source_ids), "TRAIN80_SUPPORT_MISSING")
    latest = cohort.utc(candidate["last_train_result_observed_at_utc"])
    frozen = cohort.utc(candidate["candidate_host_frozen_at_utc"])
    cohort.need(all(cohort.utc(by_id[f]["kickoff_utc"]) + timedelta(hours=3) <= latest for f in source_ids)
                and latest < frozen <= published and cohort.digest(candidate["candidate_sha256"])
                and cohort.digest(candidate["train_result_receipts_sha256"])
                and cohort.digest(candidate["candidate_host_receipt_sha256"]), "EVAL_CANDIDATE_FREEZE_PROOF")
    return frozen


@dataclass(frozen=True)
class Admission:
    """An authenticated roster snapshot. Entrypoints call read only after caller authentication."""

    _members: MappingProxyType
    _catalog: MappingProxyType
    _fixture_ids: frozenset
    _excluded_ids: frozenset
    _excluded_fixtures: frozenset
    _consumers: MappingProxyType
    _candidates: MappingProxyType
    expires_at: datetime
    head_sha256: str
    signer_sha256: str
    _current_head: Callable[[], str]

    def authorize(self, consumer, requested, *, entrypoint_sha256, now):
        cohort.need(self._current_head() == self.head_sha256, "ISOLATION_HEAD_CHANGED")
        cohort.need(now < self.expires_at, "ISOLATION_RECEIPT_EXPIRED")
        cohort.need(consumer in self._consumers and entrypoint_sha256 == self._consumers[consumer],
                    "UNREGISTERED_LABEL_ENTRYPOINT")
        by_id, _ = index(requested)
        cohort.need(bool(by_id), "EMPTY_LABEL_REQUEST")
        for fid, row in by_id.items():
            fixture = cohort.fixture(row)
            cohort.need(fid not in self._excluded_ids and fixture not in self._excluded_fixtures,
                        "PROTECTED_OR_PREVIOUSLY_USED_MATCH")
            if consumer in PHASES:
                member = self._members.get(fid)
                kickoff = cohort.utc(row["kickoff_utc"])
                cohort.need(member == (fixture, consumer, kickoff), "NOT_IN_REQUESTED_PHASE")
                cohort.need(kickoff + timedelta(hours=3) <= now, "COHORT_RESULT_NOT_MATURE")
            else:
                cohort.need(fid not in self._members and fixture not in self._fixture_ids,
                            "RESERVED_FIXTURE_CONFLICT")
            cohort.need(self._catalog.get(fid) == fixture, "UNVERIFIED_LABEL_CROSSWALK")
        return tuple(sorted(by_id))

    def read(self, consumer, requested, *, entrypoint_sha256, now, fetch_exact):
        # fetch_exact belongs to the isolated service and is never called on rejection.
        ids = self.authorize(consumer, requested, entrypoint_sha256=entrypoint_sha256, now=now)
        labels = fetch_exact(ids)
        cohort.need(isinstance(labels, dict) and set(labels) == set(ids), "LABEL_RESPONSE_SCOPE_MISMATCH")
        cohort.need(self._current_head() == self.head_sha256, "ISOLATION_HEAD_CHANGED")
        return labels


def approved_history(envelopes, public, published):
    rows, candidates = [], {}
    parent, previous_clock = None, None
    for envelope in envelopes:
        manifest = attestation.verify(envelope, DOMAIN, public)
        members, host = manifest["members"], manifest["host_receipt"]
        host_clock, approved = map(cohort.utc, (host["published_at_utc"], manifest["approved_at_utc"]))
        cohort.need(manifest["schema"] == SCHEMA and manifest["policy"] == POLICY
                    and manifest["previous_approval_sha256"] == parent and bool(members)
                    and (previous_clock is None or previous_clock < host_clock)
                    and host_clock <= approved < published
                    and host["roster_sha256"] == cohort.sha(members)
                    and all(r["role"] in PHASES and approved < cohort.utc(r["kickoff_utc"]) - timedelta(minutes=90)
                            for r in members), "PRIOR_RESERVATION_CHAIN_INVALID")
        for league, candidate in manifest["frozen_candidates"].items():
            cohort.need(league not in candidates or candidates[league] == candidate, "EVAL_CANDIDATE_CHANGED")
            candidates[league] = candidate
        rows.extend(members)
        parent, previous_clock = cohort.sha(manifest), approved
    return rows, candidates, parent


def open_admission(envelope, snapshot_rows, *, snapshot_sha256, snapshot_as_of, now,
                   current_head, previous_approvals=(), public=None):
    """Open only an externally authenticated roster with evidence for every label gate.

    The attestation must come from the owner after independent checks of the
    host receipts, reader identities, immutable inventories and OS access
    controls. Creating this in memory never reserves a fixture in another system.
    """
    public = public if public is not None else attestation.trusted_key()
    manifest = attestation.verify(envelope, DOMAIN, public)
    head_sha256 = cohort.sha(manifest)
    cohort.need(current_head() == head_sha256, "ISOLATION_HEAD_CHANGED")
    cohort.need(manifest["schema"] == SCHEMA and manifest["policy"] == POLICY
                and manifest["snapshot_sha256"] == snapshot_sha256 and cohort.digest(snapshot_sha256)
                and cohort.utc(manifest["snapshot_as_of_utc"]) == snapshot_as_of,
                "COHORT_SNAPSHOT_OR_POLICY")
    reserved = manifest["members"]
    new, _ = index(reserved)
    published = cohort.utc(manifest["host_receipt"]["published_at_utc"])
    approved, expires = map(cohort.utc, (manifest["approved_at_utc"], manifest["expires_at_utc"]))
    host = manifest["host_receipt"]
    cohort.need(bool(new) and host["roster_sha256"] == cohort.sha(reserved)
                and cohort.digest(host["artifact_sha256"]) and type(host["artifact_id"]) is int
                and host["artifact_id"] > 0 and snapshot_as_of <= published <= approved <= now < expires,
                "COHORT_HOST_PUBLICATION")
    current, _ = index(snapshot_rows)
    prior, previous_candidates, parent = approved_history(previous_approvals, public, published)
    cohort.need(manifest["previous_approval_sha256"] == parent, "PRIOR_RESERVATION_CHAIN_INVALID")
    cohort.need(not any(r["role"] == "TRAIN80" and r["league"] in previous_candidates for r in reserved),
                "TRAIN_ALREADY_FROZEN_FOR_LEAGUE")
    for fid, row in new.items():
        src = current.get(fid)
        cohort.need(src and row["role"] in PHASES and cohort.fixture(row) == cohort.fixture(src)
                    and row["kickoff_utc"] == src["kickoff_utc"] and not src["locked"] and not src["settled"]
                    and cohort.proof_status(src, snapshot_as_of) == "HOST_PROOF_VERIFIED_IN_SNAPSHOT"
                    and snapshot_as_of >= cohort.utc(src["captured_at_utc"])
                    and approved < cohort.utc(row["kickoff_utc"]) - timedelta(minutes=90),
                    "COHORT_NOT_TIMELY_OR_PROTECTED")
    for row in prior:
        src = current.get(row["forecast_id"])
        cohort.need(src and not src["locked"] and cohort.fixture(row) == cohort.fixture(src)
                    and row["kickoff_utc"] == src["kickoff_utc"], "PRIOR_TRAIN_IDENTITY_DRIFT")
    all_members = [*prior, *reserved]
    eligible, fixture_ids = index(all_members)

    protected = manifest["protected_exclusions"]
    cohort.need(set(protected) == PROTECTED, "PROTECTED_INVENTORY_INCOMPLETE")
    excluded_ids, excluded_fixtures = set(), set()
    for group, proof in protected.items():
        # ENG TEST remains in a separate league and namespace; never enumerate its labels.
        cohort.need(cohort.digest(proof["evidence_sha256"]) and proof["coverage_verified"] is True,
                    "PROTECTED_INVENTORY_UNVERIFIED")
        if group == "ENG_TEST":
            cohort.need(proof["scope"] == "ENG_ONLY" and not proof["members"], "ENG_SCOPE_NOT_PROVEN")
        ids, fixtures = index(proof["members"])
        if group in {"FIT100", "HOLDOUT50"}:
            cohort.need(len(ids) == {"FIT100": 100, "HOLDOUT50": 50}[group],
                        "PROTECTED_INVENTORY_INCOMPLETE")
        excluded_ids.update(ids)
        excluded_fixtures.update(fixtures)
    cohort.need(not eligible.keys() & excluded_ids and not fixture_ids & excluded_fixtures,
                "COHORT_PROTECTED_OVERLAP")
    cohort.need({fid for fid, row in current.items() if row["locked"]} <= excluded_ids,
                "SNAPSHOT_PROTECTED_INVENTORY_DRIFT")
    gates = manifest["label_gates"]
    cohort.need(set(gates) == CONSUMERS | PHASES, "ISOLATION_CONSUMER_COVERAGE")
    entrypoints = {}
    for name, gate in gates.items():
        installed, audited = map(cohort.utc, (gate["installed_at_utc"], gate["inventory_as_of_utc"]))
        cohort.need(gate["mode"] == "GATEWAY_ONLY_ACL_VERIFIED" and installed <= audited <= published
                    and cohort.digest(gate["entrypoint_sha256"]) and cohort.digest(gate["acl_evidence_sha256"])
                    and gate["inventory_sha256"] == cohort.sha(gate["inventory"]),
                    "ISOLATION_GATE_NOT_VERIFIED")
        if name in CONSUMERS:
            # Collision with any earlier exposure blocks the entire reservation.
            ids, fixtures = index(gate["inventory"])
            cohort.need(not eligible.keys() & ids and not fixture_ids & fixtures, "PRIOR_CONSUMER_OVERLAP")
        entrypoints[name] = gate["entrypoint_sha256"]
    cohort.need(len(set(entrypoints.values())) == len(entrypoints), "AMBIGUOUS_LABEL_ENTRYPOINT")
    eval_leagues = {r["league"] for r in all_members if r["role"] == "EVAL100"}
    candidates = manifest["frozen_candidates"]
    cohort.need(set(candidates) == eval_leagues, "EVAL_CANDIDATE_FREEZE_PROOF")
    for league, candidate in candidates.items():
        cohort.need(candidate["league"] == league and
                    (league not in previous_candidates or previous_candidates[league] == candidate),
                    "EVAL_CANDIDATE_CHANGED")
        cohort.need(not any(r["league"] == league and r["role"] == "TRAIN80" for r in reserved),
                    "TRAIN_ALREADY_FROZEN_FOR_LEAGUE")
        frozen = train_evidence(prior, candidate, published)
        cohort.need(all(current[fid]["settled"] for fid in candidate["train_ids"]), "TRAIN80_RESULTS_UNAVAILABLE")
        cohort.need(all(frozen < cohort.utc(current[r["forecast_id"]]["captured_at_utc"])
                        for r in reserved if r["role"] == "EVAL100" and r["league"] == league),
                    "EVAL_NOT_AFTER_CANDIDATE_FREEZE")

    return Admission(MappingProxyType({fid: (cohort.fixture(r), r["role"], cohort.utc(r["kickoff_utc"]))
                                       for fid, r in eligible.items()}),
                     MappingProxyType({fid: cohort.fixture(r) for fid, r in current.items()}),
                     frozenset(fixture_ids), frozenset(excluded_ids), frozenset(excluded_fixtures),
                     MappingProxyType(entrypoints),
                     MappingProxyType({league: c["candidate_sha256"] for league, c in candidates.items()}),
                     expires, head_sha256, attestation.fingerprint(public), current_head)


def evaluation_support(admission, envelope, *, now, public=None):
    """Count independently verified exact pairs by league and kickoff ISO week."""
    public = public if public is not None else attestation.trusted_key()
    cohort.need(admission.signer_sha256 == attestation.fingerprint(public), "EVAL_ATTESTATION_SIGNER_MISMATCH")
    receipt = attestation.verify(envelope, PAIR_DOMAIN, public)
    verified = cohort.utc(receipt["verified_at_utc"])
    cohort.need(receipt["schema"] == "KB3_T16_4_EXACT_EVAL_PAIRS_V1"
                and receipt["cohort_approval_sha256"] == admission.head_sha256 == admission._current_head()
                and verified <= now < admission.expires_at, "EVAL_RECEIPT_SCOPE_OR_CLOCK")
    pairs = receipt["pairs"]
    matches, _ = index(pairs)
    if matches:
        admission.authorize("EVAL100", pairs, entrypoint_sha256=admission._consumers["EVAL100"], now=now)
    counts = Counter()
    weeks = {league: set() for league in cohort.LEAGUES}
    for row in matches.values():
        kick = cohort.utc(row["kickoff_utc"])
        cohort.need(row["exact_candidate_pair_verified"] is True and cohort.digest(row["pair_receipt_sha256"])
                    and row["candidate_sha256"] == admission._candidates[row["league"]]
                    and kick + timedelta(hours=3) <= cohort.utc(row["observed_at_utc"]) <= verified,
                    "EVAL_PAIR_UNVERIFIED")
        league = row["league"]
        week = kick.isocalendar()
        counts[league] += 1
        weeks[league].add((week.year, week.week))
    return {league: {"pairs": counts[league], "iso_weeks": len(weeks[league]),
                     "minimum_met": counts[league] >= POLICY["eval_min_per_league"]
                     and len(weeks[league]) >= POLICY["eval_min_iso_weeks"]}
            for league in cohort.LEAGUES}
