"""Review the 41 retained R13 kickoff conflicts. Print aggregate diagnostics only."""

import argparse
from collections import Counter, defaultdict
from datetime import timedelta
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import zipfile
from zoneinfo import ZoneInfo

from research.t16 import r13_metadata_reconciliation as r13
from research.t16 import r13_retained_sources as retained
from src.kb3_p2_count_research import digest

utc = r13.cohort.utc
need = r13.cohort.need
local_path = r13.inventory.local_path
read = r13.attestation.read_json
SCHEMA = "KB3_T16_4_R13_KICKOFF_ID_ONLY_V1"
CACHE_BEFORE = "2026-12-28T23:00:00Z"  # End of the receipt date in Europe/Warsaw.
RECEIPT_SCOPE = {"ESP": (420, 138, 101, 36), "GER": (114, 10, 53, 5), "ITA": (124, 0, 107, 0)}
ROLES = {"HISTORY_FEATURE": 126, "SETTLED": 22}
RESOLVED = {"DOCUMENTED_POSTPONEMENT", "DOCUMENTED_KICKOFF_CHANGE"}
R13_LEAD = timedelta(hours=2)  # R13 preflight LEAD and historical protocol.cutoff_hours
T16_LEAD = timedelta(minutes=90)
MATURITY = timedelta(hours=3)
PROTOCOL_PIN = "4d2d8cbd932591b21059e48af3301858ca3a75d9bdf6ce822306dc17387319d8"


def receipt_scope(report):
    delta = report["delta_against_429_377"]
    for league, (confirmed, review, unique_confirmed, unique_review) in RECEIPT_SCOPE.items():
        result = delta[league]
        need(tuple(result[k][s] for k in ("occurrences", "unique_matches")
                   for s in ("confirmed", "KICKOFF_REVIEW"))
             == (confirmed, review, unique_confirmed, unique_review), "R13_USERLAND_LEAGUE_DRIFT")
    for kind, expected in (("occurrences", (377, 148, 229)), ("unique_matches", (141, 41, 100))):
        row = delta["ALL"][kind]
        need(tuple(row[k] for k in ("newly_confirmed", "lost_to_conflict", "net_confirmed")) == expected
             and not any(row[k] for k in ("SIDE_CONFLICT", "LEAGUE_CONFLICT", "no_existing_metadata")),
             "R13_USERLAND_DELTA_DRIFT")
    need({role: counts["KICKOFF_REVIEW"] for role, counts in report["by_role"].items()
          if counts.get("KICKOFF_REVIEW")} == ROLES, "R13_USERLAND_ROLE_DRIFT")
    archive, cache, t04 = (report["sources"][name] for name in ("R13_249", "STEP17_R13_CACHE", "T04"))
    need((archive["status"], archive["new_witnesses"], cache["status"], cache["verified_archives"],
          cache["new_witnesses"], t04["status"], t04["new_witnesses"], report["a7_reuse_recounted"])
         == ("VERIFIED", 141, "VERIFIED_CACHE", 24, 42, "VERIFIED", 0, 0), "R13_USERLAND_SOURCE_DRIFT")


def identity(row):
    return r13.fixture(*(row[k] for k in ("scope", "match_id", "home_id", "away_id", "kickoff_utc")))


def add_catalog_observation_clocks(private, cases, pins):
    t04 = private / "laliga-counts-source-v1.sqlite"
    xg_fields = ("country", "provider_match_id", "home_team_id", "away_team_id", "kickoff_utc")
    catalogs = (
        ("M0_720", r13.ROOT / r13.DB_PATH, "forecasts", r13.IDENTITY_FIELDS,
         "captured_at_utc", "source_chain_sha256"),
        ("STEP17_XG", r13.ROOT / r13.XG_PATH, "observed_native_xg", xg_fields,
         "observed_utc", "source_chain_sha256"),
        ("T04", t04, "finished_fixture_index", retained.T04_COLUMNS,
         "listing_observed_at_utc", "source_listing_sha256"),
        ("T04", t04, "observations", retained.T04_COLUMNS,
         "source_observed_at_utc", "source_chain_sha256"),
    )
    params = [value for key in cases for value in key]
    selection = ",".join("(?,?)" for _ in cases)
    for source, path, table, fields, time, pin in catalogs:
        rows = r13.sqlite_metadata(path, pins[source], table, fields + (time, pin),
                                   where=f"WHERE ({fields[0]},{fields[1]}) IN ({selection})",
                                   params=params)
        for league, native, _, _, kickoff, observed, chain in rows:
            need(r13.cohort.digest(chain), "R13_CATALOG_REFERENCE_PIN")
            cases[league, native]["evidence"].append({
                "kind": "CATALOG_CLOCK", "source": source, "table": table,
                "kickoff_utc": utc(kickoff).isoformat(), "observed_utc": utc(observed).isoformat(),
                "source_sha256": chain, "catalog_sha256": pins[source]})


