"""Audit a frozen Serie A snapshot and gate the offline R05/R11 benchmark."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path
from statistics import fmean
import json
import os
import re
import sqlite3

from scripts.kb3_p2_non_goal_offline_coverage import FIELDS, inspect_items, sha256_file
from src.kb3_historical_feature_quality import WINDOWS
from src.kb3_p2_count_research import digest, require
from src.kb3_pit_ledger import as_utc
from src.kb3_rolling_count_comparison import (
    BOOTSTRAP_REPLICATES, CALIBRATION_BINS, MIN_COHORT, MIN_EVALUATION_WEEKS,
    PRIOR_MATCHES, VARIANTS, compare,
)

ROOT = Path(__file__).resolve().parents[1]
RECHECKS = ROOT / "data/research/historical_multistat/issue_rechecks.sqlite"
SOURCE_SHA = "57e56e854adc16414ad1e01643619fa9357f11f78ab24b9e37f916b4a2ad5c1d"
RECHECK_SHA = "95e108cabe777aed4d5d4b113b24cf6431685349456317323fa626301651dfe7"
SEASONS = ("2023/2024", "2024/2025", "2025/2026")
PHASES = ("WARMUP", "TRAIN", "VALIDATION", "HOLDOUT")
HOLDOUT_START = datetime(2026, 1, 1, tzinfo=timezone.utc)
PREMATCH = timedelta(hours=2)
MATURITY = timedelta(hours=3)
LINES = {"fouls": "24.5", "corners": "9.5", "total_shots": "24.5", "ShotsOnTarget": "8.5"}
CARDS = {field: "CARD_DEFINITION_AND_PERIOD_PENDING" for field in ("yellow_cards", "red_cards")}
SCOPE_QUERY = "scope='ITA' AND season IN (?, ?, ?)"
SCHEMA = "kb3-ita-r05-r11-count-preflight-v1"
CODE_FILES = (
    "scripts/kb3_serie_a_count_preflight.py", "src/kb3_rolling_count_comparison.py",
    "scripts/kb3_p2_non_goal_offline_coverage.py", "scripts/kb3_p2_native_retro_train.py",
    "scripts/kb3_p2_host_cohort.py", "scripts/kb3_p2_period_evidence.py",
    "scripts/kb3_p2_source_audit.py", "scripts/kb3_p2_source_value_review.py",
    "src/kb3_historical_feature_quality.py", "src/kb3_p2_count_research.py",
    "src/kb3_p2_source_contract.py", "src/kb3_pitch_uefa_evidence.py", "src/kb3_pit_ledger.py",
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


# Both fixtures finished over two dates. Retain the indexed resumption slot,
# but quarantine counts until the aggregation across both dates is proven.
EXCLUSIONS = {
    Fixture("m_1cLuiO", SEASONS[0], as_utc("2024-04-25T18:00:00Z"),
            "t_2ur07g", "t_0RhqmW"): "UDINESE_ROMA_SUSPENDED_RESUMED",
    Fixture("m_49L5MI", SEASONS[1], as_utc("2025-02-06T19:45:00Z"),
            "t_3QzSiW", "t_3CPHHF"): "FIORENTINA_INTER_SUSPENDED_RESUMED",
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


def fixture_order(db, exclusions, team_count):
    query = f"""SELECT match_id,season,kickoff_utc,home_team_id,away_team_id
                FROM finished_fixture_index WHERE {SCOPE_QUERY}
                ORDER BY kickoff_utc, match_id"""
    fixtures, pairs, latest = {}, defaultdict(set), {}
    for mid, season, kickoff, home, away in db.execute(query, SEASONS):
        row = Fixture(mid, season, as_utc(kickoff), home, away)
        require(mid not in fixtures and all(isinstance(v, str) and v for v in (mid, home, away))
                and home != away, "INVALID_FIXTURE_INDEX")
        start = datetime(int(season[:4]), 8, 1, tzinfo=timezone.utc)
        end = datetime(int(season[-4:]), 7, 1, tzinfo=timezone.utc)
        require(start <= row.kickoff < end, "FIXTURE_SEASON_CLOCK_MISMATCH")
        require((home, away) not in pairs[season], "DUPLICATE_DIRECTED_FIXTURE")
        pairs[season].add((home, away))
        for team in (home, away):
            require(team not in latest or latest[team] < row.kickoff, "TEAM_HAS_SIMULTANEOUS_FIXTURES")
            latest[team] = row.kickoff
        fixtures[mid] = row
    for season in SEASONS:
        teams = {team for pair in pairs[season] for team in pair}
        require(len(teams) == team_count and len(pairs[season]) == team_count * (team_count - 1),
                "INCOMPLETE_ROUND_ROBIN_INDEX")
    require(all(fixtures.get(row.mid) == row for row in exclusions), "QUARANTINED_FIXTURE_IDENTITY_CHANGED")
    return fixtures


def proof_status(prior, identity, field, pair):
    if prior is None:
        return "A7_PAYLOAD_EVIDENCE_UNAVAILABLE"
    proof_identity = (as_utc(prior["kickoff_utc"]), prior["home_id"], prior["away_id"],
                      as_utc(prior["observed_at_utc"]), prior["payload_sha256"])
    if identity != proof_identity:
        return "A7_IDENTITY_OR_PAYLOAD_MISMATCH"
    proof = prior["values"][field]
    if pair != (proof["home"], proof["away"]):
        return "A7_VALUES_MISSING_OR_MISMATCH"
    return "MATCHED_A7_NATIVE_PERIOD_AND_VALUES"


def read_counts(db, fixtures, evidence, excluded):
    raw, admitted = {}, defaultdict(dict)
    proof_counts, side_counts, xg = (defaultdict(Counter) for _ in range(3))
    query = f"""SELECT match_id,season,kickoff_utc,home_team_id,away_team_id,
                      source_observed_at_utc,stat_items_json,stats_payload_sha256,research_only,
                      xg_status,provider_first_published_at_utc
               FROM observations WHERE {SCOPE_QUERY}"""
    for row in db.execute(query, SEASONS):
        (mid, season, kickoff, home, away, observed, items, payload, research, xg_status, published) = row
        fixture = fixtures.get(mid)
        require(fixture == Fixture(mid, season, as_utc(kickoff), home, away) and mid not in raw,
                "OBSERVATION_FIXTURE_IDENTITY_OR_DUPLICATE")
        observed_dt = as_utc(observed)
        require(research == 1 and observed_dt >= fixture.kickoff + MATURITY and isinstance(payload, str)
                and re.fullmatch(r"[a-f0-9]{64}", payload),
                "OBSERVATION_CLOCK_OR_PROVENANCE_INVALID")
        try:
            values = json.loads(items)
        except (ValueError, TypeError):
            values = None
        raw[mid] = {}
        xg[fixture.phase][xg_status or "XG_STATUS_MISSING"] += 1
        xg[fixture.phase]["first_publication_clock_present"] += int(published is not None)
        for family, check in inspect_items(values).items():
            field = FIELDS[family]
            key = fixture.phase, field
            for side in ("home", "away"):
                side_counts[key][check[side + "_status"]] += 1
            if check["both_sides_present"]:
                raw[mid][field] = (check["home"], check["away"])
            if field in CARDS:
                status = CARDS[field]
            elif mid in excluded:
                status = "FIXTURE_QUARANTINED"
            elif field not in raw[mid]:
                status = "OBSERVED_PAIR_UNAVAILABLE"
            else:
                status = proof_status(evidence.get(mid), (fixture.kickoff, home, away, observed_dt, payload),
                                      field, raw[mid][field])
                if status == "MATCHED_A7_NATIVE_PERIOD_AND_VALUES":
                    admitted[mid][field] = raw[mid][field]
            proof_counts[key][status] += 1
    return raw, admitted, proof_counts, side_counts, xg


def windows(row, predecessors, counts, field):
    """Test both exact histories. A hole invalidates the window that spans it."""
    cutoff = row.kickoff - PREMATCH
    result = {}
    for size in WINDOWS:
        values = []
        for team, history in zip((row.home, row.away), predecessors, strict=True):
            recent = history[-size:]
            if len(recent) < size or any(past.kickoff + MATURITY >= cutoff for past in recent):
                break
            oriented = []
            for past in recent:
                pair = counts.get(past.mid, {}).get(field)
                if pair is None:
                    break
                oriented.append(pair if past.home == team else pair[::-1])
            if len(oriented) < size:
                break
            values.extend(fmean(side) for side in zip(*oriented, strict=True))
        if len(values) == 4:
            result[size] = tuple(values)
    return result


def build_preflight(db, evidence, roles, *, exclusions=EXCLUSIONS, team_count=20):
    fixtures = fixture_order(db, exclusions, team_count)
    excluded = {row.mid: reason for row, reason in exclusions.items()}
    raw, admitted, proofs, side_counts, xg = read_counts(db, fixtures, evidence, excluded)
    usable = {mid: counts for mid, counts in raw.items() if mid not in excluded}
    missing = defaultdict(list)
    history, records = defaultdict(list), defaultdict(list)
    samples = {field: {phase: [] for phase in PHASES[1:]} for field in LINES}
    for row in fixtures.values():
        predecessors = (history[row.home], history[row.away])
        records[row.phase].append((row, tuple(tuple(side[-max(WINDOWS):]) for side in predecessors)))
        for side in predecessors:
            side.append(row)
        if row.mid not in raw:
            missing[row.phase].append({"id": row.mid, "kickoff_utc": row.kickoff.isoformat()})

    coverage = {}
    for phase in PHASES:
        rows = records[phase]
        part = coverage[phase] = {
            "index": len(rows), "observed": sum(row.mid in raw for row, _ in rows),
            "first_kickoff": rows[0][0].kickoff.isoformat() if rows else None,
            "last_kickoff": rows[-1][0].kickoff.isoformat() if rows else None,
            "missing_observations": missing[phase],
            "quarantined_targets": Counter(excluded[row.mid] for row, _ in rows if row.mid in excluded),
            "a7_roles_in_index": Counter(roles[row.mid] for row, _ in rows if row.mid in roles),
            "xg_diagnostic_only": xg[phase],
            "fields": {},
        }
        for field in (*LINES, *CARDS):
            key = phase, field
            stats = part["fields"][field] = {
                "count_pairs": sum(field in raw.get(row.mid, {}) for row, _ in rows),
                "usable_pairs_before_a7": sum(field in usable.get(row.mid, {}) for row, _ in rows),
                "admitted_pairs": sum(field in admitted.get(row.mid, {}) for row, _ in rows),
                "side_statuses": side_counts[key],
                "period_evidence_statuses": proofs[key],
                "raw_windows": dict.fromkeys((f"last{size}" for size in WINDOWS), 0),
                "usable_windows_before_a7": dict.fromkeys((f"last{size}" for size in WINDOWS), 0),
                "windows_with_missing_observation": dict.fromkeys((f"last{size}" for size in WINDOWS), 0),
                "admitted_windows": dict.fromkeys((f"last{size}" for size in WINDOWS), 0),
            }
            stats["side_statuses"]["OBSERVATION_MISSING"] = 2 * len(missing[phase])
            for row, past in rows:
                if field in raw.get(row.mid, {}):
                    for size in windows(row, past, raw, field):
                        stats["raw_windows"][f"last{size}"] += 1
                if field in usable.get(row.mid, {}):
                    for size in windows(row, past, usable, field):
                        stats["usable_windows_before_a7"][f"last{size}"] += 1
                    for size in WINDOWS:
                        if all(len(side) >= size for side in past) and any(
                            prev.mid not in raw for side in past for prev in side[-size:]
                        ):
                            stats["windows_with_missing_observation"][f"last{size}"] += 1
                if field in admitted.get(row.mid, {}):
                    features = windows(row, past, admitted, field)
                    for size in features:
                        stats["admitted_windows"][f"last{size}"] += 1
                    if phase != "WARMUP" and all(size in features for size in WINDOWS):
                        samples[field][phase].append(MatchRow(
                            row.mid, tuple(row.kickoff.isocalendar()[:2]), admitted[row.mid][field], features,
                        ))
            if field in LINES and phase != "WARMUP":
                common = samples[field][phase]
                stats.update({
                    "common_n": len(common),
                    "common_weeks": len({row.week for row in common}),
                    "common_first_kickoff": fixtures[common[0].mid].kickoff.isoformat() if common else None,
                    "common_last_kickoff": fixtures[common[-1].mid].kickoff.isoformat() if common else None,
                    "common_ids_sha256": digest([row.mid for row in common]),
                    "a7_roles_in_common": Counter(roles[row.mid] for row in common),
                })

    blocked, eligible = CARDS.copy(), []
    for field in LINES:
        parts = {phase: coverage[phase]["fields"][field] for phase in PHASES[1:]}
        if not evidence:
            blocked[field] = "A7_PAYLOAD_EVIDENCE_UNAVAILABLE"
        elif all(stats["common_n"] >= MIN_COHORT[phase] and (
            phase == "TRAIN" or stats["common_weeks"] >= MIN_EVALUATION_WEEKS
        ) for phase, stats in parts.items()):
            eligible.append(field)
        else:
            blocked[field] = "INSUFFICIENT_COMMON_SAMPLE"
    return {"phases": coverage, "candidate_fields": eligible, "blocked_fields": blocked}, samples, fixtures


def load_evidence(cohort_path, receipt_path):
    if cohort_path is None:
        return {}, {}, None
    from scripts.kb3_p2_native_retro_train import checked_cohort

    paths = cohort_path, receipt_path
    hashes = [sha256_file(path) for path in paths]
    split = checked_cohort(*(json.loads(path.read_bytes()) for path in paths))
    require(hashes == [sha256_file(path) for path in paths], "PRIVATE_EVIDENCE_CHANGED")
    evidence, roles = {}, {}
    for role, rows in split.items():
        for row in rows:
            if row["scope"] == "ITA":
                evidence[row["match_id"]] = row
                roles[row["match_id"]] = role
    return evidence, roles, {"private_cohort_sha256": hashes[0], "receipt_sha256": hashes[1]}


def prepare(args):
    require(sha256_file(args.db) == SOURCE_SHA, "HISTORY_SQLITE_SHA_MISMATCH")
    require(sha256_file(RECHECKS) == RECHECK_SHA, "RECHECK_SHA_MISMATCH")
    evidence, roles, evidence_info = load_evidence(args.a7_cohort, args.a7_receipt)
    with closing(open_readonly(args.db)) as db, closing(open_readonly(RECHECKS)) as rechecks:
        result, samples, fixtures = build_preflight(db, evidence, roles)
        query = """SELECT match_id,issue_type,status,native_home_team_id,native_away_team_id
                   FROM issue_rechecks WHERE scope='ITA' AND issue_type IN ('YELLOW_CARDS', 'XG')"""
        counts = {phase: Counter() for phase in PHASES}
        for mid, issue, status, home, away in rechecks.execute(query):
            fixture = fixtures.get(mid)
            if fixture is not None:
                if (home, away) != (fixture.home, fixture.away):
                    status = "RECHECK_FIXTURE_IDENTITY_MISMATCH"
                counts[fixture.phase][f"{issue}.{status}"] += 1
        result["rechecks_diagnostic_only"] = counts
    require(sha256_file(args.db) == SOURCE_SHA and sha256_file(RECHECKS) == RECHECK_SHA,
            "PINNED_SOURCE_CHANGED_DURING_READ")
    result.update({
        "schema": SCHEMA, "scope": "ITA", "seasons": SEASONS,
        "status": ("READY_FOR_REVIEW" if result["candidate_fields"] else
                   "BLOCKED_INSUFFICIENT_ADMITTED_SAMPLE" if evidence_info else
                   "BLOCKED_A7_PERIOD_EVIDENCE_MISSING"),
        "source_sha256": SOURCE_SHA, "recheck_sha256": RECHECK_SHA, "a7": evidence_info,
        "code_sha256": {file: sha256_file(ROOT / file) for file in CODE_FILES},
        "protocol": {
            "holdout_start_utc": HOLDOUT_START.isoformat(), "cutoff_hours_before_kickoff": 2,
            "maturity_hours_after_predecessor_kickoff": 3,
            "lines": LINES, "windows": WINDOWS, "variants": [name for name, _, _ in VARIANTS],
            "minimum_matches": MIN_COHORT, "minimum_evaluation_weeks": MIN_EVALUATION_WEEKS,
            "prior_matches": PRIOR_MATCHES, "calibration_bins": CALIBRATION_BINS,
            "bootstrap_replicates": BOOTSTRAP_REPLICATES,
            "rolling_nomination": "VALIDATION_LOG_LOSS_THEN_VARIANT_NAME",
            "empirical_smoothing": "BETA_1_1", "post_fit_calibration": False,
        },
        "research_only": True, "retrospective_only": True, "provider_api_calls": 0,
        "historical_pit_proven": False, "independent_holdout": False,
        "bookmaker_compatibility_proven": False, "settlement_eligible": False,
        "training_performed": False, "holdout_scored": False,
    })
    return result, samples


def write_once(path, value):
    body = json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n"
    descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        handle.write(body)


def run(args):
    require((args.a7_cohort is None) == (args.a7_receipt is None), "A7_REQUIRES_COHORT_AND_RECEIPT")
    out = args.outdir.resolve()
    require(not out.is_relative_to(ROOT), "OUTPUT_MUST_BE_OUTSIDE_REPO")
    preflight, marker, report = (out / name for name in ("preflight.json", "benchmark.started", "benchmark.json"))
    require(not marker.exists() and not report.exists(), "BENCHMARK_ALREADY_STARTED")
    if args.command == "preflight":
        require(not preflight.exists(), "PREFLIGHT_ALREADY_EXISTS")
        manifest, _ = prepare(args)
        out.mkdir(mode=0o700, parents=True, exist_ok=True)
        write_once(preflight, manifest)
        print(manifest["status"], sha256_file(preflight))
        return
    approved_bytes = preflight.read_bytes()
    require(sha256(approved_bytes).hexdigest() == args.approve_preflight_sha256, "PREFLIGHT_APPROVAL_SHA_MISMATCH")
    approved = json.loads(approved_bytes)
    require(approved["schema"] == SCHEMA and approved["status"] == "READY_FOR_REVIEW"
            and approved["candidate_fields"], "PREFLIGHT_BLOCKED")
    manifest, samples = prepare(args)
    require(digest(approved) == digest(manifest) and sha256_file(preflight) == args.approve_preflight_sha256,
            "PREFLIGHT_MANIFEST_CHANGED")
    write_once(marker, {"approved_preflight_sha256": args.approve_preflight_sha256})
    fields = {field: compare(field, LINES[field], samples[field]) for field in manifest["candidate_fields"]}
    write_once(report, {
        "schema": "kb3-ita-r05-r11-count-benchmark-v1", "scope": "ITA",
        "status": "COMPLETE_RESEARCH_ONLY", "research_only": True, "retrospective_only": True,
        "historical_pit_proven": False, "independent_holdout": False, "provider_api_calls": 0,
        "bookmaker_compatibility_proven": False, "settlement_eligible": False,
        "fields": fields, "preflight_sha256": args.approve_preflight_sha256,
    })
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
    try:
        run(parser.parse_args())
    except (ValueError, KeyError, TypeError, OSError, sqlite3.Error) as exc:
        reason = str(exc)
        if not (isinstance(exc, ValueError) and re.fullmatch(r"[A-Z0-9_]{1,100}", reason)):
            reason = "SERIE_A_COUNT_INPUT_OR_OUTPUT_ERROR"
        raise SystemExit(reason) from None


if __name__ == "__main__":
    main()
