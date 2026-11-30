"""Isolated research regressions with synthetic rows and mocked GitHub proofs."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from src import kb3_xg_forward_research as research


NOW = datetime(2026, 11, 30, 12, tzinfo=timezone.utc)
EARLIER = NOW - timedelta(days=30)
PIN = "a" * 64
SOURCE = "b" * 64


def instant(value):
    return value.isoformat().replace("+00:00", "Z")


def fixture(match_id, kickoff, home="A", away="B", league="POL"):
    return {"league": league, "match_id": match_id, "kickoff_utc": instant(kickoff),
            "home_team_id": home, "away_team_id": away}


def manifest(*, engine="XG5_POISSON", data_kind="SYNTHETIC", params=None):
    return {
        "engine": engine, "version": "first_v1", "data_kind": data_kind,
        "partition": "TRAIN_ONLY", "sample_sha256": SOURCE,
        "latest_sample_result_utc": instant(EARLIER - timedelta(days=1)),
        "pinned_at_utc": instant(EARLIER),
        "parameters": params if params is not None else {"home_multiplier": 1.0, "away_multiplier": 1.0},
    }


def inputs(data_kind="SYNTHETIC"):
    history = []
    observations = []
    for side, team in enumerate(("A", "B")):
        for index in range(6):
            older = NOW - timedelta(days=1 + index, hours=side)
            prev = fixture(f"{team}_{index}", older, team if index % 2 else "C",
                           "C" if index % 2 else team)
            row = {"fixture": prev, "period": research.PERIOD, "receipt_sha256": SOURCE,
                   "observed_at_utc": instant(older + research.MATURITY)}
            history.append(row)
            home, away = (1.2, 0.6) if index % 2 else (0.6, 1.2)
            observations.append({**row, "fixture": dict(prev), "xg_home": home, "xg_away": away})
    return {
        "data_kind": data_kind, "inventory_observed_at_utc": instant(NOW - timedelta(minutes=1)),
        "inventory_receipt_sha256": SOURCE,
        "target_status": "SCHEDULED", "target": fixture("target", NOW + timedelta(hours=3)),
        "history": history, "xg": observations,
    }


class ForwardResearchTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = Path(self.temp.name) / "research.sqlite"
        research.initialize_ledger(self.db)
        self.clock = patch.object(research, "_now", return_value=NOW)
        self.now = self.clock.start()
        self.addCleanup(self.clock.stop)
        for helper in ("_gh_json", "_gh_artifact_zip"):
            offline = patch.object(research, helper, side_effect=AssertionError("network in offline test"))
            offline.start()
            self.addCleanup(offline.stop)

    def freeze(self, bundle=None, model=None, **kwargs):
        bundle = inputs() if bundle is None else bundle
        model = manifest() if model is None else model
        options = {"bundle": bundle, "bundle_pin": research._digest(bundle),
                   "manifest": model, "manifest_pin": research._digest(model)}
        return research.freeze_xg(self.db, **(options | kwargs))

    def coverage(self, model=None, data_kind="SYNTHETIC", target=None):
        model = manifest(data_kind=data_kind) if model is None else model
        target = inputs()["target"] if target is None else target
        return research.coverage(self.db, engine=model["engine"], manifest_pin=research._digest(model),
                                 eligible_fixtures=[target], data_kind=data_kind)

    def artifact(self, forecast, *, artifact_id=9, host_time=None, content=None):
        if host_time is None:
            host_time = NOW + timedelta(seconds=5)
        with io.BytesIO() as output:
            with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as z:
                z.writestr("forecast.json", research.archive_member(forecast) if content is None else content)
            data = output.getvalue()
        return {"id": artifact_id, "name": research.ARTIFACT, "expired": False,
                "archive_download_url": f"https://api.github.com/repos/{research.REPO}/actions/artifacts/{artifact_id}/zip",
                "created_at": instant(host_time), "digest": "sha256:" + sha256(data).hexdigest()}, data

    def approved_forecast(self):
        return self.freeze(inputs("APPROVED_OBSERVED"),
                           manifest(data_kind="APPROVED_OBSERVED"))["forecast"]

    def result(self, row):
        return {"fixture": row["fixture"], "data_kind": "APPROVED_OBSERVED",
                "period": research.PERIOD, "status": "FINAL", "goals_home": 2, "goals_away": 1,
                "observed_at_utc": instant(NOW + timedelta(hours=6)), "receipt_sha256": SOURCE}

    def attest(self, row, meta, blob):
        with patch.object(research, "_gh_json", return_value=meta), \
                patch.object(research, "_gh_artifact_zip", return_value=blob):
            return research.attest_publication(self.db, forecast=row, artifact_id=meta["id"], token="mock")

    def test_exact_last5_orientation_and_pinned_determinism(self):
        first = self.freeze()
        nominal = first["features"]["home"]
        self.assertAlmostEqual(nominal["mean_xg_for"], 1.2)
        self.assertAlmostEqual(nominal["mean_xg_against"], 0.6)
        self.assertEqual(nominal["prior_fixtures"], 5)
        self.assertEqual(first, self.freeze())
        self.now.return_value = NOW + timedelta(seconds=1)
        self.assertEqual(first, self.freeze())
        row = first["forecast"]
        self.assertEqual(row["params_sha256"], research._digest(manifest()["parameters"]))
        self.assertTrue(row["research_only"])
        self.assertFalse(row["production_approved"])
        self.assertEqual(row["data_kind"], "SYNTHETIC")
        self.assertAlmostEqual(sum(row["p_1x2"].values()), 1)
        with self.assertRaisesRegex(research.ResearchError, "SYNTHETIC_HAS_NO_LIVE_ARCHIVE"):
            research.archive_member(row)

    def test_missing_latest_xg_cannot_be_replaced_by_older_available_xg(self):
        bundle = inputs()
        del bundle["xg"][0]
        outcome = self.freeze(bundle)
        self.assertIsNone(outcome["forecast"])
        self.assertEqual(outcome["reason"], "INCOMPLETE_EXACT_LAST5_XG")
        self.assertEqual(outcome["features"]["home"]["verified_xg_fixtures"], 4)
        self.assertIsNone(outcome["features"]["home"]["mean_xg_for"])

    def test_zero_xg_is_not_missing(self):
        bundle = inputs()
        bundle["xg"][0]["xg_away"] = 0
        outcome = self.freeze(bundle)
        self.assertAlmostEqual(outcome["features"]["home"]["mean_xg_for"], 0.96)
        self.assertIsNotNone(outcome["forecast"])
        bundle["xg"][0]["xg_away"] = None
        self.assertIsNone(self.freeze(bundle)["forecast"])

    def test_source_dates_and_target_label_leakage_fail_closed(self):
        for field, update, reason in (
            ("xg", {"observed_at_utc": instant(NOW)}, "XG_AFTER_INVENTORY"),
            ("history", {"observed_at_utc": instant(NOW)}, "HISTORY_NOT_MATURE_AS_OF_INVENTORY"),
            ("history", {"goals_home": 2}, "HISTORY_SCHEMA"),
        ):
            with self.subTest(field=field, update=update):
                bundle = inputs()
                bundle[field][0].update(update)
                with self.assertRaisesRegex(research.ResearchError, reason):
                    self.freeze(bundle)
        bundle = inputs()
        bundle["target_status"] = "FINAL"
        with self.assertRaisesRegex(research.ResearchError, "TARGET_STATUS"):
            self.freeze(bundle)

    def test_missing_inventory_or_late_freeze_create_no_record(self):
        result = self.freeze(bundle_pin=None)
        self.assertIsNone(result["forecast"])
        self.assertIn("REQUIRED", result["reason"])
        for now in (NOW + timedelta(minutes=90), NOW + timedelta(hours=4)):
            self.now.return_value = now
            with self.assertRaisesRegex(research.ResearchError, "FORECAST_AFTER_CUTOFF"):
                self.freeze()
        self.assertEqual(self.coverage()["aggregate"]["frozen"], 0)

    def test_old_fit_only_manifest_and_actual_source_pins_are_required(self):
        with self.assertRaisesRegex(research.ResearchError, "SOURCE_BUNDLE_PIN"):
            self.freeze(bundle_pin=PIN)
        with self.assertRaisesRegex(research.ResearchError, "MANIFEST_PIN"):
            self.freeze(manifest_pin=PIN)
        model = manifest()
        model["partition"] = "HOLDOUT"
        with self.assertRaisesRegex(research.ResearchError, "UNAPPROVED_TRAIN_SAMPLE"):
            self.freeze(model=model)
        model = manifest()
        model["latest_sample_result_utc"] = instant(NOW)
        with self.assertRaisesRegex(research.ResearchError, "FUTURE_SAMPLE"):
            self.freeze(model=model)

    def test_swapped_teams_shifted_fixture_period_and_duplicates_fail_closed(self):
        variations = (
            (lambda row: row["fixture"].update(home_team_id="B"), "SIDE_IDENTITY"),
            (lambda row: row["fixture"].update(kickoff_utc=instant(NOW)), "SIDE_IDENTITY"),
            (lambda row: row.update(period="EXTRA_TIME"), "XG_PERIOD"),
        )
        for change, label in variations:
            with self.subTest(label=label):
                bundle = inputs()
                change(bundle["xg"][0])
                with self.assertRaisesRegex(research.ResearchError, label):
                    self.freeze(bundle)
        bundle = inputs()
        bundle["xg"].append(bundle["xg"][0])
        with self.assertRaisesRegex(research.ResearchError, "DUPLICATE_XG"):
            self.freeze(bundle)

    def test_same_native_identity_cannot_be_replaced(self):
        self.freeze()
        bundle = inputs()
        bundle["target"]["kickoff_utc"] = instant(NOW + timedelta(hours=4))
        with self.assertRaisesRegex(research.ResearchError, "IDENTITY_DRIFT"):
            self.freeze(bundle)
        with sqlite3.connect(self.db) as db:
            with self.assertRaisesRegex(sqlite3.IntegrityError, "LEDGER_IMMUTABLE"):
                db.execute("UPDATE forecast SET engine = 'changed'")
            with self.assertRaisesRegex(sqlite3.IntegrityError, "LEDGER_IMMUTABLE"):
                db.execute("DELETE FROM forecast")

    def test_forecast_publication_requires_exact_archived_bytes_and_real_host_clock(self):
        row = self.approved_forecast()
        badge, blob = self.artifact(row)
        self.now.return_value = NOW + timedelta(minutes=1)
        with self.assertRaisesRegex(research.ResearchError, "ARCHIVE_DIGEST"):
            self.attest(row, badge | {"digest": "sha256:" + PIN}, blob)
        altered, other = self.artifact(row, content=b"{}")
        with self.assertRaisesRegex(research.ResearchError, "FORECAST_BYTES"):
            self.attest(row, altered, other)
        late, zipbytes = self.artifact(row, host_time=NOW + timedelta(minutes=90))
        self.now.return_value = NOW + timedelta(hours=7)
        with self.assertRaisesRegex(research.ResearchError, "HOST_PUBLICATION_CLOCK"):
            self.attest(row, late, zipbytes)
        proof = self.attest(row, badge, blob)
        self.assertEqual(proof["host_created_at_utc"], "2026-11-30T12:00:05.000000Z")
        self.assertEqual(proof, self.attest(row, badge, blob))

    def test_settlement_requires_proof_identity_90min_and_maturity(self):
        row = self.approved_forecast()
        result = self.result(row)
        badge, blob = self.artifact(row)
        self.now.return_value = NOW + timedelta(hours=7)
        with self.assertRaisesRegex(research.ResearchError, "MISSING_INDEPENDENT_FORECAST_PROOF"):
            research.settle(self.db, forecast=row, result=result, result_pin=research._digest(result))
        self.attest(row, badge, blob)
        for key, value, reason in (
            ("period", "EXTRA_TIME", "IDENTITY_SOURCE_OR_PERIOD"),
            ("fixture", result["fixture"] | {"home_team_id": "C"}, "IDENTITY_SOURCE_OR_PERIOD"),
            ("observed_at_utc", instant(NOW + timedelta(hours=5)), "RESULT_MATURITY"),
            ("observed_at_utc", instant(NOW + timedelta(hours=8)), "RESULT_MATURITY"),
        ):
            modified = result | {key: value}
            with self.subTest(key=key), self.assertRaisesRegex(research.ResearchError, reason):
                research.settle(self.db, forecast=row, result=modified, result_pin=research._digest(modified))
        record = research.settle(self.db, forecast=row, result=result, result_pin=research._digest(result))
        self.assertEqual(record["outcome_1x2"], "1")
        self.assertEqual(record, research.settle(
            self.db, forecast=row, result=result, result_pin=research._digest(result)))
        inconsistent = result | {"goals_home": 0}
        with self.assertRaisesRegex(research.ResearchError, "IMMUTABLE_EVIDENCE_CONFLICT"):
            research.settle(self.db, forecast=row, result=inconsistent, result_pin=research._digest(inconsistent))

    def test_coverage_is_readonly_unique_and_separately_pinned(self):
        row = self.approved_forecast()
        before = self.db.read_bytes()
        result = self.coverage(data_kind="APPROVED_OBSERVED")
        self.assertEqual(result["aggregate"]["frozen"], 1)
        self.assertIsNone(result["aggregate"]["metrics"])
        self.assertEqual(self.db.read_bytes(), before)
        self.assertEqual(self.coverage()["aggregate"]["frozen"], 0)
        other = manifest(data_kind="APPROVED_OBSERVED", params={"home_multiplier": 2, "away_multiplier": 2})
        self.assertEqual(self.coverage(model=other, data_kind="APPROVED_OBSERVED")["aggregate"]["frozen"], 0)
        with self.assertRaisesRegex(research.ResearchError, "DUPLICATE_COVERAGE"):
            research.coverage(self.db, engine="XG5_POISSON", manifest_pin=PIN,
                              eligible_fixtures=[row["fixture"]] * 2)

        badge, blob = self.artifact(row)
        self.now.return_value = NOW + timedelta(hours=7)
        self.attest(row, badge, blob)
        evidence = self.result(row)
        research.settle(self.db, forecast=row, result=evidence, result_pin=research._digest(evidence))
        result = self.coverage(data_kind="APPROVED_OBSERVED")
        self.assertEqual(result["aggregate"]["settled"], 1)
        self.assertEqual(result["by_league"]["POL"]["host_proof_coverage"], 1)
        self.assertGreater(result["aggregate"]["metrics"]["log_loss"], 0)

    def bases(self, *, one_target=None):
        forecasts = {}
        archive_meta = {}
        archives = {}
        weights = {}
        target = inputs()["target"]
        base_time = NOW - timedelta(minutes=5)
        for engine, p, artifact_id, weight in (
            ("BASE_XG", {"1": 0.5, "X": 0.3, "2": 0.2}, 11, 0.6),
            ("BASE_NO_XG", {"1": 0.4, "X": 0.2, "2": 0.4}, 22, 0.4),
        ):
            model = manifest(engine=engine, data_kind="APPROVED_OBSERVED")
            sha = research._digest(model)
            forecast = research._prediction(one_target if artifact_id == 11 and one_target else target,
                                            model, sha, base_time, base_time, {"sha": PIN}, p)
            forecasts[engine] = (forecast, artifact_id)
            weights[engine] = {"weight": weight, "model_version": model["version"], "model_pin_sha256": sha}
            archive_meta[artifact_id], archives[artifact_id] = self.artifact(
                forecast, artifact_id=artifact_id, host_time=base_time + timedelta(seconds=5))
        model = manifest(engine="ENSEMBLE", data_kind="APPROVED_OBSERVED", params=weights)
        return target, forecasts, model, archive_meta, archives

    def test_ensemble_only_uses_base_forecasts_host_verified_before_mix(self):
        target, bases, model, metas, archives = self.bases()
        with patch.object(research, "_gh_json", side_effect=lambda url, tok: metas[int(url.split("/")[-1])]), \
             patch.object(research, "_gh_artifact_zip",
                          side_effect=lambda url, tok, limit: archives[int(url.split("/")[-2])]):
            outcome = research.freeze_ensemble(self.db, fixture=target, candidates=bases, manifest=model,
                                               manifest_pin=research._digest(model), token="mock")
        row = outcome["forecast"]
        self.assertAlmostEqual(row["p_1x2"]["1"], 0.46)
        self.assertAlmostEqual(row["p_1x2"]["X"], 0.26)
        self.assertAlmostEqual(row["p_1x2"]["2"], 0.28)
        self.assertEqual(row["inputs_asof_utc"], "2026-11-30T11:55:05.000000Z")
        self.assertFalse(row["production_approved"])
        self.assertEqual(self.coverage(model=model, data_kind="APPROVED_OBSERVED")["aggregate"]["frozen"], 1)

    def test_ensemble_blocks_missing_base_wrong_fixture_unpinned_version_and_late_weights(self):
        other_target = inputs()["target"] | {"away_team_id": "C"}
        target, bases, model, _, _ = self.bases(one_target=other_target)
        options = {"fixture": target, "manifest": model, "manifest_pin": research._digest(model),
                   "token": "mock"}
        with patch.object(research, "_gh_json") as github:
            empty = research.freeze_ensemble(self.db, candidates={}, **options)
            self.assertIsNone(empty["forecast"])
            github.assert_not_called()
        with self.assertRaisesRegex(research.ResearchError, "IDENTITY_VERSION_OR_DOMAIN"):
            research.freeze_ensemble(self.db, candidates=bases, **options)
        target, bases, model, _, _ = self.bases()
        wrong_version = json.loads(json.dumps(model))
        wrong_version["parameters"]["BASE_XG"]["model_version"] = "unexpected"
        with self.assertRaisesRegex(research.ResearchError, "IDENTITY_VERSION_OR_DOMAIN"):
            research.freeze_ensemble(self.db, fixture=target, candidates=bases,
                                     manifest=wrong_version, manifest_pin=research._digest(wrong_version), token="mock")
        model["pinned_at_utc"] = instant(NOW - timedelta(minutes=1))
        with self.assertRaisesRegex(research.ResearchError, "IDENTITY_VERSION_OR_DOMAIN"):
            research.freeze_ensemble(self.db, fixture=target, candidates=bases,
                                     manifest=model, manifest_pin=research._digest(model), token="mock")

    def test_original_step17_ensemble_component_has_exact_archived_identity_and_sha(self):
        target, bases, model, metas, archives = self.bases()
        model["parameters"].pop("BASE_NO_XG")
        bases.pop("BASE_NO_XG")
        engine = "CATBOOST_NO_XG"
        model["parameters"][engine] = {"model_version": research.STEP17_MODELS[engine],
                                       "model_pin_sha256": SOURCE, "weight": 0.4}
        generated = instant(NOW - timedelta(minutes=5))
        parent = {
            "league_country": target["league"], "provider_match_id": target["match_id"],
            "kickoff_utc": target["kickoff_utc"], "home_team_id": target["home_team_id"],
            "away_team_id": target["away_team_id"], "phase": "EARLY",
            "model_version": research.M0_MODEL, "generated_at_utc": generated,
            "feature_cutoff_utc": generated, "feature_sha256": PIN, "source_chain_sha256": SOURCE,
        }
        parent["forecast_sha256"] = research.hashobj(parent)
        child = {
            "engine": engine, "model_version": research.STEP17_MODELS[engine], "model_bytes_sha256": SOURCE,
            "source_m0_forecast_sha256": parent["forecast_sha256"],
            "league_country": target["league"], "provider_match_id": target["match_id"],
            "kickoff_utc": target["kickoff_utc"], "frozen_at_utc": generated,
            "feature_sha256": PIN, "source_chain_sha256": SOURCE, "phase": "EARLY",
            "horizon": research.HORIZON, "target_result_used": False, "production_approved": False,
            "p_1x2": {"1": 0.4, "X": 0.2, "2": 0.4},
        }
        child["challenger_sha256"] = research.hashobj(child)
        bases[engine] = (child["challenger_sha256"], 33)
        original = self.db.with_name("synthetic-original.sqlite")
        with sqlite3.connect(original) as db:
            db.executescript("""
                CREATE TABLE forecasts(id TEXT PRIMARY KEY, payload_json TEXT);
                CREATE TABLE step17_frozen_challengers(challenger_sha256 TEXT PRIMARY KEY,
                    source_m0_forecast_sha256 TEXT, engine TEXT, payload_json TEXT);
            """)
            db.execute("INSERT INTO forecasts VALUES (?, ?)", (parent["forecast_sha256"], json.dumps(parent)))
            db.execute("INSERT INTO step17_frozen_challengers VALUES (?, ?, ?, ?)",
                       (child["challenger_sha256"], parent["forecast_sha256"], engine, json.dumps(child)))
        with io.BytesIO() as output:
            with zipfile.ZipFile(output, "w") as archive:
                archive.write(original, "evidence/kb3_forward_eight.sqlite")
            archives[33] = output.getvalue()
        metas[33] = dict(metas[11], id=33, name=research.STEP17_ARTIFACT,
                         archive_download_url=metas[11]["archive_download_url"].replace("/11/", "/33/"),
                         digest="sha256:" + sha256(archives[33]).hexdigest())
        with patch.object(research, "_gh_json", side_effect=lambda url, tok: metas[int(url.split("/")[-1])]), \
                patch.object(research, "_gh_artifact_zip",
                             side_effect=lambda url, tok, limit: archives[int(url.split("/")[-2])]):
            forecast = research.freeze_ensemble(self.db, fixture=target, candidates=bases, manifest=model,
                                                manifest_pin=research._digest(model), token="mock")["forecast"]
            with self.assertRaisesRegex(research.ResearchError, "ORIGINAL_PREDICTION_MISSING"):
                research.freeze_ensemble(self.db, fixture=target, candidates=bases | {engine: (PIN, 33)},
                                         manifest=model, manifest_pin=research._digest(model), token="mock")
            with self.assertRaisesRegex(research.ResearchError, "STEP17_BASE_IDENTITY_OR_PIN"):
                model["parameters"][engine]["model_pin_sha256"] = PIN
                research.freeze_ensemble(self.db, fixture=target, candidates=bases, manifest=model,
                                         manifest_pin=research._digest(model), token="mock")
        self.assertAlmostEqual(forecast["p_1x2"]["1"], 0.46)

    def test_coverage_refuses_corrupt_stored_evidence(self):
        row = self.approved_forecast()
        with sqlite3.connect(self.db) as db:
            db.execute("INSERT INTO publication VALUES (?, ?)", (row["forecast_sha256"], b"{}"))
        prior = sha256(self.db.read_bytes()).hexdigest()
        with self.assertRaisesRegex(research.ResearchError, "STORED_PUBLICATION_SCHEMA"):
            self.coverage(data_kind="APPROVED_OBSERVED")
        self.assertEqual(sha256(self.db.read_bytes()).hexdigest(), prior)

    def test_initialized_path_is_exclusive_and_missing_path_never_created_by_freeze(self):
        with self.assertRaises(FileExistsError):
            research.initialize_ledger(self.db)
        missing = self.db.with_name("missing.sqlite")
        bundle, model = inputs(), manifest()
        with self.assertRaises(sqlite3.OperationalError):
            research.freeze_xg(missing, bundle=bundle, bundle_pin=research._digest(bundle),
                               manifest=model, manifest_pin=research._digest(model))
        self.assertFalse(missing.exists())
