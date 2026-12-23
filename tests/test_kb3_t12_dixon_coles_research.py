"""Offline algebra/contract only. No observed match outcomes or fitting."""
import math
import unittest
from dataclasses import replace
from src.kb3_step13_baseline import BaselineParameters, BaselineSafetyError
from src.kb3_step15_goal_markets import markets_from_lambdas as independent, validate_goal_markets
from src.kb3_t12_dixon_coles_research import (
    RHO_CHALLENGER, joint_score_distribution, markets_from_lambdas as dc,
)


class DixonColesResearchTests(unittest.TestCase):
    def assertNestedAlmostEqual(self, a, b):
        if isinstance(a, dict):
            self.assertEqual(set(a), set(b))
            for k in a:
                self.assertNestedAlmostEqual(a[k], b[k])
        elif isinstance(a, list):
            self.assertEqual(len(a), len(b))
            for x, y in zip(a, b):
                self.assertNestedAlmostEqual(x, y)
        else:
            self.assertAlmostEqual(a, b, delta=2e-12)

    def test_zero_rho_step15_parity(self):
        for h, a in ((1.6, 1.2), (0.001, 8), (1e-6, 1e-6), (8, 8), (2, 2)):
            with self.subTest(h=h, a=a):
                old, new = independent(h, a), dc(h, a, rho=0)
                for k in ("p_1x2", "p_over", "p_under", "p_btts", "team_goals",
                          "top_5_scorelines", "expected_goals", "retained_joint_mass_before_normalization"):
                    self.assertNestedAlmostEqual(old[k], new[k])

    def test_four_cells_only_and_exact_tau(self):
        h, a, r = 1.6, 1.2, -0.05
        old, _ = joint_score_distribution(h, a, rho=0)
        new, _ = joint_score_distribution(h, a, rho=r)
        tau = {(0, 0): 1-h*a*r, (0, 1): 1+h*r,
               (1, 0): 1+a*r, (1, 1): 1-r}
        for (i, j, p), (i2, j2, q) in zip(old, new):
            self.assertEqual((i,j), (i2,j2))
            self.assertAlmostEqual(q, p*tau.get((i,j), 1), delta=1e-16)

    def test_joint_mass_and_nonnegative_grid(self):
        for h in (1e-6, 0.1, 1.6, 3, 8):
            for a in (1e-6, 0.2, 1.2, 4, 8):
                for r in (-0.05, 0., 0.5*min(1., 1/(h*a))):
                    with self.subTest(h=h, a=a, rho=r):
                        joint, mass = joint_score_distribution(h, a, rho=r)
                        self.assertTrue(all(0 <= v <= 1 for _, _, v in joint))
                        self.assertAlmostEqual(math.fsum(v for _, _, v in joint), 1, places=12)
                        self.assertAlmostEqual(mass, 1, delta=2e-12)

    def test_team_marginals_preserved(self):
        for h, a in ((0.1, 0.2), (1.6, 1.2), (8, 8), (1e-6, 8)):
            self.assertNestedAlmostEqual(independent(h, a)["team_goals"], dc(h, a)["team_goals"])
            old, _ = joint_score_distribution(h, a, rho=0)
            new, _ = joint_score_distribution(h, a, rho=RHO_CHALLENGER)
            for idx in (0, 1):
                for k in {row[idx] for row in old}:
                    self.assertAlmostEqual(math.fsum(row[2] for row in old if row[idx]==k),
                                           math.fsum(row[2] for row in new if row[idx]==k), delta=2e-12)

    def test_analytic_draw_and_binary_market_deltas(self):
        h, a, r = 1.6, 1.2, -0.05
        old, new = independent(h, a), dc(h, a, rho=r)
        p11 = math.exp(-h-a)*h*a/old["retained_joint_mass_before_normalization"]
        for key, delta in (("1", r*p11), ("2", r*p11), ("X", -2*r*p11)):
            self.assertAlmostEqual(new["p_1x2"][key]-old["p_1x2"][key], delta, delta=2e-12)
        self.assertAlmostEqual(new["p_btts"]["yes"]-old["p_btts"]["yes"], -r*p11, delta=2e-12)
        self.assertAlmostEqual(new["p_over"]["1.5"]-old["p_over"]["1.5"], -r*p11, delta=2e-12)

    def test_higher_total_goals_unchanged(self):
        for h, a in ((1.6, 1.2), (8, 8), (0.2, 0.3)):
            for line in ("2.5", "3.5"):
                self.assertAlmostEqual(independent(h,a)["p_over"][line], dc(h,a)["p_over"][line], delta=2e-12)

    def test_positive_rho_reduces_draw(self):
        self.assertLess(dc(1.6, 1.2, rho=0.1)["p_1x2"]["X"], independent(1.6, 1.2)["p_1x2"]["X"])

    def test_swap_symmetry(self):
        x, y = dc(1.2, 2.4), dc(2.4, 1.2)
        self.assertAlmostEqual(x["p_1x2"]["1"], y["p_1x2"]["2"], delta=2e-12)
        self.assertAlmostEqual(x["p_1x2"]["X"], y["p_1x2"]["X"], delta=2e-12)
        self.assertNestedAlmostEqual(x["p_over"], y["p_over"])
        self.assertNestedAlmostEqual(x["team_goals"]["home"], y["team_goals"]["away"])

    def test_impossible_rho_rejected(self):
        for h, a, r in ((8,8,0.02),(8,1,-0.13),(1,1,1.1),(1,8,-0.13)):
            with self.assertRaises(BaselineSafetyError):
                dc(h,a,rho=r)

    def test_exact_boundaries_with_zero_probability(self):
        for r in (-0.5, 0.25):
            joint, _ = joint_score_distribution(2, 2, rho=r)
            self.assertTrue(any(v == 0 for _, _, v in joint))
            self.assertAlmostEqual(sum(v for _, _, v in joint), 1, places=12)

    def test_invalid_inputs_rejected(self):
        for x in (0, -1, 9, True, float("nan"), float("inf"), "1.0", None):
            for h,a in ((x, 1.2), (1.6, x)):
                with self.assertRaises(BaselineSafetyError):
                    dc(h,a)
        for r in (True, float("nan"), float("inf"), "0", None):
            with self.assertRaises(BaselineSafetyError):
                dc(1.6,1.2,rho=r)
        with self.assertRaises(BaselineSafetyError):
            dc(1.6,1.2,params={})

    def test_unresolved_tail_rejected(self):
        with self.assertRaises(BaselineSafetyError):
            dc(8,8,params=replace(BaselineParameters(), poisson_max_goals=16))

    def test_all_markets_and_scorelines_from_joint(self):
        for h,a in ((1e-6,1e-6), (1.6,1.2), (8,8)):
            f=dc(h,a)
            self.assertTrue(validate_goal_markets(f))
            j,_=joint_score_distribution(h,a,rho=RHO_CHALLENGER)
            best=[{"home":i,"away":a,"probability":v}
                  for i,a,v in sorted(j,key=lambda row:(-row[2],row[0],row[1]))[:5]]
            self.assertEqual(f["top_5_scorelines"],best)
            for line in f["p_over"]:
                self.assertAlmostEqual(f["p_over"][line]+f["p_under"][line],1,places=12)

    def test_research_flags_and_no_baseline_mutation(self):
        old=independent(1.6,1.2)
        x=dc(1.6,1.2)
        self.assertEqual(x,dc(1.6,1.2))
        self.assertEqual(old,independent(1.6,1.2))
        self.assertEqual(x["rho"], -0.05)
        self.assertTrue(x["research_only"])
        for k in ("production_approved", "trained_or_calibrated_here", "training_allowed"):
            self.assertFalse(x[k])
