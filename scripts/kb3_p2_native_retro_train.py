"""Local retrospective training on native PitchAPI counts, never operator settlement."""
from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import timedelta
import math
from pathlib import Path
from statistics import fmean

from scripts.kb3_p2_host_cohort import HOST, INDEX_SHA, bind, chronological_groups
from scripts.kb3_p2_source_audit import read_json
from scripts.kb3_p2_source_value_review import outside, write
from scripts.kb3_p2_period_evidence import FIELDS
from src.kb3_p2_count_research import fit_count_values, digest, require
from src.kb3_pit_ledger import as_utc

SPLITS = ("RETRO_TRAIN", "RETRO_VALIDATION", "RETRO_EVALUATION")
SCOPES = ("BEL","ESP","FRA","GER","ITA","NED","POL","TUR")
FLAGS = ("bookmaker_compatibility_proven","historical_pit_proven","settlement_eligible")


def checked_cohort(cohort, receipt):
    require(cohort.get("schema") == "kb3-private-p2-host-bound-candidate-v1"
            and cohort.get("host_evidence") == HOST and cohort.get("index_sha256") == INDEX_SHA
            and receipt.get("schema") == "kb3-p2-host-bound-candidate-report-v1"
            and receipt.get("private_cohort_canonical_sha256") == digest(cohort),
            "PRIVATE_COHORT_RECEIPT_MISMATCH")
    require(all(cohort.get(k) is False for k in (*FLAGS,"training_authorized")),
            "COHORT_APPROVAL_FLAGS_INVALID")
    split = cohort["split"]
    require(set(split) == set(SPLITS) and all(split[k] for k in SPLITS),
            "RETRO_SPLITS_MISSING")
    rows = [r for k in SPLITS for r in split[k]]
    require(len(rows) == 7329 and receipt.get("eligible_candidate_fixtures") == 7329,
            "COHORT_FIXTURE_COUNT_MISMATCH")
    seen = set()
    for r in rows:
        key = (r["scope"],r["match_id"])
        require(key not in seen and r["scope"] in SCOPES and r["approval"] is False
                and r["home_id"] != r["away_id"], "COHORT_FIXTURE_INVALID")
        seen.add(key)
        require(as_utc(r["observed_at_utc"]) >= as_utc(r["kickoff_utc"])+timedelta(hours=3)
                and r["host"] == bind(r), "COHORT_CLOCK_OR_HOST_INVALID")
        require(set(r["values"]) == set(FIELDS), "COHORT_FIELDS_INVALID")
        for field in FIELDS:
            pair = r["values"][field]
            require(all(type(pair[s]) is int and 0 <= pair[s] <= 999_999_999 for s in ("home","away")),
                    "COHORT_COUNT_INVALID")
        require(all(r["values"]["ShotsOnTarget"][s] <= r["values"]["total_shots"][s]
                    for s in ("home","away")), "COHORT_SHOTS_INCONSISTENT")
    require(split == chronological_groups(rows), "COHORT_SPLIT_DRIFT")
    return split


def count_nll(value, params, model):
    mean = params["mean"]
    shape = params["negative_binomial_shape"] if model == "negative_binomial" else None
    if mean == 0:
        return 0.0 if value == 0 else -math.log(1e-15)
    if shape is None:
        logp = value*math.log(mean)-mean-math.lgamma(value+1)
    else:
        logp = (math.lgamma(value+shape)-math.lgamma(shape)-math.lgamma(value+1)
                -shape*math.log1p(mean/shape)-value*math.log1p(shape/mean))
    return max(0.0,-logp)


def evaluate(split):
    """Fixed TRAIN only; validation and evaluation do not change fitted parameters."""
    groups = {k: defaultdict(list) for k in SPLITS}
    for part in SPLITS:
        for row in split[part]:
            for field in FIELDS:
                pair = row["values"][field]
                groups[part][(row["scope"],field)].append(pair["home"]+pair["away"])
    result = []
    for (scope,field),train in sorted(groups["RETRO_TRAIN"].items()):
        if len(train) < 2:
            continue
        params = fit_count_values(train)
        metrics = {}
        for part in SPLITS[1:]:
            values = groups[part].get((scope,field),[])
            metrics[part] = {"n":len(values),
                "mae":fmean(abs(v-params["mean"]) for v in values) if values else None,
                "mean_count_nll":{m:fmean(count_nll(v,params,m) for v in values) if values else None
                                  for m in ("poisson","negative_binomial")}}
        result.append({"scope":scope,"native_field":field,"side":"total","train_n":len(train),
                       "parameters":params,"metrics":metrics})
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private-cohort",type=Path,required=True)
    parser.add_argument("--cohort-report",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    args = parser.parse_args()
    # Existing helper requires a second excluded path; input cohort is not a key.
    outside(args.out,args.private_cohort)
    require(args.out.resolve() != args.cohort_report.resolve(), "OUTPUT_COLLISION")
    cohort = read_json(args.private_cohort)
    receipt = read_json(args.cohort_report)
    split = checked_cohort(cohort,receipt)
    result = {"schema":"kb3-p2-native-retro-fit-v1","owner_policy":"2026-12-03",
              "cohort_sha256":digest(cohort),"source":"PITCHAPI_NATIVE_COUNTS",
              "research_only":True,"retrospective_only":True,"provider_api_calls":0,
              "bookmaker_compatibility_proven":False,"historical_pit_proven":False,
              "settlement_eligible":False,"roi":None,"odds":None,
              "split_counts":{k:len(v) for k,v in split.items()},"fits":evaluate(split)}
    write(args.out,result)
    print("RETRO_NATIVE_TRAINING_COMPLETE_SHARE_ONLY_AGGREGATE",flush=True)


if __name__ == "__main__":
    main()
