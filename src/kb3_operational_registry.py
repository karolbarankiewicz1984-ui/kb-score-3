"""Versioned research calibrators. All mutations run under a single registry transaction."""
from contextlib import contextmanager
from datetime import timedelta
import fcntl
import json
import os
from pathlib import Path
import re
import tempfile

from scripts.kb3_settle_snapshot import LEAGUES, MODEL, need, sha, utc
from src.kb3_step14_m1_math_calibration import fit_temperature, score_predictions, temperature_probabilities
from src.kb3_step17_engine_comparison import paired_ci

EMBARGO = timedelta(days=7)
LEAD = timedelta(minutes=90)
MARKET = "1X2_90MIN"
HORIZON = "EARLY_90MIN_OR_MORE"
DEFAULT_POLICY = {"min_new": 30, "min_pairs": 100, "min_coverage": 0.9, "loss_margin": 0.001}


def atomic_json(path, value):
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as out:
        try:
            json.dump(value, out, sort_keys=True, indent=2, allow_nan=False)
            out.write("\n")
            out.flush()
            os.fsync(out.fileno())
            out.close()
            os.replace(out.name, path)
        finally:
            Path(out.name).unlink(missing_ok=True)


@contextmanager
def transaction(directory):
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "registry.json"
    with (directory / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        state = json.loads(path.read_text()) if path.exists() else {
            "schema": "kb3-operational-v1", "active": MODEL, "models": {}, "audit": []}
        need(state["schema"] == "kb3-operational-v1", "REGISTRY_SCHEMA")
        for version in state["models"]:
            manifest(directory, version)
        yield state
        atomic_json(path, state)


def manifest(directory, version):
    need(bool(re.fullmatch(r"[a-f0-9]{64}", version)), "INVALID_MODEL_PIN")
    body = json.loads((directory / (version + ".json")).read_text())
    need(sha(body) == version and body["base_model"] == MODEL, "IMMUTABLE_MANIFEST_DRIFT")
    return body


def train(directory, state, observed, locked, provenance, *, at, code_sha, policy, kind="OBSERVED"):
    need(re.fullmatch("[a-f0-9]{40}", code_sha) and kind in ("OBSERVED", "SYNTHETIC"), "TRAIN_METADATA")
    need(type(policy["min_new"]) is int and policy["min_new"] >= 10 and
         type(policy["min_pairs"]) is int and policy["min_pairs"] >= 10 and
         0 < policy["min_coverage"] <= 1 and 0 <= policy["loss_margin"] < 1, "UNSAFE_POLICY")
    boundary = min(utc(at).replace(hour=0, minute=0, second=0, microsecond=0) - EMBARGO, utc(provenance["as_of_utc"]))
    rows = []
    for fid, row in sorted(observed.items()):
        if fid in locked:
            continue
        need(row["fid"] == fid and row["league"] in LEAGUES and
             utc(row["captured"]) <= utc(row["host"]) <= utc(row["kick"]) - LEAD and
             utc(row["kick"]) + timedelta(hours=3) <= utc(row["settled"]) and
             utc(row["audited"]) >= utc(row["host"]), "INELIGIBLE_SOURCE")
        if max(utc(row[k]) for k in ("settled", "audited")) <= boundary:
            rows.append(row)
    members = {r["fid"]: [r["proof"], r["settlement"]] for r in rows}
    cohort = sha(members)
    previous = set()
    for version in state["models"]:
        old = manifest(directory, version)
        need(old["data_kind"] == kind, "MIXED_REGISTRY_DOMAIN")
        if old["dataset_sha256"] == cohort:
            return {"status": "NO_NEW_DATA", "version": version, "qualified": len(rows), "new": 0}
        previous.update(old["members"])
    added = len(members.keys() - previous)
    summary = {"qualified": len(rows), "new": added, "cutoff": boundary.isoformat(), "dataset_sha256": cohort}
    if added < policy["min_new"]:
        return {**summary, "status": "INSUFFICIENT_DATA", "version": None}
    fitted = fit_temperature([r["p"] for r in rows], [r["y"] for r in rows], min_rows=policy["min_new"])
    body = {"schema": "kb3-temperature-train-v1", "base_model": MODEL, "market": MARKET, "horizon": HORIZON,
            "data_kind": kind, "role": "RESEARCH_TRAIN_ONLY", "fitted_at": at, "code_sha": code_sha,
            "train_cutoff": boundary.isoformat(), "evaluation_from": max(utc(at), boundary + EMBARGO).isoformat(),
            "train_start": min(r["kick"] for r in rows), "source_snapshot": provenance,
            "source_eligibility": "M0_HOST_VERIFIED_SETTLED_PAIRS_EXCLUDING_FIT100_HOLDOUT50_ENG",
            "network_calls_fit": 0, "dataset_sha256": cohort, "members": members,
            "fit": fitted, "policy": policy, "evaluation_end": None}
    version = sha(body)
    path = directory / (version + ".json")
    if path.exists():
        manifest(directory, version)
    else:
        atomic_json(path, body)
    state["models"][version] = {"status": "STAGED", "freezes": {}, "settlements": {}, "review": None}
    return {**summary, "status": "STAGED", "version": version}


def eligible_target(body, fid, parent):
    return (fid not in body["members"] and parent["model_version"] == MODEL and
            parent["league_country"] in LEAGUES and parent["phase"] == "EARLY" and
            utc(parent["kickoff_utc"]) - LEAD > utc(body["evaluation_from"]) and
            utc(parent["generated_at_utc"]) >= utc(body["train_cutoff"]) + EMBARGO)


def prediction(body, parent):
    return temperature_probabilities(parent["p_1x2"], body["fit"]["temperature"])


def commitment(version, fid, generated, p):
    return sha({"version": version, "market": MARKET, "horizon": HORIZON, "parent": fid,
                "generated": generated, "probabilities": p})


def freeze(directory, state, forecasts, at):
    batch = []
    for version, model in state["models"].items():
        body = manifest(directory, version)
        if model["status"] == "REJECTED" and version != state["active"]:
            continue
        for fid, parent in forecasts.items():
            if fid in model["freezes"] or not eligible_target(body, fid, parent):
                continue
            if not max(utc(body["evaluation_from"]), utc(parent["generated_at_utc"])) <= utc(at) < utc(parent["kickoff_utc"]) - LEAD:
                continue
            pin = commitment(version, fid, at, prediction(body, parent))
            model["freezes"][fid] = {"pin": pin, "at": at, "proof": None}
            batch.append(pin)
        if model["freezes"] and model["status"] == "STAGED":
            model["status"] = "SHADOW"
    return sorted(batch)


def attach(state, forecasts, batch, evidence):
    published = utc(evidence["host_created_at_utc"])
    pins = set(batch)
    need(len(pins) == len(batch), "DUPLICATE_HOST_MEMBER")
    for model in state["models"].values():
        for fid, item in model["freezes"].items():
            if item["pin"] in pins:
                pins.remove(item["pin"])
                if utc(item["at"]) <= published < utc(forecasts[fid]["kickoff_utc"]) - LEAD:
                    need(item["proof"] in (None, evidence), "HOST_EVIDENCE_CONFLICT")
                    item["proof"] = evidence
    need(not pins, "UNKNOWN_HOST_COMMITMENT")


def settle(directory, state, forecasts, observed, at):
    for version, model in state["models"].items():
        body = manifest(directory, version)
        for fid, item in model["freezes"].items():
            if not item["proof"] or fid not in observed:
                continue
            row, parent = observed[fid], forecasts[fid]
            p = prediction(body, parent)
            need(eligible_target(body, fid, parent) and utc(body["evaluation_from"]) <= utc(item["at"]) <=
                 utc(item["proof"]["host_created_at_utc"]) < utc(parent["kickoff_utc"]) - LEAD and
                 utc(row["kick"]) + timedelta(hours=3) <= utc(row["settled"]) <= utc(at) and
                 item["pin"] == commitment(version, fid, item["at"], p), "SHADOW_EVIDENCE_DRIFT")
            record = {"forecast_pin": item["pin"], "settlement": row["settlement"],
                      "parent_proof": row["proof"], "outcome_pin": sha([item["pin"], row["settlement"], row["y"]])}
            need(model["settlements"].setdefault(fid, record) == record, "SETTLEMENT_DRIFT")


def evaluate(directory, state, forecasts, observed):
    incumbent = state["active"]
    for version, model in state["models"].items():
        if version == incumbent:
            continue
        body = manifest(directory, version)
        universe = [fid for fid in observed if eligible_target(body, fid, forecasts[fid])]
        matched = sorted(model["settlements"].keys() & set(universe))
        if incumbent != MODEL:
            matched = [fid for fid in matched if fid in state["models"][incumbent]["settlements"]]
        games = []
        for fid in matched:
            p = forecasts[fid]
            base = p["p_1x2"] if incumbent == MODEL else prediction(manifest(directory, incumbent), p)
            games.append({"kickoff_utc": p["kickoff_utc"], "outcome_1x2": observed[fid]["y"], "predictions": {
                "candidate": {"p_1x2": prediction(body, p)}, "active": {"p_1x2": base}}})
        scores = {engine: score_predictions([g["predictions"][engine]["p_1x2"] for g in games],
                  [g["outcome_1x2"] for g in games]) if games else None for engine in ("candidate", "active")}
        intervals = {metric: paired_ci(games, "candidate", "active", metric)
                     for metric in ("brier_sum3", "log_loss")}
        coverage = len(games) / len(universe) if universe else None
        policy = body["policy"]
        status = "EVALUATED" if games else ("SHADOW" if model["freezes"] else "STAGED")
        if (len(games) >= policy["min_pairs"] and coverage >= policy["min_coverage"]
                and all(x["ci95"] is not None for x in intervals.values())):
            candidate, active = scores["candidate"], scores["active"]
            if (all(x["ci95"][1] < -policy["loss_margin"] for x in intervals.values()) and
                    candidate["top1_ece_10bins"] <= active["top1_ece_10bins"] and
                    candidate["top1_accuracy"] >= active["top1_accuracy"]):
                status = "ELIGIBLE"
            elif any(x["ci95"][0] > policy["loss_margin"] for x in intervals.values()):
                status = "REJECTED"
        model.update(status=status, review={"compared_to": incumbent, "candidate": version,
            "paired": len(games), "eligible_settled_parents": len(universe), "coverage": coverage,
            "market": MARKET, "horizon": HORIZON, "scores": scores, "paired_ci": intervals,
            "matched_sha256": sha(matched), "recommendation": "OWNER_REVIEW" if status == "ELIGIBLE" else "KEEP_ACTIVE"})


def switch(directory, state, target, expected, *, actor, reason, rollback=False, at):
    need(actor.strip() and reason.strip() and state["active"] == expected and target != expected, "ACTIVE_CAS_OR_REASON")
    if target != MODEL:
        manifest(directory, target)
    if rollback:
        need(state["audit"] and target == state["audit"][-1]["from"], "ROLLBACK_PREDECESSOR_ONLY")
    else:
        m = state["models"].get(target, {})
        need(m.get("status") == "ELIGIBLE" and m["review"]["compared_to"] == expected, "ELIGIBLE_REVIEW_REQUIRED")
    state["audit"].append({"at": at, "actor": actor, "reason": reason, "from": expected,
                           "to": target, "action": "ROLLBACK" if rollback else "APPROVE",
                           "review_sha256": sha(state["models"].get(target, {}).get("review"))})
    state["active"] = target
