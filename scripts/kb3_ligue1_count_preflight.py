"""Audit and freeze the offline PitchAPI Ligue 1 R05/R11 protocol (from PR #235)."""
from argparse import ArgumentParser
from bisect import bisect_left
from collections import Counter, defaultdict
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import fmean
import json
import math
import os
import re
import sqlite3

from scripts.kb3_p2_non_goal_offline_coverage import FIELDS, inspect_items, sha256_file
from src.kb3_historical_feature_quality import WINDOWS
from src.kb3_rolling_count_comparison import (
    BOOTSTRAP_REPLICATES, CALIBRATION_BINS, MIN_COHORT, MIN_EVALUATION_WEEKS,
    PRIOR_MATCHES, VARIANTS, compare,
)
from src.kb3_p2_count_research import digest, require
from src.kb3_pit_ledger import as_utc

ROOT = Path(__file__).resolve().parents[1]
HISTORY_DIR = ROOT / "data/research/historical_multistat"
SOURCE_SHA = "57e56e854adc16414ad1e01643619fa9357f11f78ab24b9e37f916b4a2ad5c1d"
RECHECK_SHA = "95e108cabe777aed4d5d4b113b24cf6431685349456317323fa626301651dfe7"
SEASONS = ("2023/2024", "2024/2025", "2025/2026")
PHASES = ("WARMUP", "TRAIN", "VALIDATION", "HOLDOUT")
HOLDOUT_START = datetime(2026, 1, 1, tzinfo=timezone.utc)
LINES = {"fouls": "24.5", "corners": "9.5", "total_shots": "24.5", "ShotsOnTarget": "8.5"}
BLOCKED_CARD_FIELDS = {
    "yellow_cards": "YELLOW_DEFINITION_AND_PERIOD_PENDING",
    "red_cards": "RED_DEFINITION_AND_PERIOD_PENDING",
}
AUDIT_FIELDS = (*LINES, *BLOCKED_CARD_FIELDS)
HOURS_BEFORE_KICKOFF = 2
HOURS_AFTER_KICKOFF = 3
CANDIDATE_SCHEMA = "kb3-fra-r05-r11-count-preflight-v1"
SEASON_QUERY = "scope='FRA' AND season IN (?, ?, ?)"
CODE_FILES = (
    "scripts/kb3_ligue1_count_preflight.py", "src/kb3_rolling_count_comparison.py",
    "scripts/kb3_p2_non_goal_offline_coverage.py", "scripts/kb3_p2_native_retro_train.py",
    "scripts/kb3_p2_host_cohort.py", "scripts/kb3_p2_period_evidence.py",
    "scripts/kb3_p2_source_audit.py", "scripts/kb3_p2_source_value_review.py",
    "src/kb3_historical_feature_quality.py", "src/kb3_p2_count_research.py",
    "src/kb3_p2_source_contract.py", "src/kb3_pit_ledger.py",
)


@dataclass(frozen=True)
class Fixture:
    mid: str
    season: str
    kickoff: datetime
    home: str
    away: str

    @property
    def phase(self):
        if self.season != SEASONS[2]:
            return "WARMUP" if self.season == SEASONS[0] else "TRAIN"
        return "VALIDATION" if self.kickoff < HOLDOUT_START else "HOLDOUT"


# The reference schedules and Step10 evidence are linked in the Ligue 1 protocol.
# Keep these played/started fixtures in the index so an older match cannot fill their slot.
FIXTURE_EXCLUSIONS = {
    Fixture("m_4dO1Ew", "2024/2025", as_utc("2025-03-16T16:15:00Z"),
            "t_1ZWgCw", "t_4EnJ8g"): "MONTPELLIER_SAINT_ETIENNE_AWARDED",
    Fixture("m_14bJ5S", "2025/2026", as_utc("2026-05-17T19:00:00Z"),
            "t_0JtwBe", "t_3t6spd"): "NANTES_TOULOUSE_ABANDONED_AWARDED",
}


