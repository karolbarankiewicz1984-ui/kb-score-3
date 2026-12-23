"""Synthetic tests: native 90min targets, binary scoring and independence."""
from copy import deepcopy
import math
import unittest

from research.t16_5.audit_goal_markets import (
    MARKETS, binary_metrics, earlier_frequency, market_pairs, split_summary, verified_pairs,
)


class GoalMarketAudit(unittest.TestCase):
    def setUp(self):
        self.payload = {"p_over": {"1.5": .8, "2.5": .6, "3.5": .4}, "p_btts_yes": .55}

    def labels(self, home, away):
        return [v[1] for v in market_pairs(self.payload, home, away).values()]

    def test_exact_lines_and_btts(self):
        self.assertEqual(self.labels(0, 0), [0,0,0,0])
        self.assertEqual(self.labels(2, 0), [1,0,0,0])
        self.assertEqual(self.labels(1, 1), [1,0,0,1])
        self.assertEqual(self.labels(2, 1), [1,1,0,1])
        self.assertEqual(self.labels(4, 0), [1,1,1,0])

    def test_missing_line(self):
        self.payload["p_over"].pop("2.5")
        with self.assertRaisesRegex(ValueError, "EXACT_LINES"):
            self.labels(1, 1)

    def test_extra_line(self):
        self.payload["p_over"]["4.5"] = .2
        with self.assertRaisesRegex(ValueError, "EXACT_LINES"):
            self.labels(1, 1)

    def test_missing_btts(self):
        self.payload.pop("p_btts_yes")
        with self.assertRaisesRegex(ValueError, "INVALID_PROBABILITY"):
            self.labels(1, 1)

    def test_bad_probs(self):
        for value in (0,1,-1,1.1,float("nan"),float("inf"),True,"0.5"):
            with self.subTest(value=value):
                self.payload["p_btts_yes"] = value
                with self.assertRaisesRegex(ValueError, "INVALID_PROBABILITY"):
                    self.labels(1, 1)

    def test_bad_score(self):
        for value in (-1,31,True,1.0,"1"):
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, "SCORE_90MIN"):
                    self.labels(value, 1)

    def test_line_monotonicity(self):
        self.payload["p_over"]["3.5"] = .65
        with self.assertRaisesRegex(ValueError, "OVER_MONOTONIC"):
            self.labels(0, 0)

    def test_btts_subset(self):
        self.payload["p_btts_yes"] = .85
        with self.assertRaisesRegex(ValueError, "BTTS_NOT_SUBSET"):
            self.labels(0, 0)

    def test_binary_sum2(self):
        r = binary_metrics([(.8, 1), (.2, 0)])
        self.assertAlmostEqual(r["brier_sum2"], .08)
        self.assertAlmostEqual(r["log_loss"], -math.log(.8))
        self.assertAlmostEqual(r["ece_event_10bins"], .2)
        self.assertEqual(r["accuracy_event_threshold_0_5"], 1)

    def test_constant_half(self):
        r = binary_metrics([(.5, 1), (.5, 0)])
        self.assertEqual(r["brier_sum2"], .5)
        self.assertAlmostEqual(r["log_loss"], math.log(2))
        self.assertEqual(r["ece_event_10bins"], 0)

    def test_invalid_binary_pair(self):
        for pairs in ([(.6, "1")],[(.6, 2)],[(1, 1)],[(.6, True)]):
            with self.assertRaisesRegex(ValueError, "BAD_BINARY_PAIR"):
                binary_metrics(pairs)

    def test_empty(self):
        with self.assertRaisesRegex(ValueError,"EMPTY_METRICS"):
            binary_metrics([])
        with self.assertRaisesRegex(ValueError,"EMPTY_FIT"):
            earlier_frequency([])

    def test_laplace(self):
        self.assertEqual(earlier_frequency([(.5,1)]), 2/3)
        self.assertEqual(earlier_frequency([(.5,0)]), 1/3)

    def test_protected_id_rejects_before_db_read(self):
        with self.assertRaisesRegex(ValueError,"PROTECTED_OR_DUPLICATED_ID"):
            verified_pairs(None, ["locked"], {"locked"}, None)

    def test_duplicate_id_rejects_before_db_read(self):
        with self.assertRaisesRegex(ValueError,"PROTECTED_OR_DUPLICATED_ID"):
            verified_pairs(None, ["a", "a"], set(), None)

    def row(self, fid, native, capture, settled, h, a):
        return {"fid":fid, "native":native, "league":"BEL", "capture":capture,
                "settled":settled,"targets":market_pairs(self.payload,h,a)}

    def example(self):
        f = self.row("f","f","2026-01-01T10:00:00Z","2026-01-01T23:00:00Z",2,1)
        e = self.row("e","e","2026-01-02T10:00:00Z","2026-01-02T23:00:00Z",0,0)
        return f, e

    def test_fit_prior_does_not_use_eval(self):
        f,e=self.example()
        r=split_summary([f],[e])
        self.assertEqual(set(r),set(MARKETS))
        self.assertEqual(r["btts_yes"]["fit_only_laplace_probability"],2/3)
        self.assertEqual(r["btts_yes"]["diagnostic_raw"]["positive"],0)

    def test_id_overlap(self):
        f,e=self.example()
        with self.assertRaisesRegex(ValueError,"FIT_EVAL_OVERLAP"):
            split_summary([f],[dict(e,fid="f")])

    def test_fixture_overlap(self):
        f,e=self.example()
        with self.assertRaisesRegex(ValueError,"FIXTURE_OVERLAP"):
            split_summary([f],[dict(e,native="f")])

    def test_chronology(self):
        f,e=self.example()
        with self.assertRaisesRegex(ValueError,"CHRONOLOGY"):
            split_summary([f],[dict(e,capture=f["capture"])])


if __name__ == "__main__":
    unittest.main()
