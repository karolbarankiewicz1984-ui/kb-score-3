"""ENG R05/R11 native-All exploratory benchmark, never a market-approved training run.

Uses the exact preflight receipt, the previous #236 comparison implementation,
and an outcome-independent primary sample selected by the external schedule only.
"""
from __future__ import annotations

import argparse
from bisect import bisect_left
from collections import defaultdict
from dataclasses import dataclass
from datetime import timedelta
import json
import os
from pathlib import Path
import re
from statistics import fmean

from scripts import kb3_eng_count_preflight as prep
from src.kb3_rolling_count_comparison import compare

PREFLIGHT_SHA = "5e4736b73c1a92c68598e5032886be40edb547f759dc2f347706f0743c7ce9f4"
RESEARCH_ACCEPTANCE = "NATIVE_ALL_RETROSPECTIVE_ONLY"
MODEL_FIELDS = {"fouls":"fouls","corners":"corners","shots_total":"total_shots","shots_on_target":"ShotsOnTarget"}
PHASES=("TRAIN","VALIDATION","HOLDOUT")


@dataclass(frozen=True)
class MatchRow:
    mid: str
    week: tuple
    counts: tuple
    features: dict


def encoded(obj):
    return (json.dumps(obj,sort_keys=True,indent=2,allow_nan=False)+"\n").encode()


def build_cohorts(by_id, observed, schedule_ok, corroborated, receipt):
    history=defaultdict(list)
    ordered=sorted(by_id.values(),key=lambda r:(r["kickoff"],r["mid"]))
    for r in ordered:
        for team in (r["h"],r["a"]):
            sequence=history[team]
            prep.need(not sequence or sequence[-1]["kickoff"]<r["kickoff"],"TEAM_SIMULTANEOUS_FIXTURES")
            sequence.append(r)
    tracks={"public_schedule":list(prep.LINES),
            "public_value_agreement":receipt["public_agreement_candidate_fields"]}
    cohorts={track:{f:{p:[] for p in PHASES} for f in fields} for track,fields in tracks.items()}
    for r in ordered:
        p=prep.phase(r)
        if p not in PHASES:
            continue
        limit=r["kickoff"]-timedelta(hours=5)
        sequences=[]
        for team in (r["h"],r["a"]):
            seq=history[team]
            end=bisect_left(seq,limit,key=lambda past:past["kickoff"])
            sequences.append(seq[max(0,end-15):end])
        if any(len(seq)<15 for seq in sequences):
            continue
        ids={r["mid"],*(x["mid"] for seq in sequences for x in seq)}
        for track,fields in tracks.items():
            for field in fields:
                if track=="public_schedule":
                    accepted=ids<=schedule_ok and all(field in observed.get(mid,{}) for mid in ids)
                else:
                    # Post-observation agreement is a sensitivity analysis, not a selection rule.
                    accepted=all(field in corroborated.get(mid,{}) for mid in ids)
                if not accepted:
                    continue
                features={}
                for n in prep.WINDOWS:
                    vals=[]
                    for team,seq in zip((r["h"],r["a"]),sequences,strict=True):
                        oriented=[observed[x["mid"]][field] if x["h"]==team
                                  else observed[x["mid"]][field][::-1] for x in seq[-n:]]
                        vals.extend(fmean(side) for side in zip(*oriented,strict=True))
                    features[n]=tuple(vals)
                cohorts[track][field][p].append(
                    MatchRow(r["mid"],tuple(r["kickoff"].isocalendar()[:2]),observed[r["mid"]][field],features))
    for track,fields in cohorts.items():
        for field,parts in fields.items():
            for p,rows in parts.items():
                reference=receipt["phases"][p]["fields"][field][track]
                prep.need(len(rows)==reference["last15"] and len({row.week for row in rows})==reference["common_weeks"],
                          "PREFLIGHT_SAMPLE_MISMATCH")
                prep.need(len(rows)>=prep.MINIMUM[p] and (p=="TRAIN" or reference["common_weeks"]>=8),
                          "BENCHMARK_SAMPLE_TOO_SMALL")
    for p in PHASES:
        primary=cohorts["public_schedule"]
        identities=[[row.mid for row in primary[f][p]] for f in prep.LINES]
        prep.need(all(ids==identities[0] for ids in identities),"PRIMARY_COMMON_SAMPLE_MISMATCH")
        for f,parts in cohorts["public_value_agreement"].items():
            prep.need(set(r.mid for r in parts[p])<=set(identities[0]),"SENSITIVITY_SCOPE_INVALID")
    return cohorts


def review_inputs(cohort, counts, reference, accepted_preflight):
    prep.need(prep.sha(accepted_preflight)==PREFLIGHT_SHA,"ACCEPTED_PREFLIGHT_SHA_MISMATCH")
    receipt=json.loads(accepted_preflight,object_pairs_hook=prep.unique_object)
    recomputed=prep.preflight(cohort,counts,reference)
    prep.need(encoded(recomputed)==accepted_preflight,"PREFLIGHT_RECOMPUTE_MISMATCH")
    prep.need(receipt["status"]=="NATIVE_RESEARCH_REVIEW_REQUIRED" and receipt["training_allowed"] is False
              and receipt["ninety_minute_independent_evidence"] is False and receipt["formal_market_candidate_fields"]==[],
              "NATIVE_RESEARCH_SCOPE_INVALID")
    by_id,observed=prep.load_native(cohort,counts)
    schedule_ok,corroborated,_=prep.corroborate(by_id,observed,reference)
    return build_cohorts(by_id,observed,schedule_ok,corroborated,receipt)