@dataclass(frozen=True)
class MatchRow:
    mid: str
    week: tuple
    counts: tuple
    features: dict


def open_readonly(path):
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
    db.execute("PRAGMA query_only=ON")
    return db


def source_matches(fixtures, db, evidence, exclusions=None):
    exclusions = exclusions or {}
    raw, admitted, evidence_reasons = {}, defaultdict(dict), defaultdict(Counter)
    query = f"""SELECT match_id,season,kickoff_utc,home_team_id,away_team_id,
                      source_observed_at_utc,stat_items_json,stats_payload_sha256,research_only
               FROM observations WHERE {SEASON_QUERY}"""
    for mid, season, kickoff, home, away, observed, items, payload, research in db.execute(query, SEASONS):
        fixture = fixtures.get(mid)
        require(fixture == Fixture(mid, season, as_utc(kickoff), home, away) and mid not in raw,
                "OBSERVATION_FIXTURE_IDENTITY_OR_DUPLICATE")
        require(research == 1 and as_utc(observed) >= fixture.kickoff + timedelta(hours=HOURS_AFTER_KICKOFF)
                and isinstance(payload, str) and re.fullmatch(r"[a-f0-9]{64}", payload),
                "OBSERVATION_CLOCK_OR_PROVENANCE_INVALID")
        try:
            values = json.loads(items)
        except (ValueError, TypeError):
            values = None
        checks = inspect_items(values)
        raw[mid] = {field: checks[family] for family, field in FIELDS.items()}
        prior = evidence.get(mid)
        for field, check in raw[mid].items():
            if field in BLOCKED_CARD_FIELDS:
                reason = BLOCKED_CARD_FIELDS[field]
            elif mid in exclusions:
                reason = "FIXTURE_EXCLUDED_NON_REGULATION"
            elif prior is None:
                reason = "A7_PAYLOAD_EVIDENCE_UNAVAILABLE"
            elif (as_utc(prior["kickoff_utc"]), prior["home_id"], prior["away_id"],
                  as_utc(prior["observed_at_utc"]), prior["payload_sha256"]) != (
                      fixture.kickoff, home, away, as_utc(observed), payload):
                reason = "A7_IDENTITY_OR_PAYLOAD_MISMATCH"
            else:
                pair = check["home"], check["away"]
                proof = prior["values"][field]
                reason = "A7_VALUES_MISSING_OR_MISMATCH"
                if check["both_sides_present"] and pair == (proof["home"], proof["away"]):
                    admitted[mid][field] = pair
                    reason = "MATCHED_A7_NATIVE_PERIOD_AND_VALUES"
            evidence_reasons[fixture.phase, field][reason] += 1
    return raw, admitted, evidence_reasons


def uncertain_history(fixtures):
    """Use the directed round-robin index to identify teams with a missing fixture."""
    uncertain, missing = set(), {}
    for season in SEASONS:
        pairs = [(row.home, row.away) for row in fixtures.values() if row.season == season]
        teams = {team for pair in pairs for team in pair}
        require(len(teams) == 18 and len(set(pairs)) == len(pairs) and
                all(home != away for home, away in pairs), "UNEXPECTED_SEASON_FIXTURE_STRUCTURE")
        absent = {(home, away) for home in teams for away in teams if home != away} - set(pairs)
        missing[season] = {"expected": len(teams) * (len(teams) - 1), "teams": len(teams),
                           "missing_directed_fixtures": len(absent)}
        uncertain.update((season, team) for pair in absent for team in pair)
    return uncertain, missing


def exact_predecessors(fixture, history):
    cutoff = fixture.kickoff - timedelta(hours=HOURS_BEFORE_KICKOFF + HOURS_AFTER_KICKOFF)
    result = []
    for team in (fixture.home, fixture.away):
        team_history = history[team]
        # Equality is excluded: result maturity must be strictly before cutoff.
        end = bisect_left(team_history, cutoff, key=lambda past: past.kickoff)
        result.append(team_history[max(0, end - max(WINDOWS)):end])
    return result


