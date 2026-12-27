"""Synthetic T15.5 regression checks; no provider/private DB."""
import unittest
from unittest.mock import patch
from datetime import timedelta
import math
from fractions import Fraction

import kb3_t15_5_pol_fouls_referee_benchmark as t
from test_t15_4_pol_rolling_profiles import match, START

def example(i,h,home="team_a",away="team_b",sides=(10,8),season=t.r.SEASON,ref="referee_a"):
    v=match(i,h,ref=ref,v=sum(sides) if sides is not None else None,season=season)
    v.update(home=home,away=away,sides=sides)
    return v

def matrix(rows):
    return t.feature_rows(rows,t.r.make_features(rows)[t.EVENT])

def target(rows,i):
    return next(v for v in matrix(rows) if v["id"]==str(i))

def fitted(i,split=t.DEV,base=20,z=.2,y=30,active=True,ko=START):
    return dict(id=str(i),split=split,base=base,z=z,y=y,active=active,ko=ko.isoformat(),ref_n=2 if active else 0)

def warmup():
    return example(0,-24,season="2024/2025",sides=(12,8))

class BenchmarkTests(unittest.TestCase):
    def test_feature_reuses_t154_row_scope(self):
        rows=[warmup(),example(1,0),example(2,24,sides=None)]
        f=matrix(rows)
        self.assertEqual([v["id"] for v in f],["1","2"])
        self.assertEqual(len(t.attach_labels(f,rows)),1)
    def test_team_baseline_committed_conceded(self):
        # Prior per side=10, team_a history 16 committed/4 conceded,
        # team_b is absent; each side shrunk by 10. Totals balance at 20.
        rows=[example(0,0,away="team_c",sides=(16,4))]
        self.assertAlmostEqual(t.team_base(rows,"team_a","team_b",Fraction(20)),20)
        # 30 total for team_a, league total prior=20 => team term raises base.
        rows=[example(0,0,away="team_c",sides=(20,10))]
        self.assertAlmostEqual(t.team_base(rows,"team_a","team_b",Fraction(20)),20+5/11)
    def test_team_side_orientation(self):
        rows=[example(0,0,home="team_c",away="team_a",sides=(10,20))]
        self.assertAlmostEqual(t.team_base(rows,"team_a","team_b",Fraction(20)),20+5/11)
    def test_missing_teams_fallback(self):
        self.assertEqual(t.team_base([],"team_a","team_b",Fraction(24)),24)
    def test_feature_no_target_same_kickoff_future(self):
        rows=[warmup(),example(1,0),example(2,24),example(3,24),example(4,48)]
        f=target(rows,2)
        for v in rows[2:]:
            v["sides"]=(100,100);v["values"]["fouls"]=200
        self.assertEqual(f,target(rows,2))
    def test_maturity_and_cutoff(self):
        rows=[warmup(),example(1,0,sides=(99,1)),example(2,4.49)]
        self.assertEqual(target(rows,2)["ref_n"],1)
        rows[2]["ko"]=START+timedelta(hours=4.5)
        self.assertEqual(target(rows,2)["ref_n"],2)
    def test_target_missing_label_not_feature(self):
        rows=[warmup(),example(1,0),example(2,24)]
        before=matrix(rows)
        rows[-1]["values"]["fouls"]=None;rows[-1]["sides"]=None
        self.assertEqual(before,matrix(rows))
    def test_zero_ref_same_prediction(self):
        rows=[warmup(),example(1,0,ref=None),example(2,24,ref="referee_b")]
        f=matrix(rows)
        self.assertTrue(all(v["z"]==0 and not v["active"] for v in f))
        self.assertTrue(all(v["mu_base"]==v["mu_ref"] for v in t.predict(f,1,1.7)))
    def test_minimum_two_history(self):
        rows=[warmup(),example(1,0),example(2,24)]
        self.assertFalse(target(rows,1)["active"]);self.assertTrue(target(rows,2)["active"])
    def test_ref_profile_is_ratio(self):
        rows=[warmup(),example(1,0,sides=(20,20)),
              example(2,24,sides=(5,5),ref="referee_b"),example(3,48)]
        q=t.r.make_features(rows)[t.EVENT][-1]["fields"]["fouls"]
        self.assertAlmostEqual(target(rows,3)["z"],math.log(float(Fraction(*q["shrunk"])/Fraction(*q["league_mean"]))))
    def test_missing_prior_fails_closed(self):
        rows=[example(1,0)]
        with self.assertRaises(t.schema.Stop):matrix(rows)
    def test_prior_sum_mismatch_fails_closed(self):
        rows=[warmup(),example(1,0)]
        rows[0]["sides"]=(99,99)
        with self.assertRaises(t.schema.Stop):matrix(rows)
    def test_determinism_input_order(self):
        rows=[warmup(),example(1,0),example(2,24)]
        self.assertEqual(matrix(rows),matrix(list(reversed(rows))))
    def test_fit_positive_slope_for_positive_signal(self):
        rows=[fitted(i,z=z,y=y) for i,(z,y) in enumerate([(-.2,12),(.2,28)]*40)]
        scale,beta=t.fit(rows)
        self.assertAlmostEqual(scale,1)
        self.assertGreater(beta,0);self.assertLessEqual(beta,t.BETAMAX)
    def test_fit_negative_slope(self):
        rows=[fitted(i,z=z,y=y) for i,(z,y) in enumerate([(-.2,28),(.2,12)]*40)]
        self.assertLess(t.fit(rows)[1],0)
    def test_fit_no_active_reference_zero(self):
        self.assertAlmostEqual(t.fit([fitted(1,z=0,active=False)])[1],0,places=12)
    def test_fit_rejects_nondev(self):
        with self.assertRaises(t.schema.Stop):t.fit([fitted(1,split=t.VALID)])
    def test_training_maturity_and_no_validation_labels(self):
        old=START-timedelta(days=1)
        rows=[fitted(i,ko=old) for i in range(65)]
        rows.extend([fitted(66,ko=START-timedelta(hours=4)),fitted(67,split=t.VALID)])
        train,cut=t.training_rows(rows,rows)
        self.assertEqual(len(train),65)
        self.assertEqual(cut,START-timedelta(minutes=90))
        self.assertNotIn("66",{v["id"] for v in train})
        self.assertNotIn("67",{v["id"] for v in train})
    def test_training_insufficient_fails(self):
        rows=[fitted(0,ko=START-timedelta(days=1)),fitted(1,split=t.VALID)]
        with self.assertRaises(t.schema.Stop):t.training_rows(rows,rows)
    def test_heldout_outcome_cannot_change_fit(self):
        rows=[fitted(i,ko=START-timedelta(days=1)) for i in range(65)]
        rows.append(fitted(90,split=t.VALID))
        train,_=t.training_rows(rows,rows);f=t.fit(train)
        rows[-1]["y"]=10000
        self.assertEqual(f,t.fit(t.training_rows(rows,rows)[0]))
    def test_poisson_metrics(self):
        self.assertAlmostEqual(t.over_probability(1,.5),1-math.exp(-1))
        self.assertAlmostEqual(t.poisson_nll(0,4),4)
        g=[dict(y=4,mu_base=2,mu_ref=4)]
        self.assertEqual(t.scores(g,"mu_ref")["mae"],0)
        self.assertLess(t.scores(g,"mu_ref")["nll"],t.scores(g,"mu_base")["nll"])
        observed,q,brier,ll=t.market(g,"mu_ref",3.5)
        self.assertEqual(observed,1);self.assertAlmostEqual(brier,(1-q)**2)
        self.assertAlmostEqual(ll,-math.log(q))
    def test_diagnostic_rule_requires_both_splits(self):
        preds=[dict(split=s,y=20,mu_base=18,mu_ref=20) for s in (t.VALID,t.RESERVE)]
        self.assertTrue(t.diagnostic_signal(preds))
        preds[1]["mu_ref"]=25
        self.assertFalse(t.diagnostic_signal(preds))
    def test_prior_digest_mismatch_fails_before_fit(self):
        rows=[{}]*918
        features={k:[{}]*306 for k in t.r.MODES}
        with self.assertRaisesRegex(t.schema.Stop,"T15_4_FEATURE_SHA_DRIFT"):
            t.verify_t154(rows,features)

if __name__=="__main__":unittest.main()
