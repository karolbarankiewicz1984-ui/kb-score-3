"""Synthetic owner cycle tests. No real API, private key or GitHub writes."""
from dataclasses import asdict,replace
from datetime import datetime,timezone,timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import io,json,sqlite3,subprocess,unittest,zipfile
from urllib.error import URLError

from scripts.kb3_p2_native_host_bridge import ProofStore,latest_source,source_records,stamp,publish,write_once
from scripts.kb3_p2_native_owner_cycle import (atomic, continuity, cycle, locked, publish_step17_queue,
                                                run, reviews, a7_fits_match, follow, step17_batch)
from scripts.kb3_p2_native_settlement import priority_fixtures
from src.kb3_p2_settlement_priority import SCHEMA, due_batch
from src.kb3_p2_count_research import Observation,digest
from src.kb3_p2_source_contract import Fixture,HostProof,Source
from src.kb3_p2_native_forward import FIELDS
from src.kb3_pit_ledger import canonical

T=datetime(2026,12,10,13,tzinfo=timezone.utc)


class Step17QueuePublisherTests(unittest.TestCase):
    def test_failed_publication_retries_and_success_is_deduplicated_until_next_day(self):
        with TemporaryDirectory() as td:
            path = Path(td)
            config = {"state": td, "step17_publish_with_gh": True}
            fixture = {"scope": "POL", "match_id": "m_123456", "home_id": "t_123456",
                       "away_id": "t_123457", "kickoff_utc": stamp(T - timedelta(days=2))}
            report = {"status": "COMPLETE", "as_of": stamp(T), "source_host_utc": stamp(T),
                      "settlement_queue": {"example": {"fixture": fixture, "verified_finish": True,
                          "markets": {"freeze": "FINISHED_STATS_UNAVAILABLE"}, "last_fetch": None}}}
            marker = path / "step17-queue-published.json"
            target = "scripts.kb3_p2_native_owner_cycle"
            with patch(f"{target}.now", return_value=T) as clock, patch("builtins.print"), \
                    patch.dict("os.environ", {"GH_TOKEN": "override", "GITHUB_TOKEN": "override"}), \
                    patch(f"{target}.subprocess.run") as send:
                publish_step17_queue({"state": td}, report)
                publish_step17_queue({**config, "step17_publish_with_gh": False}, report)
                with self.assertRaisesRegex(ValueError, "FRESH_COMPLETE_SOURCE"):
                    publish_step17_queue(config, {**report, "archive_only": True})
                send.assert_not_called()
                send.side_effect = subprocess.CalledProcessError(1, "gh")
                with self.assertRaises(subprocess.CalledProcessError):
                    publish_step17_queue(config, report)
                self.assertFalse(marker.exists())
                send.reset_mock(side_effect=True)
                publish_step17_queue(config, report)
                publish_step17_queue(config, report)
                send.assert_called_once()
                command = send.call_args.args[0]
                self.assertEqual(command[:4], ["gh", "secret", "set", "KB3_STEP17_SETTLEMENT_BATCH"])
                self.assertNotIn("GH_TOKEN", send.call_args.kwargs["env"])
                self.assertNotIn("GITHUB_TOKEN", send.call_args.kwargs["env"])
                self.assertEqual(json.loads(send.call_args.kwargs["input"])["fixtures"], [fixture])
                self.assertEqual(json.loads(marker.read_text())["published_at_utc"], stamp(T))

                tomorrow = T + timedelta(days=1)
                clock.return_value = tomorrow
                publish_step17_queue(config, {**report, "as_of": stamp(tomorrow), "settlement_queue": {}})
                self.assertEqual(send.call_count, 2)
                empty = json.loads(send.call_args.kwargs["input"])
                self.assertEqual((empty["day"], empty["fixtures"]), (tomorrow.date().isoformat(), []))

    def test_follow_publishes_at_midnight_retries_and_deduplicates_after_restart(self):
        midnight = T.replace(hour=0) + timedelta(days=1)
        start = midnight - timedelta(seconds=15)
        with TemporaryDirectory() as td:
            state = Path(td)
            config = {"state": td, "step17_publish_with_gh": True}
            tick = 0
            attempts = []
            fixture = {"scope": "POL", "match_id": "m_123456", "home_id": "t_123456",
                       "away_id": "t_123457", "kickoff_utc": stamp(start - timedelta(days=2))}

            def clock():
                return start + timedelta(seconds=tick)

            def sleep(seconds):
                nonlocal tick
                tick += seconds
                if tick >= 90:
                    raise KeyboardInterrupt

            def report(config, *, backfill):
                return {"status": "COMPLETE", "as_of": stamp(clock()),
                        "source_host_utc": stamp(start - timedelta(hours=2)),
                        "settlement_queue": {"example": {"fixture": fixture, "verified_finish": True,
                             "markets": {"freeze": "FINISHED_STATS_UNAVAILABLE"}, "last_fetch": None}},
                        "provider_api_calls": 0}

            def send(*args, **kwargs):
                attempts.append(json.loads(kwargs["input"]))
                if len(attempts) == 2:
                    raise subprocess.TimeoutExpired("gh", 30)

            target = "scripts.kb3_p2_native_owner_cycle"
            with patch(f"{target}.now", side_effect=clock), patch(f"{target}.time.monotonic", lambda: tick), \
                    patch(f"{target}.time.sleep", side_effect=sleep), patch(f"{target}.run", side_effect=report) as cycle, \
                    patch(f"{target}.subprocess.run", side_effect=send), patch("builtins.print"):
                with self.assertRaises(KeyboardInterrupt):
                    follow(config)
                self.assertEqual(cycle.call_count, 1)
                self.assertEqual(attempts[1], attempts[2])
                from src.kb3_p2_settlement_priority import classify_batch
                delayed = midnight + timedelta(hours=2, minutes=36)
                self.assertEqual(classify_batch(json.dumps(attempts[0]), delayed), ([], "UTC_DAY_MISMATCH"))
                self.assertEqual(classify_batch(json.dumps(attempts[2]), delayed), ([fixture], "ELIGIBLE"))
                with self.assertRaisesRegex(ValueError, "DAY_OUT_OF_RANGE"):
                    step17_batch(report(config, backfill=False), delayed.date() + timedelta(days=1), clock())
                marker = json.loads((state / "step17-queue-published.json").read_text())
                self.assertEqual(marker["day"], midnight.date().isoformat())
                self.assertEqual(marker["published_at_utc"], stamp(midnight + timedelta(minutes=1)))
                with self.assertRaises(KeyboardInterrupt):
                    follow(config)
                self.assertEqual(cycle.call_count, 2)
                self.assertEqual(len(attempts), 3)

    def test_follow_after_suspend_does_not_publish_stale_report(self):
        with TemporaryDirectory() as td:
            tick = 0
            def clock():
                # Wall clock advanced overnight while monotonic and the worker paused.
                return T.replace(hour=23) if tick == 0 else T.replace(hour=3) + timedelta(days=1)
            def sleep(seconds):
                nonlocal tick
                tick += seconds
                if tick >= 30:
                    raise KeyboardInterrupt
            report = {"status": "COMPLETE", "as_of": stamp(clock()), "source_host_utc": stamp(clock()),
                      "settlement_queue": {}, "provider_api_calls": 0}
            target = "scripts.kb3_p2_native_owner_cycle"
            with patch(f"{target}.now", side_effect=clock), patch(f"{target}.time.monotonic", lambda: tick), \
                    patch(f"{target}.time.sleep", side_effect=sleep), patch(f"{target}.run", return_value=report), \
                    patch(f"{target}.subprocess.run") as send, patch("builtins.print"):
                with self.assertRaises(KeyboardInterrupt):
                    follow({"state": td, "step17_publish_with_gh": True})
                send.assert_called_once()
                self.assertEqual(json.loads(send.call_args.kwargs["input"])["day"], T.date().isoformat())

    def test_existing_optional_token_config_still_overrides_gh_auth(self):
        with TemporaryDirectory() as td:
            token = Path(td) / "token"
            token.touch(mode=0o600)
            token.write_text("synthetic-token", encoding="utf-8")
            config = {"state": td, "step17_secret_token_file": str(token)}
            report = {"status": "COMPLETE", "as_of": stamp(T), "source_host_utc": stamp(T),
                      "settlement_queue": {}}
            target = "scripts.kb3_p2_native_owner_cycle"
            with patch(f"{target}.now", return_value=T), patch("builtins.print"), \
                    patch(f"{target}.subprocess.run") as send:
                publish_step17_queue(config, report)
                send.assert_called_once()
                self.assertEqual(send.call_args.kwargs["env"]["GH_TOKEN"], "synthetic-token")
                self.assertNotIn("synthetic-token", send.call_args.args[0])


