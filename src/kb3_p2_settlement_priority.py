"""Owner-approved batch of exact native fixture identities for the existing Step17 run."""
from datetime import date
import json

from src.kb3_p2_count_research import checked_fixture, fixture_identity, require
from src.kb3_p2_source_contract import Fixture
from src.kb3_pit_ledger import as_utc

SCHEMA = "kb3-step17-settlement-priority-v1"
MAX_IDENTITIES = 128


def due_batch(raw, at):
    if not raw:
        return []
    require(len(raw) <= 48000, "SETTLEMENT_PRIORITY_BATCH_TOO_LARGE")
    try:
        batch = json.loads(raw)
        require(type(batch) is dict and set(batch) == {"schema", "day", "fixtures"}
                and batch["schema"] == SCHEMA, "SETTLEMENT_PRIORITY_INVALID")
        day = date.fromisoformat(batch["day"])
        if day != at.date():
            return []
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
        return sorted(fixtures, key=lambda x: (as_utc(x["kickoff_utc"]), x["scope"], x["match_id"]))
    except (TypeError, KeyError, ValueError):
        raise ValueError("SETTLEMENT_PRIORITY_INVALID") from None
