"""Experimental, SYNTHETIC-ONLY append ledger for the POL R13 contract.

No transport, real identifiers, production DB, actual forecasting or provider
calls. The caller supplies synthetic time and probability. The receipt contract
is replayed at each append and audit. Hash chains detect inconsistency, not a
malicious DB owner who can rewrite a chain; externally pin the head for that.
"""
import base64
from dataclasses import asdict
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
import sqlite3

from scripts import kb3_pol_r13_contract as c

PINS = ("protocol_sha256", "fit_sha256", "development_history_sha256")
SCHEMA = "POL_R13_SYNTHETIC_LEDGER_V1"


def need(ok, code):
    if not ok:
        raise c.Rejected(code)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value):
    return sha256(canonical(value).encode()).hexdigest()


def config(pins):
    need(isinstance(pins, dict) and set(pins) == set(PINS), "PINS_REQUIRED")
    need(all(isinstance(v, str) and re.fullmatch(r"[a-f0-9]{64}", v)
             for v in pins.values()), "PINS_INVALID")
    return {"schema": SCHEMA, "pins": dict(pins), "line": 24.5,
            "model": "poisson", "calibration": "temperature"}


def pack(receipt):
    value = asdict(receipt)
    value["raw"] = base64.b64encode(receipt.raw).decode("ascii")
    return value


def unpack(value):
    value = dict(value)
    value["raw"] = base64.b64decode(value["raw"], validate=True)
    return c.Receipt(**value)


def synthetic(f):
    for value, prefix in ((f.match_id, "match_syn"), (f.season_id, "season_syn"),
                          (f.home, "team_syn"), (f.away, "team_syn")):
        need(value.startswith(prefix), "REAL_IDENTIFIER_FORBIDDEN")


def check_prob(p):
    need(type(p) in (float, int) and math.isfinite(p) and 0 <= p <= 1,
         "SYNTHETIC_PROBABILITY_INVALID")


