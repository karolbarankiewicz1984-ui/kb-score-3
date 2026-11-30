"""Opt-in forward xG5 and ensemble research, with a separate append-only ledger.

Callers supply approved SHA-256 pins from their evidence registry. No pin,
source bundle, or operator authorization is installed with this module. Only
derived forecasts and evidence hashes are stored in the research ledger.
"""
from __future__ import annotations

from collections import Counter
from contextlib import closing
from datetime import datetime, timedelta, timezone
import io
import json
import math
from pathlib import Path
import re
import sqlite3
import tempfile
import zipfile

from src.kb3_pit_ledger import canonical, hexdigest
from src.kb3_step15_goal_markets import markets_from_lambdas
from src.kb3_step16_m0_720_calibration import REPO, _gh_artifact_zip, _gh_json
from src.kb3_step16_m0_720_eight_forward import EIGHT_COUNTRIES, MODEL as M0_MODEL, hashobj
from src.kb3_step17_challenger_provenance import ARTIFACT_NAME as STEP17_ARTIFACT
from src.kb3_step17_forward_challengers import VERSIONS as STEP17_MODELS
from src.kb3_step17_engine_comparison import LABELS, loss, prob, utc

LEAD = timedelta(minutes=90)
MATURITY = timedelta(hours=3)
HORIZON = "EARLY_90MIN_OR_MORE"
MARKET = "1X2_90MIN"
PERIOD = "REGULATION_90"
ARTIFACT = "KB3_INDEPENDENT_FORWARD_RESEARCH_FORECAST"
STEP17_M0 = "M0_ELO_POISSON_720TRAIN"
FORECAST_SCHEMA = "kb3-independent-forward-research-forecast-v1"
LEDGER_SCHEMA = "kb3-independent-forward-research-ledger-v1"
DATA_KINDS = ("SYNTHETIC", "APPROVED_OBSERVED")
FIXTURE_FIELDS = {"league", "match_id", "kickoff_utc", "home_team_id", "away_team_id"}
SCHEMA = """
CREATE TABLE research_ledger_version (schema_name TEXT NOT NULL);
CREATE TABLE forecast (
    sha TEXT PRIMARY KEY, engine TEXT NOT NULL, league TEXT NOT NULL,
    match_id TEXT NOT NULL, payload BLOB NOT NULL,
    UNIQUE(engine, league, match_id)
);
CREATE TABLE publication (
    forecast_sha TEXT PRIMARY KEY REFERENCES forecast(sha), payload BLOB NOT NULL
);
CREATE TABLE settlement (
    forecast_sha TEXT PRIMARY KEY REFERENCES publication(forecast_sha), payload BLOB NOT NULL
);
"""


class ResearchError(ValueError):
    pass


def _require(condition, reason):
    if not condition:
        raise ResearchError(reason)


def _now():
    return datetime.now(timezone.utc)


def _stamp(value):
    return value.isoformat(timespec="microseconds").replace("+00:00", "Z")


def _digest(value):
    return hexdigest(canonical(value))


