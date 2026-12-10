"""Local-only bridge from existing encrypted Step17 captures to native P2 research.

No PitchAPI requests, no private keys or plaintext provider records sent to GitHub.
Only SHA-256 commitments are published by the dedicated host workflow.
"""
from __future__ import annotations
from collections import defaultdict
from dataclasses import asdict
from datetime import datetime, timezone, timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
import hashlib, io, json, os, re, subprocess, time, zipfile
from urllib.error import HTTPError

from src.kb3_pit_ledger import as_utc, canonical
from src.kb3_p2_count_research import Observation, digest, fixture_identity, require, checked_fixture
from src.kb3_p2_source_contract import Fixture, HostProof, Source, SCOPES
from src.kb3_pitch_uefa_evidence import restore
from src.kb3_step16_m0_720_calibration import REPO, _gh_json
from src.kb3_xg_forward_research import _read_host_archive

API = "https://api.github.com/repos/"+REPO
SOURCE_WORKFLOW = "kb3-step17-native-xg-eight-daily.yml"
SOURCE_ARTIFACT = "KB3_STEP17_EIGHT_NATIVE_XG_ENCRYPTED_SHADOW"
HOST_WORKFLOW = "kb3-p2-native-commitments.yml"
HOST_ARTIFACT = "KB3_P2_NATIVE_HASH_COMMITMENTS"
HEX = re.compile(r"[a-f0-9]{64}")
SOURCE_MEMBER = re.compile(r"(?:^|/)step17_native_xg_eight/(\d{4}-\d{2}-\d{2})/XG_SOURCE\.enc$")


def now():
    return datetime.now(timezone.utc)


def stamp(t=None):
    return (t or now()).isoformat().replace("+00:00","Z")


