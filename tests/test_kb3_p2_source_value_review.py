import copy
import json
import unittest

from scripts.kb3_p2_source_value_review import Review
from src.kb3_pit_ledger import canonical, hexdigest
from test_kb3_p2_source_contract import FIXTURE, stats


def payload():
    p = stats()
    period = p["data"]["periods"][0]
    period["period"] = "All"
    a, b = copy.deepcopy(period), copy.deepcopy(period)
    a["period"], b["period"] = "1stHalf", "2ndHalf"
    for item in a["groups"][0]["items"]:
        item["home"], item["away"] = "0", "0"
    p["data"]["periods"] += [a, b]
    return p


def observe(review, p):
    receipt = {"payload": p, "payload_sha256": hexdigest(canonical(p)),
               "completed_at_utc": "2026-11-01T20:00:00Z"}
    review.observe(receipt, FIXTURE, "synthetic-archive", "a" * 64)


class ValueReviewTests(unittest.TestCase):
    def test_exact_pairs_and_halves_no_approval_no_public_ids(self):
        review = Review()
        observe(review, payload())
        observe(review, payload())
        result, index = review.result()
        self.assertEqual(result["unique_fixtures"], 1)
        self.assertEqual(result["fields"]["corners"]["ALL_EQUALS_HALVES"], 2)
        self.assertEqual(result["unique_by_field"]["corners"]["UNIQUE_VALUE_PAIR_UNAPPROVED"], 1)
        self.assertEqual(len(index), 4)
        self.assertFalse(result["settlement_eligible"])
        self.assertFalse(result["training_authorized"])
        self.assertFalse(result["regular_time_semantics_proven"])
        self.assertTrue(all(not row["approval"] for row in index))
        self.assertNotIn(FIXTURE.match_id, json.dumps(result))
        self.assertNotIn(FIXTURE.home_id, json.dumps(result))

    def test_disagreeing_repeat_and_missing_side_are_quarantined(self):
        review = Review()
        p = payload()
        observe(review, p)
        p = copy.deepcopy(p)
        p["data"]["periods"][0]["groups"][0]["items"][1]["home"] = "8"
        observe(review, p)
        p = copy.deepcopy(p)
        del p["data"]["periods"][0]["groups"][0]["items"][0]["away"]
        observe(review, p)
        result, index = review.result()
        for field in ("corners", "fouls"):
            self.assertEqual(result["unique_by_field"][field]["CONFLICTING_OR_INVALID_REPEAT"], 1)
            self.assertFalse(any(row["field"] == field for row in index))

    def test_invalid_shot_pair_not_in_private_index(self):
        review = Review()
        p = payload()
        p["data"]["periods"][0]["groups"][0]["items"][3]["home"] = "99"
        observe(review, p)
        result, index = review.result()
        self.assertEqual(result["fields"]["total_shots"]["SHOTS_ON_TARGET_EXCEED_TOTAL"], 1)
        self.assertFalse(any(row["field"] in ("total_shots", "ShotsOnTarget") for row in index))

    def test_duplicate_all_is_not_accepted(self):
        review = Review()
        p = payload()
        p["data"]["periods"].append(copy.deepcopy(p["data"]["periods"][0]))
        observe(review, p)
        result, index = review.result()
        self.assertEqual(result["observations"]["DUPLICATE_REGULATION_PERIOD"], 1)
        self.assertEqual(index, [])

    def test_bad_period_repeat_cannot_disappear_behind_valid_observation(self):
        for bad_first in (True, False):
            review = Review()
            p = payload()
            bad = copy.deepcopy(p)
            bad["data"]["periods"].append(copy.deepcopy(bad["data"]["periods"][0]))
            for value in (bad, p) if bad_first else (p, bad):
                observe(review, value)
            result, index = review.result()
            self.assertEqual(result["unique_by_field"]["corners"]["CONFLICTING_OR_INVALID_REPEAT"], 1)
            self.assertEqual(index, [])