def build_projection(private, export):
    inputs = {"archive": [], "cache": [], "cache_before": utc(CACHE_BEFORE)}
    catalogs, pins = r13.pinned_catalogs()
    report = r13.retained_report(private, catalogs, pins, review_input=inputs)
    receipt_scope(report)
    cases = {}
    for row in inputs["records"]:
        key, value = r13.fixture(*(row[k] for k in r13.IDENTITY_FIELDS))
        case = cases.setdefault(key, {"league": key[0], "native_id": key[1],
                                     "clocks": defaultdict(set), "evidence": [], "occurrences": []})
        case["clocks"]["R13_EXPORT"].add(value[2].isoformat())
        case["occurrences"].append({k: row[k] for k in ("role", "freeze_sha256", "kickoff_utc")})
    for source, rows in inputs["catalogs"].items():
        for key, (_, _, clock) in rows:
            if key in cases:
                cases[key]["clocks"][source].add(clock.isoformat())
    add_catalog_observation_clocks(private, cases, pins)
    schedules, index_receipts = set(), set()
    for source in ("cache", "archive"):
        for (key, (home, away, clock)), detail in inputs[source]:
            if key in cases:
                cases[key]["evidence"].append(detail | {"kickoff_utc": clock.isoformat()})
            if source == "cache":
                index_receipts.add((detail["artifact_id"], detail["zip_sha256"],
                                    utc(detail["host_utc"]).isoformat()))
            if detail["kind"] == "FIXTURE_LIST" and detail["status"] == "scheduled":
                observed, hosted = utc(detail["observed_utc"]), utc(detail["host_utc"])
                if (detail["latest_member"] and detail["resource"].endswith(":2026/2027")
                        and timedelta(0) <= hosted - observed <= timedelta(days=2)
                        and hosted < clock <= hosted + timedelta(days=4)):
                    pin = digest(dict(scope=key[0], match_id=key[1], home_id=home, away_id=away,
                                      kickoff_utc=detail["raw"], status="scheduled"))
                    ref = f"github-xg-artifact:{detail['artifact_id']}:{detail['cipher_sha256']}:{pin}"
                    schedules.add((ref, hosted.isoformat(), pin))
    for partition in inputs["a7"]["split"].values():
        for row in partition:
            key, (_, _, clock) = identity(row)
            if key in cases:
                f = {k: row[k] for k in ("scope", "match_id", "home_id", "away_id", "kickoff_utc")}
                supplement = {"fixture": f | {"status": "finished"}, "kind": "A7",
                              "observed_at_utc": row["observed_at_utc"],
                              "host_created_at_utc": row["host"]["created_at_utc"],
                              "values": {k: row["values"][k] for k in
                                         ("fouls", "corners", "total_shots", "ShotsOnTarget")}}
                cases[key]["evidence"].append({
                    "kind": "A7", "kickoff_utc": clock.isoformat(),
                    "observed_at_utc": supplement["observed_at_utc"],
                    "host_created_at_utc": supplement["host_created_at_utc"],
                    "verified_receipt_sha256": r13.A7_SHA256,
                    "supplement_sha256": digest(supplement)})
    for case in cases.values():
        case["clocks"] = {name: sorted(clocks) for name, clocks in sorted(case["clocks"].items())}
        unique = {r13.cohort.sha(row): row for row in case["evidence"]}
        case["evidence"] = sorted(unique.values(), key=lambda row: (
            utc(row.get("observed_utc") or row["observed_at_utc"]), r13.cohort.sha(row)))
        status, earliest, original, revised = chronology(case)
        case["chronology"] = {"status": status, "earliest_candidate_utc": earliest.isoformat(),
                              "original_utc": original.isoformat() if original else None,
                              "revised_utc": revised.isoformat() if revised else None}
    return {"schema": SCHEMA, "export_sha256": r13.cohort.sha(export), "cache_before_utc": CACHE_BEFORE,
            "catalog_pins": pins, "receipts": report["sources"],
            "schedules": sorted(schedules), "index_receipts": sorted(index_receipts),
            "cases": [cases[key] for key in sorted(cases)]}


