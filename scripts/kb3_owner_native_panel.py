"""Read-only projection of the owner's native A8/A9 snapshot.

This is local snapshot validation, not a new independent GitHub host audit.
Never opens the private cohort or PEM, never invokes the writer or a provider.
"""
from contextlib import closing
from datetime import datetime, timezone, timedelta
import json
import math
import re
import sqlite3

from scripts.kb3_owner_ui_bundle import private_path, read, MAX
from scripts.kb3_p2_native_settlement import queue_totals
from src.kb3_pit_ledger import as_utc, canonical, hexdigest

MODELS = ("poisson", "negative_binomial")
FIELDS = {"corners", "fouls", "total_shots", "ShotsOnTarget"}
SCOPES = {"BEL", "ESP", "FRA", "GER", "ITA", "NED", "POL", "TUR"}
LINES = {"corners":"9.5", "fouls":"24.5", "total_shots":"24.5", "ShotsOnTarget":"8.5"}
ORIGIN = "PITCHAPI_NATIVE_RESEARCH"

def need(ok):
    if not ok:
        raise ValueError("NATIVE_PANEL_SNAPSHOT_INCONSISTENT")

def digest(value):
    return hexdigest(canonical(value))

def is_count(value):
    return type(value) is int and value >= 0

def probability(value):
    return type(value) in (float,int) and math.isfinite(value) and 0 <= value <= 1

def without(value, key):
    return {k:v for k,v in value.items() if k != key}