def feature_windows(fixture, histories, counts, field, uncertain=frozenset(), excluded=frozenset()):
    windows = {}
    for size in WINDOWS:
        values = []
        for team, sequence in zip((fixture.home, fixture.away), histories, strict=True):
            recent = sequence[-size:]
            if len(recent) != size or any(
                past.mid in excluded or (past.season, team) in uncertain for past in recent
            ):
                break
            oriented = []
            for past in recent:
                pair = counts.get(past.mid, {}).get(field)
                if pair is None:
                    break
                oriented.append(pair if past.home == team else pair[::-1])
            if len(oriented) != size:
                break
            values.extend(fmean(side) for side in zip(*oriented, strict=True))
        if len(values) == 4:
            windows[size] = tuple(values)
    return windows


def build_preflight(db, evidence, evidence_roles, *, fixture_exclusions=FIXTURE_EXCLUSIONS):
    query = f"""SELECT match_id,season,kickoff_utc,home_team_id,away_team_id
               FROM finished_fixture_index WHERE {SEASON_QUERY}"""
    fixtures, history = {}, defaultdict(list)
    for mid, season, kickoff, home, away in db.execute(query, SEASONS):
        row = Fixture(mid, season, as_utc(kickoff), home, away)
        require(mid not in fixtures and all(isinstance(v, str) and v for v in (mid, home, away))
                and home != away, "INVALID_FIXTURE_INDEX")
        start = datetime(int(season[:4]), 8, 1, tzinfo=timezone.utc)
        end = datetime(int(season[-4:]), 7, 1, tzinfo=timezone.utc)
        require(start <= row.kickoff < end, "FIXTURE_SEASON_CLOCK_MISMATCH")
        fixtures[mid] = row
    require(all(fixtures.get(row.mid) == row for row in fixture_exclusions),
            "QUARANTINED_FIXTURE_IDENTITY_CHANGED")
    exclusions = {row.mid: reason for row, reason in fixture_exclusions.items()}
    uncertain, missing = uncertain_history(fixtures)
    ordered = sorted(fixtures.values(), key=lambda row: (row.kickoff, row.mid))
    for row in ordered:
        for team in (row.home, row.away):
            require(not history[team] or history[team][-1].kickoff < row.kickoff,
                    "TEAM_HAS_SIMULTANEOUS_FIXTURES")
            history[team].append(row)
    raw, admitted, evidence_reasons = source_matches(fixtures, db, evidence, exclusions)
    raw_pairs = {mid: {field: (check["home"], check["away"]) for field, check in fields.items()
                       if check["both_sides_present"]} for mid, fields in raw.items()}
    parts = {phase: {"index": 0, "observed": 0, "first_kickoff": None, "last_kickoff": None,
                     "excluded_targets": Counter(),
                     "fields": {field: {"count_pairs": 0, "admitted_pairs": 0,
                                         "schedule_checked_count_pairs": 0,
                                         "target_and_index_windows": Counter(),
                                         "target_and_schedule_checked_windows": Counter(),
                                         "target_and_admitted_windows": Counter(),
                                         "side_statuses": Counter()} for field in AUDIT_FIELDS}}
             for phase in PHASES}
    cohorts = {field: {phase: [] for phase in PHASES[1:]} for field in AUDIT_FIELDS}
    for row in ordered:
        part = parts[row.phase]
        part["index"] += 1
        part["observed"] += int(row.mid in raw)
        kickoff = row.kickoff.isoformat()
        part["first_kickoff"] = part["first_kickoff"] or kickoff
        part["last_kickoff"] = kickoff
        predecessors = exact_predecessors(row, history)
        if row.mid in exclusions:
            part["excluded_targets"][exclusions[row.mid]] += 1
        for field, stats in part["fields"].items():
            presence = raw.get(row.mid, {}).get(field)
            for side in ("home", "away"):
                status = presence[side + "_status"] if presence else "OBSERVATION_MISSING"
                stats["side_statuses"][status] += 1
            if field in raw_pairs.get(row.mid, {}):
                stats["count_pairs"] += 1
                stats["target_and_index_windows"].update(
                    f"last{n}" for n in feature_windows(row, predecessors, raw_pairs, field)
                )
                if row.mid not in exclusions:
                    stats["schedule_checked_count_pairs"] += 1
                    stats["target_and_schedule_checked_windows"].update(
                        f"last{n}" for n in feature_windows(
                            row, predecessors, raw_pairs, field, uncertain, exclusions
                        )
                    )
            if field in admitted.get(row.mid, {}):
                stats["admitted_pairs"] += 1
                features = feature_windows(row, predecessors, admitted, field, uncertain, exclusions)
                stats["target_and_admitted_windows"].update(f"last{n}" for n in features)
                if row.phase in cohorts[field] and all(n in features for n in WINDOWS):
                    cohorts[field][row.phase].append(MatchRow(
                        row.mid, tuple(row.kickoff.isocalendar()[:2]), admitted[row.mid][field], features,
                    ))
    for phase, part in parts.items():
        part["a7_roles_in_index"] = dict(Counter(
            evidence_roles[row.mid] for row in ordered
            if row.phase == phase and row.mid in evidence_roles
        ))
    eligible, blocked = [], BLOCKED_CARD_FIELDS.copy()
    for field in AUDIT_FIELDS:
        for phase, part in parts.items():
            stats = part["fields"][field]
            for key in ("target_and_index_windows", "target_and_schedule_checked_windows",
                        "target_and_admitted_windows"):
                stats[key] = {f"last{n}": stats[key][f"last{n}"] for n in WINDOWS}
            stats["period_evidence_statuses"] = evidence_reasons[phase, field]
            if phase == "WARMUP":
                continue
            common = cohorts[field][phase]
            stats["common_n"] = len(common)
            stats["common_weeks"] = len({row.week for row in common})
            stats["common_first_kickoff"] = fixtures[common[0].mid].kickoff.isoformat() if common else None
            stats["common_last_kickoff"] = fixtures[common[-1].mid].kickoff.isoformat() if common else None
            stats["common_ids_sha256"] = digest([row.mid for row in common])
            stats["a7_roles_in_common"] = dict(Counter(evidence_roles[row.mid] for row in common))
        if field in BLOCKED_CARD_FIELDS:
            continue
        if not evidence:
            blocked[field] = "A7_PAYLOAD_EVIDENCE_UNAVAILABLE"
        elif all(parts[p]["fields"][field]["common_n"] >= MIN_COHORT[p] and
                 (p == "TRAIN" or parts[p]["fields"][field]["common_weeks"] >= MIN_EVALUATION_WEEKS)
                 for p in PHASES[1:]):
            eligible.append(field)
        else:
            blocked[field] = "INSUFFICIENT_COMMON_SAMPLE"
    return {"phases": parts, "schedule_by_season": missing,
            "candidate_fields": eligible, "blocked_fields": blocked}, cohorts, fixtures


