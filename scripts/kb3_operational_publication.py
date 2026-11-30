"""Owner-only JSON publication and its compact JWE (RFC 7516) transport."""
from base64 import urlsafe_b64encode, urlsafe_b64decode
from collections import defaultdict
from datetime import datetime, timedelta
from decimal import Decimal
import hashlib
import json
import math
import os
from zoneinfo import ZoneInfo

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from scripts.kb3_settle_snapshot import MODEL, canonical, need, utc
from src.kb3_p2_count_research import TARGETS
from src.kb3_step19_odds_research import validate as validate_quote
from src.kb3_step14_m1_math_calibration import CLASSES, order_probability
from src.kb3_operational_registry import MARKET, manifest, prediction

HEADER = {"alg": "RSA-OAEP-256", "enc": "A256GCM", "typ": "JWE", "cty": "application/json"}
OAEP = padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None)


def b64(data):
    return urlsafe_b64encode(data).rstrip(b"=")


def seal(report, recipient):
    key = serialization.load_pem_public_key(recipient.read_bytes())
    need(isinstance(key, rsa.RSAPublicKey) and key.key_size >= 3072, "OWNER_RSA_REQUIRED")
    cek, iv = os.urandom(32), os.urandom(12)
    header = b64(canonical(HEADER))
    raw = AESGCM(cek).encrypt(iv, canonical(report), header)
    return b".".join([header, b64(key.encrypt(cek, OAEP)), b64(iv), b64(raw[:-16]), b64(raw[-16:])])


def unseal(data, private):
    header, wrapped, iv, cipher, tag = data.strip().split(b".")
    def decode(part):
        return urlsafe_b64decode(part + b"=" * (-len(part) % 4))
    need(header == b64(canonical(HEADER)), "UNEXPECTED_ENVELOPE")
    key = serialization.load_pem_private_key(private.read_bytes(), password=None)
    cek = key.decrypt(decode(wrapped), OAEP)
    return json.loads(AESGCM(cek).decrypt(decode(iv), decode(cipher) + decode(tag), header))


def xg_evidence(root, now):
    paths = sorted((root / "data/pit_sidecar/step17_native_xg_eight").glob("*/XG_READINESS_RECEIPT.json"))
    if not paths:
        return {}, {"reason": "XG_RECEIPT_MISSING"}
    path = paths[-1]
    row = json.loads(path.read_text())
    digest = hashlib.sha256(path.with_name("XG_SOURCE.enc").read_bytes()).hexdigest()
    need(digest == json.loads(path.with_name("XG_SOURCE.manifest.json").read_text())["ciphertext_sha256"]
         == row["encrypted_source_sha256"] and utc(row["observed_at_utc"]) <= now, "XG_ARCHIVE_DRIFT")
    targets = {(r["country"], r["target_provider_match_id"], r["kickoff_utc"]): r
               for r in row["real_missing_last5_predecessor_ids"]}
    coverage = row["future_form5_coverage"]
    need(len(targets) == coverage["future_targets_scanned"] and sum(
        r["both_teams_last5_verified"] for r in targets.values()) == coverage["complete_last5_both_team_xg"],
        "XG_TARGET_COUNT_DRIFT")
    return targets, {"receipt": str(path.relative_to(root)), "source_sha256": digest,
                     "observed_at": row["observed_at_utc"], "verified": row["cumulative_verified_xg_matches"],
                     "new": row["new_shots_stats_xg_verified"], **coverage}


def selections(parent, p):
    order_probability(p)
    pick = max(CLASSES, key=p.get)
    yield MARKET, None, pick, p[pick]
    for market, line, positive, negative, prob in [
        ("BTTS_90MIN", None, "YES", "NO", parent.get("p_btts_yes")),
        *(("TOTAL_GOALS_90MIN", line, "OVER", "UNDER", val) for line, val in sorted((parent.get("p_over") or {}).items()))]:
        if prob is None:
            continue
        need(type(prob) in (float, int) and math.isfinite(prob) and 0 <= prob <= 1, "INVALID_GOAL_PROBABILITY")
        yield market, line, positive if prob >= 0.5 else negative, max(prob, 1-prob)


