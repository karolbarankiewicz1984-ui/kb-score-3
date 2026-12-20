"""One owner-approved R13 backfill. Raw stats are sealed; no predictions or training."""
from __future__ import annotations

import argparse
import base64
from collections import Counter
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import time

from scripts import kb3_eng_pitchapi_pilot as transport
from scripts.kb3_p2_source_value_review import pair
from src.kb3_p2_source_contract import Fixture, Source, fixture_check, native_periods, source_check
from src.kb3_pit_ledger import as_utc, canonical, hexdigest

AS_OF = "2026-12-19T23:39:46.957505+00:00"
PREFLIGHT_SHA = "7c97711be67221042d23bff262249395336c93f4cc9cfd7e212b0cf6caa01266"
A7_SHA = "361855c828310808854042e92f7f93861d9ed85b7498990fd0652934806c7e26"
CACHE_SHA = "2b91a14e2823fbec4296f20f817c6020a3534f82b6753ba87c8490e704953372"
RECIPIENT = "B61092025F60762543E2B8122E44BC8BEA72A30EB"
COUNTS = {"ESP":73, "GER":34, "ITA":66}
REUSED = {"ESP":21, "GER":21, "ITA":15, "FRA":0}
FUTURE = {"ESP":6, "GER":3, "ITA":5, "FRA":0}
CAP = 173
MARKER = "refs/tags/kb3-r13-predecessors-20261220-reserved"
OUTPUT = Path("r13-predecessors.json.gpg")
FIELDS = ("fouls", "corners", "total_shots", "ShotsOnTarget")
IDENTITY = {"scope","match_id","home_id","away_id","kickoff_utc"}
SHA = re.compile(r"[a-f0-9]{64}")


def need(condition, reason):
    transport.require(condition, reason)


def read(raw):
    return json.loads(raw, object_pairs_hook=transport.unique_object)


def fixture(row, *, mature=True):
    need(isinstance(row, dict) and set(row) == IDENTITY
         and row["scope"] in set(COUNTS) | {"FRA"}, "R13_IDENTITY_SCHEMA")
    f = Fixture(**row, status="finished")
    need(fixture_check(f) is None, "R13_FIXTURE_INVALID")
    at = as_utc(f.kickoff_utc)
    if mature:
        need(at + timedelta(hours=3) < as_utc(AS_OF), "R13_NOT_MATURE_AT_SNAPSHOT")
    else:
        need(at > as_utc(AS_OF)+timedelta(hours=2), "R13_ORIGINAL_TARGET_CLOCK")
    return f


