"""Owner-local A5 value/period review. Diagnostic only; never approves a market."""
import argparse
import json
from collections import Counter, defaultdict
from datetime import timedelta
from pathlib import Path

from scripts.kb3_p2_source_audit import ROOT, audit_archives
from src.kb3_p2_source_contract import (
    STAT_FIELDS, Source, source_check, fixture_check, native_periods,
    select_period, period_items, side_count,
)
from src.kb3_pit_ledger import as_utc

FIELDS = (*STAT_FIELDS.values(), "yellow_cards", "red_cards")
# Exact known labels are hypotheses to compare, not approved period definitions.
HALVES = (("1stHalf", "2ndHalf"), ("1st", "2nd"), ("First Half", "Second Half"))
KNOWN = {"All", *(label for pair in HALVES for label in pair),
         "ExtraTime", "Penalties", "Extra Time"}


def pair(period, field):
    items, error = period_items(period)
    if error:
        return None, error.reason, ()
    items = [item for item in items if item.get("key") == field]
    if not items:
        return None, "FIELD_MISSING", ()
    formats = tuple(sorted({str(item.get("format_type")) for item in items}))
    home, away = (side_count(items, side) for side in ("home", "away"))
    if home.value is None or away.value is None:
        return None, home.reason if home.value is None else away.reason, formats
    return (home.value, away.value), "VALID_PAIR", formats


