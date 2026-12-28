"""Owner-local R13 cycle: validate freezes, reuse existing host stats, append settlements.
Optional next freeze uses the unchanged protocol-pinned engine. No provider requests.
"""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from dataclasses import asdict
from datetime import timedelta
from pathlib import Path
import fcntl
import json
import os
import re
import shutil
import tempfile
import zipfile

from scripts import kb3_r13_shadow_start as shadow
from scripts import kb3_r13_backfill_once as r
from scripts import kb3_r13_received_review as received
from scripts.kb3_r13_multileague_preflight import CANDIDATES, MemoryProofs, native_pair_checker, by_fixture, LEAD
from src.kb3_p2_count_research import Market, checked_fixture, digest, fixture_identity
from src.kb3_p2_source_contract import Fixture, HostProof, SCOPES
from src.kb3_pit_ledger import as_utc, hexdigest

NEED=r.need
PROTOCOL_SHA="4d2d8cbd932591b21059e48af3301858ca3a75d9bdf6ce822306dc17387319d8"
FORECAST_CODE="b2445f21a5bdbf63a5b24a5b0751ebe84bb0d5d1"
MATURITY=timedelta(hours=3)


def archive_proof(state, proof, store):
    m=re.fullmatch(r"github-native-commitment:([1-9][0-9]*):([0-9a-f]{64})",proof.reference)
    NEED(m is not None and m[2]==proof.payload_sha256 and store.get(proof.reference)==proof,"R13_CYCLE_PROOF_REFERENCE")
    aid=int(m[1]);root=state/"host-archives"
    raw=(root/f"{aid}.zip").read_bytes();meta=r.read((root/f"{aid}.json").read_bytes())
    NEED(meta["artifact_id"]==aid and meta["artifact_sha256"]==hexdigest(raw)
         and as_utc(meta["host_created_at_utc"])==as_utc(proof.created_at_utc),"R13_CYCLE_HOST_ARCHIVE_DRIFT")
    with zipfile.ZipFile(root/f"{aid}.zip") as z:
        NEED(z.namelist()==["commitments.json"] and proof.payload_sha256 in r.read(z.read("commitments.json")),"R13_CYCLE_HOST_PIN")
    return proof


def verified_protocol(state, inputs, store):
    manifest=r.read((state/"protocol.json").read_bytes());pin=digest(manifest)
    NEED(pin==PROTOCOL_SHA and manifest==shadow.protocol(inputs,FORECAST_CODE,as_utc(manifest["start_utc"])),"R13_CYCLE_PROTOCOL_DRIFT")
    proof=store.for_pin(pin,"github-native-commitment:")
    NEED(proof is not None and as_utc(proof.created_at_utc)<as_utc(manifest["start_utc"]),"R13_CYCLE_PROTOCOL_HOST")
    return manifest,archive_proof(state,proof,store)


def check_snapshot(body, key, manifest, proof):
    NEED(body["schema"]=="kb3-r13-shadow-freeze-v1" and body["research_only"] is True
         and body["odds"] is None and body["code_sha"]==manifest["code_sha"]
         and body["protocol_host"]==asdict(proof) and key==shadow.slot(body),"R13_CYCLE_SNAPSHOT_SCOPE")
    fixture=Fixture(**body["fixture"],status="scheduled");checked_fixture(fixture)
    scope=fixture.scope;field=body["market"]["target"]
    NEED(scope in CANDIDATES and field in manifest["train"][scope],"R13_CYCLE_MARKET_SCOPE")
    fit=manifest["train"][scope][field]
    market=Market(shadow.ORIGIN,digest(manifest),field,field,"total",fit["line"],"OVER",shadow.PERIOD)
    NEED(body["market"]==asdict(market) and body["train_ids_sha256"]==fit["train_ids_sha256"],"R13_CYCLE_MARKET_DRIFT")
    start,end=map(as_utc,(manifest["start_utc"],manifest["end_utc"]))
    source_at,captured,kickoff=map(as_utc,(body["source_as_of_utc"],body["captured_at_utc"],fixture.kickoff_utc))
    NEED(start<=source_at<=captured<kickoff-LEAD and start<=kickoff<end,"R13_CYCLE_CAPTURE_CLOCK")
    NEED(as_utc(body["index"]["host_created_at_utc"])<source_at
         and as_utc(body["schedule_host"]["created_at_utc"])<source_at,"R13_CYCLE_SOURCE_CLOCK")
    NEED(len(body["history"])==2,"R13_CYCLE_HISTORY")
    for team,history in zip((fixture.home_id,fixture.away_id),body["history"]):
        previous=None;seen=set()
        for item in history:
            f=Fixture(**item["fixture"],status="finished");checked_fixture(f)
            t=as_utc(f.kickoff_utc)
            NEED(f.scope==scope and team in (f.home_id,f.away_id) and f.match_id not in seen and f.match_id!=fixture.match_id
                 and (previous is None or t>previous) and t+MATURITY<source_at
                 and len(item["for_against"])==2 and all(type(v) is int and v>=0 for v in item["for_against"])
                 and bool(item["sources"]),"R13_CYCLE_HISTORY")
            previous=t;seen.add(f.match_id)
    NEED(body["probabilities"]==shadow.forecasts(fit,body["history"],market),"R13_CYCLE_FORECAST_DRIFT")
    return fixture,market


