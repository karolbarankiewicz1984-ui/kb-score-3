"""Read-only daily Step17 availability check. No provider calls or dispatch."""
import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import re
import subprocess

WORKFLOW = "kb3-step17-native-xg-eight-daily.yml"
ARTIFACT = "KB3_STEP17_EIGHT_NATIVE_XG_ENCRYPTED_SHADOW"
SCHEMA = "kb3-step17-native-xg-eight-asof-shadow-v1"
SCOPES = {"ESP","ITA","GER","FRA","NED","BEL","TUR","POL"}
HEX = re.compile(r"[a-f0-9]{64}")

def utc(value):
    dt = datetime.fromisoformat(value.replace("Z","+00:00"))
    if dt.tzinfo is None:
        raise ValueError("CLOCK_WITHOUT_OFFSET")
    return dt.astimezone(timezone.utc)

def source_runs_today(now, runs):
    return [run for run in runs if run.get("head_branch") == "main"
            and run.get("event") in ("schedule", "workflow_dispatch")
            and utc(run["created_at"]).date() == now.date()
            and utc(run["created_at"]) <= now]

def check(now, workflow_state, runs, artifacts, directory):
    day=now.date()
    def result(status, **extra):
        return {"schema":"kb3-step17-watchdog-v1","day_utc":day.isoformat(),
                "checked_at_utc":now.isoformat(),"status":status,
                "provider_api_calls":0,"dispatch_performed":False,**extra}
    if workflow_state!="active":
        return result("WORKFLOW_NOT_ACTIVE")
    if len(runs)>=100:
        return result("RUN_LIST_TRUNCATED")
    today=source_runs_today(now, runs)
    active=[r for r in today if r["status"]!="completed"]
    completed=[r for r in today if r["status"]=="completed" and r["conclusion"]=="success"]
    if not today:
        return result("MISSING_RUN")
    if not completed:
        return result("RUN_ACTIVE" if active else "NO_SUCCESSFUL_RUN")
    try:
        raw=(directory/"XG_READINESS_RECEIPT.json").read_bytes()
        manifest=json.loads((directory/"XG_SOURCE.manifest.json").read_bytes())
        receipt=json.loads(raw)
        observed=utc(receipt["observed_at_utc"])
        sha=receipt["encrypted_source_sha256"]
        calls=receipt["network_calls"]
        cipher=directory/"XG_SOURCE.enc"
        if not (receipt["schema"]==SCHEMA and observed.date()==day and observed<=now
                and type(calls) is int and 0<calls<=33 and receipt["hard_limit_calls"]==33
                and set(receipt["leagues"]) in (SCOPES,SCOPES-{"TUR"})
                and receipt["original_m0_modified"] is False
                and receipt["protected_premier_league_TEST_2026_27_requested"] is False
                and HEX.fullmatch(sha) and manifest["ciphertext_sha256"]==sha
                and 0<cipher.stat().st_size<=80*1024*1024
                and hashlib.sha256(cipher.read_bytes()).hexdigest()==sha):
            raise ValueError("RECEIPT_OR_CIPHERTEXT_INVALID")
    except (OSError,ValueError,TypeError,KeyError):
        return result("RECEIPT_MISSING_OR_INVALID")
    for run in sorted(completed,key=lambda r:r["created_at"],reverse=True):
        if utc(run["created_at"]) > observed:
            continue
        candidates=artifacts.get(run["id"],[])
        if len(candidates)>=100:
            return result("ARTIFACT_LIST_TRUNCATED")
        found=[a for a in candidates if a.get("name")==ARTIFACT and a.get("expired") is False
               and isinstance(a.get("digest"),str) and re.fullmatch(r"sha256:[a-f0-9]{64}",a["digest"])
               and observed<=utc(a["created_at"])<=now and utc(a["created_at"]).date()==day]
        if len(found)>1:
            return result("AMBIGUOUS_ARTIFACT")
        if found:
            return result("SOURCE_AVAILABLE",run_id=run["id"],artifact_id=found[0]["id"],
                          source_host_utc=found[0]["created_at"],capture_calls=calls,
                          archive_bytes_verified=False)
    return result("NO_FRESH_SUCCESS_ARTIFACT")

def api(path):
    return json.loads(subprocess.run(["gh","api",path],check=True,capture_output=True,text=True).stdout)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo",required=True)
    p.add_argument("--root",type=Path,default=Path("."))
    args=p.parse_args()
    now=datetime.now(timezone.utc)
    prefix="repos/"+args.repo+"/actions/"
    try:
        state=api(prefix+"workflows/"+WORKFLOW)["state"]
        obj=api(prefix+"workflows/"+WORKFLOW+"/runs?branch=main&created="+now.date().isoformat()+"&per_page=100")
        runs=obj["workflow_runs"]
        if obj["total_count"]>len(runs):
            raise ValueError("RUN_LIST_TRUNCATED")
        arts={}
        for r in source_runs_today(now, runs):
            if r["status"]=="completed" and r["conclusion"]=="success":
                a=api(prefix+"runs/"+str(r["id"])+"/artifacts?per_page=100")
                if a["total_count"]>len(a["artifacts"]):
                    raise ValueError("ARTIFACT_LIST_TRUNCATED")
                arts[r["id"]]=a["artifacts"]
        result=check(now,state,runs,arts,args.root/"data/pit_sidecar/step17_native_xg_eight"/now.date().isoformat())
    except (OSError,ValueError,TypeError,KeyError,subprocess.CalledProcessError):
        result={"schema":"kb3-step17-watchdog-v1","day_utc":now.date().isoformat(),
                "status":"CHECK_FAILED","provider_api_calls":0,"dispatch_performed":False}
    print(json.dumps(result,sort_keys=True))
    return 0 if result["status"]=="SOURCE_AVAILABLE" else 1

if __name__=="__main__":
    raise SystemExit(main())
