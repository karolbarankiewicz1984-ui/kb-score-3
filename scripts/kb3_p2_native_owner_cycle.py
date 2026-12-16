"""A8/A9 owner-local refresh, host freeze, settlement, audit and review candidates."""
from __future__ import annotations
from collections import defaultdict, Counter
from contextlib import contextmanager, closing
from datetime import date, timedelta
from pathlib import Path
import argparse, json, math, os, re, subprocess, sys, time

from scripts.kb3_p2_native_host_bridge import (
    REPO, ProofStore, gh_token, latest_cached_source, latest_source, publish, source_records, stamp, now, write_once,
)
from scripts.kb3_p2_native_settlement import priority_fixtures, queue_totals, reconcile
from src.kb3_p2_settlement_priority import MAX_IDENTITIES, MAX_SOURCE_AGE, SCHEMA
from scripts.kb3_p2_native_retro_train import checked_cohort, evaluate, count_nll
from scripts.kb3_p2_source_audit import ROOT
from src.kb3_p2_native_forward import NativeResearch, NativeLedger, FIELDS
from src.kb3_p2_count_research import (
    MIN_LEAD, MODELS, digest, fit_count_values, probabilities, outcome, scores, require, fixture_identity,
)
from src.kb3_pit_ledger import as_utc, canonical
from urllib.error import HTTPError, URLError
from statistics import fmean

# Fixed, explicitly synthetic research thresholds: not bookmaker lines.
LINES={"corners":("9.5",),"fouls":("24.5",),"total_shots":("24.5",),"ShotsOnTarget":("8.5",)}
MIN_REFIT=30
MIN_REFIT_REVIEW=50


def a7_fits_match(original, recomputed):
    """Preserve exact fit identity/parameters; allow only finite metric roundoff.

    libm log/lgamma may differ across Windows and ARM Linux. Never replace
    the original report (its digest is the model pin and ledger identity).
    """
    def compare(a, b, path=()):
        if type(a) is not type(b):
            return False
        if isinstance(a, dict):
            return a.keys() == b.keys() and all(
                compare(a[k], b[k], path + (k,)) for k in a)
        if isinstance(a, list):
            return len(a) == len(b) and all(
                compare(x, y, path + (i,)) for i, (x, y) in enumerate(zip(a, b)))
        metric = (len(path) in (4, 5) and type(path[0]) is int
                  and path[1] == "metrics"
                  and path[2] in ("RETRO_VALIDATION", "RETRO_EVALUATION")
                  and (path[3:] == ("mae",) or
                       (len(path) == 5 and path[3] == "mean_count_nll"
                        and path[4] in MODELS)))
        if type(a) is float:
            if not (math.isfinite(a) and math.isfinite(b)):
                return False
            if metric:
                return math.isclose(a, b, rel_tol=1e-12, abs_tol=1e-12)
        return a == b
    return type(original) is list and type(recomputed) is list and compare(original, recomputed)


def read(path):
    return json.loads(path.read_bytes())


def atomic(path,body):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(".tmp")
    tmp.write_bytes(canonical(body))
    os.replace(tmp,path)