def audit_frozen(state,manifest,proof,store):
    out={}
    for path in sorted((state/"frozen").glob("*.json")):
        row=r.read(path.read_bytes());body=row["snapshot"];attestation=HostProof(**row["host"])
        check_snapshot(body,path.stem,manifest,proof)
        NEED(row["snapshot_sha256"]==digest(body) and shadow.timely(body,attestation),"R13_CYCLE_FREEZE_ATTESTATION")
        archive_proof(state,attestation,store)
        out[path.stem]=row
    NEED(bool(out),"R13_CYCLE_NO_FROZEN_ROWS")
    return out


def copy_verified_cache(source,dest):
    """Retain original archive pairs without writing to the operational cache."""
    from scripts.kb3_p2_native_host_bridge import cached_source
    dest.mkdir(mode=0o700,parents=True,exist_ok=True)
    copied=0
    for p in sorted(source.glob("*.json")):
        if not (p.stem.isascii() and p.stem.isdecimal() and p.with_suffix(".zip").is_file()):continue
        raw,meta=cached_source(source,int(p.stem))
        for old in (p.with_suffix(".zip"),p):
            new=dest/old.name
            if new.exists():
                NEED(new.read_bytes()==old.read_bytes(),"R13_CYCLE_CACHE_DRIFT");continue
            # Cache artifacts are immutable; hard links preserve them past cleanup.
            # Cross-filesystem fallback is atomic and never replaces an existing pair.
            try: os.link(old,new)
            except OSError:
                with tempfile.NamedTemporaryFile(dir=dest,delete=False) as tmp:
                    temp=Path(tmp.name)
                try:
                    shutil.copyfile(old,temp);os.link(temp,new)
                finally:temp.unlink(missing_ok=True)
        cached_source(dest,int(p.stem));copied+=1
    return copied


def load_observations(config, at):
    from scripts.kb3_p2_native_host_bridge import cached_source, source_records
    from src.kb3_p2_native_forward import NativeResearch
    NEED("ENG" not in SCOPES,"R13_CYCLE_SOURCE_SCOPE")
    cache=Path(config["state"])/"source-cache"
    proofs=MemoryProofs();results=defaultdict(list);latest=None
    for aid in sorted(int(p.stem) for p in cache.glob("*.json") if p.stem.isascii() and p.stem.isdecimal() and p.with_suffix(".zip").is_file()):
        raw,meta=cached_source(cache,aid);host=as_utc(meta["host_created_at_utc"])
        if host>=at:continue
        coverage={};_,rows=source_records(raw,meta,Path(config["owner_key"]),proofs,from_day="2025-01-01",coverage=coverage)
        NEED(all(s in SCOPES for s,_ in coverage["fixtures"]) and all(o.fixture.scope in SCOPES for o in rows),"R13_CYCLE_SOURCE_SCOPE")
        for o in rows:
            if o.fixture.scope in CANDIDATES:results[(o.fixture.scope,o.fixture.match_id)].append(o)
        if latest is None or (host,aid)>latest[0]:latest=((host,aid),coverage["fixtures"])
    NEED(latest is not None,"R13_CYCLE_NO_SOURCE_ARCHIVE")
    report=r.read(Path(config["a7_report"]).read_bytes())
    NEED(report.get("cohort_sha256")==r.A7_SHA,"R13_CYCLE_A7_REPORT_PIN")
    return NativeResearch(report,report_reference="",resolve_proof=proofs.get),results,latest[1],latest[0][0]


