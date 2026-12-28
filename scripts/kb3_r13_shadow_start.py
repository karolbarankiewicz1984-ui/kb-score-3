"""Owner-operated R13 prospective research; only SHA commitments leave device.
No provider traffic, production integration, odds, scoring, or model fitting.
"""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from math import isclose, isfinite
from pathlib import Path
from statistics import fmean
import fcntl
import json
import re
import time

from scripts import kb3_r13_backfill_once as r
from scripts import kb3_r13_protocol_intake as intake
from scripts import kb3_r13_received_review as received
from scripts.kb3_r13_multileague_preflight import (CANDIDATES, LEAD, INDEX_MAX_AGE,
    MemoryProofs, inspect_league, native_pair_checker, by_fixture)
from src.kb3_p2_count_research import Market, digest, probabilities, fixture_identity
from src.kb3_pit_ledger import as_utc, hexdigest
from src.kb3_p2_source_contract import SCOPES, source_check

NEED = r.need
INPUT_SHA = "98da396be2af91a19c279ed7e5013e37d17d09e315b8f79a3be6cde4e940b1ff"
ORIGIN = "PITCHAPI_MULTILEAGUE_R13_SHADOW"
PERIOD = "NATIVE_ALL_TWO_HALVES"


def now(): return datetime.now(timezone.utc)


def load_input(path):
    raw=path.read_bytes()
    NEED(hexdigest(raw)==INPUT_SHA,"R13_PROTOCOL_INPUT_PIN")
    p=r.read(raw)
    NEED(p["schema"]=="kb3-r13-protocol-inputs-v1" and p["research_only"] is True
         and p["protocol_published"] is False and p["start_utc"] is None
         and all(p[k] is False for k in ("production_changes","training_executed",
            "holdout_scored","fit_or_freeze_executed","protected_eng_test_accessed"))
         and p["new_provider_api_calls"]==0 and set(p["train"])==set(CANDIDATES),
         "R13_PROTOCOL_INPUT_SCOPE")
    for scope, fields in CANDIDATES.items():
        NEED(set(p["train"][scope])=={f for f,_,_ in fields}
             and p["index"]["leagues"][scope]["structurally_complete"] is True,
             "R13_PROTOCOL_INDEX_OR_SCOPE")
        for f,model,size in fields:
            fit=p["train"][scope][f]
            NEED((fit["candidate"],fit["window"],fit["line"],fit["n"])==
                 (model,size,intake.LINES[f],intake.PINS[scope][2]),"R13_PROTOCOL_TRAIN_DRIFT")
    return p


def protocol(p, code_sha, start):
    NEED(re.fullmatch(r"[0-9a-f]{40}",code_sha) is not None,"R13_CODE_PIN")
    return {"schema":"kb3-r13-multileague-shadow-v1","origin":ORIGIN,
            "input_receipt_sha256":INPUT_SHA,"code_sha":code_sha,"start_utc":start.isoformat(),
            "end_utc":(start+timedelta(weeks=16)).isoformat(),
            "review_utc":(start+timedelta(weeks=16,days=7)).isoformat(),
            "train":p["train"],"index_intake":p["index"],"period":PERIOD,
            "index_basis":"HOST_ATTESTED_PROVIDER_ROUND_ROBIN_STRUCTURAL_NOT_INDEPENDENT_OFFICIAL",
            "research_only":True,"bookmaker_compatibility_proven":False,
            "cutoff_hours":2,"maturity_hours":3,"prior_matches":5,
            "minimum_settled_matches_per_market":50,"minimum_utc_weeks_per_market":8,
            "bootstrap_week_replicates":600,"bootstrap_seed":20261218,
            "no_metrics_before_review":True,"no_retrospective_freezes":True,
            "no_automatic_promotion":True,"odds":None,"roi":None}


def forecasts(fit, histories, market):
    """The exact nested-window role-adjusted R05/R11 rate; no fit."""
    roles=fit["role_means"]
    prior=fmean(roles)
    size=fit["window"]
    NEED(len(histories)==2 and all(len(h)==size for h in histories),"R13_FORECAST_WINDOW")
    rates={}
    for n in (5,10,15):
        if n>size: break
        h_for,h_against,a_for,a_against=(fmean(row["for_against"][i] for row in team[-n:])
            for team in histories for i in range(2))
        pooled=((h_for+a_against)/2,(a_for+h_against)/2)
        rates[n]=sum(mu/prior*(n*x+5*prior)/(n+5) for mu,x in zip(roles,pooled)) if prior else 0.0
    out={}
    for name in [fit["candidate"],*fit["controls"]]:
        if name=="empirical":
            p=fit["empirical_over"]
            out[name]={"p_win":p,"p_loss":1-p,"p_push":0.0}
            continue
        family="negative_binomial" if "negative_binomial" in name else "poisson"
        n=0 if name.startswith("static_") else int(name.rsplit("last",1)[1])
        mean=fmean(v for k,v in rates.items() if k<=n) if n else fit["parameters"]["mean"]
        out[name]=probabilities(market,{**fit["parameters"],"mean":mean},family)
    NEED(all(all(isfinite(v) and 0<=v<=1 for v in x.values()) and x["p_push"]==0
             and isclose(sum(x.values()),1,rel_tol=0,abs_tol=1e-12) for x in out.values()),
         "R13_FORECAST_PROBABILITY")
    return out