def prepare_plan(preflight_raw, reuse_raw, a7_raw):
    need(hexdigest(preflight_raw) == PREFLIGHT_SHA, "R13_PREFLIGHT_SHA_MISMATCH")
    pre, reuse, a7 = map(read, (preflight_raw, reuse_raw, a7_raw))
    actual_a7_sha = hexdigest(canonical(a7))
    if actual_a7_sha != A7_SHA:
        # Hash only, never raw protected inputs or private file contents.
        print("R13_A7_CANONICAL_SHA256", actual_a7_sha)
    need(actual_a7_sha == A7_SHA, "R13_A7_SHA_MISMATCH")
    ps, private = pre["summary"], pre["private_missing_and_settlement_ids"]
    rs, candidates = reuse["summary"], reuse["private_candidates"]
    need(ps["status"] == "FEASIBILITY_ONLY_REVIEW_REQUIRED"
         and ps["as_of_utc"] == AS_OF and ps["cache_commitment_sha256"] == CACHE_SHA
         and rs["schema"] == "kb3-r13-existing-data-reuse-v1"
         and rs["status"] == "REUSE_PLAN_REVIEW_REQUIRED"
         and rs["source_receipt_sha256"] == PREFLIGHT_SHA and rs["a7_cohort_sha256"] == A7_SHA
         and rs["snapshot_as_of_utc"] == AS_OF and rs["missing_in_step17_and_a7"] == CAP
         and rs["a7_exact_identity_clock_matches"] == 57 and rs["a7_overlap_requires_review"] == 0
         and rs["original_future_settlements_not_authorized"] == 14
         and rs["provider_api_calls"] == rs["new_calls_authorized"] == 0
         and rs["protected_eng_test_accessed"] is False
         and rs["production_changes"] is False and rs["fit_or_freeze_executed"] is False,
         "R13_LOCAL_RECEIPT_MISMATCH")
    need(set(private) == set(candidates) == set(REUSED), "R13_SCOPE_MISMATCH")
    known = {}
    all_a7_ids = set()
    for part in a7["split"].values():
        for row in part:
            need(row["scope"] in ("BEL","ESP","FRA","GER","ITA","NED","POL","TUR"),
                 "R13_A7_SCOPE_EXCLUDED")
            need(row["match_id"] not in all_a7_ids, "R13_A7_DUPLICATE_MATCH")
            all_a7_ids.add(row["match_id"])
            known[(row["scope"],row["match_id"])] = row
    need(len(known) == 7329, "R13_A7_COUNT_MISMATCH")
    rows, seen = [], set()
    for scope in sorted(REUSED):
        p, q = private[scope], candidates[scope]
        absent = q["uncovered_candidate_identities"]
        recovered = q["a7_reusable_candidate_identities"]
        targets = q["original_future_settlements"]
        need(len(absent) == COUNTS.get(scope,0) and len(recovered) == REUSED[scope]
             and len(targets) == FUTURE[scope] and not q["identity_or_clock_review"]
             and not p["unverified_predecessor_ids"], "R13_PARTITION_SIZE_MISMATCH")
        for group, mature in ((absent,True),(recovered,True),(targets,False)):
            for row in group:
                f = fixture(row,mature=mature)
                need(f.scope == scope and f.match_id not in seen, "R13_SCOPE_OR_ID_COLLISION")
                seen.add(f.match_id)
        need({r["match_id"] for r in absent+recovered} == set(p["missing_predecessor_ids"])
             and {r["match_id"] for r in targets} == set(p["future_settlement_ids"]),
             "R13_ORIGINAL_ID_PARTITION_MISMATCH")
        for row in recovered:
            old = known.get((scope,row["match_id"]))
            need(old is not None and all(row[k] == old[k] for k in IDENTITY-{"kickoff_utc"})
                 and as_utc(old["kickoff_utc"]) == as_utc(row["kickoff_utc"])
                 and as_utc(row["kickoff_utc"])+timedelta(hours=3) <= as_utc(old["observed_at_utc"])
                 <= as_utc(old["host"]["created_at_utc"]) < as_utc(AS_OF), "R13_A7_REUSE_DRIFT")
        need(not any(row["match_id"] in all_a7_ids for row in absent), "R13_REDOWNLOAD_A7_DENIED")
        rows.extend(absent)
    need(len(seen) == 244, "R13_ORIGINAL_UNION_MISMATCH")
    plan = {"schema":"kb3-r13-predecessor-stats-once-v1","snapshot_as_of_utc":AS_OF,
            "preflight_sha256":PREFLIGHT_SHA,"a7_cohort_sha256":A7_SHA,
            "reuse_receipt_sha256":hexdigest(reuse_raw),"max_http_attempts":CAP,
            "provider_operation":"matches.stats","fixtures":sorted(rows,key=lambda r:(r["scope"],r["match_id"]))}
    validate_plan(plan)
    return plan


def validate_plan(plan):
    need(set(plan) == {"schema","snapshot_as_of_utc","preflight_sha256","a7_cohort_sha256",
                       "reuse_receipt_sha256","max_http_attempts","provider_operation","fixtures"}
         and plan["schema"] == "kb3-r13-predecessor-stats-once-v1"
         and plan["snapshot_as_of_utc"] == AS_OF and plan["preflight_sha256"] == PREFLIGHT_SHA
         and plan["a7_cohort_sha256"] == A7_SHA
         and SHA.fullmatch(plan["reuse_receipt_sha256"])
         and type(plan["max_http_attempts"]) is int and plan["max_http_attempts"] == CAP
         and plan["provider_operation"] == "matches.stats", "R13_PLAN_SCHEMA_OR_SCOPE")
    rows = plan["fixtures"]
    need(isinstance(rows,list) and len(rows) == CAP, "R13_PLAN_COUNT")
    fixtures = [fixture(row) for row in rows]
    need(Counter(f.scope for f in fixtures) == COUNTS and len({f.match_id for f in fixtures}) == CAP
         and rows == sorted(rows,key=lambda r:(r["scope"],r["match_id"])), "R13_PLAN_SCOPE_OR_ORDER")
    return fixtures


