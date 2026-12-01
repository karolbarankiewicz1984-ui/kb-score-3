import copy
import unittest

from scripts.kb3_p2_period_evidence import collect, period_review, safe_label
from test_kb3_p2_source_contract import stats


def sample():
    p = stats()["data"]["periods"][0]
    p["period"] = "All"
    a, b = copy.deepcopy(p), copy.deepcopy(p)
    a["period"], b["period"] = "FirstHalf", "SecondHalf"
    for item in a["groups"][0]["items"]:
        item["home"], item["away"] = "0", "0"
    row = {"field": "corners", "home": 5, "away": 0, "format": ["integer"]}
    return [p,a,b], row


class PeriodEvidenceTests(unittest.TestCase):
    def test_exact_unrecognized_labels_and_both_sides(self):
        periods, row = sample()
        self.assertEqual(period_review(periods, row),
                         ("TWO_OTHER_PERIODS_SUM_EQUALS_ALL", ("FirstHalf","SecondHalf")))
        periods[2]["groups"][0]["items"][1]["away"] = "1"
        self.assertEqual(period_review(periods, row)[0], "TWO_OTHER_PERIODS_SUM_DIFFERS_FROM_ALL")

    def test_missing_and_duplicate_and_extra_periods_not_approved(self):
        periods, row = sample()
        self.assertEqual(period_review(periods[:2], row)[0], "NOT_EXACTLY_TWO_DISTINCT_OTHER_PERIODS")
        self.assertEqual(period_review(periods+[periods[0]], row)[0], "DUPLICATE_REGULATION_PERIOD")
        extra = copy.deepcopy(periods[2])
        extra["period"] = "ExtraTime"
        self.assertEqual(period_review(periods+[extra], row)[0], "NOT_EXACTLY_TWO_DISTINCT_OTHER_PERIODS")
        periods[2]["period"] = periods[1]["period"]
        self.assertEqual(period_review(periods, row)[0], "NOT_EXACTLY_TWO_DISTINCT_OTHER_PERIODS")

    def test_index_mismatch_and_absent_side(self):
        periods, row = sample()
        self.assertEqual(period_review(periods, {**row,"home": 99})[0], "A5_INDEX_VALUES_OR_FORMAT_MISMATCH")
        del periods[1]["groups"][0]["items"][1]["away"]
        self.assertEqual(period_review(periods, row)[0], "OTHER_PERIOD_VALUE_MISSING_OR_INVALID")

    def test_index_paths_and_duplicate_rejected(self):
        row = {"field":"corners","scope":"POL","match_id":"m_123456","approval":False,
               "archive":"data/pit_sidecar/historical_multistat/2026-11-01/run-1/HISTORICAL_SOURCE.enc",
               "payload_sha256":"a"*64}
        index = {"schema":"kb3-private-unapproved-a5-index-v1","rows":[row]}
        self.assertEqual(collect(index)[1], 1)
        with self.assertRaisesRegex(ValueError, "A5_INDEX_DUPLICATE"):
            collect({**index,"rows":[row,row]})
        with self.assertRaisesRegex(ValueError, "A5_INDEX_ARCHIVE_PATH_INVALID"):
            collect({**index,"rows":[{**row,"archive":"../private/HISTORICAL_SOURCE.enc"}]})
        self.assertEqual(safe_label("bad\nlabel"), "REDACTED_INVALID_LABEL")
