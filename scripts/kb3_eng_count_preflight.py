"""ENG R05/R11 offline preflight: immutable owner receipt + public FT corroboration.

No network, no fit, no use of protected TEST, no production changes.
Public agreement is not the previous A7 same-payload halves proof.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import re
from bisect import bisect_left
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

COHORT_SHA = "5a07240802066391e82b6e9c15cbc1c7fb9f89d176afdec29b67d9ab20c15952"
COUNTS_SHA = "764bab815b03289f8ddc738e9bf1066a1493f87e9c83c521102072e3a1a0b8e4"
SEASONS = ("2023-24", "2024-25", "2025-26")
PHASES = ("WARMUP", "TRAIN", "VALIDATION", "HOLDOUT")
WINDOWS = (5, 10, 15)
LINES = {"fouls": "24.5", "corners": "9.5", "shots_total": "24.5", "shots_on_target": "8.5"}
CSV_FIELDS = {
    "fouls": ("HF", "AF"), "corners": ("HC", "AC"),
    "shots_total": ("HS", "AS"), "shots_on_target": ("HST", "AST"),
}
CSV_FILES = dict(zip(SEASONS, ("2324.csv", "2425.csv", "2526.csv")))
TOTAL = 1140
HOLDOUT_CUTOFF = datetime(2026, 1, 1, tzinfo=timezone.utc)
LONDON = ZoneInfo("Europe/London")
MINIMUM = {"TRAIN": 100, "VALIDATION": 50, "HOLDOUT": 50}


def need(ok, code):
    if not ok:
        raise ValueError(code)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def unique_object(items):
    result = dict(items)
    need(len(result) == len(items), "DUPLICATE_JSON_KEY")
    return result


def timestamp(text):
    t = datetime.fromisoformat(text)
    need(t.utcoffset() == timedelta(0), "NON_UTC_TIMESTAMP")
    return t


def phase(row):
    if row["season"] == SEASONS[0]:
        return "WARMUP"
    if row["season"] == SEASONS[1]:
        return "TRAIN"
    return "VALIDATION" if row["kickoff"] < HOLDOUT_CUTOFF else "HOLDOUT"


def season_range(season, dt):
    return datetime(int(season[:4]), 8, 1, tzinfo=timezone.utc) <= dt < datetime(
        int(season[:4])+1, 7, 1, tzinfo=timezone.utc)


def directed_pairs(rows, get_home, get_away):
    pairs = [(get_home(r), get_away(r)) for r in rows]
    teams = {team for pair in pairs for team in pair}
    need(len(rows) == 380 and len(teams) == 20 and len(set(pairs)) == 380
         and set(pairs) == {(h, a) for h in teams for a in teams if h != a},
         "SEASON_ROUND_ROBIN_INCOMPLETE")


def count_pair(p):
    need(isinstance(p, dict) and set(p) == {"home", "away"}
         and all(type(n) is int and 0 <= n <= 999999 for n in p.values()),
         "INVALID_NATIVE_COUNT")
    return p["home"], p["away"]


def load_native(cohort_bytes, counts_bytes):
    need(sha(cohort_bytes) == COHORT_SHA and sha(counts_bytes) == COUNTS_SHA, "OWNER_INPUT_SHA_MISMATCH")
    cohort, source = (json.loads(raw, object_pairs_hook=unique_object) for raw in (cohort_bytes, counts_bytes))
    need(cohort["cohort_id"] == "ENG_HIST_2023_2026_RETRO_V1" and cohort["match_count"] == TOTAL
         and cohort["research_only"] is True and cohort["training_allowed"] is False,
         "COHORT_SCOPE_INVALID")
    need(source["schema"] == "eng-historical-full-counts-v1" and source["cohort_sha256"] == COHORT_SHA
         and source["research_only"] is True and source["training_allowed"] is False
         and source["native_all_period"] is True and source["ninety_minute_independent_evidence"] is False
         and source["expected_matches"] == source["observed_matches"] == source["complete_all_four"] == TOTAL
         and source["reused_complete"] == 3 and source["additional_attempts"] == 1137
         and source["batches_received"] == list(range(6))
         and source["complete_both_sides_by_field"] == dict.fromkeys(LINES, TOTAL), "OWNER_RECEIPT_INVALID")
    by_id = {}
    for item in cohort["matches"]:
        mid, season = item["match_id"], item["season"]
        need(isinstance(mid, str) and re.fullmatch(r"m_[A-Za-z0-9]{6}", mid)
             and mid not in by_id and season in SEASONS, "NATIVE_SCOPE_OR_IDENTITY_INVALID")
        h, a = item["home_team_id"], item["away_team_id"]
        need(all(isinstance(x, str) and re.fullmatch(r"t_[A-Za-z0-9]{6}", x) for x in (h, a))
             and h != a, "NATIVE_TEAM_ID_INVALID")
        kickoff = timestamp(item["kickoff_utc"])
        need(season_range(season, kickoff), "NATIVE_KICKOFF_SEASON_INVALID")
        by_id[mid] = {"identity": item, "mid": mid, "season": season, "kickoff": kickoff, "h": h, "a": a}
    need(len(by_id) == TOTAL, "NATIVE_COUNT_INVALID")
    for season in SEASONS:
        directed_pairs([r for r in by_id.values() if r["season"] == season], lambda r:r["h"], lambda r:r["a"])
    observed = {}
    provenance = Counter()
    for row in source["rows"]:
        mid = row["fixture"]
        need(mid in by_id and mid not in observed and row["identity"] == by_id[mid]["identity"]
             and row["season"] == by_id[mid]["season"] and row["state"] == "observed"
             and row["http_status"] == 200 and set(row["fields"]) == set(LINES)
             and timestamp(row["observed_at_utc"]) >= by_id[mid]["kickoff"] + timedelta(hours=3),
             "OBSERVATION_SCOPE_OR_CLOCK_INVALID")
        origin = row["source"]
        if origin == "pitchapi_stats":
            need(re.fullmatch(r"[a-f0-9]{64}", row["stats_payload_sha256"]), "PAYLOAD_HASH_INVALID")
        else:
            need(origin == "reused_shots_diagnostic" and row["diagnostic_run_id"] == 50547124795,
                 "DIAGNOSTIC_PROVENANCE_INVALID")
        provenance[origin] += 1
        pairs = {f: count_pair(p) for f,p in row["fields"].items()}
        need(all(t <= s for t,s in zip(pairs["shots_on_target"], pairs["shots_total"])), "NATIVE_SHOTS_CONTRADICTION")
        observed[mid] = pairs
    need(set(observed) == set(by_id) and provenance == {"pitchapi_stats":1137,"reused_shots_diagnostic":3},
         "OBSERVATION_PROVENANCE_COUNT_INVALID")
    return by_id, observed


def public_number(value):
    value = (value or "").strip()
    if not re.fullmatch(r"[0-9]{1,6}", value):
        return None
    return int(value)


def parse_date(value):
    for fmt in ("%d/%m/%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            pass
    raise ValueError("PUBLIC_DATE_INVALID")


def public_csv(raw, season):
    need(season in SEASONS and len(raw) < 5_000_000, "PUBLIC_CSV_SCOPE_OR_SIZE_INVALID")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252")
    reader = csv.DictReader(io.StringIO(text))
    required = {"Div","Date","Time","HomeTeam","AwayTeam","FTHG","FTAG","FTR",
                *(n for pair in CSV_FIELDS.values() for n in pair)}
    need(reader.fieldnames and required <= set(reader.fieldnames) and
         len(reader.fieldnames) == len(set(reader.fieldnames)), "PUBLIC_CSV_SCHEMA_INVALID")
    # Read only results/identity and the four count columns; ignore odds entirely.
    rows = []
    for row in reader:
        if not any((v or "").strip() for k,v in row.items() if isinstance(v,str)):
            continue
        need(row["Div"] == "E0" and row["HomeTeam"] and row["AwayTeam"] and
             row["HomeTeam"] != row["AwayTeam"], "PUBLIC_CSV_LEAGUE_OR_TEAM_INVALID")
        day = parse_date(row["Date"])
        need(season_range(season, datetime.combine(day, datetime.min.time(), timezone.utc)),
             "PUBLIC_CSV_SEASON_MISMATCH")
        goal_h, goal_a = (public_number(row[key]) for key in ("FTHG","FTAG"))
        need(goal_h is not None and goal_a is not None and row["FTR"] ==
             ("H" if goal_h > goal_a else "A" if goal_h < goal_a else "D"),
             "PUBLIC_FULLTIME_RESULT_INVALID")
        clock = (row["Time"] or "").strip()
        need(not clock or re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", clock), "PUBLIC_TIME_INVALID")
        pairs = {}
        for field,(hc,ac) in CSV_FIELDS.items():
            vals = public_number(row[hc]),public_number(row[ac])
            if None not in vals:
                pairs[field] = vals
        if {"shots_total","shots_on_target"} <= pairs.keys() and any(
                t>s for t,s in zip(pairs["shots_on_target"],pairs["shots_total"])):
            pairs.pop("shots_total")
            pairs.pop("shots_on_target")
        rows.append({"h":row["HomeTeam"],"a":row["AwayTeam"],"day":day,"clock":clock,"pairs":pairs})
    directed_pairs(rows,lambda r:r["h"],lambda r:r["a"])
    return rows


def signatures(rows, day):
    result = defaultdict(Counter)
    for r in rows:
        result[r["h"]][("H",day(r))]+=1
        result[r["a"]][("A",day(r))]+=1
    return result


def team_crosswalk(native, public):
    """No outcomes or stats participate in mapping. Require unique bijection at 37/38 dates."""
    src = signatures(native,lambda r:r["kickoff"].astimezone(LONDON).date())
    dest = signatures(public,lambda r:r["day"])
    need(len(src)==len(dest)==20 and all(sum(s.values())==38 for s in (*src.values(),*dest.values())),
         "CROSSWALK_TEAM_SCHEDULE_INVALID")
    options = {team:[name for name,other in dest.items() if sum((sig & other).values())>=37]
               for team,sig in src.items()}
    need(all(len(v)==1 for v in options.values()), "PUBLIC_CROSSWALK_AMBIGUOUS_OR_UNMATCHED")
    mapping = {team:v[0] for team,v in options.items()}
    need(len(set(mapping.values()))==20, "PUBLIC_CROSSWALK_NOT_BIJECTIVE")
    return mapping


def corroborate(by_id, observed, public_bytes):
    paired = defaultdict(dict)
    schedule_ok = set()
    summary = {}
    for season in SEASONS:
        native = [r for r in by_id.values() if r["season"]==season]
        public = public_csv(public_bytes[season],season)
        mapping = team_crosswalk(native,public)
        lookup = {(r["h"],r["a"]):r for r in public}
        reasons = Counter()
        agreement = {field:Counter() for field in LINES}
        for r in native:
            ext = lookup[mapping[r["h"]],mapping[r["a"]]]
            local = r["kickoff"].astimezone(LONDON)
            if ext["day"] != local.date():
                reasons["PUBLIC_DATE_DIFFERS"] += 1
                continue
            if not ext["clock"] or ext["clock"] != local.strftime("%H:%M"):
                reasons["PUBLIC_KICKOFF_CLOCK_NOT_EXACT"] += 1
                continue
            reasons["PUBLIC_DATE_TIME_AND_DIRECTED_PAIR_MATCH"] += 1
            schedule_ok.add(r["mid"])
            for f, pair in observed[r["mid"]].items():
                other = ext["pairs"].get(f)
                status = "PUBLIC_COUNT_MISSING" if other is None else (
                    "AGREES_BOTH_SIDES" if other == pair else "COUNT_CONFLICT")
                agreement[f][status] += 1
                if status=="AGREES_BOTH_SIDES":
                    paired[r["mid"]][f]=pair
        summary[season]={"external_sha256":sha(public_bytes[season]),"public_rows":len(public),
                         "identity":dict(reasons),"fields":{f:dict(v) for f,v in agreement.items()}}
    return schedule_ok, paired, summary


def window_report(by_id, observed, schedule_ok, corroborated):
    history=defaultdict(list)
    ordered=sorted(by_id.values(),key=lambda r:(r["kickoff"],r["mid"]))
    for r in ordered:
        for team in (r["h"],r["a"]):
            sequence=history[team]
            need(not sequence or sequence[-1]["kickoff"]<r["kickoff"],"TEAM_SIMULTANEOUS_FIXTURES")
            sequence.append(r)
    result={p:{"targets":0,"fields":{f:{track:dict.fromkeys(WINDOWS,0)
             for track in ("native_index","public_schedule","public_value_agreement")}
             for f in LINES}} for p in PHASES}
    weeks=defaultdict(set)
    for r in ordered:
        p=phase(r)
        result[p]["targets"]+=1
        # Same exact predecessor rule as #236: kickoff + 3h < target kickoff - 2h.
        limit=r["kickoff"]-timedelta(hours=5)
        sequences=[]
        for team in (r["h"],r["a"]):
            seq=history[team]
            end=bisect_left(seq,limit,key=lambda x:x["kickoff"])
            sequences.append(seq[max(0,end-15):end])
        for n in WINDOWS:
            if any(len(seq)<n for seq in sequences):
                continue
            ids={r["mid"],*(x["mid"] for seq in sequences for x in seq[-n:])}
            for field in LINES:
                tracks={
                    "native_index":all(field in observed.get(mid,{}) for mid in ids),
                    "public_schedule":ids<=schedule_ok and all(field in observed.get(mid,{}) for mid in ids),
                    "public_value_agreement":all(field in corroborated.get(mid,{}) for mid in ids),
                }
                for track, ok in tracks.items():
                    if ok:
                        result[p]["fields"][field][track][n]+=1
                        if n==15:
                            weeks[p,field,track].add(tuple(r["kickoff"].isocalendar()[:2]))
    for p, data in result.items():
        for field, tracks in data["fields"].items():
            for track in tuple(tracks):
                tracks[track]={"last"+str(n):tracks[track][n] for n in WINDOWS}
                tracks[track]["common_weeks"]=len(weeks[p,field,track])
    def eligible(track):
        return [f for f in LINES if all(
            result[p]["fields"][f][track]["last15"]>=n and
            (p=="TRAIN" or result[p]["fields"][f][track]["common_weeks"]>=8)
            for p,n in MINIMUM.items())]
    return result,eligible("native_index"),eligible("public_value_agreement")


def preflight(cohort_bytes, counts_bytes, public_bytes):
    by_id,observed=load_native(cohort_bytes,counts_bytes)
    schedule_ok,corroborated,external=corroborate(by_id,observed,public_bytes)
    phases,native_candidates,corroborated_candidates=window_report(by_id,observed,schedule_ok,corroborated)
    return {
        "schema":"eng-r05-r11-count-preflight-v1",
        "status":"NATIVE_RESEARCH_REVIEW_REQUIRED",
        "cohort_sha256":sha(cohort_bytes),"counts_sha256":sha(counts_bytes),
        "research_only":True,"training_allowed":False,"benchmark_executed":False,
        "protected_test_accessed":False,"provider_api_calls":0,"historical_pit_certified":False,
        "ninety_minute_independent_evidence":False,
        "period_note":"Independent compilation corroboration; same-payload FirstHalf+SecondHalf not available; common upstream not excluded.",
        "native_matches":len(by_id),"exact_public_schedule_matches":len(schedule_ok),
        "external_reference":external,
        "complete_public_agreement_by_field":{f:sum(f in p for p in corroborated.values()) for f in LINES},
        "complete_public_agreement_all_four":sum(set(p)==set(LINES) for p in corroborated.values()),
        "native_upper_bound_candidate_fields":native_candidates,
        "public_agreement_candidate_fields":corroborated_candidates,
        "formal_market_candidate_fields":[],
        "blocked_fields":{"yellow_cards":"NOT_COLLECTED","red_cards":"NOT_COLLECTED",
                          **dict.fromkeys(LINES,"A7_SAME_PAYLOAD_PERIOD_EVIDENCE_UNAVAILABLE")},
        "lines":LINES,"phases":phases,
    }


def main():
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cohort",required=True,type=Path)
    parser.add_argument("--counts",required=True,type=Path)
    parser.add_argument("--reference",required=True,type=Path)
    parser.add_argument("--output",required=True,type=Path)
    args=parser.parse_args()
    try:
        need(not args.output.exists(),"OUTPUT_ALREADY_EXISTS")
        result=preflight(args.cohort.read_bytes(),args.counts.read_bytes(),
                         {s:(args.reference/name).read_bytes() for s,name in CSV_FILES.items()})
        raw=(json.dumps(result,sort_keys=True,indent=2,allow_nan=False)+"\n").encode()
        with args.output.open("xb") as f:
            f.write(raw)
        print(json.dumps({k:v for k,v in result.items() if k not in ("external_reference", "phases")},indent=2))
        for p,part in result["phases"].items():
            print(p,"targets",part["targets"])
            for field, tracks in part["fields"].items():
                print(field,*(f"{label}: {v['last5']}/{v['last10']}/{v['last15']}" for label,v in tracks.items()))
        print("PREFLIGHT_SHA256",sha(raw))
        print("PREFLIGHT_READY_FOR_REVIEW")
    except (ValueError, KeyError, TypeError, OSError, AttributeError) as error:
        # Never disclose native identifiers, source names, or private paths.
        code=str(error)
        print(code if re.fullmatch(r"[A-Z0-9_]{1,100}",code) else "ENG_PREFLIGHT_INPUT_OR_SCHEMA_ERROR")
        return 1
    return 0


if __name__=="__main__":
    raise SystemExit(main())