FIT={"schema":"kb3-p2-native-retro-fit-v1","owner_policy":"2026-12-03",
     "source":"PITCHAPI_NATIVE_COUNTS","research_only":True,"retrospective_only":True,
     "bookmaker_compatibility_proven":False,"historical_pit_proven":False,
     "settlement_eligible":False,"odds":None,"roi":None,"cohort_sha256":"a"*64,
     "split_counts":{"RETRO_TRAIN":5130,"RETRO_VALIDATION":1099,"RETRO_EVALUATION":1100},
     "fits":[{"scope":"POL","native_field":f,"side":"total","train_n":100,
              "parameters":{"mean":10.0,"negative_binomial_shape":5.0,
                            "negative_binomial_poisson_limit":False}} for f in FIELDS]}
FIX=Fixture("POL","m_123456","t_123456","t_123457","2026-12-10T18:00:00Z","scheduled")


def stats(f):
    def period(label,scale):
        return {"period":label,"groups":[{"items":[
            {"key":k,"home":3*scale,"away":3*scale,"format_type":"integer"} for k in FIELDS]}]}
    return {"match_id":f.match_id,"home_team":{"id":f.home_id},
            "away_team":{"id":f.away_id},"periods":[period("All",2),
                    period("FirstHalf",1),period("SecondHalf",1)]}


