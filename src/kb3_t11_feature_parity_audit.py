"""Research-only T11 diagnostic; compare V3 vectors and exact fixture windows.

The supplied index is a separate, normalized reference of finished fixtures,
not evidence of completeness or historical availability by itself. It is
used for checking identities/windows, NEVER as a feature or label source.
No network, training, live integration or changes to pinned V3 semantics.
"""
from __future__ import annotations

from collections import Counter

from src.kb3_features import WINDOWS, digest
from src.kb3_p1_shared_asof_features_v2 import (
    LEAGUES, RESULT_MIN_LAG, build_shared_features, compare_same_asof, need, when,
)
from src.kb3_catboost_research_v3 import contract, vector

SCHEMA = "kb3-t11-feature-parity-index-audit-v1"
ID_KEYS = ("fixture_id", "home_team_id", "away_team_id")


def identity(row, league):
    need(isinstance(row, dict) and row.get("league") == league
         and league in LEAGUES, "T11_CROSS_OR_PROTECTED_LEAGUE")
    need(all(type(row.get(k)) in (str, int) and str(row[k]) for k in ID_KEYS),
         "T11_ID_REQUIRED")
    mid, home, away = (str(row[k]) for k in ID_KEYS)
    need(home != away, "T11_SAME_TEAM")
    year = row.get("season_start_year")
    need(type(year) is int and 1900 <= year <= 2200, "T11_SEASON")
    ko = when(row.get("kickoff_utc"))
    return (mid, home, away, year, ko)


def exact_index(rows, target, cutoff):
    """Validate a pre-sliced, finished, mature reference index for one league."""
    need(isinstance(rows, list), "T11_INDEX_LIST_REQUIRED")
    league = target["league"]
    target_id, _, _, target_year, target_ko = identity(target, league)
    found, active = {}, set()
    for row in rows:
        item = identity(row, league)
        mid, home, away, year, ko = item
        need(row.get("status") == "FINISHED", "T11_INDEX_NOT_FINISHED")
        need(mid != target_id and mid not in found, "T11_INDEX_DUPLICATE_OR_TARGET")
        need(year <= target_year and ko < target_ko
             and ko + RESULT_MIN_LAG <= cutoff, "T11_INDEX_NOT_MATURE_AT_CUTOFF")
        need((home, ko) not in active and (away, ko) not in active,
             "T11_INDEX_SIMULTANEOUS_TEAM")
        active.update(((home, ko), (away, ko)))
        found[mid] = item
    return found


def accepted_ids(view, inp, reference):
    """Bind the existing builder's actual accepted IDs to the reference."""
    league = inp["target"]["league"]
    rows = {str(r["fixture_id"]): identity(r, league) for r in inp["predecessor_rows"]}
    for mid in rows.keys() & reference.keys():
        need(rows[mid] == reference[mid], "T11_INDEX_IDENTITY_OR_KICKOFF_DRIFT")
    accepted = {str(r["fixture_id"]) for r in view["lineage"]}
    need(len(accepted) == view["accepted_predecessor_count"],
         "T11_LINEAGE_COUNT_DRIFT")
    need(accepted <= rows.keys() and accepted <= reference.keys(),
         "T11_ACCEPTED_FIXTURE_ABSENT_FROM_INDEX")
    return accepted