def approval_for(raw, now):
    return {"schema":"kb3-r13-owner-approval-v1","plan_sha256":hexdigest(raw),
            "max_http_attempts":CAP,"cost_policy":"owner_accepts_possible_cost",
            "recipient_fingerprint":RECIPIENT,"expires_utc":(now+timedelta(hours=3)).isoformat()}


def validate_approval(approval, raw, now):
    expected = approval_for(raw,now)
    need(set(approval) == set(expected)
         and all(type(approval[k]) is type(v) and approval[k] == v
                 for k,v in expected.items() if k != "expires_utc"),"R13_APPROVAL_MISMATCH")
    expiry = as_utc(approval["expires_utc"])
    need(now < expiry <= now+timedelta(hours=3), "R13_APPROVAL_EXPIRED")
    return expiry


def exact_pairs(data):
    periods, error = native_periods(data)
    if error or sorted(p["period"] for p in periods) != ["All","FirstHalf","SecondHalf"]:
        return {}, {field:"PERIODS_UNAVAILABLE_OR_NOT_EXACT" for field in FIELDS}
    by_label = {p["period"]:p for p in periods}
    values, reasons = {}, {}
    for field in FIELDS:
        all_, first, second = [pair(by_label[label],field) for label in ("All","FirstHalf","SecondHalf")]
        counts = [x[0] for x in (all_,first,second)]
        formats = [x[2] for x in (all_,first,second)]
        if (any(x is None for x in counts) or not all(len(f)==1 and f[0]!="None" for f in formats)
                or len(set(formats)) != 1):
            reasons[field] = "FIELD_OR_FORMAT_UNAVAILABLE"
        elif any(not 0 <= n <= 999999999 for counts_pair in counts for n in counts_pair):
            reasons[field] = "FIELD_OUT_OF_RANGE"
        elif counts[0] != tuple(a+b for a,b in zip(counts[1],counts[2])):
            reasons[field] = "HALVES_DISAGREE"
        else:
            values[field] = {"home":counts[0][0],"away":counts[0][1]}
            reasons[field] = "EXACT_NATIVE_PAIR_CANDIDATE"
    if all(f in values for f in ("total_shots","ShotsOnTarget")) and any(
            values["ShotsOnTarget"][side] > values["total_shots"][side] for side in ("home","away")):
        for field in ("total_shots","ShotsOnTarget"):
            values.pop(field)
            reasons[field] = "SHOTS_CONTRADICTION"
    return values, reasons


def collect(fixtures,key,send,now,expiry,wait=time.sleep):
    need(0 < len(fixtures) <= CAP and len({f.match_id for f in fixtures}) == len(fixtures)
         and all(f.scope in COUNTS and fixture_check(f) is None for f in fixtures), "R13_COLLECTION_SCOPE")
    rows = []
    for f in fixtures:
        if now()+timedelta(seconds=30) >= expiry:
            break
        if rows:
            wait(2)
        if now()+timedelta(seconds=30) >= expiry:
            break
        r = {"fixture":f.match_id,"scope":f.scope,"state":"unavailable_or_invalid"}
        rows.append(r)  # reservation before the sole request, no retries
        try:
            status, body = send("api.pitchapi.dev","GET",f"/v1/matches/{f.match_id}/stats",
                                {"X-API-KEY":key,"Accept":"application/json","User-Agent":"kb3-r13-stats"})
            observed = now()
            r.update(http_status=status, observed_at_utc=observed.isoformat())
            if status != 200:
                r["state"] = "http_error"
                break
            need(as_utc(f.kickoff_utc)+timedelta(hours=3) <= observed,"R13_OBSERVATION_CLOCK")
            raw = read(body)
            need(isinstance(raw,dict) and not raw.get("error") and not raw.get("errors"),
                 "R13_SOURCE_ERROR")
            pin = hexdigest(canonical(raw))
            data,error = source_check(Source(raw,observed.isoformat(),pin),f,None)
            need(error is None,"R13_SOURCE_IDENTITY_OR_CLOCK")
            values,reasons = exact_pairs(data)
            r.update(state="observed", fields=values, field_status=reasons,
                     payload_sha256=pin, raw_sha256=hexdigest(body),
                     raw_payload_b64=base64.b64encode(body).decode())
        except Exception:
            # Never include arbitrary provider values or exception text in public logs.
            break
    return rows