def report(directory, state, forecasts, observed, proofs, provenance, at, xg, xg_receipt, p2):
    now = utc(at)
    need(utc(provenance["as_of_utc"]) <= now, "FUTURE_SNAPSHOT")
    updated = now.astimezone(ZoneInfo("Europe/Warsaw"))
    incumbent = state["active"]
    active_model = state["models"].get(incumbent)
    active_body = manifest(directory, incumbent) if active_model else None
    quality = defaultdict(list)
    rows = []
    for fid, parent in sorted(forecasts.items(), key=lambda item: (item[1]["kickoff_utc"], item[0])):
        kick = utc(parent["kickoff_utc"])
        need(utc(parent["generated_at_utc"]) <= now, "FUTURE_SOURCE")
        row = observed.get(fid)
        if kick <= now and not row:
            continue
        pick_p = parent["p_1x2"]
        candidate_used = bool(active_model and active_model["freezes"].get(fid, {}).get("proof"))
        if candidate_used:
            pick_p = prediction(active_body, parent)
        league, match = parent["league_country"], parent["provider_match_id"]
        target = xg.get((league, match, parent["kickoff_utc"]))
        xg_reason = ("XG_TARGET_OUTSIDE_RECEIPT" if target is None else
                     "INCOMPLETE_EXACT_LAST5_XG" if not target["both_teams_last5_verified"] else "APPROVED_TRAIN_PIN_REQUIRED")
        for market, line, pick, probability in selections(parent, pick_p):
            version = incumbent if candidate_used and market == MARKET else MODEL
            if row:
                home, away = row["score"]
                outcome = (row["y"] if market == MARKET else
                           ("YES" if home and away else "NO") if market == "BTTS_90MIN" else
                           ("OVER" if home + away > float(line) else "UNDER"))
                quality[(market, line, version)].append(int(pick == outcome))
            if kick > now:
                rows.append({"fixture": match, "home": parent["home_team_id"], "away": parent["away_team_id"],
                    "kickoff": kick.astimezone(updated.tzinfo).isoformat(), "league": league, "market": market,
                    "line": line, "selection": pick, "probability": probability, "model": version,
                    "generated_at": parent["generated_at_utc"] if version == MODEL else active_model["freezes"][fid]["at"],
                    "evidence": "HOST_VERIFIED" if (candidate_used and market == MARKET) or fid in proofs else "HOST_PENDING",
                    "freshness": "OVER_24H_SINCE_BASE_FREEZE" if now-utc(parent["generated_at_utc"]) > timedelta(days=1) else "WITHIN_24H",
                    "xg_unavailable": xg_reason, "odds": None, "odds_reason": "NO_VERIFIED_PRICE", "roi": None})
    return {"schema": "kb3-owner-forecast-report-v1", "updated": updated.isoformat(), "timezone": "Europe/Warsaw",
            "classification": "DATED_RESEARCH_SNAPSHOT", "active_1x2": incumbent, "source": provenance,
            "source_counts": {"frozen": len(forecasts), "host_verified": len(proofs), "settled_verified": len(observed)},
            "future_fixtures": len({(r["league"], r["fixture"]) for r in rows}), "row_count": len(rows),
            "rows": rows, "empty_reason": None if rows else "NO_FUTURE_FROZEN_FIXTURES",
            "accuracy": [{"market": k[0], "line": k[1], "model": k[2], "n": len(v), "top1": sum(v)/len(v)}
                         for k, v in sorted(quality.items())],
            "xg": xg_receipt, "ensemble": {"value": None, "reason": "APPROVED_TRAIN_WEIGHTS_AND_ATTESTED_BASES_REQUIRED"},
            "count_markets": {k: {"value": None, "reason": p2["targets"][k]["reason"],
                                 "operator_definition": "REQUIRED"} for k in TARGETS}}


