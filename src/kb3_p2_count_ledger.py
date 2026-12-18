"""Separate append-only storage for independently attested count-market research."""
from __future__ import annotations

from contextlib import closing
from dataclasses import asdict, dataclass
import json
import math
import re
import sqlite3

from src.kb3_p2_count_research import (
    MATURITY, MIN_LEAD, MODELS, MODEL_VERSION, Fixture, Market, Observation,
    checked_fixture, digest, fixture_identity, iso_week, outcome, probabilities, require, scores, summarize, unavailable,
)
from src.kb3_pit_ledger import as_utc, canonical

APPLICATION_ID = 0x4B423350


@dataclass(frozen=True)
class OperatorVoid:
    fixture: Fixture
    market: Market
    observed_at_utc: str
    reference: str

    def payload(self):
        return {"fixture": fixture_identity(self.fixture), "market": asdict(self.market),
                "outcome": "VOID", "observed_at_utc": self.observed_at_utc}


class CountLedger:
    """Use a dedicated SQLite file. Missing/delayed evidence is returned without writing."""

    def __init__(self, path, research):
        self.path = path
        self.research = research
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            app = db.execute("PRAGMA application_id").fetchone()[0]
            if app == 0:
                require(db.execute("SELECT count(*) FROM sqlite_master").fetchone()[0] == 0,
                        "COUNT_LEDGER_NEEDS_DEDICATED_SQLITE")
                db.execute(f"PRAGMA application_id={APPLICATION_ID}")
                db.execute("CREATE TABLE ledger_metadata(origin TEXT NOT NULL)")
                db.execute("INSERT INTO ledger_metadata VALUES (?)", (research.origin,))
                db.execute("""CREATE TABLE freezes(
                    sha256 TEXT PRIMARY KEY NOT NULL, market_key TEXT UNIQUE NOT NULL,
                    body TEXT NOT NULL, host TEXT NOT NULL
                )""")
                db.execute("""CREATE TABLE settlements(
                    freeze_sha256 TEXT PRIMARY KEY NOT NULL REFERENCES freezes(sha256), body TEXT NOT NULL
                )""")
                for table in ("ledger_metadata", "freezes", "settlements"):
                    for operation in ("UPDATE", "DELETE"):
                        db.execute(f"""CREATE TRIGGER {table}_{operation.lower()}_forbidden
                            BEFORE {operation} ON {table} BEGIN
                                SELECT RAISE(ABORT, 'COUNT_LEDGER_IMMUTABLE');
                            END""")
            require(db.execute("PRAGMA application_id").fetchone()[0] == APPLICATION_ID,
                    "COUNT_LEDGER_NEEDS_DEDICATED_SQLITE")
            require(db.execute("SELECT origin FROM ledger_metadata").fetchall() == [(research.origin,)],
                    "COUNT_LEDGER_ORIGIN_MISMATCH")

    def connect(self):
        db = sqlite3.connect(self.path)
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA recursive_triggers=ON")
        return db

    def probabilities_match(self, stored, expected):
        return stored == expected

    def expected_probabilities(self, market, snapshot):
        return {model: probabilities(market, snapshot["parameters"], model) for model in MODELS}

    def verify_freeze(self, snapshot, reference):
        require(snapshot.get("schema") == "kb3-p2-count-freeze-v1" and
                snapshot.get("model_version") == MODEL_VERSION and snapshot.get("research_only") is True and
                snapshot.get("origin") == self.research.origin, "COUNT_FREEZE_SCHEMA_OR_ORIGIN_MISMATCH")
        body = {key: value for key, value in snapshot.items() if key != "freeze_sha256"}
        require(snapshot.get("freeze_sha256") == digest(body), "COUNT_FREEZE_HASH_MISMATCH")
        fixture = Fixture(**snapshot["fixture"], status="scheduled")
        checked_fixture(fixture)
        market = Market(**snapshot["market"])
        definition = self.research.definition(market)
        require(definition is not None and snapshot["definition_sha256"] == digest(asdict(definition)),
                "COUNT_FREEZE_DEFINITION_NOT_APPROVED")
        require(isinstance(snapshot.get("code_sha"), str) and re.fullmatch(r"[0-9a-f]{40}", snapshot["code_sha"])
                and isinstance(snapshot.get("training_input_sha256"), str)
                and re.fullmatch(r"[0-9a-f]{64}", snapshot["training_input_sha256"])
                and type(snapshot.get("training_unique_matches")) is int and snapshot["training_unique_matches"] >= 2,
                "COUNT_FREEZE_TRAINING_PROVENANCE_INVALID")
        params = snapshot["parameters"]
        mean, shape = params["mean"], params["negative_binomial_shape"]
        require(type(mean) in (int, float) and 0 <= mean <= 999_999_999
                and (shape is None or (type(shape) in (int, float) and math.isfinite(shape) and shape > 0 and mean > 0))
                and params["negative_binomial_poisson_limit"] is (shape is None), "COUNT_FREEZE_PARAMETERS_INVALID")
        require(self.probabilities_match(snapshot.get("probabilities"),
                self.expected_probabilities(market, snapshot)),
                "COUNT_FREEZE_PROBABILITIES_MISMATCH")
        captured = as_utc(snapshot["captured_at_utc"])
        cutoff = as_utc(fixture.kickoff_utc) - MIN_LEAD
        require(captured < cutoff, "COUNT_FREEZE_AT_OR_AFTER_CUTOFF")
        proof = self.research.host(reference, digest(snapshot), earliest=captured, latest=cutoff)
        require(proof is not None, "COUNT_FREEZE_HOST_MISSING_OR_OUTSIDE_CUTOFF")
        return fixture, market, definition, proof

    def append_freeze(self, snapshot, *, host_reference):
        fixture, market, _, proof = self.verify_freeze(snapshot, host_reference)
        key = digest({"match_id": fixture.match_id, "market": asdict(market)})
        try:
            with closing(self.connect()) as db, db:
                db.execute("INSERT INTO freezes VALUES (?, ?, ?, ?)", (
                    snapshot["freeze_sha256"], key, canonical(snapshot).decode(), canonical(asdict(proof)).decode(),
                ))
        except sqlite3.IntegrityError as exc:
            raise ValueError("DUPLICATE_COUNT_FREEZE") from exc
        return snapshot["freeze_sha256"]

    def append_settlement(self, freeze_sha256, *, result, evaluated_at_utc):
        """Only finalized rows are appended. Pending evidence can be rechecked later."""
        evaluated = as_utc(evaluated_at_utc)
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            record = db.execute("SELECT body, host FROM freezes WHERE sha256=?", (freeze_sha256,)).fetchone()
            require(record is not None, "COUNT_SETTLEMENT_FREEZE_MISSING")
            require(db.execute("SELECT 1 FROM settlements WHERE freeze_sha256=?", (freeze_sha256,)).fetchone() is None,
                    "DUPLICATE_COUNT_SETTLEMENT")
            snapshot, host = map(json.loads, record)
            require(snapshot["freeze_sha256"] == freeze_sha256, "COUNT_FREEZE_STORAGE_ID_MISMATCH")
            fixture, market, definition, proof = self.verify_freeze(snapshot, host["reference"])
            require(asdict(proof) == host, "COUNT_FREEZE_STORED_HOST_CHANGED")
            if result is None:
                return unavailable("COUNT_RESULT_MISSING_OR_DELAYED")
            require(isinstance(result, (Observation, OperatorVoid)), "COUNT_RESULT_EVIDENCE_INVALID")
            require(fixture_identity(result.fixture) == snapshot["fixture"], "COUNT_SETTLEMENT_FIXTURE_MISMATCH")
            if evaluated < as_utc(fixture.kickoff_utc) + MATURITY:
                return unavailable("COUNT_RESULT_NOT_MATURE")
            if isinstance(result, OperatorVoid):
                require(result.market == market, "COUNT_VOID_MARKET_MISMATCH")
                observed = as_utc(result.observed_at_utc)
                require(observed >= as_utc(fixture.kickoff_utc), "COUNT_VOID_PREDATES_KICKOFF")
                source_hash = digest(result.payload())
                receipt = self.research.host(result.reference, source_hash, earliest=observed, latest=evaluated)
                if receipt is None:
                    return unavailable("COUNT_VOID_HOST_UNVERIFIED")
                label, value, observed_at_utc = "VOID", None, result.observed_at_utc
            else:
                count = self.research.observed_count(definition, market, result, evaluated)
                if count.status != "PASS":
                    return unavailable(count.reason, evidence_status=count.status)
                label, value = outcome(market, count.value), count.value
                receipt, source_hash, observed_at_utc = result.source.host, result.source.payload_sha256, result.source.observed_at_utc
            row = {"schema": "kb3-p2-count-settlement-v1", "freeze_sha256": freeze_sha256,
                   "fixture": snapshot["fixture"], "market": snapshot["market"], "model_version": snapshot["model_version"],
                   "origin": self.research.origin, "research_only": True, "outcome": label, "count": value,
                   "settled_at_utc": evaluated_at_utc, "result_observed_at_utc": observed_at_utc,
                   "result_delay_seconds": (as_utc(observed_at_utc) - as_utc(fixture.kickoff_utc)).total_seconds(),
                   "source_sha256": source_hash, "result_host": asdict(receipt),
                   "scores": {model: scores(p, label) for model, p in snapshot["probabilities"].items()}}
            row["settlement_sha256"] = digest(row)
            db.execute("INSERT INTO settlements VALUES (?, ?)", (freeze_sha256, canonical(row).decode()))
        return {"value": row, "reason": None, "research_only": True}

    def report(self):
        groups = {}
        with closing(self.connect()) as db:
            rows = db.execute("""SELECT f.body, s.body FROM freezes f LEFT JOIN settlements s
                                 ON f.sha256=s.freeze_sha256 ORDER BY f.sha256""")
            for freeze_raw, result_raw in rows:
                freeze = json.loads(freeze_raw)
                market, fixture = freeze["market"], freeze["fixture"]
                key = (fixture["scope"], freeze["model_version"], *(market[field] for field in (
                    "operator", "market_version", "market_id", "target", "side", "period", "line", "selection",
                )))
                group = groups.setdefault(key, {"frozen": set(), "rows": [], "pending": set()})
                match_id = fixture["match_id"]
                group["frozen"].add(match_id)
                if result_raw is None:
                    group["pending"].add(match_id)
                else:
                    row = json.loads(result_raw)
                    group["rows"].append({**row, "match_id": match_id, "iso_week": iso_week(fixture["kickoff_utc"])})
        details = []
        for key, group in sorted(groups.items()):
            fields = ("league", "model_version", "operator", "market_version", "market_id", "target", "side", "period", "line", "selection")
            records = group["rows"]
            details.append({**dict(zip(fields, key)), **summarize(records),
                            "frozen_unique_matches": len(group["frozen"]), "pending_unique_matches": len(group["pending"]),
                            "per_iso_week": {week: summarize([row for row in records if row["iso_week"] == week])
                                             for week in sorted({row["iso_week"] for row in records})}})
        return {"value": details or None, "reason": None if details else "NO_ATTESTED_FREEZES", "research_only": True,
                "origin": self.research.origin, "roi": None, "roi_reason": "NO_ATTESTED_PRICES"}