def _sha(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def _pinned(value, expected, reason):
    _require(_sha(expected) and _digest(value) == expected, reason)


def _fields(row, names, reason):
    _require(isinstance(row, dict) and set(row) == names, reason)


def _id(value):
    return isinstance(value, str) and re.fullmatch(r"[a-zA-Z0-9_-]{1,100}", value) is not None


def _identity(fixture):
    _fields(fixture, FIXTURE_FIELDS, "FIXTURE_SCHEMA")
    _require(fixture["league"] in EIGHT_COUNTRIES and
             all(_id(fixture[key]) for key in ("match_id", "home_team_id", "away_team_id")) and
             fixture["home_team_id"] != fixture["away_team_id"], "FIXTURE_SCOPE_OR_SIDES")
    utc(fixture["kickoff_utc"])
    return fixture["league"], fixture["match_id"]


def _bounded(value, lower, upper):
    return type(value) in (int, float) and math.isfinite(value) and lower <= value <= upper


def _approved_manifest(manifest, manifest_pin, *, engine, cutoff):
    _pinned(manifest, manifest_pin, "MANIFEST_PIN_MISMATCH_OR_ABSENT")
    _fields(manifest, {"engine", "version", "data_kind", "partition", "sample_sha256",
                       "latest_sample_result_utc", "pinned_at_utc", "parameters"},
            "MANIFEST_SCHEMA")
    _require(manifest["engine"] == engine and _id(manifest["version"]) and
             manifest["data_kind"] in DATA_KINDS and manifest["partition"] == "TRAIN_ONLY" and
             _sha(manifest["sample_sha256"]), "UNAPPROVED_TRAIN_SAMPLE_OR_MODEL")
    _require(utc(manifest["latest_sample_result_utc"]) <
             utc(manifest["pinned_at_utc"]) < cutoff, "FUTURE_SAMPLE_OR_MANIFEST")
    return manifest["parameters"]


def derive_last5(bundle, bundle_pin, *, cutoff, data_kind):
    """Use the last five mature *fixtures* for each team from an as-of inventory."""
    _pinned(bundle, bundle_pin, "SOURCE_BUNDLE_PIN_MISMATCH_OR_ABSENT")
    _fields(bundle, {"data_kind", "inventory_observed_at_utc", "inventory_receipt_sha256",
                     "target_status", "target", "history", "xg"}, "SOURCE_BUNDLE_SCHEMA")
    _require(data_kind in DATA_KINDS and bundle["data_kind"] == data_kind and
             _sha(bundle["inventory_receipt_sha256"]) and bundle["target_status"] == "SCHEDULED",
             "UNAPPROVED_INVENTORY_OR_TARGET_STATUS")
    seen_at = utc(bundle["inventory_observed_at_utc"])
    _require(seen_at <= cutoff, "INVENTORY_AFTER_FREEZE")
    target = bundle["target"]
    target_key = _identity(target)
    history = {}
    for row in bundle["history"]:
        _fields(row, {"fixture", "observed_at_utc", "receipt_sha256", "period"}, "HISTORY_SCHEMA")
        prior = row["fixture"]
        key = _identity(prior)
        _require(key not in history and key != target_key, "DUPLICATE_OR_TARGET_HISTORY")
        _require(key[0] == target_key[0] and row["period"] == PERIOD and
                 _sha(row["receipt_sha256"]), "HISTORY_SCOPE_OR_PERIOD")
        _require(utc(prior["kickoff_utc"]) + MATURITY <= utc(row["observed_at_utc"]) <= seen_at,
                 "HISTORY_NOT_MATURE_AS_OF_INVENTORY")
        history[key] = row

    observations = {}
    for row in bundle["xg"]:
        _fields(row, {"fixture", "observed_at_utc", "receipt_sha256", "period",
                      "xg_home", "xg_away"}, "XG_OBSERVATION_SCHEMA")
        key = _identity(row["fixture"])
        _require(key in history and history[key]["fixture"] == row["fixture"],
                 "XG_MATCH_OR_SIDE_IDENTITY_MISMATCH")
        _require(key not in observations, "DUPLICATE_XG_OBSERVATION")
        _require(row["period"] == PERIOD and _sha(row["receipt_sha256"]) and
                 utc(row["fixture"]["kickoff_utc"]) + MATURITY <= utc(row["observed_at_utc"]),
                 "XG_PERIOD_SOURCE_OR_MATURITY")
        _require(utc(row["observed_at_utc"]) <= seen_at, "XG_AFTER_INVENTORY")
        _require(all(row[side] is None or _bounded(row[side], 0, 30)
                     for side in ("xg_home", "xg_away")), "XG_OUT_OF_RANGE")
        observations[key] = row

    features = {}
    for side in ("home", "away"):
        team = target[side + "_team_id"]
        eligible = [row["fixture"] for row in history.values()
                    if team in (row["fixture"]["home_team_id"], row["fixture"]["away_team_id"])]
        eligible.sort(key=lambda f: (utc(f["kickoff_utc"]), f["match_id"]), reverse=True)
        window = eligible[:5]
        _require(len({utc(f["kickoff_utc"]) for f in eligible[:6]}) == len(eligible[:6]),
                 "AMBIGUOUS_TEAM_HISTORY_KICKOFF")
        values = []
        for prior in window:
            row = observations.get(_identity(prior))
            if row is None:
                continue
            home, away = row["xg_home"], row["xg_away"]
            if home is not None and away is not None:
                values.append((home, away) if team == prior["home_team_id"] else (away, home))
        complete = len(values) == 5
        features[side] = {
            "prior_fixtures": len(window),
            "verified_xg_fixtures": len(values),
            "mean_xg_for": math.fsum(x[0] for x in values) / 5 if complete else None,
            "mean_xg_against": math.fsum(x[1] for x in values) / 5 if complete else None,
            "reason": None if complete else ("FIVE_PRIOR_MATCHES_UNAVAILABLE" if len(window) < 5
                                             else "MISSING_ASOF_XG_IN_EXACT_LAST5"),
        }
    return features


def _prediction(fixture, manifest, pin, cutoff, inputs_asof, inputs, probabilities):
    prob(probabilities)
    body = {
        "schema": FORECAST_SCHEMA,
        "engine": manifest["engine"],
        "model_version": manifest["version"],
        "data_kind": manifest["data_kind"],
        "fixture": fixture,
        "generated_at_utc": _stamp(cutoff),
        "inputs_asof_utc": _stamp(inputs_asof),
        "market": MARKET,
        "horizon": HORIZON,
        "params_sha256": _digest(manifest["parameters"]),
        "manifest_sha256": pin,
        "inputs_sha256": _digest(inputs),
        "p_1x2": probabilities,
        "research_only": True,
        "production_approved": False,
        "target_result_used": False,
    }
    return {**body, "forecast_sha256": _digest(body)}


def _check_forecast(row):
    _fields(row, {"schema", "engine", "model_version", "data_kind", "fixture",
                  "generated_at_utc", "inputs_asof_utc", "market", "horizon", "params_sha256",
                  "manifest_sha256", "inputs_sha256", "p_1x2", "research_only",
                  "production_approved", "target_result_used", "forecast_sha256"},
            "FORECAST_SCHEMA")
    league, match_id = _identity(row["fixture"])
    _require(row["schema"] == FORECAST_SCHEMA and _id(row["engine"]) and
             _id(row["model_version"]) and row["data_kind"] in DATA_KINDS and
             row["market"] == MARKET and row["horizon"] == HORIZON and
             row["research_only"] is True and row["production_approved"] is False and
             row["target_result_used"] is False and
             all(_sha(row[key]) for key in ("params_sha256", "manifest_sha256", "inputs_sha256")),
             "FORECAST_POLICY")
    _pinned({k: v for k, v in row.items() if k != "forecast_sha256"}, row["forecast_sha256"],
            "FORECAST_HASH_MISMATCH")
    _require(utc(row["inputs_asof_utc"]) <= utc(row["generated_at_utc"]) <
             utc(row["fixture"]["kickoff_utc"]) - LEAD,
             "FORECAST_AFTER_CUTOFF")
    prob(row["p_1x2"])
    return league, match_id


def _open_ledger(path, *, write=False):
    uri = Path(path).resolve().as_uri() + ("?mode=rw" if write else "?mode=ro")
    db = sqlite3.connect(uri, uri=True)
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA recursive_triggers=ON")
    return db


def initialize_ledger(path):
    """Create a new dedicated ledger. Existing ledgers are never initialized here."""
    with Path(path).open("xb"):
        pass
    try:
        with closing(_open_ledger(path, write=True)) as db, db:
            db.executescript(SCHEMA)
            db.execute("INSERT INTO research_ledger_version VALUES (?)", (LEDGER_SCHEMA,))
            for table in ("research_ledger_version", "forecast", "publication", "settlement"):
                for operation in ("UPDATE", "DELETE"):
                    db.execute(f"""CREATE TRIGGER {table}_no_{operation.lower()}
                                   BEFORE {operation} ON {table}
                                   BEGIN SELECT RAISE(ABORT, 'RESEARCH_LEDGER_IMMUTABLE'); END""")
    except (OSError, sqlite3.DatabaseError):
        Path(path).unlink()
        raise


def _require_ledger(db):
    _require(db.execute("SELECT schema_name FROM research_ledger_version").fetchall() ==
             [(LEDGER_SCHEMA,)], "WRONG_RESEARCH_LEDGER")


def _append_forecast(path, row):
    league, match_id = _check_forecast(row)
    _require(_now() < utc(row["fixture"]["kickoff_utc"]) - LEAD, "COMMIT_AFTER_CUTOFF")
    with closing(_open_ledger(path, write=True)) as db, db:
        _require_ledger(db)
        db.execute("BEGIN IMMEDIATE")
        prior = db.execute("SELECT payload FROM forecast WHERE engine=? AND league=? AND match_id=?",
                           (row["engine"], league, match_id)).fetchone()
        if prior is not None:
            original = json.loads(prior[0])
            _check_forecast(original)
            run_fields = {"generated_at_utc", "forecast_sha256"}
            _require(all(original[key] == row[key] for key in row.keys() - run_fields),
                     "FORECAST_DUPLICATE_OR_IDENTITY_DRIFT")
            _require(utc(original["generated_at_utc"]) <= utc(row["generated_at_utc"]),
                     "FORECAST_RETRY_CLOCK_REGRESSION")
            return original
        _require(_now() < utc(row["fixture"]["kickoff_utc"]) - LEAD, "COMMIT_AFTER_CUTOFF")
        db.execute("INSERT INTO forecast VALUES (?, ?, ?, ?, ?)",
                   (row["forecast_sha256"], row["engine"], league, match_id, canonical(row)))
    return row


def _unavailable(reason, *, features=None):
    return {"forecast": None, "reason": reason, "features": features,
            "research_only": True, "production_approved": False}


def _freeze_result(path, fixture, manifest, manifest_pin, cutoff, inputs_asof, inputs, p, features=None):
    row = _prediction(fixture, manifest, manifest_pin, cutoff, inputs_asof, inputs, p)
    row = _append_forecast(path, row)
    return {"forecast": row, "reason": None, "features": features,
            "research_only": True, "production_approved": False}


def freeze_xg(path, *, bundle, bundle_pin, manifest, manifest_pin):
    """Generate only forward at current wall clock under an already-pinned model."""
    if manifest is None or manifest_pin is None or bundle is None or bundle_pin is None:
        return _unavailable("APPROVED_ASOF_SOURCE_AND_XG_MANIFEST_REQUIRED")
    cutoff = _now()
    params = _approved_manifest(manifest, manifest_pin, engine="XG5_POISSON", cutoff=cutoff)
    _fields(params, {"home_multiplier", "away_multiplier"}, "XG_PARAMETER_SCHEMA")
    _require(all(_bounded(weight, 0.1, 5) for weight in params.values()), "XG_PARAMETER_RANGE")
    features = derive_last5(bundle, bundle_pin, cutoff=cutoff, data_kind=manifest["data_kind"])
    target = bundle["target"]
    _require(cutoff < utc(target["kickoff_utc"]) - LEAD, "FORECAST_AFTER_CUTOFF")
    home, away = features["home"], features["away"]
    if home["reason"] or away["reason"]:
        return _unavailable("INCOMPLETE_EXACT_LAST5_XG", features=features)
    home_rate = (home["mean_xg_for"] + away["mean_xg_against"]) / 2 * params["home_multiplier"]
    away_rate = (away["mean_xg_for"] + home["mean_xg_against"]) / 2 * params["away_multiplier"]
    if not all(1e-6 <= rate <= 8 for rate in (home_rate, away_rate)):
        return _unavailable("XG_RATE_OUTSIDE_PINNED_POISSON_SUPPORT", features=features)
    p = markets_from_lambdas(home_rate, away_rate)["p_1x2"]
    return _freeze_result(path, target, manifest, manifest_pin, cutoff,
                          utc(bundle["inventory_observed_at_utc"]),
                          {"bundle_sha256": bundle_pin, "features": features}, p, features)


def archive_member(forecast):
    """Return the canonical derived forecast expected in the independent upload."""
    _check_forecast(forecast)
    _require(forecast["data_kind"] == "APPROVED_OBSERVED", "SYNTHETIC_HAS_NO_LIVE_ARCHIVE")
    return canonical(forecast)


def _read_host_archive(artifact_id, token, *, now, deadline, name, limit):
    _require(type(artifact_id) is int and artifact_id > 0 and token, "GITHUB_READ_ACCESS_REQUIRED")
    url = f"https://api.github.com/repos/{REPO}/actions/artifacts/{artifact_id}"
    meta = _gh_json(url, token)
    _require(meta.get("id") == artifact_id and meta.get("name") == name and
             meta.get("expired") is False and meta.get("archive_download_url") == url + "/zip",
             "UNTRUSTED_GITHUB_ARTIFACT")
    created = utc(meta["created_at"])
    _require(created <= now and created < deadline, "HOST_PUBLICATION_CLOCK")
    raw = _gh_artifact_zip(url + "/zip", token, limit=limit)
    archive_sha = hexdigest(raw)
    _require(meta.get("digest") == "sha256:" + archive_sha, "GITHUB_ARCHIVE_DIGEST_MISMATCH")
    return raw, {"artifact_id": artifact_id, "host_created_at_utc": _stamp(created),
                 "artifact_sha256": archive_sha}


def _verify_publication(forecast, artifact_id, token, now):
    member = archive_member(forecast)
    raw, evidence = _read_host_archive(artifact_id, token, now=now,
        deadline=utc(forecast["fixture"]["kickoff_utc"]) - LEAD, name=ARTIFACT, limit=256 * 1024)
    _require(utc(forecast["generated_at_utc"]) <= utc(evidence["host_created_at_utc"]),
             "HOST_PUBLICATION_CLOCK")
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        _require(archive.namelist() == ["forecast.json"] and
                 archive.getinfo("forecast.json").file_size == len(member) and
                 archive.read("forecast.json") == member, "ARCHIVED_FORECAST_BYTES_MISMATCH")
    body = {**evidence, "forecast_sha256": forecast["forecast_sha256"]}
    return {**body, "proof_sha256": _digest(body)}


def _archived_step17_component(raw, engine, expected_sha):
    """Recover the original parent and, for a challenger, its separately hashed child."""
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        members = [info for info in archive.infolist()
                   if Path(info.filename).name == "kb3_forward_eight.sqlite"]
        _require(len(members) == 1 and 0 < members[0].file_size <= 80 * 1024 * 1024,
                 "STEP17_ORIGINAL_SQLITE_MEMBER_MISSING_OR_OVERSIZED")
        content = archive.read(members[0])
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "kb3_forward_eight.sqlite"
        path.write_bytes(content)
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
            _require(db.execute("PRAGMA integrity_check").fetchall() == [("ok",)],
                     "STEP17_ORIGINAL_SQLITE_INTEGRITY")
            if engine == STEP17_M0:
                rows = db.execute("SELECT id, payload_json, NULL FROM forecasts WHERE id=?",
                                  (expected_sha,)).fetchall()
            else:
                rows = db.execute("""SELECT f.id, f.payload_json, c.payload_json
                    FROM step17_frozen_challengers c JOIN forecasts f ON f.id=c.source_m0_forecast_sha256
                    WHERE c.challenger_sha256=? AND c.engine=?""", (expected_sha, engine)).fetchall()
    _require(len(rows) == 1, "STEP17_ORIGINAL_PREDICTION_MISSING")
    parent_sha, parent_json, child_json = rows[0]
    parent = json.loads(parent_json)
    _require(parent["forecast_sha256"] == parent_sha and
             hashobj({k: v for k, v in parent.items() if k != "forecast_sha256"}) == parent_sha and
             parent["model_version"] == M0_MODEL and parent["phase"] == "EARLY" and
             parent["feature_cutoff_utc"] == parent["generated_at_utc"], "STEP17_ORIGINAL_PARENT_SHA")
    if child_json is None:
        return parent, parent, parent["manifest_sha256"]
    child = json.loads(child_json)
    _require(child["challenger_sha256"] == expected_sha and
             hashobj({k: v for k, v in child.items() if k != "challenger_sha256"}) == expected_sha and
             child["engine"] == engine and child["model_version"] == STEP17_MODELS[engine] and
             child["source_m0_forecast_sha256"] == parent_sha and
             child["feature_sha256"] == parent["feature_sha256"] and
             child["source_chain_sha256"] == parent["source_chain_sha256"] and
             child["frozen_at_utc"] == parent["generated_at_utc"] and
             all(child[key] == parent[key] for key in ("league_country", "provider_match_id", "kickoff_utc")) and
             child["phase"] == "EARLY" and child["horizon"] == HORIZON and
             child["target_result_used"] is False and child["production_approved"] is False,
             "STEP17_ORIGINAL_CHILD_SHA_OR_PARENT_DRIFT")
    return parent, child, child["model_bytes_sha256"]


def _verify_step17_base(*, fixture, engine, expected, original_sha, artifact_id, token, cutoff, weights_pinned):
    blob, proof = _read_host_archive(artifact_id, token, now=cutoff, name=STEP17_ARTIFACT,
        deadline=utc(fixture["kickoff_utc"]) - LEAD, limit=30 * 1024 * 1024)
    parent, prediction, model_pin = _archived_step17_component(blob, engine, original_sha)
    identity = {key: parent[key] for key in ("kickoff_utc", "home_team_id", "away_team_id")}
    identity.update(league=parent["league_country"], match_id=parent["provider_match_id"])
    _require(identity == fixture and prediction["model_version"] == expected["model_version"] and
             model_pin == expected["model_pin_sha256"], "STEP17_BASE_IDENTITY_OR_PIN")
    _require(weights_pinned < utc(parent["generated_at_utc"]) <= utc(proof["host_created_at_utc"]),
             "STEP17_BASE_FORECAST_CLOCK")
    return prob(prediction["p_1x2"]), {**proof, "forecast_sha256": original_sha}


def _stored_proof(forecast, payload):
    proof = json.loads(payload)
    _fields(proof, {"forecast_sha256", "artifact_id", "host_created_at_utc",
                    "artifact_sha256", "proof_sha256"}, "STORED_PUBLICATION_SCHEMA")
    _pinned({k: v for k, v in proof.items() if k != "proof_sha256"}, proof["proof_sha256"],
            "STORED_PUBLICATION_SHA")
    _require(proof["forecast_sha256"] == forecast["forecast_sha256"] and
             type(proof["artifact_id"]) is int and proof["artifact_id"] > 0 and
             _sha(proof["artifact_sha256"]) and
             utc(forecast["generated_at_utc"]) <= utc(proof["host_created_at_utc"]) <
             utc(forecast["fixture"]["kickoff_utc"]) - LEAD, "INDEPENDENT_FORECAST_PROOF_DRIFT")
    return proof


def _append_once(db, table, forecast_sha, record):
    previous = db.execute(f"SELECT payload FROM {table} WHERE forecast_sha=?", (forecast_sha,)).fetchone()
    payload = canonical(record)
    _require(previous is None or previous[0] == payload, "IMMUTABLE_EVIDENCE_CONFLICT")
    if previous is None:
        db.execute(f"INSERT INTO {table} VALUES (?, ?)", (forecast_sha, payload))


def attest_publication(path, *, forecast, artifact_id, token):
    proof = _verify_publication(forecast, artifact_id, token, _now())
    with closing(_open_ledger(path, write=True)) as db, db:
        _require_ledger(db)
        db.execute("BEGIN IMMEDIATE")
        stored = db.execute("SELECT payload FROM forecast WHERE sha=?",
                            (forecast["forecast_sha256"],)).fetchone()
        _require(stored == (canonical(forecast),), "FORECAST_NOT_FROZEN_IN_RESEARCH_LEDGER")
        _append_once(db, "publication", proof["forecast_sha256"], proof)
    return proof


def freeze_ensemble(path, *, fixture, candidates, manifest, manifest_pin, token):
    """Mix only exact, independently archived forward predictions already available."""
    if manifest is None or manifest_pin is None:
        return _unavailable("APPROVED_ENSEMBLE_TRAIN_WEIGHTS_REQUIRED")
    cutoff = _now()
    _identity(fixture)
    _require(cutoff < utc(fixture["kickoff_utc"]) - LEAD, "FORECAST_AFTER_CUTOFF")
    weights = _approved_manifest(manifest, manifest_pin, engine="ENSEMBLE", cutoff=cutoff)
    _require(isinstance(weights, dict) and len(weights) >= 2 and "ENSEMBLE" not in weights,
             "ENSEMBLE_REQUIRES_DISTINCT_BASE_ENGINES")
    for engine, entry in weights.items():
        _fields(entry, {"weight", "model_version", "model_pin_sha256"}, "BASE_REGISTRY_SCHEMA")
        _require(_id(engine) and _id(entry["model_version"]) and
                 _sha(entry["model_pin_sha256"]) and _bounded(entry["weight"], 1e-9, 1),
                 "INVALID_BASE_WEIGHT_OR_PIN")
    _require(abs(math.fsum(x["weight"] for x in weights.values()) - 1) <= 1e-12,
             "UNNORMALIZED_ENSEMBLE_WEIGHTS")
    _require(set(candidates) <= set(weights), "UNPINNED_BASE_ENGINE")
    if set(candidates) != set(weights) or not token:
        return _unavailable("INDEPENDENT_BASE_FORECASTS_OR_GITHUB_READ_ACCESS_MISSING")
    _require(manifest["data_kind"] == "APPROVED_OBSERVED", "ENSEMBLE_REQUIRES_APPROVED_OBSERVED")
    weights_pinned = utc(manifest["pinned_at_utc"])
    for engine, candidate in candidates.items():
        forecast, artifact_id = candidate
        _require(type(artifact_id) is int and artifact_id > 0, "BASE_ARTIFACT_ID")
        if isinstance(forecast, str):
            _require(_sha(forecast) and engine in (STEP17_M0, *STEP17_MODELS),
                     "UNKNOWN_ORIGINAL_BASE_FORMAT")
            continue
        _check_forecast(forecast)
        entry = weights[engine]
        _require(forecast["fixture"] == fixture and forecast["engine"] == engine and
                 forecast["model_version"] == entry["model_version"] and
                 forecast["manifest_sha256"] == entry["model_pin_sha256"] and
                 forecast["data_kind"] == "APPROVED_OBSERVED" and
                 weights_pinned < utc(forecast["generated_at_utc"]),
                 "BASE_FORECAST_IDENTITY_VERSION_OR_DOMAIN")
    probabilities = {}
    proofs = {}
    for engine in sorted(weights):
        original, artifact_id = candidates[engine]
        if isinstance(original, str):
            probabilities[engine], proofs[engine] = _verify_step17_base(
                fixture=fixture, engine=engine, expected=weights[engine], original_sha=original,
                artifact_id=artifact_id, token=token, cutoff=cutoff, weights_pinned=weights_pinned,
            )
        else:
            probabilities[engine] = original["p_1x2"]
            proofs[engine] = _verify_publication(original, artifact_id, token, cutoff)
    p = {label: math.fsum(weights[e]["weight"] * probabilities[e][label]
                          for e in sorted(weights)) for label in LABELS}
    inputs_asof = max(utc(proof["host_created_at_utc"]) for proof in proofs.values())
    return _freeze_result(path, fixture, manifest, manifest_pin, cutoff, inputs_asof, proofs, p)


def settle(path, *, forecast, result, result_pin):
    """Append a 90-minute outcome only for an independently witnessed forecast."""
    _check_forecast(forecast)
    _pinned(result, result_pin, "APPROVED_RESULT_RECEIPT_PIN_REQUIRED")
    _fields(result, {"fixture", "data_kind", "period", "status", "observed_at_utc",
                     "goals_home", "goals_away", "receipt_sha256"}, "RESULT_SCHEMA")
    _require(result["fixture"] == forecast["fixture"] and result["period"] == PERIOD and
             result["status"] == "FINAL" and _sha(result["receipt_sha256"]) and
             result["data_kind"] == forecast["data_kind"] == "APPROVED_OBSERVED",
             "RESULT_IDENTITY_SOURCE_OR_PERIOD")
    observed = utc(result["observed_at_utc"])
    _require(utc(forecast["fixture"]["kickoff_utc"]) + MATURITY <= observed <= _now(),
             "RESULT_MATURITY_OR_FUTURE")
    home, away = result["goals_home"], result["goals_away"]
    _require(all(type(g) is int and 0 <= g <= 30 for g in (home, away)), "INVALID_90MIN_SCORE")
    label = "1" if home > away else "2" if away > home else "X"
    sha = forecast["forecast_sha256"]
    result_fields = {"forecast_sha256": sha, "outcome_1x2": label, "result_pin": result_pin,
                     "observed_at_utc": result["observed_at_utc"]}
    with closing(_open_ledger(path, write=True)) as db, db:
        _require_ledger(db)
        db.execute("BEGIN IMMEDIATE")
        stored = db.execute("""SELECT f.payload, p.payload FROM forecast f JOIN publication p
                               ON p.forecast_sha=f.sha WHERE f.sha=?""", (sha,)).fetchone()
        _require(stored and stored[0] == canonical(forecast), "MISSING_INDEPENDENT_FORECAST_PROOF")
        proof = _stored_proof(forecast, stored[1])
        body = {**result_fields, "proof_sha256": proof["proof_sha256"]}
        record = {**body, "settlement_sha256": _digest(body)}
        _append_once(db, "settlement", sha, record)
    return record


def coverage(path, *, engine, manifest_pin, eligible_fixtures, data_kind="APPROVED_OBSERVED"):
    """Report distinct fixtures and scores by league for one challenger."""
    _require(data_kind in DATA_KINDS and _sha(manifest_pin), "COVERAGE_DOMAIN_OR_MODEL_PIN")
    eligible = {}
    for fixture in eligible_fixtures:
        key = _identity(fixture)
        _require(key not in eligible, "DUPLICATE_COVERAGE_FIXTURE")
        eligible[key] = fixture
    grouped = {league: Counter() for league in {key[0] for key in eligible}}
    for league, _ in eligible:
        grouped[league]["eligible"] += 1
    with closing(_open_ledger(path)) as db:
        _require_ledger(db)
        rows = db.execute("""SELECT f.league, f.match_id, f.payload, p.payload, s.payload
              FROM forecast f LEFT JOIN publication p ON p.forecast_sha=f.sha
              LEFT JOIN settlement s ON s.forecast_sha=f.sha WHERE f.engine=?""", (engine,))
        for league, mid, payload, proof, result in rows:
            row = json.loads(payload)
            _check_forecast(row)
            if (row["data_kind"] != data_kind or row["manifest_sha256"] != manifest_pin
                    or (league, mid) not in eligible):
                continue
            _require(row["fixture"] == eligible[league, mid], "COVERAGE_FIXTURE_DRIFT")
            counts = grouped[league]
            counts["frozen"] += 1
            checked_proof = _stored_proof(row, proof) if proof is not None else None
            counts["host_proved"] += int(checked_proof is not None)
            if result is not None:
                settled = json.loads(result)
                _fields(settled, {"forecast_sha256", "outcome_1x2", "result_pin", "observed_at_utc",
                                  "proof_sha256", "settlement_sha256"}, "STORED_SETTLEMENT_SCHEMA")
                _pinned({k: v for k, v in settled.items() if k != "settlement_sha256"},
                        settled["settlement_sha256"], "STORED_SETTLEMENT_SHA")
                _require(checked_proof is not None and
                         settled["proof_sha256"] == checked_proof["proof_sha256"] and
                         settled["forecast_sha256"] == row["forecast_sha256"] and
                         utc(row["fixture"]["kickoff_utc"]) + MATURITY <= utc(settled["observed_at_utc"]),
                         "STORED_SETTLEMENT_PROOF_OR_MATURITY")
                logloss, brier, correct = loss(row["p_1x2"], settled["outcome_1x2"])
                counts.update({"settled": 1, "log_loss": logloss, "brier_sum3": brier,
                               "correct": correct})

    def summarize(counts):
        n = counts["settled"]
        return {**{key: counts[key] for key in ("eligible", "frozen", "host_proved", "settled")},
                "host_proof_coverage": counts["host_proved"] / counts["eligible"]
                if counts["eligible"] else None,
                "metrics": None if not n else {"log_loss": counts["log_loss"] / n,
                    "brier_sum3": counts["brier_sum3"] / n, "accuracy": counts["correct"] / n},
                "reason": None if n else "NO_HOST_ATTESTED_MATURE_SETTLEMENTS"}

    total = Counter()
    for counts in grouped.values():
        total.update(counts)
    return {"engine": engine, "manifest_sha256": manifest_pin,
            "data_kind": data_kind, "research_only": True,
            "production_approved": False, "aggregate": summarize(total),
            "by_league": {league: summarize(counts) for league, counts in sorted(grouped.items())}}
