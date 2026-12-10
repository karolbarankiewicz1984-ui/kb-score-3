"""Queue projection and settlement for the single owner-local A8/A9 writer."""
from collections import Counter, defaultdict
from datetime import timedelta

from src.kb3_p2_count_research import MATURITY, digest, fixture_identity
from src.kb3_pit_ledger import as_utc

HOURS = (24, 48, 72)
RETRY_HOURS = (2, 4, 8, 16, 24)
FETCH_RETRY_HOURS = (30, 48, 72)


def pending_entries(rows):
    groups = defaultdict(list)
    for freeze, _, settled in rows:
        if settled is None:
            groups[digest(freeze["fixture"])].append(freeze)
    return sorted(groups.items(), key=lambda item: (
        as_utc(item[1][0]["fixture"]["kickoff_utc"]), item[0]))


def reconcile(ledger, rows, results, coverage, previous, meta, clock, stamp, counters):
    by_match = defaultdict(list)
    for obs in sorted(results, key=lambda x: as_utc(x.source.observed_at_utc)):
        by_match[obs.fixture.scope, obs.fixture.match_id].append(obs)
    at = clock()
    queue = {}
    artifact = meta["artifact_id"]
    for key, freezes in pending_entries(rows):
        fixture = freezes[0]["fixture"]
        kickoff = as_utc(fixture["kickoff_utc"])
        maturity = kickoff + MATURITY
        old = previous.get(key, {})
        market_ids = {f["freeze_sha256"] for f in freezes}
        if (old.get("artifact_id") == artifact and old.get("next_attempt_utc")
                and at < as_utc(old["next_attempt_utc"]) and market_ids == set(old["markets"])):
            queue[key] = old
            continue
        identity = (fixture["scope"], fixture["match_id"])
        observations = by_match[identity]
        exact = [o for o in observations if fixture_identity(o.fixture) == fixture]
        source_fixture = coverage["fixtures"].get(identity)
        identity_changed = source_fixture is not None and fixture_identity(source_fixture) != fixture
        if identity_changed:
            exact = []
        verified_finish = not identity_changed and (
            bool(exact) or (source_fixture is not None and source_fixture.status == "finished"))
        attempt_log = coverage["attempts"].get(key, [])
        last_fetch = max(attempt_log, key=lambda x: as_utc(x["at"]), default=None)
        fetch_count = len(attempt_log)
        previous_fetch = old.get("last_fetch")
        previous_count = old.get("fetch_attempts", 0)
        if previous_fetch:
            if last_fetch is None or as_utc(previous_fetch["at"]) >= as_utc(last_fetch["at"]):
                last_fetch = previous_fetch
                fetch_count = max(fetch_count, previous_count)
            else:
                fetch_count = max(fetch_count, previous_count + 1)
        if at < kickoff:
            reason = "FUTURE_FIXTURE"
        elif at < maturity:
            reason = "AWAITING_MATURITY"
        elif identity_changed:
            reason = "RESULT_IDENTITY_CHANGED"
        elif verified_finish:
            reason = "FINISHED_STATS_UNAVAILABLE"
        elif observations:
            reason = "RESULT_IDENTITY_CHANGED"
        elif source_fixture is None:
            reason = "FIXTURE_IDENTITY_UNRESOLVED"
        else:
            reason = "FINISH_NOT_CONFIRMED"
        failed_fetch = last_fetch and last_fetch["status"] in ("SOURCE_ERROR", "RATE_LIMIT")
        if failed_fetch and reason == "FINISHED_STATS_UNAVAILABLE":
            reason = "PITCHAPI_" + last_fetch["status"]
        markets = {}
        for f in freezes:
            fsha = f["freeze_sha256"]
            failure = reason
            if at >= maturity:
                for obs in exact:
                    settled = ledger.append_settlement(fsha, result=obs, evaluated_at_utc=stamp(clock()))
                    if settled["value"] is not None:
                        counters["settled_new"] += 1
                        failure = None
                        break
                    failure = settled["reason"]
                    counters[failure] += 1
            if failure is not None:
                markets[fsha] = failure
        if markets:
            attempts = old.get("attempts", 0) + int(at >= maturity)
            retry = at + timedelta(hours=RETRY_HOURS[min(max(0, attempts - 1), len(RETRY_HOURS) - 1)])
            if at < maturity:
                retry = kickoff if at < kickoff else maturity
            queue[key] = {
                "fixture": fixture, "markets": markets, "verified_finish": verified_finish,
                "artifact_id": artifact, "attempts": attempts,
                "last_attempt_utc": stamp(at) if at >= maturity else None,
                "next_attempt_utc": stamp(retry),
                "last_fetch": last_fetch, "fetch_attempts": fetch_count,
            }
    return queue


def queue_totals(queue, at):
    reasons = Counter()
    category = Counter()
    buckets = {str(hours): 0 for hours in HOURS}
    match_buckets = dict(buckets)
    for item in queue.values():
        for reason in item["markets"].values():
            reasons[reason] += 1
            if reason == "FUTURE_FIXTURE":
                category["future"] += 1
            elif "IDENTITY" in reason or "_ID_" in reason or "_SIDE_" in reason:
                category["identity"] += 1
            elif reason.startswith("PITCHAPI_") or "HOST_" in reason or "HASH_" in reason:
                category["source"] += 1
            elif item["verified_finish"]:
                category["finished_without_stats"] += 1
            else:
                category["finish_unconfirmed"] += 1
        if item["verified_finish"]:
            age = at - as_utc(item["fixture"]["kickoff_utc"]) - MATURITY
            for hours in HOURS:
                if age > timedelta(hours=hours):
                    buckets[str(hours)] += len(item["markets"])
                    match_buckets[str(hours)] += 1
    return {"by_reason": dict(reasons), "by_category": dict(category),
            "markets_over_hours": buckets, "matches_over_hours": match_buckets}


def priority_fixtures(queue, at):
    eligible = []
    for item in queue.values():
        if not item["verified_finish"] or all(
                reason in ("RESULT_IDENTITY_CHANGED", "NATIVE_RESULT_HOST_UNVERIFIED")
                for reason in item["markets"].values()):
            continue
        fixture = item["fixture"]
        if as_utc(fixture["kickoff_utc"]) + MATURITY > at:
            continue
        last = item["last_fetch"]
        if last:
            delay = FETCH_RETRY_HOURS[min(item["fetch_attempts"] - 1, len(FETCH_RETRY_HOURS) - 1)]
            elapsed = (at - as_utc(last["at"])).total_seconds()
            if elapsed < max(delay * 3600, last.get("retry_after_seconds") or 0):
                continue
        eligible.append(fixture)
    return sorted(eligible, key=lambda x: (as_utc(x["kickoff_utc"]), x["scope"], x["match_id"]))