def launch(env,send,recipient_factory,now,output,wait=time.sleep):
    need(env["GITHUB_REPOSITORY"] == transport.REPO and env["GITHUB_REF"] == "refs/heads/main"
         and env["GITHUB_EVENT_NAME"] == "workflow_dispatch" and env["GITHUB_RUN_ATTEMPT"] == "1"
         and env.get("GITHUB_ACTOR") == env.get("GITHUB_TRIGGERING_ACTOR") == transport.OWNER
         and re.fullmatch(r"[a-f0-9]{40}",env["GITHUB_SHA"])
         and env["GITHUB_RUN_ID"].isdigit(),"R13_WORKFLOW_CONTEXT_DENIED")
    raw = base64.b64decode(env["R13_BACKFILL_INPUT_B64"],validate=True)
    need(len(raw)<35000 and hexdigest(raw)==env["R13_PLAN_SHA256"],"R13_PLAN_PIN_MISMATCH")
    fixtures = validate_plan(read(raw))
    approval = read(env["R13_BACKFILL_APPROVAL"])
    expiry = validate_approval(approval,raw,now())
    key,token = env["PITCHAPI_API_KEY"],env["GH_TOKEN"]
    need(re.fullmatch(r"[!-~]{1,512}",key) and bool(token) and not output.exists(),
         "R13_CREDENTIAL_OR_OUTPUT_INVALID")
    with tempfile.TemporaryDirectory(prefix="r13-backfill-") as temp:
        recipient = recipient_factory(temp,env["ENG_PILOT_RECIPIENT"].encode(),RECIPIENT)
        validate_approval(approval,raw,now())
        transport.reserve_once(token,env["GITHUB_SHA"],send,MARKER)
        rows = collect(fixtures,key,send,now,expiry,wait)
        observed = [r for r in rows if r["state"] == "observed"]
        report = {"schema":"kb3-r13-predecessor-stats-result-v1","research_only":True,
                  "production_changes":False,"protected_eng_test_accessed":False,
                  "plan_sha256":hexdigest(raw),"workflow_run_id":env["GITHUB_RUN_ID"],
                  "expected":CAP,"attempts":len(rows),"observed":len(observed),
                  "exact_native_pairs_by_field":{f:sum(f in r["fields"] for r in observed) for f in FIELDS},
                  "exact_all_four":sum(set(r["fields"])==set(FIELDS) for r in observed),
                  "rows":rows}
        ciphertext = recipient.encrypt(canonical(report))
        need(bool(ciphertext),"R13_CIPHERTEXT_EMPTY")
        with tempfile.NamedTemporaryFile(dir=output.parent) as spool:
            spool.write(ciphertext)
            spool.flush()
            os.link(spool.name,output)
    return len(observed)==CAP


def prepare(args):
    plan = prepare_plan(args.preflight.read_bytes(),args.reuse.read_bytes(),args.a7_cohort.read_bytes())
    raw = canonical(plan)
    encoded = base64.b64encode(raw)
    need(len(encoded)<48000,"R13_SECRET_TOO_LARGE")
    args.out.mkdir(mode=0o700,parents=False,exist_ok=False)
    (args.out/"R13_BACKFILL_INPUT_B64").write_bytes(encoded)
    (args.out/"R13_BACKFILL_APPROVAL").write_bytes(canonical(approval_for(raw,datetime.now(timezone.utc))))
    (args.out/"plan.sha256").write_text(hexdigest(raw)+"\n")
    print("R13_INPUT_READY",CAP,hexdigest(raw))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action",required=True)
    prep=sub.add_parser("prepare")
    for flag in ("preflight","reuse","a7-cohort","out"):
        prep.add_argument("--"+flag,required=True,type=Path)
    sub.add_parser("collect")
    args=parser.parse_args()
    try:
        if args.action=="prepare":
            prepare(args)
            return 0
        complete=launch(os.environ,transport.request,transport.Recipient,
                        lambda:datetime.now(timezone.utc),OUTPUT)
        print("R13_COLLECTION_SEALED" if complete else "R13_PARTIAL_COLLECTION_SEALED")
        return 0 if complete else 1
    except transport.PilotError as error:
        print(str(error))
        return 1
    except Exception:
        print("R13_PREFLIGHT_OR_EXECUTION_FAILED")
        return 1


if __name__=="__main__":
    raise SystemExit(main())