def audit_pair(*, train_input, forward_input, reference_index):
    """Independently rebuild TRAIN/FORWARD from two supplied input objects.

    The output is structural only, even when every supplied index row matches.
    V3 intentionally uses last *eligible* rows, so equal vectors need not prove
    last *actual* N. Report that difference without modifying either vector.
    """
    for inp in (train_input, forward_input):
        need(isinstance(inp, dict) and isinstance(inp.get("target"), dict),
             "T11_INPUT_REQUIRED")
        need(inp["target"].get("league") in LEAGUES, "T11_CROSS_OR_PROTECTED_LEAGUE")
    target = train_input["target"]
    league = target["league"]
    need(identity(target, league) == identity(forward_input["target"], league),
         "T11_PAIR_TARGET_DRIFT")
    cutoff = when(train_input.get("cutoff_utc"))
    need(cutoff == when(forward_input.get("cutoff_utc")), "T11_PAIR_CUTOFF_DRIFT")
    ref = exact_index(reference_index, target, cutoff)
    # V3 is explicitly no-xG, unlike the more general shared builder.
    for inp in (train_input, forward_input):
        need(isinstance(inp.get("predecessor_rows"), list), "T11_PREDECESSORS_REQUIRED")
        need(all(isinstance(row, dict) and all(row.get(k) is None for k in
                 ("xgh", "xga", "xgh_receipt", "xga_receipt"))
                 for row in inp["predecessor_rows"]), "T11_V3_NO_XG")
    train = build_shared_features(purpose="TRAIN", **train_input)
    forward = build_shared_features(purpose="FORWARD", **forward_input)
    parity = compare_same_asof(train, forward)
    c = contract()
    train_vec, forward_vec = vector(train), vector(forward)
    need(train_vec == forward_vec and len(train_vec) == c["feature_count"] == 87,
         "T11_VECTOR_PARITY_OR_LENGTH")
    a = accepted_ids(train, train_input, ref)
    b = accepted_ids(forward, forward_input, ref)
    need(a == b, "T11_ACCEPTED_INDEX_DRIFT")

    ordered = sorted(ref.values(), key=lambda item: (item[4], item[0]))
    windows = {}
    last = {}
    for side, team, venue_position in (("home", str(target["home_team_id"]), 1),
                                       ("away", str(target["away_team_id"]), 2)):
        seq = [r[0] for r in ordered if team in (r[1], r[2])]
        accepted_seq = [mid for mid in seq if mid in a]
        last[side] = bool(seq and accepted_seq and seq[-1] == accepted_seq[-1])
        for kind, sequence in (("all", seq), ("venue", [
                r[0] for r in ordered if r[venue_position] == team])):
            eligible = [mid for mid in sequence if mid in a]
            for n in WINDOWS:
                actual_n, used_n = sequence[-n:], eligible[-n:]
                stem = f"{side}_{kind}_{n}"
                need(train["features"][stem+"_n"] == len(used_n),
                     "T11_BUILDER_WINDOW_COUNT_DRIFT")
                missing_n = sum(mid not in a for mid in actual_n)
                windows[stem] = {
                    "reference_n": len(actual_n), "eligible_n": len(used_n),
                    "missing_from_reference_window": missing_n,
                    "substituted_older_n": sum(mid not in actual_n for mid in used_n),
                    "exact_complete": len(actual_n) == n and actual_n == used_n,
                }
    # Elo has transitive inputs, not merely the latest N of the two targets.
    # This is relative to the supplied index, not proof of the complete prefix.
    summary = {
        "schema": SCHEMA, "league": league,
        "cutoff_utc": train["feature_cutoff_utc"],
        "contract_sha256": digest(c),
        "feature_count": len(train_vec),
        "feature_units": dict(sorted(Counter(s["unit"] for s in c["features"]).items())),
        "vector_sha256": digest(train_vec),
        "same_asof_feature_parity": parity["same_asof_feature_parity"],
        "reference_index_sha256": digest([
            [mid, h, aw, year, ko.isoformat()] for mid, h, aw, year, ko in ordered]),
        "reference_n": len(ref), "accepted_n": len(a),
        "unaccepted_reference_n": len(ref) - len(a),
        "windows": windows,
        "exact_complete_windows": sum(w["exact_complete"] for w in windows.values()),
        "last_kickoff_matches_reference": last,
        "elo_all_supplied_reference_results_available": bool(ref) and a == set(ref),
        "reference_index_completeness_independently_verified": False,
        "independent_source_bytes_verified": False,
        "original_provider_first_publication_certified": False,
        "research_only": True, "training_allowed": False, "production_approved": False,
    }
    summary["audit_sha256"] = digest(summary)
    return summary
