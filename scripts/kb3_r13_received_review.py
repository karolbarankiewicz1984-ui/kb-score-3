"""Owner-local R13 receipt replay and fresh visible-window feasibility only."""
from argparse import ArgumentParser
import base64
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import zipfile

from scripts import kb3_r13_backfill_once as r
from scripts.kb3_r13_multileague_preflight import inspect_cache
from scripts.kb3_p2_native_retro_train import checked_cohort
from scripts.kb3_p2_source_value_review import pair
from src.kb3_p2_source_contract import Source, source_check
from src.kb3_pit_ledger import as_utc, canonical, hexdigest

RUN = "50600253522"
ARTIFACT = 17357665889
HOST = "2026-12-20T09:01:26Z"
ZIP_SHA = "b8210989ff1d2a36e6f555cc4324f1d3de8b9dc2597da4cf5cfbbfc9e3af3fc0"
REPORT_SHA = "1ed642542f82269a83fdec62427199eecf38d0781e1b0f980ea09bcc7af6eb80"
PLAN_SHA = "cfd89f4d91684036841ed7412b675e4b6e48d157b811298f7730d87c8388e009"

@dataclass(frozen=True)
class Supplement:
    fixture: object
    values: dict
    observed_at_utc: str
    host_created_at_utc: str
    kind: str


def verify_archive(archive, ciphertext):
    # Independently pinned GitHub ZIP and exact previously decrypted ciphertext.
    r.need(hexdigest(archive.read_bytes()) == ZIP_SHA, "R13_ARTIFACT_ZIP_SHA")
    with zipfile.ZipFile(archive) as z:
        r.need(z.namelist() == ["r13-predecessors.json.gpg"], "R13_ARTIFACT_INVENTORY")
        encrypted = z.read("r13-predecessors.json.gpg")
    r.need(encrypted == ciphertext.read_bytes() and bool(encrypted),
           "R13_ARTIFACT_CIPHERTEXT_MISMATCH")
    return hexdigest(encrypted)


def replay(plan, raw_report):
    # Owner receipt pins the decrypted bytes, not a new provider read.
    r.need(hexdigest(canonical(plan)) == PLAN_SHA, "R13_RECEIVED_PLAN_SHA")
    r.need(hexdigest(raw_report) == REPORT_SHA, "R13_RECEIVED_REPORT_SHA")
    report = r.read(raw_report)
    r.need(report["schema"] == "kb3-r13-predecessor-stats-result-v1"
           and report["workflow_run_id"] == RUN
           and report["plan_sha256"] == PLAN_SHA
           and report["research_only"] is True and report["production_changes"] is False
           and report["protected_eng_test_accessed"] is False
           and report["expected"] == report["attempts"] == report["observed"] == r.CAP,
           "R13_RECEIVED_REPORT_SCOPE")
    fixtures = r.validate_plan(plan)
    rows = report["rows"]
    r.need(isinstance(rows,list) and len(rows) == len(fixtures) == r.CAP,
           "R13_RECEIVED_COUNT")
    supplements = []
    host = as_utc(HOST)
    for f, row in zip(fixtures,rows):
        r.need(row["fixture"] == f.match_id and row["scope"] == f.scope
               and row["state"] == "observed" and row["http_status"] == 200,
               "R13_RECEIVED_ID_OR_STATUS")
        observed = as_utc(row["observed_at_utc"])
        r.need(as_utc(r.AS_OF) < observed <= host
               and as_utc(f.kickoff_utc)+timedelta(hours=3) <= observed,
               "R13_RECEIVED_OBSERVATION_CLOCK")
        raw = base64.b64decode(row["raw_payload_b64"], validate=True)
        payload = r.read(raw)
        digest = hexdigest(canonical(payload))
        r.need(hexdigest(raw) == row["raw_sha256"] and digest == row["payload_sha256"],
               "R13_RECEIVED_PAYLOAD_SHA")
        r.need(isinstance(payload,dict) and not payload.get("error") and not payload.get("errors"),
               "R13_RECEIVED_SOURCE_ERROR")
        data,error = source_check(Source(payload,row["observed_at_utc"],digest),f,None)
        r.need(error is None,"R13_RECEIVED_SOURCE_IDENTITY")
        values,reasons = r.exact_pairs(data)
        r.need(values == row["fields"] and reasons == row["field_status"]
               and set(values) == set(r.FIELDS), "R13_RECEIVED_PERIOD_OR_FIELD_MISMATCH")
        supplements.append(Supplement(f,values,row["observed_at_utc"],HOST,"R13"))
    r.need(report["exact_all_four"] == r.CAP
           and report["exact_native_pairs_by_field"] == dict.fromkeys(r.FIELDS,r.CAP),
           "R13_RECEIVED_AGGREGATE_MISMATCH")
    return supplements