def verify_projection(body, export):
    retained_rows = defaultdict(Counter)
    for row in export["consumers"]["R13"]["records"]:
        key = (row["league"], row["native_match_id"])
        retained_rows[key][(row["role"], row["freeze_sha256"], row["kickoff_utc"])] += 1
    leagues = Counter()
    matches = Counter()
    seen = set()
    for case in body["cases"]:
        key = (case["league"], case["native_id"])
        need(key not in seen and case["clocks"].get("R13_EXPORT"), "R13_PROJECTION_KEY")
        seen.add(key)
        rows = Counter((r["role"], r["freeze_sha256"], r["kickoff_utc"]) for r in case["occurrences"])
        need(rows == retained_rows[key] and bool(rows), "R13_PROJECTION_OCCURRENCES")
        leagues[key[0]] += rows.total()
        matches[key[0]] += 1
    need(body["schema"] == SCHEMA and body["cache_before_utc"] == CACHE_BEFORE
         and body["export_sha256"] == r13.cohort.sha(export)
         and leagues == {"ESP": 138, "GER": 10} and matches == {"ESP": 36, "GER": 5}
         and Counter(r["role"] for case in body["cases"] for r in case["occurrences"]) == ROLES,
         "R13_PROJECTION_SCOPE")


def projection(private, export):
    # A separate, owner-only directory outside both the operational state and Git.
    research = private.parent / "t16-4-r13-kickoff-research"
    research.mkdir(mode=0o700, exist_ok=True)
    need(local_path(research, private.parent) == research and research.is_dir()
         and research.stat().st_uid == os.getuid() and research.stat().st_mode & 0o077 == 0,
         "R13_PROJECTION_DIRECTORY")
    path = research / "retained-20261228-id-only-v1.json"
    if path.exists() or path.is_symlink():
        need(local_path(path, research).is_file() and path.stat().st_uid == os.getuid()
             and path.stat().st_mode & 0o077 == 0 and path.stat().st_nlink == 1
             and path.stat().st_size <= 16 * 1024 * 1024, "R13_PROJECTION_FILE")
        envelope = read(path.read_bytes())
        body = envelope["body"]
        need(r13.cohort.sha(body) == envelope["sha256"], "R13_PROJECTION_SHA")
        verify_projection(body, export)
        return body, "REUSED_VERIFIED_LOCAL_PROJECTION"

    # Exclusive one-time replay. A concurrent report or interrupted replay can
    # never replace a completed projection or re-enter the decrypt loop.
    lock = research / ".projection-build"
    try:
        with lock.open("xb"):
            pass
    except FileExistsError:
        raise ValueError("R13_PROJECTION_BUILD_IN_PROGRESS_OR_INTERRUPTED") from None
    try:
        # Another process may have completed after our first existence check.
        if path.exists():
            return projection(private, export)
        body = build_projection(private, export)
        verify_projection(body, export)
        with tempfile.NamedTemporaryFile(dir=research) as temporary:
            temporary.write(json.dumps({"sha256": r13.cohort.sha(body), "body": body},
                                       sort_keys=True).encode())
            temporary.flush()
            os.fsync(temporary.fileno())
            os.link(temporary.name, path)
        return body, "BUILT_VERIFIED_LOCAL_PROJECTION"
    finally:
        lock.unlink()


