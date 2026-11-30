"""Consume separately approved private packets using the existing P2 and P3 ledgers.

Only registry pins from the reviewed checkout authorize packets and host indexes.
Private state and prepared archive members stay outside the code/registry branch.
"""
from contextlib import closing
from datetime import datetime, timezone
import json
import os
import tempfile
from pathlib import Path
import re
import sqlite3

from scripts.kb3_settle_snapshot import canonical, need, sha
from src.kb3_p2_count_ledger import CountLedger
from src.kb3_p2_count_research import Definition, Market, Observation, Research, TARGETS, freeze_candidate
from src.kb3_p2_source_contract import CardRule, Fixture, HostProof, Source, StatRule
from src import kb3_xg_forward_research as p3


def packet(inbox, pin):
    need(isinstance(pin, str) and re.fullmatch("[a-f0-9]{64}", pin), "APPROVED_PACKET_PIN_REQUIRED")
    body = json.loads((inbox / (pin + ".json")).read_text())
    need(sha(body) == pin, "APPROVED_PACKET_BYTES_DRIFT")
    return body


def observation(row):
    source = row["source"]
    host = source.get("host")
    return Observation(Fixture(**row["fixture"]), Source(**{**source, "host": HostProof(**host) if host else None}))


def member(directory, identity, value):
    path = directory / identity / "forecast.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = canonical(value)
    with tempfile.NamedTemporaryFile(dir=path.parent) as tmp:
        tmp.write(raw)
        tmp.flush()
        os.fsync(tmp.fileno())
        try:
            os.link(tmp.name, path)
        except FileExistsError:
            need(path.read_bytes() == raw, "PRIVATE_FORECAST_BYTES_DRIFT")
    return path


def count_job(inbox, directory, entry, job, now, code):
    rules = packet(inbox, entry["definitions_pin"])
    proofs = {h["reference"]: HostProof(**h) for h in packet(inbox, entry["verified_hosts_pin"])}
    definitions = []
    for row in rules:
        rule_type = CardRule if row["target"] == "yellow_cards" else StatRule
        definitions.append(Definition(**{**row, "rule": rule_type(**row["rule"])}))
    research = Research(origin="AUTHORIZED_RESEARCH", definitions=definitions, resolve_proof=proofs.get)
    market = Market(**job["market"])
    need(market.target == entry["engine"], "COUNT_PACKET_MARKET_DRIFT")
    fixture = Fixture(**job["fixture"])
    ident = sha([fixture.scope, fixture.match_id, job["market"]])
    original = directory / ident / "forecast.json"
    ledger = CountLedger(directory / "count.sqlite", research)
    if not original.exists():
        frozen = freeze_candidate(research, market, fixture, [observation(r) for r in job["history"]],
                                  captured_at_utc=now, code_sha=code)
        if frozen["value"] is None:
            return frozen
        original = member(directory, ident, frozen["value"])
    frozen = json.loads(original.read_bytes())
    need(frozen["market"] == job["market"] and frozen["fixture"]["match_id"] == fixture.match_id,
         "COUNT_PACKET_IDENTITY_DRIFT")
    if not job.get("freeze_host"):
        return {"value": None, "reason": "FREEZE_HOST_REQUIRED", "archive_member": str(original)}
    fid = frozen["freeze_sha256"]
    ledger.verify_freeze(frozen, job["freeze_host"])
    with closing(ledger.connect()) as db:
        exists = db.execute("SELECT 1 FROM freezes WHERE sha256=?", (fid,)).fetchone()
        settled = db.execute("SELECT 1 FROM settlements WHERE freeze_sha256=?", (fid,)).fetchone()
    if not exists:
        ledger.append_freeze(frozen, host_reference=job["freeze_host"])
    if job.get("result") and not settled:
        ledger.append_settlement(fid, result=observation(job["result"]), evaluated_at_utc=now)
    return {"value": frozen, "reason": None, "audit": ledger.report()}


def xg_job(inbox, directory, entry, job, targets, receipt, token):
    engine = entry["engine"]
    model_pin = entry["manifest_pin"]
    model = packet(inbox, model_pin)
    need(model["data_kind"] == "APPROVED_OBSERVED" and model["engine"] == engine, "OBSERVED_MODEL_REQUIRED")
    path = directory / (model_pin + ".sqlite")
    if not path.exists():
        p3.initialize_ledger(path)
    fixture = job["fixture"]
    identity = sha([engine, model_pin, fixture])
    original = directory / identity / "forecast.json"
    if not original.exists():
        if engine == "XG5_POISSON":
            target = targets.get((fixture["league"], fixture["match_id"], fixture["kickoff_utc"]))
            if not target or not target["both_teams_last5_verified"]:
                return {"value": None, "reason": "INCOMPLETE_EXACT_LAST5_XG"}
            bundle = packet(inbox, entry["bundle_pin"])
            need(bundle["target"] == fixture and job["xg_archive_sha256"] == receipt["source_sha256"],
                 "XG_TARGET_OR_SOURCE_RECEIPT_DRIFT")
            record = p3.freeze_xg(path, bundle=bundle, bundle_pin=entry["bundle_pin"], manifest=model, manifest_pin=model_pin)
        else:
            record = p3.freeze_ensemble(path, fixture=fixture, candidates=job["candidates"], manifest=model,
                                        manifest_pin=model_pin, token=token)
        if record["forecast"] is None:
            return {"value": None, "reason": record["reason"]}
        original = member(directory, identity, record["forecast"])
    frozen = json.loads(original.read_bytes())
    need(p3.archive_member(frozen) == original.read_bytes(), "PRIVATE_MEMBER_DRIFT")
    if not job.get("artifact_id"):
        return {"value": None, "reason": "PRIVATE_FORECAST_ARTIFACT_REQUIRED", "archive_member": str(original)}
    p3.attest_publication(path, forecast=frozen, artifact_id=job["artifact_id"], token=token)
    if entry.get("result_pin"):
        p3.settle(path, forecast=frozen, result=packet(inbox, entry["result_pin"]), result_pin=entry["result_pin"])
    return {"value": frozen, "reason": None, "audit": p3.coverage(path, engine=engine, manifest_pin=model_pin,
                                                                  eligible_fixtures=[fixture])}


def run(approvals, inbox, directory, targets, receipt, *, code, token=None):
    results = []
    engines = (*TARGETS, "XG5_POISSON", "ENSEMBLE")
    for engine in engines:
        for entry in (r for r in approvals if isinstance(r, dict) and r.get("engine") == engine):
            try:
                need(inbox and directory, "AUTHORIZED_PRIVATE_MARKET_INBOX_REQUIRED")
                directory.mkdir(mode=0o700, parents=True, exist_ok=True)
                job = packet(inbox, entry["job_pin"])
                now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
                if engine in TARGETS:
                    result = count_job(inbox, directory, entry, job, now, code)
                else:
                    result = xg_job(inbox, directory, entry, job, targets, receipt, token)
            except (OSError, sqlite3.Error, ValueError, KeyError, TypeError) as exc:
                result = {"value": None, "reason": "MARKET_PACKET_QUARANTINED", "detail": str(exc)[:160]}
            results.append({"engine": engine, "job_pin": entry.get("job_pin"), **result})
    return results