def recheck_diagnostics(db, fixtures):
    rows = db.execute("""SELECT match_id,issue_type,status,native_home_team_id,native_away_team_id
                         FROM issue_rechecks WHERE scope='FRA' AND issue_type IN ('YELLOW_CARDS', 'XG')""")
    counts = {phase: Counter() for phase in PHASES}
    for mid, issue, status, home, away in rows:
        fixture = fixtures.get(mid)
        if fixture is not None:
            if (home, away) != (fixture.home, fixture.away):
                status = "RECHECK_FIXTURE_IDENTITY_MISMATCH"
            elif status not in {"EVENT_YELLOW_CONFIRMED", "EVENTS_TEAM_STATS_CONFLICT",
                                "XG_DISAGREEMENT_PERSISTS", "XG_VERIFIED"}:
                status = "OTHER_RECHECK_STATUS"
            counts[fixture.phase][f"{issue}.{status}"] += 1
    return counts


def xg_diagnostics(db, fixtures):
    query = f"""SELECT match_id,xg_status,xg_home,xg_away,provider_first_published_at_utc
                FROM observations WHERE {SEASON_QUERY}"""
    counts = {phase: Counter(valid_verified_pair=0, first_publication_clock_present=0)
              for phase in PHASES}
    for mid, status, home, away, published in db.execute(query, SEASONS):
        part = counts[fixtures[mid].phase]
        part[status or "XG_STATUS_MISSING"] += 1
        if status == "VERIFIED" and all(type(value) in (int, float) and math.isfinite(value)
                                       and value >= 0 for value in (home, away)):
            part["valid_verified_pair"] += 1
        if published is not None:
            part["first_publication_clock_present"] += 1
    return counts