def timed_observations(case, *, as_of=None):
    rows = []
    for row in case["evidence"]:
        if row["kind"] != "FIXTURE_LIST":
            continue
        observed, host, kickoff = (utc(row[k]) for k in ("observed_utc", "host_utc", "kickoff_utc"))
        if observed <= host and (as_of is None or host < as_of):
            rows.append((observed, host, kickoff, row))
    return sorted(rows, key=lambda row: row[:3])


def chronology(case):
    candidates = sorted({utc(clock) for clocks in case["clocks"].values() for clock in clocks})
    need(bool(candidates), "R13_NO_CANDIDATE_KICKOFF")
    observations = timed_observations(case)
    scheduled = [row for row in observations if row[3]["status"] == "scheduled" and row[1] < row[2]]
    finished = [row for row in observations if row[3]["status"] == "finished" and row[0] >= row[2]]
    if len(candidates) == 2:
        for first_at, first_host, first, before in scheduled:
            for next_at, next_host, revised, after in scheduled:
                if (first != revised and first_at < next_at and first_host < next_at
                        and before["resource"] == after["resource"]
                        and any(end[2] == revised and next_host < end[0]
                                and end[3]["resource"] == after["resource"] for end in finished)
                        and {row[2] for row in finished} == {revised}
                        and not any(row[0] >= next_at and row[2] == first for row in scheduled)):
                    zone = ZoneInfo("Europe/Madrid" if case["league"] == "ESP" else "Europe/Berlin")
                    day_changed = first.astimezone(zone).date() != revised.astimezone(zone).date()
                    documented_postponement = any(
                        row[3]["status"] in {"postponed", "delayed"} and row[2] == first
                        and row[3]["resource"] == before["resource"] and first_at < row[0] <= next_at
                        for row in observations)
                    status = ("DOCUMENTED_POSTPONEMENT" if documented_postponement
                              or (day_changed and first < revised) else "DOCUMENTED_KICKOFF_CHANGE")
                    return status, min(first, revised), first, revised
    if len({row[2] for row in finished}) > 1 or any(
        left[0] == right[0] and left[2] != right[2] for left, right in zip(scheduled, scheduled[1:])):
        return "SOURCE_CONFLICT", candidates[0], None, None
    if len(candidates) == 2 and candidates[1] - candidates[0] in (timedelta(hours=1), timedelta(hours=2)):
        return "UTC_CET_PATTERN_UNPROVEN", candidates[0], None, None
    status = "SOURCE_CONFLICT" if len({row[2] for row in scheduled}) > 1 else "INSUFFICIENT_EVIDENCE"
    return status, candidates[0], None, None


def source_impact(case):
    clocks = {source: set(times) for source, times in case["clocks"].items()}
    reference = clocks["R13_EXPORT"]
    for source, times in clocks.items():
        other = set().union(*(values for name, values in clocks.items() if name != source))
        yield source, {
            "has_clock": True,
            "disagrees_with_r13_export": bool(times - reference),
            "sole_source_of_candidate_clock": bool(times - other),
            "removal_drops_distinct_clock_conflict": len(other) == 1 and len(times | other) > 1,
        }


def committed(state, proof):
    match = re.fullmatch(r"github-native-commitment:([1-9][0-9]*):([0-9a-f]{64})", proof["reference"])
    if match is None or match[2] != proof["payload_sha256"]:
        return False
    record = read(local_path(state / "proofs" / (digest(proof["reference"]) + ".json"), state).read_bytes())
    if record != {"proof": proof, "sha256": digest(proof)}:
        return False
    path = state / "host-archives" / match[1]
    meta = read(local_path(path.with_suffix(".json"), state).read_bytes())
    raw = local_path(path.with_suffix(".zip"), state).read_bytes()
    if (meta["artifact_id"] != int(match[1]) or sha256(raw).hexdigest() != meta["artifact_sha256"]
            or utc(meta["host_created_at_utc"]) != utc(proof["created_at_utc"])):
        return False
    with zipfile.ZipFile(BytesIO(raw)) as archive:
        return archive.namelist() == ["commitments.json"] and match[2] in read(archive.read("commitments.json"))


