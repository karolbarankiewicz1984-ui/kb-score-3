"""Step17 availability, daily capture reservation and opt-in recovery."""
import argparse
import hashlib
import json
from datetime import datetime, time, timezone
import os
from pathlib import Path
import re
import subprocess

WORKFLOW = "kb3-step17-native-xg-eight-daily.yml"
ARTIFACT = "KB3_STEP17_EIGHT_NATIVE_XG_ENCRYPTED_SHADOW"
SCHEMA = "kb3-step17-native-xg-eight-asof-shadow-v1"
SCOPES = {"ESP","ITA","GER","FRA","NED","BEL","TUR","POL"}
HEX = re.compile(r"[a-f0-9]{64}")
SOURCE_DIR = Path("data/pit_sidecar/step17_native_xg_eight")
RECOVERY_FROM = time(8, 15)
SCHEDULED_AT = time(6, 41)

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
        return result("WAITING_FOR_SCHEDULE" if now.time() < SCHEDULED_AT else "MISSING_RUN")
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
            priority = receipt.get("settlement_priority", {}).get("outcomes", {})
            no_new = receipt.get("new_shots_stats_xg_verified") == 0 and priority.get("FETCHED", 0) == 0
            return result("NO_NEW_DATA" if no_new else "SOURCE_AVAILABLE",
                          delayed=utc(run["created_at"]).time() >= RECOVERY_FROM,
                          run_id=run["id"],artifact_id=found[0]["id"],
                          source_host_utc=found[0]["created_at"],capture_calls=calls,
                          archive_bytes_verified=False)
    return result("NO_FRESH_SUCCESS_ARTIFACT")

def api(path, *args):
    raw = subprocess.run(["gh", "api", path, *args], check=True, capture_output=True,
                         text=True, timeout=30).stdout
    return json.loads(raw) if raw else None


def has_receipt(root, day):
    return (root / SOURCE_DIR / day / "XG_READINESS_RECEIPT.json").exists()


def reservation_ref(day):
    return "refs/tags/kb3-step17-attempt-" + day


def today_runs(repo, day):
    obj = api(f"repos/{repo}/actions/workflows/{WORKFLOW}/runs?branch=main&created={day}&per_page=100")
    runs = obj["workflow_runs"]
    if obj["total_count"] > len(runs) or len(runs) >= 100:
        raise ValueError("RUN_LIST_TRUNCATED")
    return runs


def recovery_decision(now, *, approval, budget, state, runs, receipt, reserved):
    if approval != now.date().isoformat() or budget != "33":
        return "RECOVERY_BUDGET_NOT_APPROVED"
    if now.time() < RECOVERY_FROM:
        return "RECOVERY_GRACE_PERIOD"
    if state != "active" or len(runs) >= 100:
        return "RECOVERY_SOURCE_UNVERIFIED"
    if receipt or reserved or source_runs_today(now, runs):
        return "RECOVERY_PRIOR_RUN_OR_RESERVATION"
    return "RECOVERY_ELIGIBLE"


def recover(repo, root, now, approval, budget):
    day = now.date().isoformat()
    if approval != day or budget != "33":
        return "RECOVERY_BUDGET_NOT_APPROVED"
    prefix = f"repos/{repo}/"
    state = api(prefix + f"actions/workflows/{WORKFLOW}")["state"]
    refs = api(prefix + "git/matching-refs/" + reservation_ref(day).removeprefix("refs/"))
    reason = recovery_decision(now, approval=approval, budget=budget, state=state,
                               runs=today_runs(repo, day), receipt=has_receipt(root, day),
                               reserved=any(r["ref"] == reservation_ref(day) for r in refs))
    if reason == "RECOVERY_ELIGIBLE":
        api(prefix + f"actions/workflows/{WORKFLOW}/dispatches", "--method", "POST",
            "-f", "ref=main", "-f", f"inputs[recovery_day]={day}")
        return "RECOVERY_DISPATCHED"
    return reason


def reserve(repo, root, now, run_id, sha, recovery_day, approval, budget):
    day = now.date().isoformat()
    if recovery_day and (recovery_day != day or recovery_day != approval or budget != "33"):
        raise ValueError("RECOVERY_BUDGET_NOT_APPROVED")
    if has_receipt(root, day):
        return False
    current = api(f"repos/{repo}/actions/runs/{run_id}")
    if utc(current["created_at"]).date() != now.date():
        raise ValueError("SOURCE_RUN_CROSSED_UTC_DAY")
    if any((utc(run["created_at"]), run["id"]) < (utc(current["created_at"]), current["id"])
           for run in source_runs_today(now, today_runs(repo, day))):
        return False
    # GitHub creates refs atomically. Never release the reservation if capture
    # fails: the job can have spent some calls before producing a receipt.
    api(f"repos/{repo}/git/refs", "--method", "POST",
        "-f", "ref=" + reservation_ref(day), "-f", "sha=" + sha)
    return True

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo",required=True)
    p.add_argument("--root",type=Path,default=Path("."))
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--recover", action="store_true")
    mode.add_argument("--reserve", action="store_true")
    args=p.parse_args()
    now=datetime.now(timezone.utc)
    prefix="repos/"+args.repo+"/actions/"
    if args.recover or args.reserve:
        approval = os.getenv("KB3_STEP17_RECOVERY_APPROVAL_UTC", "")
        budget = os.getenv("KB3_STEP17_SETTLEMENT_CALL_BUDGET", "")
        if args.recover:
            print(recover(args.repo, args.root, now, approval, budget))
        else:
            sha = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
            admitted = reserve(args.repo, args.root, now, os.environ["GITHUB_RUN_ID"],
                               sha, os.getenv("KB3_STEP17_RECOVERY_DAY", ""), approval, budget)
            print(f"day={now.date().isoformat()}")
            print("admitted=true" if admitted else "admitted=false")
        return 0
    try:
        state=api(prefix+"workflows/"+WORKFLOW)["state"]
        runs=today_runs(args.repo, now.date().isoformat())
        arts={}
        for r in source_runs_today(now, runs):
            if r["status"]=="completed" and r["conclusion"]=="success":
                a=api(prefix+"runs/"+str(r["id"])+"/artifacts?per_page=100")
                if a["total_count"]>len(a["artifacts"]):
                    raise ValueError("ARTIFACT_LIST_TRUNCATED")
                arts[r["id"]]=a["artifacts"]
        result=check(now,state,runs,arts,args.root/SOURCE_DIR/now.date().isoformat())
    except (OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError):
        result={"schema":"kb3-step17-watchdog-v1","day_utc":now.date().isoformat(),
                "status":"CHECK_FAILED","provider_api_calls":0,"dispatch_performed":False}
    print(json.dumps(result,sort_keys=True))
    return 0 if result["status"] in ("SOURCE_AVAILABLE", "NO_NEW_DATA", "WAITING_FOR_SCHEDULE") else 1

if __name__=="__main__":
    raise SystemExit(main())