@contextmanager
def locked(directory):
    directory.mkdir(parents=True,exist_ok=True)
    with (directory/"cycle.lock").open("a+b") as f:
        f.seek(0,2)
        if f.tell()==0:
            f.write(b"0"); f.flush()
        f.seek(0)
        if os.name=="nt":
            import msvcrt
            msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            try: yield
            finally:
                f.seek(0); msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
        else:
            import fcntl
            fcntl.flock(f.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
            try: yield
            finally: fcntl.flock(f.fileno(),fcntl.LOCK_UN)


def frozen_rows(ledger):
    with closing(ledger.connect()) as db:
        return [(json.loads(f),json.loads(h),json.loads(s) if s else None)
                for f,h,s in db.execute("SELECT f.body,f.host,s.body FROM freezes f LEFT JOIN settlements s ON f.sha256=s.freeze_sha256")]


def validated_pairs(ledger):
    groups=defaultdict(list)
    for f,h,s in frozen_rows(ledger):
        if not s:
            continue
        fixture,market,_,proof=ledger.verify_freeze(f,h["reference"])
        require(asdict_safe(proof)==h and s["settlement_sha256"]==digest({k:v for k,v in s.items() if k!="settlement_sha256"})
                and s["freeze_sha256"]==f["freeze_sha256"] and s["fixture"]==f["fixture"]
                and s["market"]==f["market"] and type(s["count"]) is int and s["count"]>=0
                and s["outcome"]==outcome(market,s["count"]),"NATIVE_SETTLEMENT_STORAGE_DRIFT")
        observed=as_utc(s["result_observed_at_utc"])
        settled=as_utc(s["settled_at_utc"])
        host=ledger.research.host(s["result_host"]["reference"],s["source_sha256"],earliest=observed,latest=settled)
        require(host is not None and asdict_safe(host)==s["result_host"]
                and observed>=as_utc(fixture.kickoff_utc)+timedelta(hours=3),
                "NATIVE_SETTLEMENT_HOST_DRIFT")
        groups[(fixture.scope,market.target,market.line)].append((f,s))
    return groups


def asdict_safe(value):
    from dataclasses import asdict
    return asdict(value)


def reviews(ledger,split,review_at):
    history=defaultdict(list)
    for r in split["RETRO_TRAIN"]:
        for field in FIELDS:
            pair=r["values"][field]
            history[(r["scope"],field)].append(pair["home"]+pair["away"])
    result=[]
    for (scope,field,line),pairs in sorted(validated_pairs(ledger).items()):
        # Freeze sample membership by chronological settlement order; only
        # forecasts captured AFTER candidate cutoff can be used in later review.
        pairs.sort(key=lambda p:(as_utc(p[1]["settled_at_utc"]),p[0]["freeze_sha256"]))
        require(len({p[0]["fixture"]["match_id"] for p in pairs})==len(pairs),
                "NATIVE_REVIEW_DUPLICATE_MATCH")
        item={"scope":scope,"field":field,"line":line,"unique_matches":len(pairs),
              "calibration":[],"refit":{"state":"WAITING_FOR_NEW_RESULTS","min_new":MIN_REFIT},
              "auto_activation":False}
        eligible=[p for p in pairs if as_utc(p[1]["settled_at_utc"])<review_at]
        if len(eligible)>=100:
            cut=as_utc(eligible[99][1]["settled_at_utc"])+timedelta(microseconds=1)
            if cut<review_at:
                item["calibration"]=[ledger.calibration(scope=scope,field=field,line=line,model=m,
                    cutoff_utc=stamp(cut),review_utc=stamp(review_at)) for m in MODELS]
        if len(eligible)>=MIN_REFIT:
            fit=eligible[:MIN_REFIT]
            cut=as_utc(fit[-1][1]["settled_at_utc"])+timedelta(microseconds=1)
            later=[p for p in eligible if as_utc(p[0]["captured_at_utc"])>=cut]
            base=ledger.research.fits[(scope,field)]["parameters"]
            params=fit_count_values(history[(scope,field)]+[p[1]["count"] for p in fit])
            r={"state":"WAITING_FOR_LATER_REVIEW","new_fit_matches":len(fit),
               "later_review_matches":len(later),"cutoff_utc":stamp(cut),
               "training_members_sha256":digest([p[0]["freeze_sha256"] for p in fit]),
               "parameters":params,"min_later":MIN_REFIT_REVIEW,"auto_activation":False}
            if len(later)>=MIN_REFIT_REVIEW:
                # A retrospective candidate review, not a historically published
                # candidate forecast. Current published parent stays unchanged.
                market=ledger.research.market(field,line)
                r["state"]="CANDIDATE_REVIEW_READY"
                r["paired_metrics"]={}
                for model in MODELS:
                    before=[count_nll(p[1]["count"],base,model) for p in later]
                    after=[count_nll(p[1]["count"],params,model) for p in later]
                    old=probabilities(market,base,model)
                    new=probabilities(market,params,model)
                    r["paired_metrics"][model]={"count_nll_raw":fmean(before),"count_nll_candidate":fmean(after),
                        "brier_raw":fmean(scores(old,p[1]["outcome"])["brier"] for p in later),
                        "brier_candidate":fmean(scores(new,p[1]["outcome"])["brier"] for p in later)}
                r["review_members_sha256"]=digest([p[0]["freeze_sha256"] for p in later])
            item["refit"]=r
        result.append(item)
    return result


def cycle(directory,report,split,key,code,token,*,source_loader=latest_source,
          source_reader=source_records,publisher=publish,clock=now,backfill=False):
    model=digest(report)
    work=directory/"models"/model
    work.mkdir(parents=True,exist_ok=True)
    store=ProofStore(work/"proofs")
    model_proof = store.for_pin(model, "github-native-commitment:")
    if model_proof is None:
        require(token is not None, "OFFLINE_MODEL_PROOF_UNAVAILABLE")
        model_proof = publisher(token, [model], store)[model]
    research=NativeResearch(report,report_reference=model_proof.reference,resolve_proof=store.get)
    ledger=NativeLedger(work/"native.sqlite",research)
    old=frozen_rows(ledger)
    pending_dates=[as_utc(f["fixture"]["kickoff_utc"]).date() for f,_,s in old if s is None]
    from_day=min([clock().date()-timedelta(days=7),*pending_dates]).isoformat()
    raw,meta=source_loader(token,directory/"source-cache")
    coverage = {"fixtures": {}, "attempts": {}}
    schedules, results = source_reader(raw, meta, key, store, from_day=from_day, coverage=coverage)
    counters = Counter()
    previous_path = directory / "latest-report.json"
    previous = read(previous_path) if previous_path.is_file() else {}
    if previous.get("model_pin") == model and previous.get("source_host_utc"):
        require(as_utc(meta["host_created_at_utc"]) >= as_utc(previous["source_host_utc"]),
                "SOURCE_ARCHIVE_ROLLBACK")
    pending = reconcile(ledger, old, results, coverage,
                        previous.get("settlement_queue", {}) if previous.get("model_pin") == model else {},
                        meta, clock, stamp, counters)
    # Fixed research lines. Candidates persisted before host dispatch for retries.
    exists={(f["fixture"]["scope"],f["fixture"]["match_id"],f["market"]["target"],f["market"]["line"]) for f,_,_ in old}
    batch=[]
    for ident,(fixture,proof) in sorted(schedules.items() if not backfill else ()):
        at=clock()
        if at>=as_utc(fixture.kickoff_utc)-MIN_LEAD or as_utc(proof.created_at_utc)<at-timedelta(days=7):
            continue
        if as_utc(proof.created_at_utc)>=at:
            continue
        for field in FIELDS:
            for line in LINES[field]:
                if (*ident,field,line) in exists:
                    continue
                path=work/"candidates"/(digest([*ident,field,line])+ ".json")
                if path.exists():
                    f=read(path)
                    if f["fixture"]!=fixture_identity(fixture):
                        counters["SCHEDULE_CHANGED_PENDING"]+=1
                        continue
                else:
                    value=research.freeze(fixture,field,line,captured_at_utc=stamp(at),
                                          code_sha=code,schedule_reference=proof.reference)
                    if value["value"] is None:
                        counters[value["reason"]]+=1
                        continue
                    f=value["value"]
                    write_once(path,f)
                batch.append(f)
    for start in range(0,len(batch),400):
        chunk=batch[start:start+400]
        pins=[digest(f) for f in chunk]
        proof_map=publisher(token,pins,store)
        for f,pin in zip(chunk,pins):
            proof=proof_map[pin]
            if as_utc(proof.created_at_utc)>=as_utc(f["fixture"]["kickoff_utc"])-MIN_LEAD:
                counters["LATE_HOST_NOT_COUNTED"]+=1
                continue
            ledger.append_freeze(f,host_reference=proof.reference)
            counters["frozen_new"]+=1
    audit=ledger.report()
    rows=frozen_rows(ledger)
    at = clock()
    for f, _, settled in rows:
        key_id = digest(f["fixture"])
        if settled is None and key_id not in pending:
            kickoff = as_utc(f["fixture"]["kickoff_utc"])
            pending[key_id] = {"fixture": f["fixture"], "markets": {},
                               "verified_finish": False, "artifact_id": meta["artifact_id"],
                               "attempts": 0, "last_attempt_utc": None, "next_attempt_utc": stamp(kickoff),
                               "last_fetch": None, "fetch_attempts": 0}
        if settled is None and pending[key_id]["attempts"] == 0:
            pending[key_id]["markets"].setdefault(f["freeze_sha256"], "FUTURE_FIXTURE")
    return {"schema":"kb3-native-owner-cycle-v1","status":"COMPLETE",
            "model_pin":model,"as_of":stamp(at),"source_artifact_id":meta["artifact_id"],
            "source_host_utc":meta["host_created_at_utc"],"source_scope_fixtures":len(schedules),
            "source_result_observations":len(results),"counters":dict(counters),
            "frozen":len(rows),"settled":sum(s is not None for _,_,s in rows),
            "pending":sum(s is None for _,_,s in rows),"audit":audit,
            "settlement_queue": pending, "settlement_backlog": queue_totals(pending, at),
            "reviews":reviews(ledger,split,clock()),"research_only":True,
            "provider_api_calls":0,"odds":None,"roi":None,"auto_activation":False,
            "bookmaker_compatibility_proven":False}


def safe_error(exc):
    if isinstance(exc, HTTPError):
        return f"GITHUB_HTTP_{exc.code}"
    if isinstance(exc, URLError):
        return "GITHUB_CONNECTION_FAILED"
    if (isinstance(exc, subprocess.CalledProcessError) and isinstance(exc.cmd, (list, tuple))
            and exc.cmd and exc.cmd[0] == "gh"):
        return "GITHUB_CLI_FAILED"
    code=str(exc)
    if isinstance(exc,ValueError) and re.fullmatch(r"[A-Z0-9_]{1,100}",code):
        return code
    return "NATIVE_OWNER_CYCLE_"+type(exc).__name__.upper()


def run(config, *, backfill=False, archive_only=False):
    state=Path(config["state"]).resolve()
    require(not state.is_relative_to(ROOT.resolve()),"NATIVE_STATE_OUTSIDE_REPO_REQUIRED")
    with locked(state):
        paths={k:Path(config[k]).resolve() for k in ("owner_key","private_cohort","cohort_report","a7_report")}
        require(all(not p.is_relative_to(ROOT.resolve()) for p in paths.values()),"OWNER_FILES_OUTSIDE_REPO_REQUIRED")
        missing=[k for k,p in paths.items() if not p.is_file()]
        if missing:
            status={"schema":"kb3-native-owner-cycle-v1","status":"WAITING_FOR_A7_OR_KEY",
                    "missing":missing,"as_of":stamp(),"provider_api_calls":0,"research_only":True}
            if not (state/"latest-report.json").exists():
                atomic(state/"latest-report.json",status)
            atomic(state/"last-attempt.json",status)
            return status
        try:
            code=config["code_sha"]
            require(isinstance(code,str) and re.fullmatch(r"[a-f0-9]{40}",code),"PINNED_CODE_SHA_REQUIRED")
            report=read(paths["a7_report"])
            if config.get("require_existing_ledger"):
                require((state/"models"/digest(report)/"native.sqlite").is_file()
                        and read(state/"latest-report.json")["model_pin"] == digest(report),
                        "EXISTING_PINNED_LEDGER_REQUIRED")
            cohort=read(paths["private_cohort"])
            receipt=read(paths["cohort_report"])
            split=checked_cohort(cohort,receipt)
            require(report["cohort_sha256"]==digest(cohort)
                    and report["split_counts"]=={k:len(v) for k,v in split.items()}
                    and a7_fits_match(report["fits"],evaluate(split)),"A7_REPORT_RECOMPUTE_DRIFT")
            status = cycle(state, report, split, paths["owner_key"], code,
                           None if archive_only else gh_token(),
                           source_loader=latest_cached_source if archive_only else latest_source,
                           backfill=backfill or archive_only)
            status["archive_only"] = archive_only
            atomic(state/"latest-report.json",status)
            atomic(state/"last-attempt.json",{"status":"COMPLETE","as_of":status["as_of"],"provider_api_calls":0})
            return status
        except Exception as exc:
            atomic(state/"last-attempt.json",{"status":"FAILED","reason":safe_error(exc),
                   "as_of":stamp(),"provider_api_calls":0})
            raise



def fresh_step17_report(report, at):
    return (report.get("status") == "COMPLETE" and "settlement_queue" in report
            and not report.get("archive_only")
            and timedelta(0) <= at - as_utc(report["as_of"]) < timedelta(hours=3)
            and timedelta(0) <= at - as_utc(report["source_host_utc"]) < MAX_SOURCE_AGE)


def step17_batch(report, day, at):
    require(fresh_step17_report(report, at), "SETTLEMENT_QUEUE_REQUIRES_FRESH_COMPLETE_SOURCE")
    require(day == at.date(),
            "SETTLEMENT_PRIORITY_DAY_OUT_OF_RANGE")
    return {"schema": SCHEMA, "day": day.isoformat(),
            "source_host_utc": report["source_host_utc"],
            "fixtures": priority_fixtures(report["settlement_queue"], at)[:MAX_IDENTITIES]}


def step17_publication_enabled(config):
    return bool(config.get("step17_publish_with_gh") is True or config.get("step17_secret_token_file"))


def publish_step17_queue(config, report, *, at=None):
    """Publish the current UTC batch from the existing scheduled local worker."""
    token_file = config.get("step17_secret_token_file")
    if not step17_publication_enabled(config) or report["status"] != "COMPLETE":
        return
    at = at if at is not None else now()
    batch = step17_batch(report, at.date(), at)
    state = Path(config["state"]).resolve()
    marker = state / "step17-queue-published.json"
    receipt = {"day": batch["day"], "batch_sha256": digest(batch)}
    if marker.is_file():
        previous = read(marker)
        require(date.fromisoformat(previous["day"]) <= at.date(), "STEP17_PUBLICATION_CLOCK_ROLLBACK")
        if all(previous.get(field) == value for field, value in receipt.items()):
            return
    env = os.environ.copy()
    # Prefer the stored gh session over inherited token overrides in session mode.
    env.pop("GH_TOKEN", None)
    env.pop("GITHUB_TOKEN", None)
    if token_file:
        token_path = Path(token_file).expanduser().resolve()
        require(not token_path.is_relative_to(ROOT.resolve()) and token_path.is_file()
                and (os.name == "nt" or not token_path.stat().st_mode & 0o077),
                "STEP17_QUEUE_REQUIRES_PRIVATE_TOKEN_FILE")
        token = token_path.read_text(encoding="utf-8").strip()
        require(bool(token) and not any(c.isspace() for c in token), "STEP17_QUEUE_TOKEN_INVALID")
        env["GH_TOKEN"] = token
    # gh encrypts stdin for the repository. Neither the batch nor token is logged.
    subprocess.run(["gh", "secret", "set", "KB3_STEP17_SETTLEMENT_BATCH", "--repo", REPO],
                   input=canonical(batch), env=env,
                   capture_output=True, check=True, timeout=30)
    receipt["published_at_utc"] = stamp(now())
    atomic(marker, receipt)
    print(json.dumps({"status": "STEP17_QUEUE_PUBLISHED", "day": batch["day"],
                      "published_at_utc": receipt["published_at_utc"],
                      "fixtures": len(batch["fixtures"])}), flush=True)


def continuity(previous, at, monotonic, complete):
    """Track consecutive successful scheduled cycles in this writer session."""
    if not complete:
        return {"since": None, "last_complete": None, "complete_cycles": 0, "observed_seconds": 0}
    since = previous.get("since")
    if (since is None or not 0 <= monotonic - previous["last_monotonic"] <= 4500
            or not timedelta(0) <= at - as_utc(previous["last_complete"]) <= timedelta(minutes=75)):
        since = stamp(at)
        previous = {"complete_cycles": 0, "first_monotonic": monotonic}
    return {"since": since, "last_complete": stamp(at), "complete_cycles": previous["complete_cycles"] + 1,
            "first_monotonic": previous["first_monotonic"], "last_monotonic": monotonic,
            "observed_seconds": int(monotonic - previous["first_monotonic"])}


def refresh_teams(config, status):
    if not config.get("team_map") or status["status"] != "COMPLETE":
        return
    from scripts.kb3_owner_native_team_map import build
    from scripts.kb3_owner_ui_bundle import private_path
    target = private_path(config["team_map"])
    expected = "LOCAL_VERIFIED_STEP17_RECEIPTS_CACHE:" + str(status["source_artifact_id"])
    if target.is_file():
        try:
            if read(target).get("source") == expected:
                return
        except (ValueError, AttributeError):
            pass
    build(Path(config["state"]), Path(config["owner_key"]), target)


def follow(config):
    state = Path(config["state"]).resolve()
    require(not state.is_relative_to(ROOT.resolve()), "NATIVE_STATE_OUTSIDE_REPO_REQUIRED")
    request_path = state / "settlement-request"
    with locked(state / "worker"):
        evidence_path = state / "worker" / "continuity.json"
        evidence = continuity({}, now(), time.monotonic(), False)
        atomic(evidence_path, evidence)
        next_run = 0.0
        last_start = float("-inf")
        queue_report = None
        published_day = None
        next_publish = 0.0
        while True:
            requested = request_path.is_file()
            tick = time.monotonic()
            scheduled = tick >= next_run
            complete = False
            if scheduled or (requested and tick - last_start >= 60):
                request_path.unlink(missing_ok=True)
                atomic(state / "worker" / "heartbeat.json", {"phase": "RUNNING", "as_of": stamp()})
                last_start = time.monotonic()
                # Preserve the hourly full cycle even under repeated manual requests.
                queue_report = None
                try:
                    status = run(config, backfill=not scheduled)
                    complete = status["status"] == "COMPLETE"
                    print(json.dumps({k: status[k] for k in ("status", "as_of", "provider_api_calls")}),
                          flush=True)
                    if complete:
                        queue_report = status
                        if scheduled:
                            published_day = None
                            next_publish = 0.0
                    try:
                        refresh_teams(config, status)
                    except Exception as exc:
                        print("TEAM_MAP_REFRESH_FAILED", safe_error(exc), file=sys.stderr, flush=True)
                except Exception as exc:
                    print(safe_error(exc), file=sys.stderr, flush=True)
            at = now()
            if (queue_report is not None and step17_publication_enabled(config)
                    and published_day != at.date() and time.monotonic() >= next_publish):
                try:
                    if not fresh_step17_report(queue_report, at):
                        queue_report = None
                        raise ValueError("SETTLEMENT_QUEUE_REQUIRES_FRESH_COMPLETE_SOURCE")
                    publish_step17_queue(config, queue_report, at=at)
                    published_day = at.date()
                except (OSError, ValueError, subprocess.SubprocessError) as exc:
                    complete = False
                    evidence = continuity({}, at, time.monotonic(), False)
                    atomic(evidence_path, evidence)
                    next_publish = time.monotonic() + 60
                    print("STEP17_QUEUE_PUBLISH_FAILED", safe_error(exc), file=sys.stderr, flush=True)
            if scheduled:
                evidence = continuity(evidence, now(), time.monotonic(), complete)
                atomic(evidence_path, evidence)
                next_run = last_start + 3600
            atomic(state / "worker" / "heartbeat.json", {"phase": "IDLE", "as_of": stamp()})
            time.sleep(15)


def inspect_state(config, export_day=None):
    state = Path(config["state"]).resolve()
    require(not state.is_relative_to(ROOT.resolve()), "NATIVE_STATE_OUTSIDE_REPO_REQUIRED")
    from scripts.kb3_owner_native_panel import project

    snapshot = json.loads(project(state))
    if export_day is None:
        marker = state / "step17-queue-published.json"
        status = {"enabled": step17_publication_enabled(config),
                  "published_for_current_utc_day": False}
        if marker.is_file():
            receipt = read(marker)
            day = date.fromisoformat(receipt["day"])
            status.update(last_published_day=day.isoformat(), published_for_current_utc_day=day == now().date(),
                          last_published_at_utc=receipt.get("published_at_utc"))
        return {"step17_publication": status, **{k: snapshot[k] for k in (
            "as_of", "source_host_utc", "last_attempt", "worker", "synchronization_error",
            "archive_only", "frozen", "settled", "pending",
            "settlement_backlog", "freeze_inventory_sha256", "settlement_inventory_sha256",
            "source_artifact_id", "continuity",
        )}}

    report = read(state / "latest-report.json")
    require(report["as_of"] == snapshot["as_of"]
            and (snapshot["last_attempt"] or {}).get("status") == "COMPLETE",
            "SETTLEMENT_QUEUE_REQUIRES_FRESH_COMPLETE_SOURCE")
    return step17_batch(report, date.fromisoformat(export_day), now())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--export-state", type=Path, help="copy stopped writer to a new private directory")
    mode.add_argument("--compare-backfill", nargs=2, metavar=("ORIGINAL_DIRECTORY", "SHA256"),
                      help="compare stopped target with verified immutable transfer before enabling writer")
    mode.add_argument("--verify-state", metavar="SHA256", help="verify imported copy before first use")
    mode.add_argument("--follow", action="store_true", help="existing hourly writer and local queue wake-up")
    mode.add_argument("--backfill", action="store_true", help="settle from the verified archive without new forecasts")
    mode.add_argument("--archive-only", action="store_true", help="backfill from verified local cache without network")
    mode.add_argument("--diagnose", action="store_true", help="read-only local aggregate and immutable row hashes")
    mode.add_argument("--export-step17", metavar="UTC_DATE", help="fixture identities only, pipe to GitHub Actions secret")
    args = parser.parse_args()
    try:
        config = read(args.config)
        if args.compare_backfill:
            from scripts.kb3_native_handoff import compare_backfill
            print(json.dumps(compare_backfill(*args.compare_backfill, config["state"], locked),
                             sort_keys=True))
        elif args.export_state or args.verify_state:
            from scripts.kb3_native_handoff import export_state, verify
            os.umask(0o077)
            result = (export_state(config, args.export_state, locked) if args.export_state
                      else verify(config["state"], args.verify_state))
            if args.verify_state:
                from scripts.kb3_owner_ui_bundle import private_path
                require(digest(read(private_path(config["a7_report"]))) == result["model_pin"],
                        "HANDOFF_A7_DRIFT")
            print(json.dumps(result, sort_keys=True))
        elif args.follow:
            follow(config)
        elif args.diagnose or args.export_step17:
            if args.export_step17:
                require(not sys.stdout.isatty(), "PIPE_PRIVATE_FIXTURE_IDENTITIES")
            print(json.dumps(inspect_state(config, args.export_step17), separators=(",", ":")), flush=True)
        else:
            from scripts.kb3_owner_ui_bundle import private_path
            with locked(private_path(config["state"]) / "worker"):
                report = run(config, backfill=args.backfill, archive_only=args.archive_only)
            fields = ("status", "as_of", "provider_api_calls")
            if (args.backfill or args.archive_only) and report["status"] == "COMPLETE":
                fields += ("frozen", "settled", "pending", "counters", "settlement_backlog")
            print(json.dumps({k: report[k] for k in fields}), flush=True)
    except Exception as exc:
        # Never print decrypted data, tokens, subprocess command output or paths.
        raise SystemExit(safe_error(exc)) from None


if __name__ == "__main__":
    main()