def resolve_result(snapshot, observations, current, probe, at, review):
    f=Fixture(**snapshot["fixture"],status="scheduled");field=snapshot["market"]["target"]
    maturity=as_utc(f.kickoff_utc)+MATURITY
    if at<=maturity:return None,"NOT_MATURE"
    if current is not None and by_fixture(f)!=by_fixture(current):return None,"IDENTITY_OR_KICKOFF_CHANGED"
    if any(by_fixture(f)!=by_fixture(o.fixture) for o in observations):return None,"IDENTITY_OR_KICKOFF_CHANGED"
    if not observations:return None,"MISSING_RESULT_IN_CACHE"
    # Final cutoff is independent of when owner runs the cycle; never use results after review deadline.
    cutoff=min(at,review)
    if cutoff<=maturity:return None,"RESULT_OUTSIDE_REVIEW_WINDOW"
    eligible=[o for o in observations if o.fixture.status=="finished" and o.source is not None and o.source.host is not None
              and maturity<=as_utc(o.source.observed_at_utc)<=as_utc(o.source.host.created_at_utc)<cutoff]
    if not eligible:return None,"NO_MATURE_ATTESTED_RESULT"
    if current is not None and current.status!="finished":return None,"CURRENT_STATUS_CONFLICT"
    reason=native_pair_checker(probe)(field,eligible,cutoff)
    if reason:return None,"RESULT_"+reason
    pair,sources=shadow.predecessor_pair(probe,field,eligible,cutoff)
    NEED(all(type(n) is int and n>=0 for n in pair),"R13_CYCLE_RESULT_COUNT")
    total=sum(pair);line=float(snapshot["market"]["line"])
    NEED(line%1==.5,"R13_CYCLE_RESULT_LINE")
    return {"counts":{"home":pair[0],"away":pair[1]},"total":total,
            "outcome":"WIN" if total>line else "LOSS","source_evidence":sources},None


def reconcile(state, frozen, manifest, observations, current, probe, at, write_once):
    settled=state/"settled";counts=Counter();by_market=defaultdict(Counter);missing=set();new=0
    review=as_utc(manifest["review_utc"])
    NEED(all(p.stem in frozen for p in settled.glob("*.json")),"R13_CYCLE_ORPHAN_SETTLEMENT")
    for key,row in frozen.items():
        body=row["snapshot"];f=body["fixture"];k=(f["scope"],f["match_id"]);market=(k[0],body["market"]["target"])
        out,reason=resolve_result(body,observations.get(k,[]),current.get(k),probe,at,review)
        path=settled/(key+".json")
        if path.exists():
            obj=r.read(path.read_bytes());saved=obj["body"]
            NEED(obj["sha256"]==digest(saved) and saved["schema"]=="kb3-r13-shadow-settlement-v1"
                 and saved["research_only"] is True and as_utc(saved["settled_at_utc"])<=at
                 and saved["snapshot_sha256"]==row["snapshot_sha256"]
                 and saved["protocol_sha256"]==digest(manifest) and saved["fixture"]==f and saved["market"]==body["market"],"R13_CYCLE_SETTLEMENT_DRIFT")
            if (out is None or any(saved[x]!=out[x] for x in ("counts","total","outcome"))
                    or not {digest(x) for x in saved["source_evidence"]}<={digest(x) for x in out["source_evidence"]}):
                status="SETTLED_REVIEW_REQUIRED"
            else:status="SETTLED"
        elif out is not None:
            saved={"schema":"kb3-r13-shadow-settlement-v1","protocol_sha256":digest(manifest),"snapshot_sha256":row["snapshot_sha256"],
                   "fixture":f,"market":body["market"],"settled_at_utc":at.isoformat(),"research_only":True,**out}
            write_once(path,{"body":saved,"sha256":digest(saved)});status="SETTLED";new+=1
        else:
            status=reason
            if reason=="MISSING_RESULT_IN_CACHE":missing.add(k)
        counts[status]+=1;by_market[market][status]+=1
    return counts,by_market,missing,new


def publish_next(state,config,manifest,proof,inputs,supplements,store,token):
    from scripts.kb3_p2_native_host_bridge import publish,write_once
    at=shadow.now();pending=state/"pending";final=state/"frozen"
    if at<as_utc(manifest["end_utc"]):
        try:rows,_=shadow.candidate_rows(config,supplements,manifest,proof,at)
        except ValueError as exc:
            if str(exc)!="R13_FRESH_INDEX_REQUIRED":raise
            rows=[];print("R13_NEXT_FREEZE_DEFERRED_STALE_INDEX",flush=True)
        for body in rows:
            key=shadow.slot(body);check_snapshot(body,key,manifest,proof)
            if not (final/(key+".json")).exists() and not (pending/(key+".json")).exists() and shadow.now()<as_utc(body["fixture"]["kickoff_utc"])-LEAD:
                write_once(pending/(key+".json"),body)
    batch={};new=0
    for path in sorted(pending.glob("*.json")):
        if (final/path.name).exists():continue
        body=r.read(path.read_bytes());check_snapshot(body,path.stem,manifest,proof);pin=digest(body)
        receipt=store.for_pin(pin,"github-native-commitment:")
        if receipt is not None and shadow.timely(body,receipt):
            shadow.save_host_archive(token,receipt,state);write_once(final/path.name,{"snapshot":body,"host":asdict(receipt),"snapshot_sha256":pin});new+=1
        elif shadow.now()<as_utc(body["fixture"]["kickoff_utc"])-LEAD and shadow.now()<as_utc(manifest["end_utc"]):batch[pin]=(path,body)
    for i in range(0,len(batch),400):
        pins=[p for p in list(batch)[i:i+400] if shadow.now()<as_utc(batch[p][1]["fixture"]["kickoff_utc"])-LEAD]
        if not pins:continue
        for pin,attestation in publish(token,pins,store).items():
            path,body=batch[pin]
            if shadow.timely(body,attestation):
                shadow.save_host_archive(token,attestation,state);write_once(final/path.name,{"snapshot":body,"host":asdict(attestation),"snapshot_sha256":pin});new+=1
    return new