def predecessor_pair(probe, field, obs, at):
    # Called only after the existing native/supplement checker passed.
    from scripts.kb3_p2_source_value_review import pair
    eligible=[]
    for item in obs:
        if isinstance(item,received.Supplement):
            observed,host=as_utc(item.observed_at_utc),as_utc(item.host_created_at_utc)
            if observed<=host<at:
                value=item.values[field]
                eligible.append(((value["home"],value["away"]),{
                    "kind":item.kind,"observed_at_utc":item.observed_at_utc,
                    "host_created_at_utc":item.host_created_at_utc,
                    "verified_receipt_sha256":received.REPORT_SHA if item.kind=="R13" else r.A7_SHA,
                    "supplement_sha256":digest(asdict(item))}))
            continue
        src=item.source
        if src is None or src.host is None or as_utc(src.observed_at_utc)>=at: continue
        if probe.host(src.host.reference,src.payload_sha256,earliest=as_utc(src.observed_at_utc),latest=at)!=src.host: continue
        data,error=source_check(src,item.fixture,None)
        if error: continue
        market=probe.market(field,"0.5")
        if probe.observed_count(probe.definition(market),market,item,at).status!="PASS": continue
        values,_,_=pair(next(p for p in data["periods"] if p["period"]=="All"),field)
        eligible.append((values,{"kind":"STEP17","observed_at_utc":src.observed_at_utc,
                         "host":asdict(src.host)}))
    NEED(bool(eligible) and len({x[0] for x in eligible})==1,"R13_FORECAST_PAIR_DRIFT")
    return eligible[0][0],[x[1] for x in sorted(eligible,key=lambda v:digest(v[1]))]