def evidence_clocks(case):
    clocks = defaultdict(set)
    for row in case["evidence"]:
        kickoff = utc(row["kickoff_utc"])
        if row["kind"] in {"A7", "R13"}:
            binding = {k: row[k] for k in ("kind", "observed_at_utc", "host_created_at_utc",
                                           "verified_receipt_sha256", "supplement_sha256")}
            observed, host = utc(row["observed_at_utc"]), utc(row["host_created_at_utc"])
        elif row["kind"] == "STATS":
            pin = row["payload_sha256"]
            ref = f"github-xg-artifact:{row['artifact_id']}:{row['cipher_sha256']}:{pin}"
            observed, host = utc(row["observed_utc"]), utc(row["host_utc"])
            binding = {"kind": "STEP17", "observed_at_utc": row["observed_utc"], "host": {
                "reference": ref, "created_at_utc": row["host_utc"], "payload_sha256": pin}}
        else:
            continue
        clocks[digest(binding)].add((kickoff, observed, host))
    return clocks


def result_window(sources, bindings, cutoff, actual):
    if actual is None:
        return "RESULT_KICKOFF_UNRESOLVED"
    earliest = actual + MATURITY
    if earliest >= cutoff:
        return "RESULT_NOT_MATURE_AT_CUTOFF"
    if not sources:
        return "RESULT_PROOF_MISSING"
    late, immature = False, False
    missing = 0
    for source in sources:
        rows = bindings.get(digest(source), ())
        attached = {row for row in rows if row[0] == actual}
        if len(attached) != 1:
            missing += 1
            continue
        _, observed, host = attached.pop()
        immature |= observed < earliest
        late |= not observed <= host < cutoff
    if immature:
        return "RESULT_OBSERVED_BEFORE_MATURITY"
    if late:
        return "RESULT_PROOF_AFTER_CUTOFF"
    return "RESULT_PROOF_MISSING_OR_WRONG_KICKOFF" if missing else "RESULT_CLOCK_VERIFIED"


def cutoff_flags(source_at, captured, hosted, stored, earliest):
    return {
        "r13_original_cutoff": "PASS" if source_at <= captured <= hosted < stored - R13_LEAD else "FAIL",
        "r13_earliest_cutoff_sensitivity": "PASS" if source_at <= captured <= hosted < earliest - R13_LEAD else "FAIL",
        "t16_4_90m_cutoff": "PASS" if source_at <= captured < earliest - T16_LEAD
        and captured <= hosted <= earliest - T16_LEAD else "FAIL",
    }


def audit_freeze_clock(state, envelope, protocol, schedules, index_receipts, readiness):
    body, proof = envelope["snapshot"], envelope["host"]
    pin = digest(body)
    fixture = body["fixture"]
    schedule = body["schedule_host"]
    index = body["index"]
    source_at, captured, hosted, stored = (utc(raw) for raw in (
        body["source_as_of_utc"], body["captured_at_utc"], proof["created_at_utc"], fixture["kickoff_utc"]))
    schedule_pin = digest(fixture | {"status": "scheduled"})
    protocol_proof = body["protocol_host"]
    need(readiness is True and envelope["snapshot_sha256"] == proof["payload_sha256"] == pin
         and body["schema"] == "kb3-r13-shadow-freeze-v1" and body["research_only"] is True
         and body["code_sha"] == protocol["code_sha"] and protocol_proof["payload_sha256"] == PROTOCOL_PIN
         and utc(protocol_proof["created_at_utc"]) < utc(protocol["start_utc"]) <= source_at
         and utc(protocol["start_utc"]) <= stored < utc(protocol["end_utc"]), "R13_FREEZE_SCOPE")
    need(committed(state, proof), "R13_FREEZE_PROOF_MISSING")
    bound = ((schedule["reference"], utc(schedule["created_at_utc"]).isoformat(), schedule["payload_sha256"])
             in schedules and schedule["payload_sha256"] == schedule_pin
             and (index["artifact_id"], index["artifact_sha256"], utc(index["host_created_at_utc"]).isoformat())
             in index_receipts and max(utc(index["host_created_at_utc"]), utc(schedule["created_at_utc"])) < source_at)
    return source_at, captured, hosted, stored, bound