class Ledger:
    """Explicit synthetic test DB. No default path or wall-clock override in production."""
    def __init__(self, path, pins, *, synthetic_clock, create=False):
        self.path = Path(path).resolve()
        self.cfg = config(pins)
        self.clock = synthetic_clock
        need(callable(self.clock), "SYNTHETIC_CLOCK_REQUIRED")
        # No open of a known KB3 live DB: even the file name is distinct.
        need(self.path.name.endswith(".pol-r13-synthetic.sqlite"),
             "SYNTHETIC_DB_FILENAME_REQUIRED")
        if create:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            os.close(fd)
        self.db = sqlite3.connect(self.path.as_uri() + "?mode=rw", uri=True,
                                  isolation_level=None, timeout=5)
        try:
            self.db.execute("PRAGMA recursive_triggers=ON")
            if create:
                self.db.executescript("""
                    BEGIN IMMEDIATE;
                    CREATE TABLE meta (id INTEGER PRIMARY KEY CHECK(id=1), body TEXT NOT NULL);
                    CREATE TABLE events (
                        seq INTEGER PRIMARY KEY, match_id TEXT NOT NULL,
                        kind TEXT NOT NULL CHECK(kind IN ('SYNTHETIC_FREEZE','SYNTHETIC_RESULT')),
                        at TEXT NOT NULL, body TEXT NOT NULL, prev TEXT NOT NULL,
                        sha TEXT NOT NULL UNIQUE, UNIQUE(match_id,kind));
                    CREATE TRIGGER meta_no_update BEFORE UPDATE ON meta
                    BEGIN SELECT RAISE(ABORT,'APPEND_ONLY'); END;
                    CREATE TRIGGER meta_no_delete BEFORE DELETE ON meta
                    BEGIN SELECT RAISE(ABORT,'APPEND_ONLY'); END;
                    CREATE TRIGGER events_no_update BEFORE UPDATE ON events
                    BEGIN SELECT RAISE(ABORT,'APPEND_ONLY'); END;
                    CREATE TRIGGER events_no_delete BEFORE DELETE ON events
                    BEGIN SELECT RAISE(ABORT,'APPEND_ONLY'); END;
                """)
                self.db.execute("INSERT INTO meta VALUES (1,?)", (canonical(self.cfg),))
                self.db.commit()
            self.audit()
        except BaseException:
            self.db.close()
            raise

    def close(self):
        self.db.close()

    def _freeze_evidence(self, body, at):
        need(body.get("pins") == self.cfg["pins"], "FIT_PIN_MISMATCH")
        check_prob(body["p_over"])
        listing = unpack(body["list"])
        candidate = c.select_candidate(listing, body["season_id"],
                                       body["start"], body["end"], at)
        # Also refuse non-synthetic IDs in unselected listing rows, since the
        # complete raw listing receipt is retained for replay.
        for item in c.decode(listing.raw)["data"]:
            synthetic(c.fixture(item, body["season_id"]))
        synthetic(candidate.fixture)
        return c.verify_pre_match(candidate, unpack(body["details"]), at)

    def _result_evidence(self, body, pre, at):
        result = c.verify_result(pre, unpack(body["details"]), unpack(body["stats"]), at)
        expected = "OVER" if result.total_shots > self.cfg["line"] else "UNDER"
        need(body["total_shots"] == result.total_shots and body["side"] == expected,
             "SYNTHETIC_RESULT_MISMATCH")
        return result

    def _read(self):
        need(self.db.execute("SELECT id,body FROM meta").fetchall() ==
             [(1, canonical(self.cfg))], "LEDGER_CONFIG_MISMATCH")
        prev = digest(self.cfg)
        count = 0
        frozen, settled = {}, set()
        last = None
        for seq, mid, kind, at, body_json, previous, sha in self.db.execute(
                "SELECT seq,match_id,kind,at,body,prev,sha FROM events ORDER BY seq"):
            count += 1
            body = c.decode(body_json.encode())
            need(seq == count and previous == prev and canonical(body) == body_json
                 and sha == digest([seq, mid, kind, at, body, previous]),
                 "LEDGER_CHAIN_MISMATCH")
            now = c.utc(at)
            need(last is None or now >= last, "LEDGER_CLOCK_REVERSED")
            if kind == "SYNTHETIC_FREEZE":
                need(mid not in frozen, "DUPLICATE_FREEZE")
                evidence = self._freeze_evidence(body, at)
                need(mid == evidence.candidate.fixture.match_id, "LEDGER_ID_MISMATCH")
                frozen[mid] = evidence
            elif kind == "SYNTHETIC_RESULT":
                need(mid in frozen and mid not in settled, "RESULT_WITHOUT_UNIQUE_FREEZE")
                self._result_evidence(body, frozen[mid], at)
                settled.add(mid)
            else:
                raise c.Rejected("UNKNOWN_EVENT_KIND")
            prev, last = sha, now
        return count, prev, last, frozen, settled

    def audit(self, expected_head=None):
        self.db.execute("BEGIN")
        try:
            n, head, _, frozen, settled = self._read()
            need(expected_head is None or expected_head == head, "EXTERNAL_HEAD_MISMATCH")
            return {"schema": SCHEMA, "events": n, "head": head,
                    "freezes": len(frozen), "results": len(settled)}
        finally:
            self.db.rollback()

    def _append(self, kind, mid, body_builder):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            n, prev, last, frozen, settled = self._read()
            at = self.clock()
            now = c.utc(at)
            need(last is None or now >= last, "LEDGER_CLOCK_REVERSED")
            body, actual_mid = body_builder(at, frozen, settled)
            need(mid is None or mid == actual_mid, "LEDGER_ID_MISMATCH")
            seq = n + 1
            head = digest([seq, actual_mid, kind, at, body, prev])
            self.db.execute("INSERT INTO events VALUES (?,?,?,?,?,?,?)",
                            (seq, actual_mid, kind, at, canonical(body), prev, head))
            self.db.commit()
            return head
        except BaseException:
            self.db.rollback()
            raise

    def freeze(self, *, listing, details, season_id, start, end, pins, p_over):
        """Freeze only synthetic evidence, using clock at write; no caller as_of."""
        body = {"list": pack(listing), "details": pack(details), "season_id": season_id,
                "start": start, "end": end, "pins": dict(pins), "p_over": p_over}
        def build(at, frozen, settled):
            evidence = self._freeze_evidence(body, at)
            mid = evidence.candidate.fixture.match_id
            need(mid not in frozen, "DUPLICATE_FREEZE")
            return body, mid
        return self._append("SYNTHETIC_FREEZE", None, build)

    def result(self, *, match_id, details, stats):
        def build(at, frozen, settled):
            need(match_id in frozen, "RESULT_WITHOUT_FREEZE")
            need(match_id not in settled, "DUPLICATE_RESULT")
            result = c.verify_result(frozen[match_id], details, stats, at)
            body = {"details": pack(details), "stats": pack(stats),
                    "total_shots": result.total_shots,
                    "side": "OVER" if result.total_shots > self.cfg["line"] else "UNDER"}
            return body, match_id
        return self._append("SYNTHETIC_RESULT", match_id, build)
