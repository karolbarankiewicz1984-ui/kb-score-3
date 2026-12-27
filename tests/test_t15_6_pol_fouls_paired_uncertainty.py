"""Synthetic T15.6 paired cluster checks, no private DB or provider."""
from datetime import datetime, timezone, timedelta
from unittest.mock import patch
import unittest
import math

import kb3_t15_6_pol_fouls_paired_uncertainty as m

START=datetime(2026,1,5,12,tzinfo=timezone.utc) # Monday

def pair(i,w=0,*,day=0,y=20,base=21,ref=20,split=m.VALID):
    return {"id":str(i),"ko":(START+timedelta(weeks=w,days=day)).isoformat(),
            "split":split,"y":y,"mu_base":base,"mu_ref":ref}

def cohort(w=8,n=8,*,base=21,ref=20):
    return [pair(i*n+j,i,day=j%7,base=base,ref=ref) for i in range(w) for j in range(n)]

class UncertaintyTests(unittest.TestCase):
    def test_match_losses_and_sign(self):
        v=pair(1,y=20,base=23,ref=21)
        ls=m.match_losses(v)
        self.assertEqual(ls[1],(3,1));self.assertEqual(ls[2],(9,1))
        self.assertLess(ls[0][1],ls[0][0])
        self.assertEqual(len(ls),len(m.METRICS))
    def test_market_losses_match_t15_5(self):
        v=pair(1,y=28,base=25,ref=28)
        ls=m.match_losses(v)
        for i,line in enumerate(m.t.LINES):
            a=m.t.market([v],"mu_base",line);b=m.t.market([v],"mu_ref",line)
            self.assertEqual(ls[3+i],(a[2],b[2]));self.assertEqual(ls[6+i],(a[3],b[3]))
    def test_week_calendar_and_pairing(self):
        group=[pair(1,0,day=6),pair(2,1),pair(3,0)]
        blocks=m.week_blocks(group)
        self.assertEqual([v["n"] for v in blocks],[2,1])
        self.assertEqual(blocks[0]["week"],"2026-W02")
        self.assertEqual(blocks[1]["week"],"2026-W03")
    def test_duplicate_match_rejected(self):
        with self.assertRaises(m.schema.Stop):
            m.week_blocks([pair(1),pair(1,1)])
    def test_split_mixing_rejected(self):
        with self.assertRaises(m.schema.Stop):
            m.week_blocks([pair(1),pair(2,split=m.RESERVE)])
    def test_all_metrics_fallback_zero(self):
        result=m.uncertainty(cohort(base=20,ref=20),123,reps=100)
        self.assertTrue(result["interval_available"])
        for v in result["metrics"].values():
            self.assertEqual((v["delta"],v["lo"],v["hi"],v["loo_min"],v["loo_max"]),(0,0,0,0,0))
            self.assertEqual((v["week_better"],v["week_worse"]),(0,0))
    def test_uniform_improvement(self):
        result=m.uncertainty(cohort(),123,reps=100)
        v=result["metrics"]["MAE"]
        self.assertEqual((v["delta"],v["lo"],v["hi"]),(-1,-1,-1))
        self.assertEqual((v["week_better"],v["week_worse"]),(8,0))
    def test_uniform_harm(self):
        result=m.uncertainty(cohort(base=20,ref=21),123,reps=100)
        self.assertEqual(result["metrics"]["MAE"]["lo"],1)
        self.assertEqual(result["metrics"]["MAE"]["week_worse"],8)
    def test_match_weighted_not_week_average(self):
        group=[pair(0,y=20,base=20,ref=24)]
        group.extend(pair(i,1,y=20,base=22,ref=20) for i in range(1,10))
        d=m.deltas(m.week_blocks(group))
        self.assertAlmostEqual(d[1],(4-9*2)/10)
        self.assertAlmostEqual(d[2],math.sqrt(16/10)-math.sqrt(36/10))
    def test_resampled_duplicates_count(self):
        blocks=m.week_blocks([pair(0,y=20,base=20,ref=24),pair(1,1,y=20,base=22,ref=20)])
        self.assertAlmostEqual(m.deltas([blocks[0],blocks[0],blocks[1]])[1],2)
    def test_insufficient_weeks(self):
        result=m.uncertainty(cohort(w=6,n=10),123,reps=100)
        self.assertFalse(result["interval_available"])
        self.assertIsNone(result["metrics"]["NLL"]["lo"])
        self.assertIsNotNone(result["metrics"]["NLL"]["loo_min"])
    def test_insufficient_match_count(self):
        result=m.uncertainty(cohort(w=8,n=5),123,reps=100)
        self.assertFalse(result["interval_available"])
        self.assertIsNone(result["metrics"]["MAE"]["hi"])
    def test_single_week_loo_na(self):
        result=m.uncertainty(cohort(w=1,n=60),123,reps=100)
        self.assertIsNone(result["metrics"]["MAE"]["loo_min"])
    def test_exact_week_gate(self):
        result=m.uncertainty(cohort(w=7,n=8),123,reps=100)
        self.assertTrue(result["interval_available"])
    def test_seed_deterministic_input_order(self):
        group=cohort()
        for v in group[::3]:v["mu_ref"]=22
        a=m.uncertainty(group,123,reps=100)
        self.assertEqual(a,m.uncertainty(list(reversed(group)),123,reps=100))
    def test_loo_can_reveal_single_week(self):
        group=[pair(i,0,y=20,base=20,ref=24) for i in range(8)]
        group.extend(pair(i*8+j,i,y=20,base=21,ref=20) for i in range(1,8) for j in range(8))
        v=m.uncertainty(group,123,reps=100)["metrics"]["MAE"]
        self.assertAlmostEqual(v["loo_min"],-1)
        self.assertGreater(v["loo_max"],v["loo_min"])
    def test_percentile_interpolation(self):
        self.assertAlmostEqual(m.percentile([0,10,20,30],.25),7.5)
        self.assertEqual(m.percentile([2],.975),2)
    def test_invalid_finite_input_rejected(self):
        with self.assertRaises(m.schema.Stop):m.match_losses(pair(1,base=float("nan")))
        with self.assertRaises(m.schema.Stop):m.match_losses(pair(1,y=-1))
    def test_print_precision_tolerance(self):
        self.assertTrue(m.close_numbers([1.00004999],[1],4))
        self.assertFalse(m.close_numbers([1.00008],[1],4))
        self.assertFalse(m.close_numbers([float("nan")],[1],4))
    def test_score_drift_blocks(self):
        with self.assertRaisesRegex(m.schema.Stop,"T15_5_PAIR_DRIFT"):
            m.verify_scores([pair(0)])
    def test_score_drift_on_full_count(self):
        group=[pair(i,split=m.DEV) for i in range(103)]
        group.extend(pair(103+i,split=m.VALID) for i in range(61))
        group.extend(pair(164+i,split=m.RESERVE) for i in range(61))
        with self.assertRaisesRegex(m.schema.Stop,"T15_5_ALL_SCORE_DRIFT"):
            m.verify_scores(group)
    def test_frozen_predictions_never_fit(self):
        matrix=[{"id":"x"}];train=[{"active":i<63,"ref_n":5 if i<21 else 2} for i in range(102)]
        cut=datetime.fromisoformat(m.FIT_CUTOFF)
        with patch.object(m.r,"make_features",return_value={m.t.EVENT:[]}), \
             patch.object(m.t,"verify_t154"),patch.object(m.t,"feature_rows",return_value=matrix), \
             patch.object(m.p,"sha",return_value=m.MATRIX_SHA),patch.object(m.t,"attach_labels",return_value=[]), \
             patch.object(m.t,"training_rows",return_value=(train,cut)), \
             patch.object(m.t,"fit",side_effect=AssertionError("refit forbidden")), \
             patch.object(m.t,"predict",return_value=[pair(0)]) as predict,patch.object(m,"verify_scores"):
            self.assertEqual(m.frozen_predictions([]),[pair(0)])
            predict.assert_called_once_with([],m.SCALE,m.BETA)
    def test_frozen_matrix_drift_blocks_before_prediction(self):
        with patch.object(m.r,"make_features",return_value={m.t.EVENT:[]}), \
             patch.object(m.t,"verify_t154"),patch.object(m.t,"feature_rows",return_value=[]), \
             patch.object(m.p,"sha",return_value="wrong"),patch.object(m.t,"predict") as predict:
            with self.assertRaisesRegex(m.schema.Stop,"T15_5_MATRIX_SHA_DRIFT"):
                m.frozen_predictions([])
            predict.assert_not_called()

if __name__=="__main__":unittest.main()