def write_once(path, body):
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = canonical(body)
    if path.exists():
        require(path.read_bytes() == raw, "LOCAL_EVIDENCE_CHANGED")
        return
    with NamedTemporaryFile(dir=path.parent, suffix=".tmp", delete=False) as stream:
        temporary = Path(stream.name)
    try:
        with temporary.open("wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        # Publish completed bytes atomically without replacing an immutable receipt.
        try:
            os.link(temporary, path)
        except FileExistsError:
            require(path.read_bytes() == raw, "LOCAL_EVIDENCE_CHANGED")
    finally:
        temporary.unlink(missing_ok=True)


class ProofStore:
    """Trusted owner-local receipt cache, not a substitute for host verification."""
    def __init__(self,path):
        self.path=path
        self.proofs={}
        for p in path.glob("*.json"):
            obj=json.loads(p.read_bytes())
            proof=HostProof(**obj["proof"])
            require(p.stem==digest(proof.reference) and obj["sha256"]==digest(obj["proof"]),
                    "LOCAL_PROOF_CACHE_DRIFT")
            self.proofs[proof.reference]=proof

    def add(self,proof):
        require(isinstance(proof,HostProof) and HEX.fullmatch(proof.payload_sha256),
                "INVALID_HOST_PROOF")
        write_once(self.path/(digest(proof.reference)+".json"),
                   {"proof":asdict(proof),"sha256":digest(asdict(proof))})
        self.proofs[proof.reference]=proof
        return proof

    def get(self,ref):
        return self.proofs.get(ref)

    def for_pin(self,pin,prefix):
        return min((p for p in self.proofs.values() if p.payload_sha256==pin
                    and p.reference.startswith(prefix)),key=lambda p:as_utc(p.created_at_utc),default=None)


def gh_token():
    result=subprocess.run(["gh","auth","token"],capture_output=True,text=True,check=True)
    token=result.stdout.strip()
    require(bool(token),"GITHUB_LOGIN_REQUIRED")
    return token


def runs(token,workflow):
    obj=_gh_json(API+"/actions/workflows/"+workflow+"/runs?branch=main&per_page=30",token)
    return [r for r in obj["workflow_runs"] if r.get("head_branch")=="main"
            and (r.get("head_repository") or {}).get("full_name")==REPO
            and r.get("event")!="pull_request"]


def artifact_id(token,run,name):
    items=_gh_json(API+"/actions/runs/"+str(run["id"])+"/artifacts?per_page=100",token)["artifacts"]
    matches=[a["id"] for a in items if a.get("name")==name and a.get("expired") is False]
    require(len(matches)<=1,"AMBIGUOUS_HOST_ARTIFACT")
    return matches[0] if matches else None


def cached_source(cache, aid):
    meta = json.loads((cache / (str(aid) + ".json")).read_bytes())
    raw = (cache / (str(aid) + ".zip")).read_bytes()
    require(meta["artifact_id"] == aid
            and as_utc(meta["host_created_at_utc"]) <= now()
            and hashlib.sha256(raw).hexdigest() == meta["artifact_sha256"],
            "SOURCE_CACHE_DIGEST_OR_CLOCK_DRIFT")
    return raw, meta


def latest_cached_source(_token, cache):
    entries = []
    for path in cache.glob("*.json"):
        if path.stem.isdecimal() and path.with_suffix(".zip").is_file():
            meta = json.loads(path.read_bytes())
            entries.append((as_utc(meta["host_created_at_utc"]), int(path.stem)))
    require(bool(entries), "NO_VERIFIED_STEP17_SOURCE_IN_CACHE")
    return cached_source(cache, max(entries)[1])


def latest_source(token,cache):
    for run in sorted(runs(token,SOURCE_WORKFLOW),key=lambda r:as_utc(r["created_at"]),reverse=True):
        if run.get("conclusion")!="success":
            continue
        aid=artifact_id(token,run,SOURCE_ARTIFACT)
        if aid is None:
            continue
        path=cache/(str(aid)+".zip")
        meta_path=cache/(str(aid)+".json")
        if path.exists() and meta_path.exists():
            raw, meta = cached_source(cache, aid)
        else:
            t=now()
            raw,meta=_read_host_archive(aid,token,now=t,deadline=t+timedelta(seconds=1),
                                       name=SOURCE_ARTIFACT,limit=256*1024*1024)
            cache.mkdir(parents=True,exist_ok=True)
            tmp=path.with_suffix(".tmp")
            tmp.write_bytes(raw)
            os.replace(tmp,path)
            write_once(meta_path,meta)
        return raw,meta
    raise ValueError("NO_EXISTING_STEP17_SOURCE_ARTIFACT")


def publish(token,pins,store,*,timeout=180):
    """Dispatch a hash-only workflow, then verify actual server ZIP and clock."""
    pins=sorted(set(pins))
    require(pins and len(pins)<=400 and all(HEX.fullmatch(p) for p in pins),
            "INVALID_NATIVE_COMMITMENT_BATCH")
    existing={p:store.for_pin(p,"github-native-commitment:") for p in pins}
    missing=[p for p in pins if existing[p] is None]
    if not missing:
        return existing
    nonce=digest(missing)
    title="KB3 native commitments "+nonce
    def matching():
        return [r for r in runs(token, HOST_WORKFLOW) if r.get("display_title") == title
                and r.get("event") == "workflow_dispatch"
                and (r.get("status") != "completed" or r.get("conclusion") == "success")]

    found = matching()
    recent = now() - timedelta(minutes=3)
    if not any(r.get("status") != "completed" or as_utc(r["created_at"]) >= recent
               or artifact_id(token, r, HOST_ARTIFACT) is not None for r in found):
        env={**os.environ,"GH_TOKEN":token}
        subprocess.run(["gh","workflow","run",HOST_WORKFLOW,"--repo",REPO,"--ref","main","--json"],
                       input=json.dumps({"pins":",".join(missing),"nonce":nonce}),
                       text=True,env=env,capture_output=True,check=True)
    until=time.monotonic()+timeout
    while time.monotonic()<until:
        for run in matching():
            if run.get("status")=="completed":
                aid=artifact_id(token,run,HOST_ARTIFACT)
                if aid is None:
                    continue
                t=now()
                try:
                    raw,meta=_read_host_archive(aid,token,now=t,deadline=t+timedelta(seconds=1),
                                                name=HOST_ARTIFACT,limit=128*1024)
                except HTTPError as exc:
                    expected = f"{API}/actions/artifacts/{aid}"
                    if exc.code == 404 and exc.url == expected:
                        continue
                    raise
                with zipfile.ZipFile(io.BytesIO(raw)) as z:
                    require(z.namelist()==["commitments.json"] and
                            z.read("commitments.json")==canonical(missing),
                            "NATIVE_HOST_COMMITMENT_BYTES_DRIFT")
                for pin in missing:
                    existing[pin]=store.add(HostProof(
                        f"github-native-commitment:{aid}:{pin}",meta["host_created_at_utc"],pin))
                return existing
        time.sleep(5)
    raise ValueError("NATIVE_HOST_WORKFLOW_TIMEOUT")


def source_records(raw,meta,key,store,*,from_day,coverage=None):
    """Restore only the original eight-league capture members; never return raw to host.

    All normalized proofs inherit the *actual* archive upload timestamp, never
    a backdated provider observation or git author timestamp.
    """
    host=as_utc(meta["host_created_at_utc"])
    schedules={}
    results=[]
    if coverage is not None:
        coverage.update(fixtures={}, attempts=defaultdict(list))
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names=z.namelist()
        require(len(names)==len(set(names)),"SOURCE_ZIP_DUPLICATE_MEMBERS")
        selected=sorted((m.group(1),n) for n in names
                        if (m:=SOURCE_MEMBER.search(n)) and m.group(1)>=from_day)
        require(bool(selected),"NO_RECENT_STEP17_ARCHIVE")
        require(len({day for day,_ in selected})==len(selected),"DUPLICATE_STEP17_DAY")
        for day,name in selected:
            manifest=name.removesuffix(".enc")+".manifest.json"
            require(manifest in names and 0<z.getinfo(name).file_size<=80*1024*1024
                    and 0<z.getinfo(manifest).file_size<=1024*1024,"SOURCE_MEMBER_INVALID")
            cipher=z.read(name)
            cipher_sha=hashlib.sha256(cipher).hexdigest()
            with TemporaryDirectory() as tmp:
                p=Path(tmp)/"source.enc"
                q=Path(tmp)/"source.manifest.json"
                p.write_bytes(cipher)
                q.write_bytes(z.read(manifest))
                receipts=restore(p,q,key,include_receipts=True)["receipts"]
            fixtures={}
            latest=day==selected[-1][0]
            for rec in receipts:
                parts=rec["resource"].split(":")
                if len(parts)!=5 or parts[:3]!=["pitchapi","step17xg","fixtures"]:
                    continue
                scope,season=parts[3:]
                require(scope in SCOPES and season in ("2025/2026","2026/2027"),
                        "SOURCE_SCOPE_EXCLUDED")
                observed=as_utc(rec["completed_at_utc"])
                require(observed<=host,"SOURCE_AFTER_HOST")
                for m in rec["payload"]["matches"]:
                    status=m["status"]
                    schedulable = status in ("scheduled", "not_started", "upcoming")
                    if not schedulable and status != "finished" and coverage is None:
                        continue
                    f=Fixture(scope,m["id"],m["home_team"]["id"],m["away_team"]["id"],
                              m["time_utc"],"scheduled" if schedulable else status)
                    checked_fixture(f)
                    require(f.match_id not in fixtures,"SOURCE_FIXTURE_ID_COLLISION")
                    fixtures[f.match_id]=f
                    if coverage is not None and latest:
                        coverage["fixtures"][f.scope, f.match_id] = f
                    if (latest and season=="2026/2027" and f.status=="scheduled"
                            and host-observed<=timedelta(days=2)
                            and host < as_utc(f.kickoff_utc)<=host+timedelta(days=4)):
                        require(m.get("score_home") is None and m.get("score_away") is None,
                                "SOURCE_FUTURE_CONTAINS_RESULT")
                        pin=digest(asdict(f))
                        proof=store.add(HostProof(
                            f"github-xg-artifact:{meta['artifact_id']}:{cipher_sha}:{pin}",
                            meta["host_created_at_utc"],pin))
                        schedules[(f.scope,f.match_id)]=(f,proof)
            explicit_attempts = {r["resource"] for r in receipts
                                 if r["resource"].startswith("pitchapi:step17xg:settlement-attempt:")}
            for rec in receipts:
                parts=rec["resource"].split(":")
                if len(parts)!=4 or parts[:2]!=["pitchapi","step17xg"]:
                    continue
                f=fixtures.get(parts[3])
                if parts[2] == "settlement-attempt" and coverage is not None:
                    attempt = rec["payload"]
                    require(f is not None and f.status == "finished"
                            and attempt.get("status") in ("FETCHED", "SOURCE_ERROR", "RATE_LIMIT")
                            and as_utc(rec["completed_at_utc"]) <= host,
                            "SOURCE_SETTLEMENT_ATTEMPT_INVALID")
                    delay = attempt.get("retry_after_seconds")
                    require(delay is None or (type(delay) is int and delay >= 0),
                            "SOURCE_SETTLEMENT_RETRY_INVALID")
                    coverage["attempts"][digest(fixture_identity(f))].append(
                        {"at": rec["completed_at_utc"], "status": attempt["status"],
                         "retry_after_seconds": delay})
                if parts[2] != "stats":
                    continue
                if f is None or f.status!="finished":
                    continue
                pin=rec["payload_sha256"]
                require(pin==digest(rec["payload"]) and as_utc(rec["completed_at_utc"])<=host,
                        "SOURCE_STATS_HASH_OR_CLOCK_DRIFT")
                if (coverage is not None
                        and "pitchapi:step17xg:settlement-attempt:" + f.match_id not in explicit_attempts):
                    # The normal xG selector also fetches stats. Reuse those
                    # observations and their retry clock for pending markets.
                    coverage["attempts"][digest(fixture_identity(f))].append(
                        {"at": rec["completed_at_utc"], "status": "FETCHED", "retry_after_seconds": None})
                proof=store.add(HostProof(
                    f"github-xg-artifact:{meta['artifact_id']}:{cipher_sha}:{pin}",
                    meta["host_created_at_utc"],pin))
                results.append(Observation(f,Source(rec["payload"],rec["completed_at_utc"],pin,host=proof)))
    return schedules,results