def load_evidence(cohort_path, receipt_path):
    if cohort_path is None:
        return {}, {}, None
    # Reuse the production-independent A7 input contract without invoking its fit.
    from scripts.kb3_p2_native_retro_train import checked_cohort

    hashes = [sha256_file(path) for path in (cohort_path, receipt_path)]
    cohort, receipt = [json.loads(path.read_bytes()) for path in (cohort_path, receipt_path)]
    split = checked_cohort(cohort, receipt)
    require(hashes == [sha256_file(path) for path in (cohort_path, receipt_path)],
            "PRIVATE_EVIDENCE_CHANGED")
    evidence, roles = {}, {}
    for role, rows in split.items():
        for row in rows:
            if row["scope"] == "FRA":
                evidence[row["match_id"]] = row
                roles[row["match_id"]] = role
    return evidence, roles, {"private_cohort_sha256": hashes[0], "receipt_sha256": hashes[1]}


def prepare(args):
    rechecks = HISTORY_DIR / "issue_rechecks.sqlite"
    require(sha256_file(args.db) == SOURCE_SHA, "HISTORY_SQLITE_SHA_MISMATCH")
    require(sha256_file(rechecks) == RECHECK_SHA, "RECHECK_SHA_MISMATCH")
    evidence, roles, evidence_info = load_evidence(args.a7_cohort, args.a7_receipt)
    with closing(open_readonly(args.db)) as db, closing(open_readonly(rechecks)) as issues:
        result, cohorts, fixtures = build_preflight(db, evidence, roles)
        result["rechecks_diagnostic_only"] = recheck_diagnostics(issues, fixtures)
        result["xg_diagnostic_only"] = xg_diagnostics(db, fixtures)
    require(sha256_file(args.db) == SOURCE_SHA and sha256_file(rechecks) == RECHECK_SHA,
            "PINNED_SOURCE_CHANGED_DURING_READ")
    result.update({
        "schema": CANDIDATE_SCHEMA, "scope": "FRA", "seasons": SEASONS,
        "status": ("READY_FOR_REVIEW" if result["candidate_fields"] else
                   "BLOCKED_INSUFFICIENT_ADMITTED_SAMPLE" if evidence_info else
                   "BLOCKED_A7_PERIOD_EVIDENCE_MISSING"),
        "source_sha256": SOURCE_SHA, "recheck_sha256": RECHECK_SHA, "a7": evidence_info,
        "code_sha256": {file: sha256_file(ROOT / file) for file in CODE_FILES},
        "protocol": {"holdout_start_utc": HOLDOUT_START.isoformat(),
                     "hours_before_kickoff": HOURS_BEFORE_KICKOFF,
                     "hours_after_predecessor_kickoff": HOURS_AFTER_KICKOFF,
                     "lines": LINES, "windows": WINDOWS, "variants": [name for name, _, _ in VARIANTS],
                     "minimum_matches": MIN_COHORT, "minimum_evaluation_weeks": MIN_EVALUATION_WEEKS,
                     "prior_matches": PRIOR_MATCHES, "calibration_bins": CALIBRATION_BINS,
                     "bootstrap_replicates": BOOTSTRAP_REPLICATES,
                     "empirical_smoothing": "BETA_1_1", "post_fit_calibration": False,
                     "rolling_nomination": "VALIDATION_LOG_LOSS_THEN_VARIANT_NAME"},
        "research_only": True, "retrospective_only": True,
        "historical_pit_proven": False, "independent_holdout": False,
        "bookmaker_compatibility_proven": False, "settlement_eligible": False, "provider_api_calls": 0,
        "training_performed": False, "holdout_scored": False,
    })
    return result, cohorts