class Review:
    def __init__(self):
        self.reasons = Counter()
        self.periods = Counter()
        self.fields = {field: Counter() for field in FIELDS}
        self.matches = defaultdict(dict)
        self.identities = {}
        self.conflicts = set()

    def observe(self, receipt, fixture, archive, cipher_sha):
        self.reasons["observations"] += 1
        source = Source(receipt["payload"], receipt["completed_at_utc"], receipt["payload_sha256"])
        error = fixture_check(fixture)
        if error:
            self.reasons[error.reason] += 1
            return
        data, error = source_check(source, fixture, None)
        if error:
            self.reasons[error.reason] += 1
            return
        if as_utc(source.observed_at_utc) < as_utc(fixture.kickoff_utc) + timedelta(hours=3):
            self.reasons["NOT_MATURE_3H"] += 1
            return
        key = (fixture.scope, fixture.match_id)
        identity = (fixture.home_id, fixture.away_id, fixture.kickoff_utc)
        # Match IDs must not refer to different identities or scopes.
        old = self.identities.setdefault(fixture.match_id, (key, identity))
        if old != (key, identity):
            self.conflicts.update((key, old[0]))
            self.reasons["IDENTITY_CONFLICT"] += 1
            return
        periods, error = native_periods(data)
        if not error:
            for period in periods:
                label = period["period"]
                self.periods[label if label in KNOWN else "OTHER"] += 1
            all_period, error = select_period(periods, "All")
        if error:
            self.reasons[error.reason] += 1
            for field in FIELDS:
                self.fields[field][error.reason] += 1
                self.matches[key].setdefault(field, {})[("INVALID", error.reason)] = None
            return
        half_candidates = [(a, b) for a, b in HALVES if
                           sum(p["period"] == a for p in periods) == 1 and
                           sum(p["period"] == b for p in periods) == 1]
        half_pair = half_candidates[0] if len(half_candidates) == 1 else None
        values = {field: pair(all_period, field) for field in FIELDS}
        if values["total_shots"][0] is not None and values["ShotsOnTarget"][0] is not None:
            if any(a < b for a, b in zip(values["total_shots"][0], values["ShotsOnTarget"][0])):
                for field in ("total_shots", "ShotsOnTarget"):
                    values[field] = (None, "SHOTS_ON_TARGET_EXCEED_TOTAL", values[field][2])
        for field, (count, reason, formats) in values.items():
            bucket = self.fields[field]
            bucket[reason] += 1
            if count is None:
                # A bad repeat must not silently disappear from the unique fixture review.
                self.matches[key].setdefault(field, {})[("INVALID", reason)] = None
                continue
            if len(formats) != 1 or formats[0] == "None":
                bucket["FORMAT_UNVERIFIED"] += 1
            relation = "HALVES_UNAVAILABLE_OR_AMBIGUOUS"
            if half_pair:
                first, second = [pair(select_period(periods, label)[0], field)[0] for label in half_pair]
                if first is not None and second is not None:
                    relation = "ALL_EQUALS_HALVES" if count == tuple(a+b for a,b in zip(first,second)) else "ALL_DIFFERS_FROM_HALVES"
            bucket[relation] += 1
            if any(p["period"] not in {"All", *(half_pair or ())} for p in periods):
                bucket["OTHER_PERIOD_PRESENT"] += 1
            signature = (count, formats, relation, tuple(sorted(p["period"] for p in periods)))
            record = {"scope": fixture.scope, "match_id": fixture.match_id,
                      "home_id": fixture.home_id, "away_id": fixture.away_id,
                      "kickoff_utc": fixture.kickoff_utc, "field": field,
                      "home_name": data["home_team"].get("name"),
                      "away_name": data["away_team"].get("name"),
                      "home": count[0], "away": count[1], "format": list(formats),
                      "period_relation": relation, "observed_at_utc": source.observed_at_utc,
                      "payload_sha256": source.payload_sha256,
                      "archive": archive, "ciphertext_sha256": cipher_sha,
                      "approval": False}
            versions = self.matches[key].setdefault(field, {})
            # Keep earliest observed representative; compare all repeat observations.
            prior = versions.get(signature)
            if prior is None or as_utc(record["observed_at_utc"]) < as_utc(prior["observed_at_utc"]):
                versions[signature] = record

    def result(self):
        unique = {field: Counter() for field in FIELDS}
        per_scope = defaultdict(lambda: {field: Counter() for field in FIELDS})
        index = []
        for key, fields in sorted(self.matches.items()):
            for field in FIELDS:
                versions = fields.get(field, {})
                row = next(iter(versions.values())) if len(versions) == 1 else None
                if key in self.conflicts:
                    status = "IDENTITY_CONFLICT"
                elif len(versions) > 1:
                    status = "CONFLICTING_OR_INVALID_REPEAT"
                elif row is None:
                    status = "UNAVAILABLE"
                else:
                    status = "UNIQUE_VALUE_PAIR_UNAPPROVED"
                    index.append(row)
                unique[field][status] += 1
                per_scope[key[0]][field][status] += 1
        return {"schema": "kb3-owner-a5-value-review-v1",
                "observations": self.reasons, "native_period_labels": self.periods,
                "fields": self.fields, "unique_fixtures": len(self.matches),
                "unique_by_field": unique, "per_scope": per_scope,
                "regular_time_semantics_proven": False,
                "bookmaker_compatibility_proven": False,
                "independent_host_attestation_verified": False,
                "settlement_eligible": False, "training_authorized": False,
                "provider_api_calls": 0}, index


def outside(path, key):
    resolved = path.resolve()
    if resolved.is_relative_to(ROOT.resolve()) or resolved == key.resolve() or resolved.exists():
        raise ValueError("OUTPUT_MUST_BE_NEW_AND_OUTSIDE_REPO")


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as handle:
        json.dump(value, handle, sort_keys=True, indent=2)
        handle.write("\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--owner-key", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--private-index", required=True, type=Path)
    args = parser.parse_args()
    try:
        for path in (args.out, args.private_index):
            outside(path, args.owner_key)
        if args.out.resolve() == args.private_index.resolve():
            raise ValueError("OUTPUT_PATH_COLLISION")
        review = Review()
        evidence = audit_archives(ROOT, args.owner_key, stat_observer=review.observe)
        report, index = review.result()
        report.update(archive_inventory_sha256=evidence["archive_inventory_sha256"],
                      archives=evidence["archives"], raw_access=evidence["raw_access"],
                      private_index_rows=len(index))
        write(args.private_index, {"schema": "kb3-private-unapproved-a5-index-v1", "rows": index})
        write(args.out, report)
    except Exception:
        raise SystemExit("A5_OWNER_REVIEW_FAILED") from None
    print("A5_OWNER_REVIEW_COMPLETED_SHARE_ONLY_AGGREGATE")


if __name__ == "__main__":
    main()