def evaluate(cohorts, comparator=compare):
    outputs={}
    for track,fields in cohorts.items():
        outputs[track]={}
        for field,parts in fields.items():
            report=comparator(MODEL_FIELDS[field],prep.LINES[field],parts)
            outputs[track][field]=report
    return {
        "schema":"eng-r05-r11-native-all-retro-benchmark-v1",
        "status":"RESEARCH_BENCHMARK_COMPLETE_NO_GO_PRODUCTION",
        "accepted_preflight_sha256":PREFLIGHT_SHA,
        "counts_sha256":prep.COUNTS_SHA,"cohort_sha256":prep.COHORT_SHA,
        "comparison_protocol":"PR236/8a633b8c83ab842ae8dd9da0888214d545ccd59c",
        "research_only":True,"training_allowed":False,"formal_market_candidate_fields":[],
        "ninety_minute_independent_evidence":False,"historical_pit_certified":False,
        "protected_test_accessed":False,"provider_api_calls":0,"production_changes":False,
        "primary_sample":"public_schedule; identity and kickoff agreement only, native All targets and lagged native values",
        "sensitivity_sample":"public_value_agreement; selection uses retrospective target and predecessor values; not independent evidence or a promotion criterion",
        "holdout_note":"Previously used historical VALIDATION, not a protected or prospective TEST",
        "results":outputs,
    }


def summaries(report):
    result={}
    for track,fields in report["results"].items():
        result[track]={}
        for field,r in fields.items():
            name=r["rolling_nomination_from_validation"]
            validation=r["phases"]["VALIDATION"]
            holdout=r["phases"]["HOLDOUT"]
            static=name.rsplit("_last",1)[0]
            key=f"{name} minus empirical_train"
            skey=f"{name} minus {static}"
            loss=holdout["variants"][name]["log_loss"]
            base=holdout["variants"]["empirical_train"]["log_loss"]
            stat=holdout["variants"][static]["log_loss"]
            result[track][field]={
                "n":[r["train_n"],validation["n"],holdout["n"]],
                "nominee":name,"validation_log_loss":round(validation["variants"][name]["log_loss"],6),
                "holdout_log_loss":round(loss,6),"empirical_log_loss":round(base,6),
                "static_log_loss":round(stat,6),
                "holdout_delta_empirical":round(loss-base,6),"holdout_delta_static":round(loss-stat,6),
                "holdout_brier_sum3":round(holdout["variants"][name]["brier_sum3"],6),
                "ci95_delta_empirical":holdout["paired_week_ci95"][key]["log_loss"],
                "ci95_delta_static":holdout["paired_week_ci95"][skey]["log_loss"],
            }
    return result


def launch(cohort,counts,reference,preflight,out,acceptance,comparator=compare):
    prep.need(acceptance==RESEARCH_ACCEPTANCE,"EXPLICIT_NATIVE_RESEARCH_ACCEPTANCE_MISSING")
    prep.need(not out.exists(),"BENCHMARK_OUTPUT_ALREADY_EXISTS")
    cohorts=review_inputs(cohort,counts,reference,preflight)
    out.mkdir(mode=0o700,parents=False,exist_ok=False)
    (out/"benchmark.started").write_text(PREFLIGHT_SHA+"\n")
    report=evaluate(cohorts,comparator)
    summary=summaries(report)
    raw=encoded(report)
    with (out/"benchmark.json").open("xb") as f:
        f.write(raw)
    with (out/"summary.json").open("xb") as f:
        f.write(encoded(summary))
    print("PRIMARY_PUBLIC_SCHEDULE; SENSITIVITY_POST_OBSERVATION_SELECTION")
    for track, fields in summary.items():
        print("\n"+track)
        for field, r in fields.items():
            print(field, "n", "/".join(map(str,r["n"])), r["nominee"],
                  "LL", r["holdout_log_loss"], "Brier", r["holdout_brier_sum3"],
                  "delta_base", r["holdout_delta_empirical"],
                  "delta_static", r["holdout_delta_static"],
                  "CI_base", [round(x,6) for x in r["ci95_delta_empirical"]],
                  "CI_static", [round(x,6) for x in r["ci95_delta_static"]])
    print("BENCHMARK_SHA256",prep.sha(raw))
    print(report["status"])
    return report


def main():
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("cohort","counts","reference","preflight","out"):
        parser.add_argument("--"+name,required=True,type=Path)
    parser.add_argument("--accept",required=True)
    args=parser.parse_args()
    try:
        if args.accept!=RESEARCH_ACCEPTANCE:
            raise ValueError("EXPLICIT_NATIVE_RESEARCH_ACCEPTANCE_MISSING")
        launch(args.cohort.read_bytes(),args.counts.read_bytes(),
               {s:(args.reference/name).read_bytes() for s,name in prep.CSV_FILES.items()},
               args.preflight.read_bytes(),args.out,args.accept)
    except (ValueError,KeyError,TypeError,OSError,AttributeError) as error:
        code=str(error)
        print(code if re.fullmatch(r"[A-Z0-9_]{1,100}",code) else "ENG_BENCHMARK_EXECUTION_FAILED")
        return 1
    return 0


if __name__=="__main__":
    raise SystemExit(main())