def read_settlement(state, path, envelope):
    body = envelope["snapshot"]
    settled = state / "settled" / path.name
    row = read(local_path(settled, state).read_bytes())
    stored = row["body"]
    need(row["sha256"] == digest(stored) and stored["schema"] == "kb3-r13-shadow-settlement-v1"
         and stored["research_only"] is True and stored["protocol_sha256"] == PROTOCOL_PIN
         and stored["snapshot_sha256"] == envelope["snapshot_sha256"]
         and stored["fixture"] == body["fixture"] and stored["market"] == body["market"],
         "R13_SETTLEMENT_BINDING")
    return stored


def review_impacts(private, projection_body, decisions):
    cases = {(c["league"], c["native_id"]): c for c in projection_body["cases"]}
    bindings = {key: evidence_clocks(case) for key, case in cases.items()}
    wanted = defaultdict(Counter)
    for key, case in cases.items():
        for row in case["occurrences"]:
            wanted[row["freeze_sha256"]][key, row["role"], utc(row["kickoff_utc"])] += 1
    impacts = defaultdict(list)
    state = private / "r13-shadow-v1"
    try:
        local_path(state, private)
        protocol = read(local_path(state / "protocol.json", state).read_bytes())
        need(digest(protocol) == PROTOCOL_PIN and protocol["cutoff_hours"] == 2
             and protocol["maturity_hours"] == 3, "R13_PROTOCOL_PIN")
        frozen_dir = local_path(state / "frozen", state)
    except retained.SOURCE_ERRORS:
        return impacts

    schedules = set(map(tuple, projection_body["schedules"]))
    indexes = set(map(tuple, projection_body["index_receipts"]))
    for path in sorted(frozen_dir.glob("*.json")):
        try:
            envelope = read(local_path(path, frozen_dir).read_bytes())
            pin = envelope["snapshot_sha256"]
            if pin not in wanted:
                continue
            body = envelope["snapshot"]
            target_key, target_value = identity(body["fixture"])
            need(path.stem == digest([*target_key, body["market"]["target"]]), "R13_WRONG_FREEZE_SLOT")
            protocol_bound = committed(state, body["protocol_host"])
            source_at, captured, hosted, stored, schedule_bound = audit_freeze_clock(
                state, envelope, protocol, schedules, indexes, protocol_bound)
            target_decision = decisions.get(target_key)
            target_earliest = target_decision[1] if target_decision else stored
            flags = cutoff_flags(source_at, captured, hosted, stored, target_earliest)
            if not schedule_bound:
                flags["historical_schedule_and_index"] = "UNVERIFIED"
            else:
                historical = timed_observations(cases[target_key], as_of=source_at) if target_key in cases else []
                recorded_schedule_host = utc(body["schedule_host"]["created_at_utc"])
                conflict = any(row[0] >= recorded_schedule_host and row[2] != stored
                               and row[3]["status"] == "scheduled" for row in historical)
                flags["historical_schedule_and_index"] = "CONFLICT" if conflict else "CLOCK_BOUND"
            flags["t16_4_earliest_basis"] = ("UNRESOLVED_CANDIDATES" if target_decision
                                             and target_decision[3] is None else "RECORDED_OR_RESOLVED")
        except retained.SOURCE_ERRORS:
            continue

        pending = wanted.pop(pin)
        for history in body.get("history", []):
            ordered = []
            for item in history:
                key, value = identity(item["fixture"])
                actual = decisions[key][3] if key in cases else value[2]
                ordered.append((key, value[2], actual, item))
            for i, (key, old, actual, item) in enumerate(ordered):
                occurrence = (key, "HISTORY_FEATURE", old)
                if pending[occurrence] <= 0:
                    continue
                pending[occurrence] -= 1
                neighbors = ordered[max(0, i - 1):i + 2]
                if any(row[2] is None for row in neighbors):
                    order = "UNRESOLVED"
                else:
                    times = [row[2] for row in neighbors]
                    order = "PRESERVED" if all(a < b for a, b in zip(times, times[1:])) else "CHANGED"
                impacts[key].append(flags | {"role": "HISTORY_FEATURE", "history_order": order,
                    "historical_r13_maturity": "PASS" if old + MATURITY < source_at else "FAIL",
                    "historical_result_clock": result_window(item["sources"], bindings[key], source_at, old),
                    "revised_result_clock": result_window(item["sources"], bindings[key], source_at, actual)})

        occurrence = (target_key, "SETTLED", target_value[2])
        if pending[occurrence] == 1:
            pending[occurrence] -= 1
            actual = decisions[target_key][3]
            try:
                settled = read_settlement(state, path, envelope)
                at = utc(settled["settled_at_utc"])
                need(hosted <= at <= utc(r13.BASELINE_OBSERVED_UTC), "R13_SETTLEMENT_CLOCK")
                cutoff = min(at, utc(protocol["review_utc"]))
                original = result_window(settled["source_evidence"], bindings[target_key], cutoff, stored)
                updated = result_window(settled["source_evidence"], bindings[target_key], cutoff, actual)
            except retained.SOURCE_ERRORS:
                original = updated = "SETTLEMENT_PROOF_MISSING_OR_INVALID"
            impacts[target_key].append(flags | {"role": "SETTLED", "historical_result_clock": original,
                "revised_result_clock": updated, "r13_kickoff_guard": (
                    "UNRESOLVED" if actual is None else "CHANGED" if actual != stored else "MATCH")})
    return impacts


