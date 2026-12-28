"""ID-only R13 reconciliation tests."""

from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from research.t16 import r13_metadata_reconciliation as r13


def occurrence(native, *, kickoff="2026-12-01T18:00:00Z", home="t_111111", away="t_222222",
               role="HISTORY_FEATURE"):
    return dict(zip(r13.IDENTITY_FIELDS, ("FRA", native, home, away, kickoff), strict=True)) | {"role": role}


def witness(row):
    return r13.fixture(*(row[key] for key in r13.IDENTITY_FIELDS))


class R13ReconciliationTests(unittest.TestCase):
    def test_existing_verified_native_catalog_improves_m0_coverage_per_occurrence(self):
        same = occurrence("m_111111")
        outside = occurrence("m_222222")
        report = r13.reconcile([same, outside, outside | {"role": "SETTLED"}],
                               {"M0_720": [witness(same)], "STEP17_XG": [witness(outside)]})
        self.assertEqual(report["status_counts"], {"CONFIRMED_M0": 1, "CONFIRMED_NATIVE_OUTSIDE_M0": 2})
        self.assertEqual(report["distinct_native_keys"], 2)
        self.assertEqual(report["unresolved_by_previous_m0_identity_rule"], 2)
        self.assertEqual(report["newly_corroborated_by_existing_native_metadata"], 2)

    def test_no_inference_from_111111_sides_and_clock_or_r13_repeat(self):
        row = occurrence("m_333333")
        report = r13.reconcile([row, row], {"STEP17_XG": [witness(occurrence("m_444444"))]})
        self.assertEqual(report["status_counts"], {"NO_EXISTING_METADATA": 2})
        self.assertEqual(report["newly_corroborated_by_existing_native_metadata"], 0)

    def test_conflicting_ordered_sides_blocks_even_with_second_exact_source(self):
        row = occurrence("m_333333")
        different = occurrence("m_333333", home="t_222222", away="t_111111")
        report = r13.reconcile([row], {"STEP17_XG": [witness(row)], "A7_R13": [witness(different)]})
        self.assertEqual(report["status_counts"], {"SIDE_CONFLICT": 1})

    def test_changed_time_needs_review_and_never_uses_fuzzy_match(self):
        row = occurrence("m_555555")
        different = occurrence("m_555555", kickoff="2026-12-01T18:05:00Z")
        report = r13.reconcile([row, different], {"M0_720": [witness(row)]})
        self.assertEqual(report["status_counts"], {"KICKOFF_REVIEW": 2})
        self.assertEqual(report["unresolved_by_previous_m0_identity_rule"], 0)

    def test_catalog_queries_identity_columns_and_refuses_wrong_pin(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "meta.sqlite"
            columns = r13.IDENTITY_FIELDS
            row = occurrence("m_666666")
            with closing(sqlite3.connect(path)) as db:
                db.execute("CREATE TABLE meta (" + ",".join(columns) + ", outcome)")
                db.execute("INSERT INTO meta VALUES (?,?,?,?,?,?)",
                           (*(row[k] for k in columns), "secret"))
                db.commit()
            pin = r13.cohort.hashfile(path)
            self.assertEqual(r13.sqlite_identities(path, pin, "meta", columns), [witness(row)])
            with self.assertRaisesRegex(ValueError, "R13_CATALOG_PIN"):
                r13.sqlite_identities(path, "0" * 64, "meta", columns)
            self.assertEqual(r13.cohort.hashfile(path), pin)

    def test_original_export_requires_matching_pin_and_all_456_occurrences(self):
        def row(i, status):
            return occurrence(f"m_{i:06d}") | {"crosswalk": status, "canonical_m0": None,
                                                 "freeze_sha256": "a" * 64, "scope_sha256": None}

        exact = [row(i, "EXACT") for i in range(151)]
        unresolved = [row(i, "UNRESOLVED") for i in range(151, 302)]
        retained = exact + [exact[0]] * 199 + unresolved + [unresolved[0]] * 305
        saved = {"observed_at_utc": r13.BASELINE_OBSERVED_UTC,
                 "m0_snapshot_sha256": r13.REPLAY_SNAPSHOT_SHA256,
                 "schema": "KB3_T16_4_USERLAND_INVENTORY_V1", "admission_proof": False,
                 "consumers": {"R13": {"status": "OBSERVED_ID_ONLY", "records": retained}}}
        with patch.object(r13.owner_export, "latest_inventory", return_value=saved):
            catalog = [witness(r) for r in exact]
            all_rows, original_456 = r13.recorded_inventory(Path("/not-used"), catalog)
            self.assertEqual(len(all_rows), 806)
            self.assertEqual(len(original_456), 456)
            with self.assertRaisesRegex(ValueError, "R13_RECORDED_INVENTORY_DRIFT"):
                r13.recorded_inventory(Path("/not-used"), catalog[:-1])

    def test_eng_is_out_of_scope_and_a7_requires_existing_pin(self):
        with self.assertRaisesRegex(ValueError, "R13_IDENTITY_SCOPE"):
            witness(occurrence("m_666666") | {"league": "ENG"})
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "a7.json"
            path.write_text('{"split":{}}')
            with self.assertRaisesRegex(ValueError, "R13_A7_COHORT_PIN"):
                r13.a7_identities(path)
