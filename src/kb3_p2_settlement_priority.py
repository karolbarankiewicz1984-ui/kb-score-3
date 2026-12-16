"""Owner-approved batch of exact native fixture identities for the existing Step17 run."""
from datetime import date, timedelta
import json

from src.kb3_p2_count_research import checked_fixture, fixture_identity, require
from src.kb3_p2_source_contract import Fixture
from src.kb3_pit_ledger import as_utc

SCHEMA = "kb3-step17-settlement-priority-v1"
MAX_IDENTITIES = 128
MAX_SOURCE_AGE = timedelta(hours=36)


def due_batch(raw, at, *, latest_source_observed=None):
    return classify_batch(raw, at, latest_source_observed=latest_source_observed)[0]


def classify_batch(raw, at, *, latest_source_observed=None):
    """Report only the reason, never contents of the private batch."""
    if not raw:
        return [], "NO_BATCH"
    require(len(raw) <= 48000, "SETTLEMENT_PRIORITY_BATCH_TOO_LARGE")
    try:
        batch = json.loads(raw)
        fields = {"schema", "day", "fixtures"}
        require(type(batch) is dict and set(batch) in (fields, fields | {"source_host_utc"})
                and batch["schema"] == SCHEMA, "SETTLEMENT_PRIORITY_INVALID")
        day = date.fromisoformat(batch["day"])
        if day != at.date():
            return [], "UTC_DAY_MISMATCH"
        if "source_host_utc" not in batch:
            return [], "SOURCE_HOST_MISSING"
        host = as_utc(batch["source_host_utc"])
        require(host <= at, "SETTLEMENT_PRIORITY_FUTURE_SOURCE")
        if at - host >= MAX_SOURCE_AGE:
            return [], "SOURCE_EXPIRED"
        if latest_source_observed is not None and host < latest_source_observed:
            # The owner has not reconciled the last capture yet.
            return [], "SOURCE_BEHIND"
        rows = batch["fixtures"]
        require(type(rows) is list and len(rows) <= MAX_IDENTITIES,
                "SETTLEMENT_PRIORITY_INVALID")
        fixtures = []
        seen = set()
        for row in rows:
            fixture = Fixture(status="finished", **row)
            checked_fixture(fixture)
            require(fixture.match_id not in seen, "SETTLEMENT_PRIORITY_DUPLICATE")
            seen.add(fixture.match_id)
            fixtures.append(fixture_identity(fixture))
        ordered = sorted(fixtures, key=lambda x: (as_utc(x["kickoff_utc"]), x["scope"], x["match_id"]))
        return ordered, "ELIGIBLE" if ordered else "NO_DUE_FIXTURES"
    except (TypeError, KeyError, ValueError):
        raise ValueError("SETTLEMENT_PRIORITY_INVALID") from None