def a7_reuse(reuse, cohort, receipt):
    # checked_cohort checks original host evidence, splits and all four values.
    split = checked_cohort(cohort, receipt)
    known = {(row["scope"],row["match_id"]):row for rows in split.values() for row in rows}
    out = []
    for scope, body in sorted(reuse["private_candidates"].items()):
        for identity in body["a7_reusable_candidate_identities"]:
            old = known[(scope,identity["match_id"])]
            f = r.fixture(identity)
            r.need(all(identity[k]==old[k] for k in r.IDENTITY-{"kickoff_utc"})
                   and as_utc(identity["kickoff_utc"])==as_utc(old["kickoff_utc"]),
                   "R13_A7_RECEIVED_IDENTITY")
            out.append(Supplement(f,{k:{side:old["values"][k][side]
                                     for side in ("home","away")} for k in r.FIELDS},
                                  old["observed_at_utc"],old["host"]["created_at_utc"],"A7"))
    r.need(Counter(x.fixture.scope for x in out) == Counter(r.REUSED)
           and len(out)==57, "R13_A7_RECEIVED_COUNT")
    return out


def supplement_checker(probe, original):
    def check(field, observations, at):
        old = [x for x in observations if not isinstance(x,Supplement)]
        extra = [x for x in observations if isinstance(x,Supplement)]
        if not extra:
            return original(field,old,at)
        eligible = [x for x in extra if as_utc(x.observed_at_utc) <= as_utc(x.host_created_at_utc) < at]
        if not eligible:
            return original(field,old,at) if old else "PREDECESSOR_CLOCK_OR_HOST_UNVERIFIED"
        values = {(x.values[field]["home"],x.values[field]["away"]) for x in eligible
                  if field in x.values}
        if len(values)!=1 or any(field not in x.values for x in eligible):
            return "PREDECESSOR_SUPPLEMENT_CONFLICT"
        if old:
            # Never override conflicting or unverified cache evidence with backfill.
            reason = original(field,old,at)
            if reason:
                return reason
            for item in old:
                src = item.source
                if src is None or src.host is None or as_utc(src.observed_at_utc)>=at:
                    continue
                if probe.host(src.host.reference,src.payload_sha256,
                              earliest=as_utc(src.observed_at_utc),latest=at)!=src.host:
                    continue
                data,error = source_check(src,item.fixture,None)
                if error:
                    return "PREDECESSOR_STATS_QUARANTINED"
                all_periods = [p for p in data.get("periods",[]) if p.get("period")=="All"]
                if len(all_periods)!=1:
                    return "PREDECESSOR_CACHE_SUPPLEMENT_UNVERIFIED"
                counts,_,_ = pair(all_periods[0],field)
                if counts is None or counts not in values:
                    return "PREDECESSOR_CACHE_SUPPLEMENT_CONFLICT"
        return None
    return check