def native(f):
    return {"id":f.match_id,"home_team":{"id":f.home_id},"away_team":{"id":f.away_id},
            "time_utc":f.kickoff_utc,"status":f.status,
            "score_home":None if f.status=="scheduled" else 1,
            "score_away":None if f.status=="scheduled" else 0}


def zip_bytes(name,body):
    out=io.BytesIO()
    with zipfile.ZipFile(out,"w") as z:
        z.writestr(name,body)
    return out.getvalue()


class OwnerCycleTests(unittest.TestCase):
    def test_batch_waits_for_owner_reconciliation_of_latest_archive(self):
        fixture = asdict(FIX)
        del fixture["status"]
        batch = {"schema": SCHEMA, "day": T.date().isoformat(), "fixtures": [fixture],
                 "source_host_utc": stamp(T - timedelta(hours=5))}
        recent = T - timedelta(hours=1)
        self.assertEqual(due_batch(json.dumps(batch), T, latest_source_observed=recent), [])
        batch["source_host_utc"] = stamp(recent)
        self.assertEqual(due_batch(json.dumps(batch), T, latest_source_observed=recent), [fixture])

    def test_writer_lock_released_on_interruption(self):
        with TemporaryDirectory() as td:
            root = Path(td)
            with self.assertRaises(KeyboardInterrupt):
                with locked(root):
                    with self.assertRaises(OSError):
                        with locked(root):
                            self.fail("accepted concurrent writer")
                    raise KeyboardInterrupt
            with locked(root):
                self.assertTrue((root / "cycle.lock").exists())

    def test_connection_failure_and_incomplete_cache_retry(self):
        import hashlib
        with TemporaryDirectory() as td:
            cache = Path(td)
            (cache / "99.tmp").write_bytes(b"partial")
            raw = b"fixture"
            meta = {"artifact_id": 99, "artifact_sha256": hashlib.sha256(raw).hexdigest(),
                    "host_created_at_utc": stamp(T)}
            target = "scripts.kb3_p2_native_host_bridge"
            with patch(f"{target}.now", return_value=T), \
                    patch(f"{target}.runs", return_value=[{"conclusion": "success", "created_at": stamp(T)}]), \
                    patch(f"{target}.artifact_id", return_value=99), \
                    patch(f"{target}._read_host_archive", side_effect=[URLError("offline"), (raw, meta)]) as fetch:
                with self.assertRaises(URLError):
                    latest_source("fixture", cache)
                self.assertFalse((cache / "99.json").exists())
                self.assertEqual(latest_source("fixture", cache), (raw, meta))
                self.assertEqual(latest_source("fixture", cache), (raw, meta))
                self.assertEqual(fetch.call_count, 2)

    def test_48_hour_window_resets_on_restart_failed_cycle_or_gap(self):
        full = {}
        for hour in range(49):
            full = continuity(full, T + timedelta(hours=hour), hour * 3600, True)
        self.assertEqual(full["observed_seconds"], 48 * 3600)
        self.assertEqual(full["complete_cycles"], 49)
        self.assertEqual(continuity(full, T, 50 * 3600, False)["observed_seconds"], 0)
        self.assertEqual(continuity(full, T, 50 * 3600, True)["observed_seconds"], 0)
        self.assertEqual(continuity({}, T, 0, True)["observed_seconds"], 0)

    def test_a7_cross_platform_only_finite_metric_roundoff(self):
        old = json.loads(json.dumps(FIT["fits"]))
        for row in old:
            row["metrics"] = {
                part: {"n": 20, "mae": 2.5,
                       "mean_count_nll": {"poisson": 3.0, "negative_binomial": 2.9}}
                for part in ("RETRO_VALIDATION", "RETRO_EVALUATION")}
        new = json.loads(json.dumps(old))
        self.assertTrue(a7_fits_match(old, new))
        new[0]["metrics"]["RETRO_EVALUATION"]["mean_count_nll"]["poisson"] += 1e-13
        new[0]["metrics"]["RETRO_VALIDATION"]["mae"] += 1e-13
        self.assertTrue(a7_fits_match(old, new))
        self.assertNotEqual(old, new)
        for key, value in (("mean", 10.0 + 1e-13),
                           ("negative_binomial_shape", 5.0 + 1e-13)):
            bad = json.loads(json.dumps(new))
            bad[0]["parameters"][key] = value
            self.assertFalse(a7_fits_match(old, bad))
        for value in (True, 21, 20.0):
            bad = json.loads(json.dumps(new))
            bad[0]["metrics"]["RETRO_VALIDATION"]["n"] = value
            self.assertFalse(a7_fits_match(old, bad))
        for value in (3.00001, float("nan"), float("inf")):
            bad = json.loads(json.dumps(new))
            bad[0]["metrics"]["RETRO_EVALUATION"]["mean_count_nll"]["poisson"] = value
            self.assertFalse(a7_fits_match(old, bad))
        bad = json.loads(json.dumps(new))
        del bad[0]["metrics"]["RETRO_EVALUATION"]["mae"]
        self.assertFalse(a7_fits_match(old, bad))
        self.assertFalse(a7_fits_match(old, new[::-1]))
        self.assertFalse(a7_fits_match(old, new[:-1]))
        self.assertEqual(old[0]["metrics"]["RETRO_EVALUATION"]["mean_count_nll"]["poisson"], 3.0)

    def test_native_probability_roundoff_keeps_original_hash_and_host(self):
        from src.kb3_p2_native_forward import NativeResearch, NativeLedger
        from src.kb3_p2_count_ledger import CountLedger
        from src.kb3_p2_count_research import probabilities
        with TemporaryDirectory() as td:
            store=ProofStore(Path(td)/"proofs")
            pin=digest(FIT)
            model=store.add(HostProof("model:"+pin,"2026-12-10T12:00:00Z",pin))
            schedule_pin=digest(asdict(FIX))
            schedule=store.add(HostProof("schedule:"+schedule_pin,
                                         "2026-12-10T12:00:00Z",schedule_pin))
            research=NativeResearch(FIT,report_reference=model.reference,resolve_proof=store.get)
            ledger=NativeLedger(Path(td)/"native.sqlite",research)
            f=research.freeze(FIX,"corners","9.5",captured_at_utc=stamp(T),
                              code_sha="a"*40,schedule_reference=schedule.reference)["value"]
            host=store.add(HostProof("freeze:"+digest(f),stamp(T+timedelta(seconds=5)),digest(f)))
            original=canonical(f)
            def drift(market,params,model):
                p=probabilities(market,params,model)
                p["p_win"]+=1e-13
                p["p_loss"]-=1e-13
                return p
            with patch("src.kb3_p2_count_ledger.probabilities",side_effect=drift):
                self.assertEqual(ledger.append_freeze(f,host_reference=host.reference),f["freeze_sha256"])
                self.assertEqual(canonical(f),original)
                self.assertEqual(ledger.verify_freeze(f,host.reference)[3],host)
                self.assertFalse(CountLedger.probabilities_match(ledger,f["probabilities"],
                                 {m:drift(research.market("corners","9.5"),f["parameters"],m)
                                  for m in f["probabilities"]}))
                tampered=json.loads(original)
                tampered["probabilities"]["poisson"]["p_win"]+=1e-13
                with self.assertRaisesRegex(ValueError,"COUNT_FREEZE_HASH_MISMATCH"):
                    ledger.verify_freeze(tampered,host.reference)
                tampered["freeze_sha256"]=digest({k:v for k,v in tampered.items() if k!="freeze_sha256"})
                with self.assertRaisesRegex(ValueError,"COUNT_FREEZE_HOST_MISSING_OR_OUTSIDE_CUTOFF"):
                    ledger.verify_freeze(tampered,host.reference)
            expected=f["probabilities"]
            for val in (True,float("nan"),float("inf"),-1e-14,1.00000000000001):
                bad=json.loads(original)["probabilities"]
                bad["poisson"]["p_win"]=val
                self.assertFalse(ledger.probabilities_match(bad,expected))
            bad=json.loads(original)["probabilities"]
            bad["poisson"]["p_win"]+=1e-5
            bad["poisson"]["p_loss"]-=1e-5
            self.assertFalse(ledger.probabilities_match(bad,expected))
            bad=json.loads(original)["probabilities"]
            bad["poisson"]["p_push"]=1e-14
            self.assertFalse(ledger.probabilities_match(bad,expected))
            bad=json.loads(original)["probabilities"]
            del bad["poisson"]["p_push"]
            self.assertFalse(ledger.probabilities_match(bad,expected))

    def test_interrupted_immutable_write_retries_without_partial_receipt(self):
        with TemporaryDirectory() as td:
            path = Path(td) / "proof.json"
            with patch("scripts.kb3_p2_native_host_bridge.os.link", side_effect=OSError("interrupted")):
                with self.assertRaises(OSError):
                    write_once(path, {"value":1})
            self.assertFalse(path.exists())
            write_once(path, {"value":1})
            write_once(path, {"value":1})
            with self.assertRaisesRegex(ValueError, "LOCAL_EVIDENCE_CHANGED"):
                write_once(path, {"value":2})
            self.assertEqual(json.loads(path.read_bytes()), {"value":1})

    def test_waiting_missing_key_no_github(self):
        with TemporaryDirectory() as td,patch("scripts.kb3_p2_native_owner_cycle.gh_token") as token:
            root=Path(td)
            config={"state":str(root/"state"),"owner_key":str(root/"missing.pem"),
                    "private_cohort":str(root/"cohort.json"),"cohort_report":str(root/"receipt.json"),
                    "a7_report":str(root/"fit.json"),"code_sha":"a"*40}
            status=run(config)
            self.assertEqual(status["status"],"WAITING_FOR_A7_OR_KEY")
            token.assert_not_called()
            self.assertEqual(status["provider_api_calls"],0)

    def test_source_bridge_scope_identity_and_actual_host_clock(self):
        with TemporaryDirectory() as td:
            store=ProofStore(Path(td)/"proofs")
            old=replace(FIX,match_id="m_123458",status="finished",kickoff_utc="2026-12-09T18:00:00Z")
            observed="2026-12-10T11:00:00Z"
            def receipt(resource,body):
                return {"resource":resource,"payload":body,"payload_sha256":digest(body),"completed_at_utc":observed}
            receipts=[receipt("pitchapi:step17xg:fixtures:POL:2026/2027",{"matches":[native(old),native(FIX)]}),
                      receipt("pitchapi:step17xg:stats:"+old.match_id,stats(old))]
            out=io.BytesIO()
            prefix="pit_sidecar/step17_native_xg_eight/2026-12-10/XG_SOURCE"
            with zipfile.ZipFile(out,"w") as z:
                z.writestr(prefix+".enc",b"synthetic ciphertext")
                z.writestr(prefix+".manifest.json",b"{}")
            meta={"artifact_id":9,"host_created_at_utc":"2026-12-10T12:00:00Z"}
            with patch("scripts.kb3_p2_native_host_bridge.restore",return_value={"receipts":receipts}):
                schedules,results=source_records(out.getvalue(),meta,Path(td)/"key",store,from_day="2026-12-10")
                self.assertEqual(schedules[("POL",FIX.match_id)][0],FIX)
                self.assertEqual(results[0].fixture,old)
                self.assertEqual(results[0].source.host.created_at_utc,meta["host_created_at_utc"])
                self.assertEqual(results[0].source.host.payload_sha256,digest(stats(old)))
                receipts[0]["resource"]="pitchapi:step17xg:fixtures:ENG:2026/2027"
                with self.assertRaisesRegex(ValueError,"SOURCE_SCOPE_EXCLUDED"):
                    source_records(out.getvalue(),meta,Path(td)/"key",store,from_day="2026-12-10")

    def test_hash_only_publication_checks_exact_bytes(self):
        with TemporaryDirectory() as td:
            store=ProofStore(Path(td))
            pins=["a"*64,"b"*64]
            title="KB3 native commitments "+digest(pins)
            r={"display_title":title,"event":"workflow_dispatch","status":"completed",
               "conclusion":"success","created_at":stamp(T)}
            with patch("scripts.kb3_p2_native_host_bridge.now",return_value=T), \
                 patch("scripts.kb3_p2_native_host_bridge.runs",side_effect=[[], [r]]), \
                 patch("scripts.kb3_p2_native_host_bridge.artifact_id",return_value=9), \
                 patch("scripts.kb3_p2_native_host_bridge.subprocess.run") as dispatch, \
                 patch("scripts.kb3_p2_native_host_bridge._read_host_archive",
                       return_value=(zip_bytes("commitments.json",canonical(pins)),
                                     {"host_created_at_utc":stamp(T)})):
                proofs=publish("synthetic-token",pins,store)
                self.assertEqual(set(proofs),set(pins))
                args=json.loads(dispatch.call_args.kwargs["input"])
                self.assertEqual(args,{"pins":",".join(pins),"nonce":digest(pins)})
                self.assertEqual(publish("synthetic-token",pins,store),proofs)
                self.assertEqual(dispatch.call_count,1)

    def test_full_cycle_retry_and_result(self):
        with TemporaryDirectory() as td:
            root = Path(td)
            at = [T]
            artifact = [99]
            match = ("POL", FIX.match_id)
            finished = replace(FIX, status="finished")

            def clock():
                at[0] += timedelta(seconds=1)
                return at[0]

            def loader(token, cache):
                return b"", {"artifact_id": artifact[0],
                             "host_created_at_utc": stamp(at[0] - timedelta(minutes=5))}

            def publisher(token, pins, store):
                at[0] += timedelta(seconds=5)
                return {p: store.add(HostProof("github-native-commitment:1:" + p, stamp(at[0]), p))
                        for p in pins}

            def reader(raw, meta, key, store, *, from_day, coverage):
                pin = digest(asdict(FIX))
                proof = store.add(HostProof("schedule:" + pin, "2026-12-10T12:00:00Z", pin))
                coverage["fixtures"][match] = finished if artifact[0] >= 100 else FIX
                if artifact[0] < 101:
                    return {match: (FIX, proof)}, []
                data = stats(finished)
                if artifact[0] == 101:
                    for part in data["periods"]:
                        part["groups"][0]["items"] = [item for item in part["groups"][0]["items"]
                                                       if item["key"] != "fouls"]
                pin = digest(data)
                host = store.add(HostProof("result:" + pin, "2026-12-10T22:00:00Z", pin))
                return {}, [Observation(finished, Source(data, "2026-12-10T21:30:00Z", pin, host=host))]

            def step(**kwargs):
                report = cycle(root, FIT, {"RETRO_TRAIN": []}, root / "key", "a" * 40, "token",
                               source_loader=loader, source_reader=reader, publisher=publisher,
                               clock=clock, **kwargs)
                atomic(root / "latest-report.json", report)
                return report

            first = step()
            self.assertEqual((first["frozen"], first["pending"]), (4, 4))
            db_path = root / "models" / digest(FIT) / "native.sqlite"
            with sqlite3.connect(db_path) as db:
                original = db.execute("SELECT * FROM freezes ORDER BY sha256").fetchall()
            self.assertEqual(step()["counters"].get("frozen_new", 0), 0)

            at[0] = datetime(2026, 12, 10, 23, tzinfo=timezone.utc)
            artifact[0] = 100
            waiting = step(backfill=True)
            self.assertEqual(waiting["settlement_backlog"]["by_category"], {"finished_without_stats": 4})
            self.assertEqual(len(priority_fixtures(waiting["settlement_queue"], at[0])), 1)
            at[0] += timedelta(minutes=30)
            self.assertEqual(step(backfill=True)["settlement_queue"], waiting["settlement_queue"])

            artifact[0] = 101
            partial = step(backfill=True)
            self.assertEqual((partial["settled"], partial["pending"]), (3, 1))
            self.assertEqual(partial["settlement_backlog"]["by_reason"],
                             {"NATIVE_RESULT_FIELD_OR_FORMAT_UNAVAILABLE": 1})
            self.assertEqual(len(partial["reviews"]), 3)

            import hashlib
            from scripts.kb3_native_handoff import compare_backfill, export_state, verify
            cache = root/"source-cache"
            cache.mkdir()
            (cache/"101.zip").write_bytes(b"synthetic")
            atomic(cache/"101.json", {"artifact_id":101, "host_created_at_utc":partial["source_host_utc"],
                                     "artifact_sha256":hashlib.sha256(b"synthetic").hexdigest()})
            atomic(root/"A7.json", FIT)
            config = {"state":str(root), "a7_report":str(root/"A7.json")}
            baseline_dir = TemporaryDirectory()
            self.addCleanup(baseline_dir.cleanup)
            baseline = Path(baseline_dir.name)/"before"
            with patch("scripts.kb3_p2_native_host_bridge.now", return_value=at[0]):
                pin = export_state(config, baseline, locked)["handoff_sha256"]
                self.assertFalse(compare_backfill(baseline, pin, root, locked)["settlement_growth_observed"])
            artifact[0] = 102
            final = step(backfill=True)
            self.assertEqual((final["frozen"], final["settled"], final["pending"]), (4, 4, 0))
            self.assertEqual(final["provider_api_calls"], 0)
            self.assertFalse(final["auto_activation"])
            self.assertEqual(len(final["reviews"]), 4)
            self.assertEqual(step()["counters"].get("settled_new", 0), 0)
            with sqlite3.connect(db_path) as db:
                self.assertEqual(db.execute("SELECT * FROM freezes ORDER BY sha256").fetchall(), original)

            # Exercise the actual handoff using this populated ledger and proofs.
            (cache/"102.zip").write_bytes(b"synthetic")
            atomic(cache/"102.json", {"artifact_id":102, "host_created_at_utc":final["source_host_utc"],
                                     "artifact_sha256":hashlib.sha256(b"synthetic").hexdigest()})
            atomic(root/"A7.json", FIT)
            (root/"secret.pem").write_bytes(b"private")
            (root/"worker").mkdir(exist_ok=True)
            (root/"worker"/"continuity.json").write_bytes(b"stale")
            config = {"state":str(root), "a7_report":str(root/"A7.json")}
            with TemporaryDirectory() as output, patch("scripts.kb3_p2_native_host_bridge.now", return_value=at[0]):
                progress = compare_backfill(baseline, pin, root, locked)
                self.assertEqual(progress["newly_settled"], 1)
                self.assertTrue(progress["settlement_growth_observed"])
                dest = Path(output)/"export"
                with locked(root/"worker"), self.assertRaises(OSError):
                    export_state(config, dest, locked)
                result = export_state(config, dest, locked)
                self.assertFalse((dest/"worker").exists() or (dest/"secret.pem").exists())
                self.assertEqual(verify(dest, result["handoff_sha256"])["settled"], 4)
                with self.assertRaises(ValueError):
                    export_state(config, dest, locked)
                (dest/"source-cache"/"102.zip").write_bytes(b"corrupt")
                with self.assertRaisesRegex(ValueError, "HANDOFF_FILE_DRIFT"):
                    verify(dest, result["handoff_sha256"])

    def test_sleep_gap_and_team_map_refresh(self):
        from scripts.kb3_p2_native_owner_cycle import refresh_teams
        previous = continuity({}, T, 1, True)
        self.assertEqual(continuity(previous, T + timedelta(hours=2), 3601, True)["complete_cycles"], 1)
        with TemporaryDirectory() as td, patch("scripts.kb3_owner_native_team_map.build") as build:
            dest = Path(td)/"team-map.json"
            config = {"state":td, "owner_key":"key", "team_map":str(dest)}
            status = {"status":"COMPLETE","source_artifact_id":123}
            refresh_teams(config, status)
            build.assert_called_once()
            atomic(dest, {"source":"LOCAL_VERIFIED_STEP17_RECEIPTS_CACHE:123"})
            refresh_teams(config, status)
            build.assert_called_once()
            refresh_teams(config, dict(status, source_artifact_id=124))
            self.assertEqual(build.call_count, 2)

    def test_queue_backoff_is_per_match_and_honors_retry_after(self):
        from src.kb3_p2_count_research import fixture_identity
        first = fixture_identity(FIX)
        second = fixture_identity(replace(FIX, match_id="m_123458", kickoff_utc="2026-12-11T18:00:00Z"))
        date = T + timedelta(days=4)
        def entry(identity, fetch):
            return {"fixture": identity, "markets": {"one": "FINISHED_STATS_UNAVAILABLE"},
                    "verified_finish": True, "last_fetch": fetch, "fetch_attempts": int(fetch is not None)}
        queue = {"first": entry(first, {"at": stamp(date), "retry_after_seconds": 200000}),
                 "second": entry(second, None)}
        self.assertEqual(priority_fixtures(queue, date + timedelta(hours=31)), [second])
        self.assertEqual(priority_fixtures(queue, date + timedelta(days=3)), [first, second])

    def test_refit_candidate_uses_first_thirty_and_later_captured_review_only(self):
        from types import SimpleNamespace
        from src.kb3_p2_native_forward import NativeResearch
        r=NativeResearch(FIT,report_reference="unused",resolve_proof=lambda _:None)
        ledger=SimpleNamespace(research=r)
        pairs=[]
        for i in range(80):
            at=T+timedelta(days=i)
            f={"freeze_sha256":f"{i:064x}","fixture":{"match_id":f"m_{i:06d}"},
               "captured_at_utc":stamp(at)}
            s={"settled_at_utc":stamp(at+timedelta(hours=10)),
               "count":12 if i<30 else 20,"outcome":"WIN"}
            pairs.append((f,s))
        split={"RETRO_TRAIN":[{"scope":"POL","values":{k:{"home":5,"away":5} for k in FIELDS}} for _ in range(100)]}
        with patch("scripts.kb3_p2_native_owner_cycle.validated_pairs",return_value={("POL","corners","9.5"):pairs}):
            a=reviews(ledger,split,T+timedelta(days=81))[0]["refit"]
        self.assertEqual(a["state"],"CANDIDATE_REVIEW_READY")
        self.assertEqual(a["new_fit_matches"],30)
        self.assertEqual(a["later_review_matches"],50)
        self.assertFalse(a["auto_activation"])
        for _,s in pairs[30:]:
            s["count"]=50
        with patch("scripts.kb3_p2_native_owner_cycle.validated_pairs",return_value={("POL","corners","9.5"):pairs}):
            b=reviews(ledger,split,T+timedelta(days=81))[0]["refit"]
        self.assertEqual(a["parameters"],b["parameters"])
        self.assertNotEqual(a["paired_metrics"],b["paired_metrics"])