def add_markets(publication, results):
    now = datetime.fromisoformat(publication["updated"])
    publication["additional_market_audits"] = []
    for result in results:
        engine, frozen = result["engine"], result["value"]
        publication["additional_market_audits"].append({k: result[k] for k in ("engine", "job_pin", "reason", "audit") if k in result})
        if frozen is None:
            continue
        fixture = frozen["fixture"]
        kickoff = utc(fixture["kickoff_utc"])
        count = engine in TARGETS
        if count:
            publication["count_markets"][engine] = {"reason": None, "status": "ATTESTED_MARKET_ROWS"}
        elif engine == "ENSEMBLE":
            publication["ensemble"] = {"reason": None, "status": "ATTESTED"}
        if kickoff <= now:
            continue
        common = {"fixture": fixture["match_id"], "home": fixture["home_id" if count else "home_team_id"],
                  "away": fixture["away_id" if count else "away_team_id"], "league": fixture["scope" if count else "league"],
                  "model": frozen["model_version"], "kickoff": kickoff.astimezone(now.tzinfo).isoformat(),
                  "generated_at": frozen["captured_at_utc" if count else "generated_at_utc"],
                  "evidence": "HOST_VERIFIED", "freshness": "FUTURE_AT_REPORT_TIME",
                  "odds": None, "odds_reason": "NO_VERIFIED_PRICE", "roi": None}
        if count:
            market = frozen["market"]
            for method, p in frozen["probabilities"].items():
                publication["rows"].append({**common, **market, "market": engine, "method": method,
                                            "probability": p["p_win"], "p_push": p["p_push"]})
        else:
            p = frozen["p_1x2"]
            pick = max(CLASSES, key=p.get)
            publication["rows"].append({**common, "market": MARKET, "engine": engine, "line": None,
                                        "selection": pick, "probability": p[pick]})
    publication["row_count"] = len(publication["rows"])
    publication["future_fixtures"] = len({(r["league"], r["fixture"]) for r in publication["rows"]})
    if publication["rows"]:
        publication["empty_reason"] = None


def apply_reviewed_quotes(publication, quotes):
    """The pinned private packet certifies the period, host evidence and redistribution scope."""
    updated = datetime.fromisoformat(publication["updated"])
    names = {"1X2": MARKET, "BTTS": "BTTS_90MIN", "TOTAL": "TOTAL_GOALS_90MIN"}
    prices = {}
    for item in quotes:
        raw = item["quote"]
        if utc(raw["kickoff_utc"]) <= updated:
            continue
        row = validate_quote(raw, observed_cutoff=updated.isoformat())
        host = utc(item["host_created_utc"])
        need(row["fixture_provider"] == "PitchAPI" and item["period"] == "REGULATION_90"
             and item["host_payload_sha256"] == hashlib.sha256(canonical(raw)).hexdigest()
             and utc(raw["captured_at_utc"]) <= host <= updated
             and host < utc(raw["kickoff_utc"]) - timedelta(minutes=90), "QUOTE_EVIDENCE_DRIFT")
        key = (row["country"], row["native_match_id"], utc(raw["kickoff_utc"]), names[row["market"]],
               row["selection"], None if row["line_key"] == "NO_LINE" else row["line_key"])
        # One reviewed source per selection. Multiple books are never silently blended.
        need(key not in prices, "AMBIGUOUS_VERIFIED_PRICE")
        prices[key] = row
    kept = []
    for row in publication["rows"]:
        key = (row["league"], row["fixture"], datetime.fromisoformat(row["kickoff"]), row["market"],
               row["selection"], row["line"])
        quote = prices.get(key)
        if quote:
            if Decimal(quote["price_decimal"]) < Decimal("1.20"):
                continue
            row.update(odds=quote["price_decimal"], odds_reason=None, bookmaker=quote["bookmaker"],
                       quote_captured_at=quote["captured_utc"])
        kept.append(row)
    publication["rows"] = kept
    publication["row_count"] = len(kept)
    publication["future_fixtures"] = len({(r["league"], r["fixture"]) for r in kept})
    if not kept and prices:
        publication["empty_reason"] = "NO_REMAINING_QUALIFIED_SELECTIONS"