def write_once(path, value):
    body = json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n"
    descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        handle.write(body)


def run(args):
    require((args.a7_cohort is None) == (args.a7_receipt is None), "A7_REQUIRES_COHORT_AND_RECEIPT")
    out = args.outdir.resolve()
    require(not out.is_relative_to(ROOT), "OUTPUT_MUST_BE_OUTSIDE_REPO")
    preflight, marker, report = (out / item for item in
                                 ("preflight.json", "benchmark.started", "benchmark.json"))
    require(not marker.exists() and not report.exists(), "BENCHMARK_ALREADY_STARTED")
    if args.command == "preflight":
        require(not preflight.exists(), "PREFLIGHT_ALREADY_EXISTS")
        manifest, _ = prepare(args)
        out.mkdir(mode=0o700, parents=True, exist_ok=True)
        write_once(preflight, manifest)
        print(manifest["status"], sha256_file(preflight))
        return
    require(sha256_file(preflight) == args.approve_preflight_sha256, "PREFLIGHT_APPROVAL_SHA_MISMATCH")
    approved = json.loads(preflight.read_bytes())
    require(approved["status"] == "READY_FOR_REVIEW" and approved["candidate_fields"],
            "PREFLIGHT_BLOCKED")
    manifest, cohorts = prepare(args)
    require(digest(approved) == digest(manifest) and sha256_file(preflight) == args.approve_preflight_sha256,
            "PREFLIGHT_MANIFEST_CHANGED")
    write_once(marker, {"approved_preflight_sha256": args.approve_preflight_sha256})
    fields = {
        field: compare(field, LINES[field], cohorts[field])
        for field in manifest["candidate_fields"]
    }
    write_once(report, {"schema": "kb3-fra-r05-r11-count-benchmark-v1", "scope": "FRA",
                        "status": "COMPLETE_RESEARCH_ONLY", "research_only": True,
                        "retrospective_only": True, "fields": fields,
                        "provider_api_calls": 0, "historical_pit_proven": False,
                        "bookmaker_compatibility_proven": False, "settlement_eligible": False,
                        "independent_holdout": False, "preflight_sha256": args.approve_preflight_sha256})
    print("COMPLETE_RESEARCH_ONLY")


def main():
    parser = ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("preflight", "benchmark"):
        command = commands.add_parser(name)
        command.add_argument("--db", required=True, type=Path)
        command.add_argument("--outdir", required=True, type=Path)
        command.add_argument("--a7-cohort", type=Path)
        command.add_argument("--a7-receipt", type=Path)
        if name == "benchmark":
            command.add_argument("--approve-preflight-sha256", required=True)
    args = parser.parse_args()
    try:
        run(args)
    except (ValueError, KeyError, TypeError, OSError, sqlite3.Error) as exc:
        reason = str(exc)
        if not (isinstance(exc, ValueError) and re.fullmatch(r"[A-Z0-9_]{1,100}", reason)):
            reason = "LIGUE1_COUNT_INPUT_OR_OUTPUT_ERROR"
        raise SystemExit(reason) from None


if __name__ == "__main__":
    main()