def candidate_rows(config, supplements, manifest, proof, at):
    from scripts.kb3_p2_native_host_bridge import cached_source, source_records
    from src.kb3_p2_native_forward import NativeResearch
    NEED("ENG" not in SCOPES,"R13_SOURCE_SCOPE")
    cache=Path(config["state"])/"source-cache"
    proofs=MemoryProofs(); obs=defaultdict(list); latest=None
    for item in supplements: obs[item.fixture.scope].append(item)
    for aid in sorted(int(p.stem) for p in cache.glob("*.json") if p.stem.isascii()
                      and p.stem.isdecimal() and p.with_suffix(".zip").is_file()):
        raw,meta=cached_source(cache,aid); host=as_utc(meta["host_created_at_utc"])
        if host>=at: continue
        coverage={}
        schedules,results=source_records(raw,meta,Path(config["owner_key"]),proofs,
                            from_day="2025-01-01",coverage=coverage)
        NEED(all(s in SCOPES for s,_ in coverage["fixtures"]) and
             all(o.fixture.scope in SCOPES for o in results),"R13_SOURCE_SCOPE")
        for item in results:
            if item.fixture.scope in CANDIDATES: obs[item.fixture.scope].append(item)
        if latest is None or (host,aid)>latest[0]: latest=((host,aid),meta,schedules,coverage)
    NEED(latest is not None and at-latest[0][0]<=INDEX_MAX_AGE,"R13_FRESH_INDEX_REQUIRED")
    _,meta,schedules,coverage=latest
    report=r.read(Path(config["a7_report"]).read_bytes())
    NEED(report.get("cohort_sha256")==r.A7_SHA,"R13_CURRENT_A7_REPORT_PIN")
    probe=NativeResearch(report,report_reference="",resolve_proof=proofs.get)
    checker=received.supplement_checker(probe,native_pair_checker(probe))
    rows_out=[]; summaries={}
    start,end=map(as_utc,(manifest["start_utc"],manifest["end_utc"]))
    NEED(start<=at<end,"R13_OUTSIDE_COHORT")
    for scope in CANDIDATES:
        rows=[f for (s,_),f in coverage["fixtures"].items() if s==scope]
        if not intake.structural_index(rows,scope)["structurally_complete"]:
            summaries[scope]="INDEX_STRUCTURE_BLOCKED";continue
        index_sha=digest([asdict(f) for f in sorted(rows,key=lambda x:(as_utc(x.kickoff_utc),x.match_id))])
        targets=[]
        for (s,_),(f,schedule_proof) in schedules.items():
            kickoff=as_utc(f.kickoff_utc)
            if s==scope and at<kickoff-LEAD and start<=kickoff<end:
                probe.verify_schedule(f,schedule_proof.reference,at);targets.append(f)
        def ready(f,field,model,windows,results):
            history=[]
            for team,window in zip((f.home_id,f.away_id),windows):
                side=[]
                for predecessor in window:
                    counts, sources=predecessor_pair(probe,field,results[by_fixture(predecessor)],at)
                    side.append({"fixture":fixture_identity(predecessor),"for_against":list(counts if team==predecessor.home_id else counts[::-1]),"sources":sources})
                history.append(side)
            fit=manifest["train"][scope][field]
            market=Market(ORIGIN,digest(manifest),field,field,"total",fit["line"],"OVER",PERIOD)
            body={"schema":"kb3-r13-shadow-freeze-v1","fixture":fixture_identity(f),
                  "market":asdict(market),"source_as_of_utc":at.isoformat(),"code_sha":manifest["code_sha"],
                  "protocol_host":asdict(proof),"index":{"artifact_id":meta["artifact_id"],
                     "artifact_sha256":meta["artifact_sha256"],"host_created_at_utc":meta["host_created_at_utc"],"index_sha256":index_sha},
                  "schedule_host":asdict(schedules[(scope,f.match_id)][1]),"history":history,
                  "train_ids_sha256":fit["train_ids_sha256"],"research_only":True,"odds":None,
                  "probabilities":forecasts(fit,history,market)}
            generated=now()
            if generated<as_utc(f.kickoff_utc)-LEAD:
                body["captured_at_utc"]=generated.isoformat()
                rows_out.append(body)
        summaries[scope],_=inspect_league(scope,rows,targets,obs[scope],at=at,check_pair=checker,on_ready=ready)
    return rows_out,summaries


def slot(body):
    return digest([body["fixture"]["scope"],body["fixture"]["match_id"],body["market"]["target"]])


def timely(body, proof):
    return proof.payload_sha256==digest(body) and as_utc(body["captured_at_utc"])<=as_utc(proof.created_at_utc)<as_utc(body["fixture"]["kickoff_utc"])-LEAD


def save_host_archive(token,proof,state):
    # Keep verified host bytes locally beyond the 30-day artifact retention.
    from scripts.kb3_p2_native_host_bridge import _read_host_archive,HOST_ARTIFACT,write_once
    import io, zipfile, os
    aid=int(proof.reference.split(":")[1]); root=state/"host-archives";root.mkdir(exist_ok=True)
    archive=root/f"{aid}.zip"; metadata=root/f"{aid}.json"
    if archive.exists() and metadata.exists():
        raw=archive.read_bytes();meta=r.read(metadata.read_bytes())
        NEED(hexdigest(raw)==meta["artifact_sha256"],"R13_HOST_ARCHIVE_DRIFT")
    else:
        t=now();raw,meta=_read_host_archive(aid,token,now=t,deadline=t+timedelta(seconds=1),name=HOST_ARTIFACT,limit=128*1024)
        if archive.exists(): NEED(archive.read_bytes()==raw,"R13_HOST_ARCHIVE_DRIFT")
        else:
            tmp=archive.with_suffix(".tmp");tmp.write_bytes(raw);os.replace(tmp,archive)
        write_once(metadata,meta)
    NEED(meta["artifact_id"]==aid and as_utc(meta["host_created_at_utc"])==as_utc(proof.created_at_utc),"R13_HOST_ARCHIVE_CLOCK")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        NEED(z.namelist()==["commitments.json"] and proof.payload_sha256 in r.read(z.read("commitments.json")),"R13_HOST_ARCHIVE_PIN")