class UserlandTeamMapStartTests(unittest.TestCase):
    def test_existing_start_script_uses_writer_dictionary_or_explicit_override(self):
        import os
        import shutil
        import sys
        if os.name == "nt" or not shutil.which("bash"):
            self.skipTest("UserLAnd Bash integration test")
        root = Path(__file__).resolve().parents[1]
        with TemporaryDirectory() as td:
            home = Path(td)
            base = home / "KB3"
            code = base / "code" / "settlement-p0"
            code.mkdir(parents=True)
            private = base / "private"
            private.mkdir()
            state = base / "native-cycle"
            state.mkdir()
            (base / "venv" / "bin").mkdir(parents=True)
            (base / "venv" / "bin" / "python").symlink_to(sys.executable)
            binpath = home / "bin"
            binpath.mkdir()
            log = home / "tmux.jsonl"
            sha = "a" * 40
            git = binpath / "git"
            git.write_text("#!/bin/sh\nprintf '%s\\n' '" + sha + "'\n")
            git.chmod(0o700)
            tmux = binpath / "tmux"
            tmux.write_text("#!" + sys.executable + "\n"
                "import json, os, sys\n"
                "if sys.argv[1] == 'has-session': raise SystemExit(1)\n"
                "if sys.argv[1] == 'new-session':\n"
                "    with open(os.environ['TMUX_TEST_LOG'], 'a') as f: f.write(json.dumps(sys.argv[1:]) + '\\n')\n")
            tmux.chmod(0o700)
            config = private / "A89_P0_CONFIG.json"
            teams = private / "team-map.json"
            env = dict(os.environ, HOME=str(home), PATH=str(binpath) + os.pathsep + os.environ["PATH"],
                       PYTHONPATH=str(root), TMUX_TEST_LOG=str(log))
            for key in ("KB3_TEAM_MAP", "KB3_M0_REPORT", "KB3_M0_AUDIT"):
                env.pop(key, None)
            for value, override, expected in ((str(teams), None, str(teams)),
                    (str(teams), str(private / "legacy.json"), str(private / "legacy.json")),
                    (None, None, None)):
                with self.subTest(value=value, override=override):
                    config.write_text(json.dumps({"state": str(state), "code_sha": sha, "team_map": value}))
                    log.unlink(missing_ok=True)
                    current = dict(env)
                    if override:
                        current["KB3_TEAM_MAP"] = override
                    subprocess.run(["bash", str(root / "scripts/kb3_userland.sh")], env=current,
                                   check=True, capture_output=True, text=True)
                    calls = [json.loads(line) for line in log.read_text().splitlines()]
                    self.assertEqual(len(calls), 2)
                    ui = calls[1]
                    self.assertIn("kb3-ui-p0", ui)
                    if expected:
                        self.assertEqual(ui[ui.index("--teams") + 1], expected)
                    else:
                        self.assertNotIn("--teams", ui)