def main():
    from scripts.kb3_p2_native_host_bridge import ProofStore,gh_token,latest_source,write_once
    p=ArgumentParser(description=__doc__)
    for arg in ("inputs","config","state","preflight","reuse","a7-cohort","a7-receipt","received","archive"):
        p.add_argument("--"+arg,type=Path,required=True)
    p.add_argument("--refresh-existing",action="store_true");p.add_argument("--publish-next",action="store_true")
    a=p.parse_args()
    try:
        NEED(a.state.is_dir(),"R13_CYCLE_STATE_REQUIRED")
        with (a.state/"lock").open("a") as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            store=ProofStore(a.state/"proofs");inputs=shadow.load_input(a.inputs)
            manifest,proof=verified_protocol(a.state,inputs,store)
            frozen=audit_frozen(a.state,manifest,proof,store)
            print("R13_FROZEN_VERIFIED",len(frozen),"MATCHES",len({(v['snapshot']['fixture']['scope'],v['snapshot']['fixture']['match_id']) for v in frozen.values()}),flush=True)
            config=r.read(a.config.read_bytes());cache=a.state/"source-cache"
            count=copy_verified_cache(Path(config["state"])/"source-cache",cache)
            # Only the existing GitHub Step17 encrypted archive. No dispatch of the provider workflow.
            token=gh_token() if a.refresh_existing or a.publish_next else None
            if a.refresh_existing:
                try:
                    _,meta=latest_source(token,cache);print("R13_EXISTING_SOURCE_REFRESHED",meta["artifact_id"],meta["host_created_at_utc"],flush=True)
                except ValueError as exc:
                    if str(exc)!="NO_EXISTING_STEP17_SOURCE_ARTIFACT":raise
                    print("R13_EXISTING_SOURCE_NOT_AVAILABLE_USING_CACHE",flush=True)
            isolated={**config,"state":str(a.state)}
            at=shadow.now();probe,obs,current,host=load_observations(isolated,at)
            counts,markets,missing,new=reconcile(a.state,frozen,manifest,obs,current,probe,at,write_once)
            print("R13_SOURCE_INDEX_HOST",host.isoformat(),"CACHED_ARCHIVES",count,flush=True)
            for k,v in sorted(markets.items()):print(*k,dict(v),flush=True)
            print("R13_SETTLEMENT_NEW",new,"STATUS",dict(counts),"DISTINCT_MATURE_MISSING",len(missing),flush=True)
            n=0
            if a.publish_next:
                raw=a.a7_cohort.read_bytes();reuse=a.reuse.read_bytes();plan=r.prepare_plan(a.preflight.read_bytes(),reuse,raw)
                received.verify_archive(a.archive,a.received.with_name("r13-predecessors.json.gpg"))
                supplements=received.replay(plan,a.received.read_bytes())+received.a7_reuse(r.read(reuse),r.read(raw),r.read(a.a7_receipt.read_bytes()))
                NEED(len({x.fixture.match_id for x in supplements})==230,"R13_CYCLE_SUPPLEMENT_SCOPE")
                n=publish_next(a.state,isolated,manifest,proof,inputs,supplements,store,token)
            print("R13_FROZEN_NEW",n,"TOTAL_MARKET_ROWS",len(list((a.state/"frozen").glob("*.json"))),flush=True)
            print("R13_CYCLE_READY NO_PROVIDER_CALLS NO_METRICS NO_PRODUCTION_CHANGES",flush=True)
    except Exception as exc:
        code=str(exc);raise SystemExit(code if isinstance(exc,ValueError) and re.fullmatch(r"[A-Z0-9_]{1,100}",code) else "R13_CYCLE_STOPPED") from None

if __name__=="__main__":main()