def aggregate(projection_body, decisions, impacts):
    rows = {league: {"reviewed_occurrences": 0, "reviewed_unique_matches": 0, "resolved_occurrences": 0,
                     "resolved_unique_matches": 0, "blocked_occurrences": 0, "blocked_unique_matches": 0,
                     "chronology_occurrences": Counter(), "chronology_unique_matches": Counter(),
                     "by_source": defaultdict(Counter), "by_role_clock_checks": defaultdict(Counter)}
            for league in ("ALL", *RECEIPT_SCOPE)}
    for case in projection_body["cases"]:
        key = (case["league"], case["native_id"])
        status = decisions[key][0]
        size = len(case["occurrences"])
        bucket = "resolved" if status in RESOLVED else "blocked"
        roles = Counter(row["role"] for row in case["occurrences"])
        for league in ("ALL", key[0]):
            line = rows[league]
            for prefix in ("reviewed", bucket):
                line[f"{prefix}_occurrences"] += size
                line[f"{prefix}_unique_matches"] += 1
            line["chronology_occurrences"][status] += size
            line["chronology_unique_matches"][status] += 1
            for source, flags in source_impact(case):
                for flag, present in flags.items():
                    if present:
                        line["by_source"][source][flag + "_unique_matches"] += 1
                        line["by_source"][source][flag + "_occurrences"] += size
            clock_checks = line["by_role_clock_checks"]
            remaining = roles.copy()
            for item in impacts[key]:
                role = item["role"]
                remaining[role] -= 1
                for field, value in item.items():
                    if field != "role":
                        clock_checks[role][f"{field}.{value}"] += 1
            for role, count in remaining.items():
                clock_checks[role]["OCCURRENCE_PROOF_UNAVAILABLE"] += count
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private-root", type=Path, default=Path.home() / "KB3/private")
    args = parser.parse_args(argv)
    sys.addaudithook(r13.offline_audit)
    try:
        private = args.private_root.resolve(strict=True)
        need(private == args.private_root and private.name == "private"
             and private.parent.name == "KB3", "R13_PRIVATE_ROOT")
        export = r13.retained_export(private)
        body, mode = projection(private, export)
        decisions = {(c["league"], c["native_id"]): chronology(c) for c in body["cases"]}
        impacts = review_impacts(private, body, decisions)
        print(json.dumps({"schema": "KB3_T16_4_R13_KICKOFF_REVIEW_V1", "projection": mode,
                          "projection_sha256": r13.cohort.sha(body), "admission_proof": False,
                          "by_league": aggregate(body, decisions, impacts)}, sort_keys=True))
    except (*retained.SOURCE_ERRORS, r13.sqlite3.Error, ImportError) as exc:
        reason = str(exc)
        code = reason if re.fullmatch(r"R13_[A-Z0-9_]{2,76}", reason) else type(exc).__name__
        print("R13_KICKOFF_REVIEW_BLOCKED", code)
        return 2
    return 0