def project(state):
    state = private_path(state)
    r = read(state/"latest-report.json", "kb3-native-owner-cycle-v1")
    need(r["status"] == "COMPLETE" and r["research_only"] is True
         and r["bookmaker_compatibility_proven"] is False
         and r["auto_activation"] is False and r["odds"] is None and r["roi"] is None)
    pin = r["model_pin"]
    need(isinstance(pin,str) and re.fullmatch("[a-f0-9]{64}",pin))
    at = as_utc(r["as_of"])
    need(as_utc(r["source_host_utc"]) <= at and r["provider_api_calls"] == 0)
    db_path = private_path(state/"models"/pin/"native.sqlite")
    need(db_path.is_relative_to(state))
    rows = []
    queue = r.get("settlement_queue", {})
    freeze_hashes = []
    settlement_hashes = []
    with closing(sqlite3.connect(db_path.as_uri()+"?mode=ro",uri=True,timeout=2)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        need(db.execute("PRAGMA application_id").fetchone()[0] == 0x4B423350)
        need(db.execute("SELECT origin FROM ledger_metadata").fetchall() == [(ORIGIN,)])
        for sha, raw, host_raw, result_raw in db.execute(
            "SELECT f.sha256,f.body,f.host,s.body FROM freezes f LEFT JOIN settlements s ON f.sha256=s.freeze_sha256 ORDER BY f.sha256"):
            f,h = json.loads(raw),json.loads(host_raw)
            m,x = f["market"],f["fixture"]
            need(sha == f["freeze_sha256"] == digest(without(f,"freeze_sha256")))
            freeze_hashes.append(sha)
            need(h["payload_sha256"] == digest(f)
                 and f["research_only"] is True and f["origin"] == ORIGIN
                 and f["bookmaker_compatibility_proven"] is False and f["odds"] is None
                 and m["operator"] == ORIGIN and m["market_version"] == pin
                 and x["scope"] in SCOPES and m["target"] in FIELDS
                 and m["line"] == LINES[m["target"]] and m["selection"] == "OVER"
                 and m["side"] == "total" and m["period"] == "NATIVE_ALL_TWO_HALVES")
            kickoff, captured, hosted = map(as_utc,(x["kickoff_utc"],f["captured_at_utc"],h["created_at_utc"]))
            need(captured <= hosted <= at and (kickoff-hosted).total_seconds() > 5400)
            p = f["probabilities"]
            need(set(p) == set(MODELS))
            for v in p.values():
                need(set(v) == {"p_win","p_loss","p_push"} and all(probability(a) for a in v.values())
                     and v["p_push"] == 0 and abs(math.fsum(v.values())-1) <= 1e-12)
            row = {"league":x["scope"],"fixture":x["match_id"],"home":x["home_id"],"away":x["away_id"],
                   "kickoff":x["kickoff_utc"],"generated_at":f["captured_at_utc"],"host_at":h["created_at_utc"],
                   "market":m["target"],"line":m["line"],"probabilities":p,
                   "freeze_sha256":sha,"outcome":None,"count":None,"settled_at":None}
            if result_raw is not None:
                s=json.loads(result_raw)
                need(s["settlement_sha256"] == digest(without(s,"settlement_sha256"))
                     and s["freeze_sha256"] == sha and s["market"] == m and s["fixture"] == x
                     and s["origin"] == ORIGIN and s["research_only"] is True
                     and is_count(s["count"]) and s["outcome"] == ("WIN" if s["count"] > float(m["line"]) else "LOSS")
                     and 10800 <= (as_utc(s["result_observed_at_utc"])-kickoff).total_seconds()
                     and as_utc(s["result_observed_at_utc"]) <= as_utc(s["settled_at_utc"]) <= at)
                scores=s["scores"]
                need(set(scores) == set(MODELS))
                for v in scores.values():
                    need(set(v) == {"brier","log_loss"} and all(type(a) in (float,int) and math.isfinite(a) and a >= 0 for a in v.values()) and v["brier"] <= 2)
                settlement_hashes.append(s["settlement_sha256"])
                correctness = {model: ("WIN" if v["p_win"] >= v["p_loss"] else "LOSS") == s["outcome"]
                               for model, v in p.items()}
                row.update(outcome=s["outcome"], count=s["count"], settled_at=s["settled_at_utc"],
                           scores=scores, model_correct=correctness)
            else:
                item = queue.get(digest(x), {})
                row.update(pending_reason=item.get("markets", {}).get(sha, "PENDING_WITHOUT_DIAGNOSIS"),
                           last_result_attempt=item.get("last_attempt_utc"),
                           last_pitchapi_attempt=(item.get("last_fetch") or {}).get("at"))
            rows.append(row)
    settled = sum(x["outcome"] is not None for x in rows)
    need(all(is_count(r[k]) for k in ("frozen","settled","pending"))
         and (len(rows),settled,len(rows)-settled) == (r["frozen"],r["settled"],r["pending"]))
    # Keep groups independent; no combined accuracy across models or markets.
    groups = {}
    for row in rows:
        key = (row["league"],row["market"],row["line"])
        g = groups.setdefault(key,{"league":key[0],"market":key[1],"line":key[2],"frozen":0,"settled":0})
        g["frozen"] += 1
        g["settled"] += int(row["outcome"] is not None)
    for review in r["reviews"]:
        key=(review["scope"],review["field"],review["line"])
        need(key in groups and review["unique_matches"] == groups[key]["settled"]
             and review["auto_activation"] is False)
        # Expose only status/counts, not fitted candidate parameter vectors.
        groups[key]["calibration"]=[{k:v[k] for k in ("model","train_unique_matches","evaluation_unique_matches","reason")}
                                      for v in review["calibration"]]
        groups[key]["refit"]={k:review["refit"][k] for k in
            ("state","min_new","new_fit_matches","later_review_matches","min_later") if k in review["refit"]}
    attempt = None
    try:
        # Last attempt is a distinct file and can legitimately be newer than last success.
        with private_path(state/"last-attempt.json").open("rb") as stream:
            raw=stream.read(65537)
        need(len(raw)<=65536)
        a=json.loads(raw)
        as_utc(a["as_of"])
        need(a["status"] in ("COMPLETE","FAILED","WAITING_FOR_A7_OR_KEY"))
        attempt={"status":a["status"],"as_of":a["as_of"]}
        reason=a.get("reason")
        if isinstance(reason,str) and re.fullmatch("[A-Z0-9_]{1,100}",reason):
            attempt["reason"]=reason
    except (OSError,ValueError,TypeError,KeyError):
        pass
    worker = None
    wall_clock = datetime.now(timezone.utc)
    try:
        worker_path = private_path(state / "worker" / "heartbeat.json")
        need(worker_path.is_relative_to(state))
        heartbeat = json.loads(worker_path.read_bytes())
        phase = heartbeat["phase"]
        elapsed = wall_clock - as_utc(heartbeat["as_of"])
        need(phase in ("RUNNING", "IDLE"))
        active = timedelta(0) <= elapsed < timedelta(minutes=15 if phase == "RUNNING" else 1)
        worker = {"phase": phase, "as_of": heartbeat["as_of"], "active": active}
    except (OSError, ValueError, TypeError, KeyError):
        pass
    continuous = {"status": "INSUFFICIENT_OBSERVATION"}
    try:
        observation = json.loads(private_path(state / "worker" / "continuity.json").read_bytes())
        first = as_utc(observation["since"])
        last = as_utc(observation["last_complete"])
        elapsed = observation["observed_seconds"]
        cycles = observation["complete_cycles"]
        need(is_count(elapsed) and is_count(cycles) and first <= last <= wall_clock)
        long_enough = elapsed >= 48 * 3600 and last - first >= timedelta(hours=48)
        fresh = worker and worker["active"] and wall_clock - last <= timedelta(minutes=75)
        continuous = {"status": "OBSERVED_48H" if long_enough and fresh else "INSUFFICIENT_OBSERVATION",
                      "since": observation["since"], "last_complete": observation["last_complete"],
                      "complete_cycles": cycles, "observed_seconds": elapsed}
    except (OSError, ValueError, TypeError, KeyError):
        pass
    pending_hashes = {row["freeze_sha256"] for row in rows if row["outcome"] is None}
    if "settlement_queue" in r:
        queue_hashes = [key for item in queue.values() for key in item["markets"]]
        need(len(queue_hashes) == len(pending_hashes) and set(queue_hashes) == pending_hashes)
    backlog = queue_totals(queue, wall_clock) if "settlement_queue" in r else None
    sync_error = None
    if attempt and attempt["status"] == "FAILED" and as_utc(attempt["as_of"]) > at:
        why = attempt.get("reason", "")
        if why.startswith(("GITHUB_", "SOURCE_", "NATIVE_HOST_", "NO_EXISTING_STEP17_")):
            sync_error = why
    value={"schema":"kb3-owner-native-panel-v1","as_of":r["as_of"],"model_pin":pin,
           "last_attempt":attempt,"source_host_utc":r["source_host_utc"],
           "source_artifact_id":r.get("source_artifact_id"),"continuity":continuous,
           "worker":worker,"synchronization_error":sync_error,"archive_only":r.get("archive_only",False),
           "settlement_requested":(state / "settlement-request").is_file(),
           "settlement_backlog":backlog, "freeze_inventory_sha256":digest(sorted(freeze_hashes)),
           "settlement_inventory_sha256":digest(sorted(settlement_hashes)),
           "frozen":len(rows),"settled":settled,"pending":len(rows)-settled,
           "provider_api_calls":r["provider_api_calls"],"research_only":True,
           "bookmaker_compatibility_proven":False,"rows":rows,
           "groups":[groups[k] for k in sorted(groups)]}
    body=canonical(value)
    need(len(body)<=MAX)
    return body