def main():
    parser = ArgumentParser(description=__doc__)
    for name in ("config","preflight","reuse","a7-cohort","a7-receipt","received","archive","output"):
        parser.add_argument("--"+name,required=True,type=Path)
    args = parser.parse_args()
    try:
        # Original decryption is already complete; verify ZIP membership + owner SHA.
        ciphertext = args.received.with_name("r13-predecessors.json.gpg")
        ciphertext_sha = verify_archive(args.archive,ciphertext)
        pre, reuse_raw, a7_raw = [p.read_bytes() for p in (args.preflight,args.reuse,args.a7_cohort)]
        plan = r.prepare_plan(pre,reuse_raw,a7_raw)
        backfill = replay(plan,args.received.read_bytes())
        reuse = r.read(reuse_raw)
        selected = a7_reuse(reuse,r.read(a7_raw),r.read(args.a7_receipt.read_bytes()))
        supplements = backfill+selected
        r.need(len({x.fixture.match_id for x in supplements})==len(supplements)==230,
               "R13_RECEIVED_PARTITION_COLLISION")
        at = datetime.now(timezone.utc)
        r.need(at>as_utc(HOST),"R13_CURRENT_CLOCK_BEFORE_ARTIFACT")
        cfg = r.read(args.config.read_bytes())
        a7_report=Path(cfg["a7_report"])
        r.need(r.read(a7_report.read_bytes()).get("cohort_sha256")==r.A7_SHA,
               "R13_CURRENT_A7_REPORT_PIN")
        freshness, private = inspect_cache(Path(cfg["state"])/"source-cache",
                Path(cfg["owner_key"]),a7_report,at=at,
                supplements=supplements,wrap_checker=supplement_checker)
        original_targets = [r.fixture(x,mature=False) for l in reuse["private_candidates"].values()
                            for x in l["original_future_settlements"]]
        summary = {"schema":"kb3-r13-received-review-v1","status":"R13_RECEIVED_REVIEW_REQUIRED",
                   "research_only":True,"production_changes":False,
                   "fit_or_freeze_executed":False,"protected_eng_test_accessed":False,
                   "new_provider_api_calls":0,"backfill_run_id":RUN,"artifact_id":ARTIFACT,
                   "artifact_zip_sha256":ZIP_SHA,"ciphertext_sha256":ciphertext_sha,
                   "owner_received_sha256":REPORT_SHA,"plan_sha256":PLAN_SHA,
                   "backfill_verified":len(backfill),"a7_reuse_verified":len(selected),
                   "original_missing_coverage":len(supplements),
                   "by_league":dict(Counter(x.fixture.scope for x in supplements)),
                   "backfill_host_utc":HOST,"original_cutoff_elapsed":sum(
                       at>=as_utc(f.kickoff_utc)-timedelta(hours=2) for f in original_targets),
                   "original_targets_not_authorized":len(original_targets),
                   "fresh_visible_window_feasibility":freshness}
        with args.output.open("x",encoding="utf-8") as handle:
            json.dump({"summary":summary,"private_missing_and_settlement_ids":private},
                      handle,sort_keys=True,indent=2)
            handle.write("\n")
        print("BACKFILL_VERIFIED", len(backfill), "A7_REUSE_VERIFIED", len(selected),
              "ORIGINAL_COVERAGE", len(supplements), "/ 230")
        print("ORIGINAL_CUTOFF_ELAPSED", summary["original_cutoff_elapsed"], "/ 14")
        print("FRESH_AS_OF_UTC", freshness["as_of_utc"])
        print("FRESH_STATUS", freshness["status"], "INDEX_HOST", freshness.get("latest_index_host_utc"))
        for scope, league in sorted(freshness["leagues"].items()):
            print(scope, league["status"], "targets", league.get("targets_before_cutoff"),
                  "missing", league.get("distinct_mature_predecessors_missing_stats"),
                  "review", league.get("distinct_predecessors_with_unverified_or_conflicting_stats"))
            for field, info in sorted(league.get("candidate_windows",{}).items()):
                print(" ", field, "complete", info["complete_visible_windows"],
                      "blockers", json.dumps(info["blockers"],sort_keys=True))
        print("NEW_STATS_READ_ESTIMATE_NOT_AUTHORIZED",
              json.dumps(freshness["pitchapi_conditional_distinct_stats_reads"],sort_keys=True))
        print("R13_RECEIVED_REVIEW_READY")
    except Exception as exc:
        # Never disclose private IDs, raw payload values, paths or key material.
        import re
        code=str(exc)
        if not isinstance(exc,ValueError) or not re.fullmatch(r"[A-Z0-9_]{1,100}",code):
            code="R13_RECEIVED_REVIEW_FAILED"
        raise SystemExit(code) from None

if __name__=="__main__":
    main()
