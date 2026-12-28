"""ID-only overlap of the pinned T16.4 proposal with the owner's local inventory.

Never exports individual IDs or labels. This is diagnostic, not admission proof.
"""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys

from research.t16 import forward_cohort_guard as cohort
from research.t16 import owner_attestation as attestation

ROOT = Path(__file__).resolve().parents[2] if __package__ else None
PROPOSAL_PATH = "research/t16/evidence/forward-cohort-proposal-2026-12-28.json"
PROPOSAL_PIN = "6038b0388d9c33e2ce8d03cbc1cbd69863d64b78264a411584dd72135a560f9f"
NAME = re.compile(r"t16-4-inventory-\d{8}T\d{6}Z\.json")
ROLES = {"FROZEN", "SETTLED", "HISTORY_FEATURE"}
CROSSWALKS = {"EXACT", "EXACT_ID_SIDES_KICKOFF_DRIFT", "UNRESOLVED"}
FIELDS = {"league", "native_match_id", "home_team_id", "away_team_id",
          "kickoff_utc", "role", "freeze_sha256", "scope_sha256",
          "canonical_m0", "crosswalk"}


def latest_inventory(private):
    files = sorted(p for p in private.iterdir() if NAME.fullmatch(p.name))
    cohort.need(bool(files), "INVENTORY_MISSING")
    path = files[-1]
    cohort.need(path.resolve(strict=True) == path and path.is_file()
                and path.stat().st_mode & 0o077 == 0
                and 0 < path.stat().st_size <= 16 * 1024 * 1024, "INVENTORY_FILE_SCOPE")
    raw = path.read_bytes()
    cohort.need(raw == path.read_bytes(), "INVENTORY_CHANGED")
    return attestation.read_json(raw)


def overlap(proposal, inventory, *, now):
    members = cohort.validate_proposal(proposal, PROPOSAL_PIN)
    cohort.need(len(members) == 28 and inventory["schema"] == "KB3_T16_4_USERLAND_INVENTORY_V1"
                and inventory["m0_snapshot_sha256"] == proposal["snapshot_sha256"]
                and inventory["complete_consumer_coverage"] is False
                and inventory["admission_proof"] is False, "INVENTORY_PIN_OR_SCOPE")
    started, observed = map(cohort.utc, (inventory["started_at_utc"], inventory["observed_at_utc"]))
    cohort.need(cohort.utc(proposal["proposal_local_as_of_utc"]) <= started <= observed <= now,
                "INVENTORY_OBSERVATION_CLOCK")
    entries = inventory["consumers"]
    cohort.need(set(entries) == {"P0", "R13"}, "INVENTORY_CONSUMERS")
    by_native = defaultdict(list)
    for m in members:
        by_native[m["native_match_id"]].append(m)

    result, union = {}, set()
    for consumer, entry in sorted(entries.items()):
        cohort.need(entry["status"] == "OBSERVED_ID_ONLY", "INVENTORY_CONSUMER_UNAVAILABLE")
        rows = entry["records"]
        cohort.need(type(rows) is list, "INVENTORY_ROWS")
        raw_roles, raw_crosswalks = Counter(), Counter()
        distinct, hits, verified, uncertain, role_hits = set(), set(), set(), set(), defaultdict(set)
        for r in rows:
            cohort.need(set(r) == FIELDS and r["league"] in cohort.LEAGUES
                        and r["role"] in ROLES and (consumer != "P0" or r["role"] != "HISTORY_FEATURE")
                        and r["crosswalk"] in CROSSWALKS
                        and all(isinstance(r[k], str) and r[k].startswith(prefix) for k, prefix in
                                (("native_match_id", "m_"), ("home_team_id", "t_"), ("away_team_id", "t_")))
                        and r["home_team_id"] != r["away_team_id"]
                        and cohort.digest(r["freeze_sha256"])
                        and (r["scope_sha256"] is None or cohort.digest(r["scope_sha256"])),
                        "INVENTORY_ROW_SCOPE")
            kickoff = cohort.utc(r["kickoff_utc"])
            raw_roles[r["role"]] += 1
            raw_crosswalks[r["crosswalk"]] += 1
            distinct.add((r["league"], r["native_match_id"]))
            c = r["canonical_m0"]
            if r["crosswalk"] == "UNRESOLVED":
                cohort.need(c is None, "INVENTORY_CROSSWALK_SCHEMA")
            else:
                cohort.need(type(c) is dict and set(c) == {"source", "league", "season", "native_match_id", "forecast_id"}
                            and cohort.fixture(c)[1::2] == (r["league"], r["native_match_id"])
                            and cohort.digest(c["forecast_id"]), "INVENTORY_CROSSWALK_SCHEMA")
            for m in by_native.get(r["native_match_id"], []):
                key = cohort.fixture(m)
                hits.add(key)
                role_hits[r["role"]].add(key)
                same = (r["league"] == m["league"] and
                        all(r[k] == m[k] for k in ("home_team_id", "away_team_id")))
                if (same and c is not None and cohort.fixture(c) == key and c["forecast_id"] == m["forecast_id"]
                        and ((kickoff == cohort.utc(m["kickoff_utc"])) == (r["crosswalk"] == "EXACT"))):
                    verified.add(key)
                else:
                    uncertain.add(key)
        cohort.need(dict(raw_roles) == entry["by_role"] and dict(raw_crosswalks) == entry["by_crosswalk"],
                    "INVENTORY_AGGREGATE_MISMATCH")
        union |= hits
        result[consumer] = {"records": len(rows), "distinct_league_native_ids": len(distinct),
                            "unresolved_records": raw_crosswalks["UNRESOLVED"],
                            "unique_candidate_id_hits": len(hits), "verified_candidate_identity_hits": len(verified),
                            "uncertain_candidate_identity_hits": len(uncertain),
                            "unique_hits_by_role": {k: len(v) for k, v in sorted(role_hits.items())},
                            "hits_by_league": dict(Counter(k[1] for k in hits))}
    counts = Counter(m["league"] for m in members)
    per_league = {league: {"candidates": counts[league],
                           **{name + "_hits": result[name]["hits_by_league"].get(league, 0)
                              for name in ("P0", "R13")},
                           "union_hits": sum(k[1] == league for k in union)}
                  for league in cohort.LEAGUES}
    return {"status": "OBSERVATIONAL_OVERLAP_ONLY", "snapshot_sha256": inventory["m0_snapshot_sha256"],
            "inventory_observed_at_utc": inventory["observed_at_utc"], "candidate_count": len(members),
            "consumers": result, "unique_union_hits": len(union), "no_recorded_hit": len(members)-len(union),
            "per_league": per_league, "complete_consumer_coverage": False, "admission_proof": False,
            "reservation_active": False, "qualified_train": 0, "qualified_eval": 0}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private-root", type=Path, default=Path.home() / "KB3/private")
    parser.add_argument("--proposal", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        private = args.private_root.resolve(strict=True)
        proposal = attestation.read_json(args.proposal.read_bytes())
        out = overlap(proposal, latest_inventory(private), now=datetime.now(timezone.utc))
        print(json.dumps(out, sort_keys=True))
        return 0
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        print("T16_4_LOCAL_OVERLAP_BLOCKED", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
