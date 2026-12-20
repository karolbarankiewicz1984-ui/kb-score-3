"""Owner-local R13 coverage diagnostic, no collection, predictions, fit or freeze."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from datetime import timedelta, datetime, timezone
import json
from pathlib import Path

from src.kb3_p2_count_research import MATURITY, checked_fixture, digest, fixture_identity
from src.kb3_pit_ledger import as_utc

# Only nominations recorded in the existing R13 register; not model activation.
CANDIDATES = {
    "ESP": (("fouls", "poisson_last15", 15), ("total_shots", "poisson_last15", 15),
            ("ShotsOnTarget", "poisson_last15", 15)),
    "GER": (("fouls", "negative_binomial_last15", 15), ("total_shots", "poisson_last15", 15)),
    "FRA": (("fouls", "poisson_last15", 15), ("corners", "negative_binomial_last5", 5)),
    "ITA": (("fouls", "poisson_last15", 15),),
}
LEAD = timedelta(hours=2)
INDEX_MAX_AGE = timedelta(days=2)
BLOCKED = {
    "POL": {"provider": "Soccer Data Pro", "candidate": "shots_total_poisson_calibrated",
            "status": "BLOCKED_SOCCER_DATA_PROSPECTIVE_SOURCE_UNVERIFIED",
            "missing_stats_estimate": None},
    "ENG": {"provider": "PitchAPI", "candidate": ["fouls_poisson_last15",
            "total_shots_negative_binomial_last15"], "status": "BLOCKED_A7_PERIOD_EVIDENCE",
            "missing_stats_estimate": None},
}


class MemoryProofs(dict):
    def add(self, proof):
        if proof.reference in self and self[proof.reference] != proof:
            raise ValueError("R13_PROOF_CONFLICT")
        self[proof.reference] = proof
        return proof


def by_fixture(row):
    identity = fixture_identity(row)
    identity["kickoff_utc"] = as_utc(row.kickoff_utc).isoformat()
    return digest(identity)


def inspect_league(scope, fixtures, targets, observations, *, at, check_pair, on_ready=None):
    """Count exact visible predecessors, never substitute older available matches."""
    if scope not in CANDIDATES:
        raise ValueError("R13_SCOPE_EXCLUDED")
    rows = sorted(fixtures, key=lambda x: (as_utc(x.kickoff_utc), x.match_id))
    for row in rows:
        checked_fixture(row)
    if any(row.scope != scope for row in rows) or len({r.match_id for r in rows}) != len(rows):
        raise ValueError("R13_INDEX_IDENTITY")
    index = {r.match_id: r for r in rows}
    teams = defaultdict(list)
    for row in rows:
        for team in (row.home_id, row.away_id):
            teams[team].append(row)
    results = defaultdict(list)
    known_ids = defaultdict(set)
    for item in observations:
        if item.fixture.scope != scope:
            raise ValueError("R13_RESULT_SCOPE_EXCLUDED")
        results[by_fixture(item.fixture)].append(item)
        known_ids[item.fixture.match_id].add(by_fixture(item.fixture))
    targets = sorted(targets, key=lambda x: (as_utc(x.kickoff_utc), x.match_id))
    if len({r.match_id for r in targets}) != len(targets):
        raise ValueError("R13_DUPLICATE_TARGET")
    missing, needs_review, complete_targets = set(), set(), set()
    markets = {}
    memo = {}
    for field, model, size in CANDIDATES[scope]:
        reasons = Counter()
        ready = 0
        for target in targets:
            if target.scope != scope or target.status != "scheduled" or index.get(target.match_id) != target:
                raise ValueError("R13_TARGET_INDEX_DRIFT")
            kickoff = as_utc(target.kickoff_utc)
            if at >= kickoff - LEAD:
                raise ValueError("R13_TARGET_CUTOFF")
            blockers = set()
            previous = set()
            ordered_windows = []
            for team in (target.home_id, target.away_id):
                # Include known not-yet-mature fixtures, do not jump over them.
                prior = [r for r in teams[team] if as_utc(r.kickoff_utc) < kickoff]
                window = prior[-size:]
                ordered_windows.append(window)
                if len(prior) > size and as_utc(prior[-size-1].kickoff_utc) == as_utc(window[0].kickoff_utc):
                    blockers.add("AMBIGUOUS_FIXTURE_WINDOW")
                if len(window) != size:
                    blockers.add("INCOMPLETE_VISIBLE_FIXTURE_WINDOW")
                if len({as_utc(r.kickoff_utc) for r in window}) != len(window):
                    blockers.add("AMBIGUOUS_FIXTURE_WINDOW")
                if any(r.match_id != target.match_id and as_utc(r.kickoff_utc) == kickoff
                       for r in teams[team]):
                    blockers.add("AMBIGUOUS_TARGET_KICKOFF")
                previous.update(window)
            for row in previous:
                if as_utc(row.kickoff_utc) + MATURITY >= at:
                    blockers.add("PREDECESSOR_NOT_YET_MATURE")
                    continue
                if row.status != "finished":
                    blockers.add("PREDECESSOR_NOT_FINISHED")
                    continue
                key = (by_fixture(row), field)
                if key not in memo:
                    obs = results[key[0]]
                    if len(known_ids.get(row.match_id, ())) > 1:
                        memo[key] = "PREDECESSOR_IDENTITY_DRIFT"
                    elif not obs:
                        memo[key] = ("PREDECESSOR_IDENTITY_DRIFT" if row.match_id in known_ids
                                     else "PREDECESSOR_STATS_MISSING")
                    else:
                        # Do not count unvalidated observations as missing GETs.
                        memo[key] = check_pair(field, obs, at)
                reason = memo[key]
                if reason:
                    blockers.add(reason)
                    if reason == "PREDECESSOR_STATS_MISSING":
                        missing.add(row.match_id)
                    else:
                        needs_review.add(row.match_id)
            if blockers:
                reasons.update(blockers)
            else:
                ready += 1
                complete_targets.add(target.match_id)
                if on_ready is not None:
                    on_ready(target, field, model, ordered_windows, results)
        markets[field] = {"candidate": model, "window": size, "complete_visible_windows": ready,
                          "blockers": dict(sorted(reasons.items()))}
    summary = {"provider": "PitchAPI", "indexed_fixtures": len(rows),
               "observed_stats_fixture_ids": len({o.fixture.match_id for o in observations}),
               "targets_before_cutoff": len(targets), "candidate_windows": markets,
               "distinct_mature_predecessors_missing_stats": len(missing),
               "distinct_predecessors_with_unverified_or_conflicting_stats": len(needs_review),
               "distinct_visible_future_settlements": len(targets),
               "distinct_future_settlements_for_complete_windows": len(complete_targets),
               "status": ("NO_VISIBLE_TARGETS" if not targets else
                          "SOME_VISIBLE_WINDOWS_COMPLETE" if complete_targets else
                          "BLOCKED_NO_COMPLETE_VISIBLE_WINDOWS")}
    return summary, {"missing_predecessor_ids": sorted(missing),
                     "unverified_predecessor_ids": sorted(needs_review),
                     "future_settlement_ids": sorted({r.match_id for r in targets})}


def native_pair_checker(probe):
    from scripts.kb3_p2_source_value_review import pair
    from src.kb3_p2_source_contract import source_check

    def check(field, obs, at):
        # Reuse the production-independent A7 validator for identity, clocks,
        # host proof, exact halves, and shots consistency. Compare both sides.
        market = probe.market(field, "0.5")
        eligible = []
        values = set()
        for item in obs:
            src = item.source
            if (src is None or src.host is None or as_utc(src.observed_at_utc) >= at
                    or probe.host(src.host.reference, src.payload_sha256,
                                  earliest=as_utc(src.observed_at_utc), latest=at) != src.host):
                continue
            count = probe.observed_count(probe.definition(market), market, item, at)
            observed = as_utc(src.observed_at_utc)
            if count.status == "QUARANTINE":
                return "PREDECESSOR_STATS_QUARANTINED"
            result = None
            if count.status == "PASS":
                data, error = source_check(src, item.fixture, None)
                if error:
                    return "PREDECESSOR_STATS_QUARANTINED"
                result, _, _ = pair(next(p for p in data["periods"] if p["period"] == "All"), field)
                if result is None:
                    return "PREDECESSOR_PERIOD_OR_FIELD_UNVERIFIED"
                values.add(result)
            eligible.append((observed, result))
        if not eligible:
            return "PREDECESSOR_CLOCK_OR_HOST_UNVERIFIED"
        if len(values) != 1:
            return "PREDECESSOR_PERIOD_OR_FIELD_UNVERIFIED_OR_CONFLICTING"
        latest = max(t for t, _ in eligible)
        if any(value is None for t, value in eligible if t == latest):
            return "LATEST_PREDECESSOR_STATS_UNAVAILABLE"
        return None
    return check


def inspect_cache(cache, key, report, *, at, supplements=(), wrap_checker=None):
    # This original eight-league capture schema explicitly excludes ENG.
    # Do not search other directories, ENG files or alternate source artifacts.
    from scripts.kb3_p2_native_host_bridge import cached_source, source_records
    from src.kb3_p2_source_contract import SCOPES
    from src.kb3_p2_native_forward import NativeResearch
    if "ENG" in SCOPES:
        raise ValueError("R13_STEP17_SCOPE_GUARD_CHANGED")
    ids = sorted(int(p.stem) for p in cache.glob("*.json")
                 if p.stem.isascii() and p.stem.isdecimal()
                 and p.with_suffix(".zip").is_file())
    proofs = MemoryProofs()
    observations = defaultdict(list)
    for item in supplements:
        if item.fixture.scope not in CANDIDATES:
            raise ValueError("R13_SUPPLEMENT_SCOPE_EXCLUDED")
        observations[item.fixture.scope].append(item)
    latest = None
    commitments = []
    for aid in ids:
        raw, meta = cached_source(cache, aid)
        host = as_utc(meta["host_created_at_utc"])
        if host >= at:
            continue
        coverage = {}
        schedules, results = source_records(raw, meta, key, proofs,
                                            from_day="2025-01-01", coverage=coverage)
        if any(s not in SCOPES for s, _ in coverage["fixtures"]) or any(
                item.fixture.scope not in SCOPES for item in results):
            raise ValueError("R13_STEP17_SCOPE_EXCLUDED")
        commitments.append((aid, meta["artifact_sha256"], meta["host_created_at_utc"]))
        if latest is None or (host, aid) > latest[0]:
            latest = ((host, aid), schedules, coverage)
        for item in results:
            if item.fixture.scope in CANDIDATES:
                observations[item.fixture.scope].append(item)
    summary = {"schema": "kb3-r13-multileague-feasibility-v1", "research_only": True,
               "status": "BLOCKED_NO_FRESH_STEP17_INDEX", "as_of_utc": at.isoformat(),
               "provider_api_calls": 0, "new_calls_authorized": 0, "protected_eng_test_accessed": False,
               "production_changes": False, "fit_or_freeze_executed": False,
               "verified_cached_archives": len(commitments),
               "cache_commitment_sha256": digest(commitments), "leagues": dict(BLOCKED)}
    private = {}
    if latest is None or at - latest[0][0] > INDEX_MAX_AGE:
        for scope in CANDIDATES:
            summary["leagues"][scope] = {"provider": "PitchAPI", "status": "BLOCKED_NO_FRESH_STEP17_INDEX"}
        summary["pitchapi_conditional_distinct_stats_reads"] = None
        return summary, private
    probe = NativeResearch(json.loads(report.read_bytes()), report_reference="", resolve_proof=proofs.get)
    check_pair = native_pair_checker(probe)
    if wrap_checker is not None:
        check_pair = wrap_checker(probe, check_pair)
    (host, aid), schedules, coverage = latest
    summary["latest_index_host_utc"] = host.isoformat()
    summary["status"] = "FEASIBILITY_ONLY_REVIEW_REQUIRED"
    for scope in CANDIDATES:
        rows = [r for (s, _), r in coverage["fixtures"].items() if s == scope]
        targets = []
        for (s, _), (row, proof) in schedules.items():
            if s == scope and at < as_utc(row.kickoff_utc) - LEAD:
                probe.verify_schedule(row, proof.reference, at)
                targets.append(row)
        summary["leagues"][scope], private[scope] = inspect_league(
            scope, rows, targets, observations[scope], at=at, check_pair=check_pair)
    missing = {i for body in private.values() for i in body["missing_predecessor_ids"]}
    future = {i for body in private.values() for i in body["future_settlement_ids"]}
    summary["pitchapi_conditional_distinct_stats_reads"] = {
        "mature_missing_in_this_cache": len(missing),
        "future_visible_settlement_ids": len(future), "union": len(missing | future),
        "is_authorization_or_complete_cost": False}
    return summary, private


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    cfg = json.loads(args.config.read_bytes())
    summary, private = inspect_cache(Path(cfg["state"]) / "source-cache", Path(cfg["owner_key"]),
                                     Path(cfg["a7_report"]), at=datetime.now(timezone.utc))
    # IDs stay in the owner-local report, stdout is aggregate only.
    with args.output.open("x", encoding="utf-8") as handle:
        json.dump({"summary": summary, "private_missing_and_settlement_ids": private}, handle,
                  sort_keys=True, indent=2)
        handle.write("\n")
    print(json.dumps(summary, indent=2, sort_keys=True))
    print("R13_FEASIBILITY_REVIEW_READY")


if __name__ == "__main__":
    main()