def main():
    from scripts.kb3_p2_native_host_bridge import ProofStore, gh_token, publish, write_once
    p=ArgumentParser(description=__doc__)
    for arg in ("inputs","config","preflight","reuse","a7-cohort","a7-receipt","received","archive","state"):
        p.add_argument("--"+arg,type=Path,required=True)
    p.add_argument("--code-sha",required=True);p.add_argument("--publish-and-freeze",action="store_true",required=True)
    a=p.parse_args()
    try:
        inputs=load_input(a.inputs)
        raw_cohort=a.a7_cohort.read_bytes();reuse_raw=a.reuse.read_bytes()
        plan=r.prepare_plan(a.preflight.read_bytes(),reuse_raw,raw_cohort)
        received.verify_archive(a.archive,a.received.with_name("r13-predecessors.json.gpg"))
        supplements=received.replay(plan,a.received.read_bytes())+received.a7_reuse(r.read(reuse_raw),r.read(raw_cohort),r.read(a.a7_receipt.read_bytes()))
        NEED(len({x.fixture.match_id for x in supplements})==230,"R13_SUPPLEMENT_SCOPE")
        config=r.read(a.config.read_bytes());a.state.mkdir(mode=0o700,parents=True,exist_ok=True)
        with (a.state/"lock").open("a") as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            store=ProofStore(a.state/"proofs"); token=gh_token(); path=a.state/"protocol.json"
            if path.exists():
                manifest=r.read(path.read_bytes());start=as_utc(manifest["start_utc"])
                NEED(manifest==protocol(inputs,a.code_sha,start),"R13_PROTOCOL_DRIFT")
            else:
                fresh=intake.current_index(config,now())
                NEED(all(x["structurally_complete"] for x in fresh["leagues"].values()),"R13_PROTOCOL_CURRENT_INDEX_INCOMPLETE")
                start=now()+timedelta(minutes=5)
                manifest=protocol(inputs,a.code_sha,start);write_once(path,manifest)
            pin=digest(manifest)
            proof=store.for_pin(pin,"github-native-commitment:")
            if proof is None:
                NEED(now()<start,"R13_PROTOCOL_START_ELAPSED_UNPUBLISHED")
                proof=publish(token,[pin],store)[pin]
            NEED(as_utc(proof.created_at_utc)<start,"R13_PROTOCOL_HOST_LATE")
            save_host_archive(token,proof,a.state)
            print("R13_PROTOCOL_PUBLISHED",pin,"START_UTC",start.isoformat(),"HOST_UTC",proof.created_at_utc,flush=True)
            while now()<start: time.sleep(max(0,min(5,(start-now()).total_seconds())))
            at=now();rows,summaries=candidate_rows(config,supplements,manifest,proof,at)
            for scope,v in summaries.items():
                print(scope, v if isinstance(v,str) else {k:x["complete_visible_windows"] for k,x in v["candidate_windows"].items()},flush=True)
            pending=a.state/"pending";final=a.state/"frozen"
            for row in rows:
                key=slot(row);dst=pending/(key+".json")
                if not dst.exists() and not (final/dst.name).exists() and now()<as_utc(row["fixture"]["kickoff_utc"])-LEAD:
                    write_once(dst,row)
            batch={}
            for f in sorted(pending.glob("*.json")):
                if (final/f.name).exists():continue
                row=r.read(f.read_bytes())
                NEED(f.stem==slot(row) and row["code_sha"]==a.code_sha and row["protocol_host"]==asdict(proof)
                     and row["market"]["market_version"]==pin,"R13_PENDING_DRIFT")
                old_proof=store.for_pin(digest(row),"github-native-commitment:")
                if old_proof is not None and timely(row,old_proof):
                    save_host_archive(token,old_proof,a.state)
                    write_once(final/f.name,{"snapshot":row,"host":asdict(old_proof),"snapshot_sha256":digest(row)})
                elif now()<as_utc(row["fixture"]["kickoff_utc"])-LEAD:
                    batch[digest(row)]=(f,row)
            counts=Counter()
            for i in range(0,len(batch),400):
                pins=list(batch)[i:i+400];receipts=publish(token,pins,store)
                for pin2 in pins:
                    f,row=batch[pin2];attestation=receipts[pin2]
                    if not timely(row,attestation):continue
                    save_host_archive(token,attestation,a.state)
                    write_once(final/f.name,{"snapshot":row,"host":asdict(attestation),"snapshot_sha256":pin2})
                    counts[row["fixture"]["scope"]]+=1
            print("R13_FROZEN_NEW",dict(counts),"TOTAL_MARKET_ROWS",len(list(final.glob("*.json"))))
            print("R13_SHADOW_FREEZE_COMPLETE" if any(final.glob("*.json")) else "R13_SHADOW_NO_TIMELY_FREEZES", "NO_PROVIDER_CALLS", "NO_PRODUCTION_CHANGES")
    except Exception as exc:
        code=str(exc)
        raise SystemExit(code if isinstance(exc,ValueError) and re.fullmatch(r"[A-Z0-9_]{1,100}",code) else "R13_SHADOW_STOPPED") from None

if __name__=="__main__": main()
