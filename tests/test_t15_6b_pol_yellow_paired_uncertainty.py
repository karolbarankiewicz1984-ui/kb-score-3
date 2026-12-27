"""Offline checks for exact benchmark replay and paired week-cluster statistics."""
from contextlib import ExitStack, redirect_stdout
from copy import deepcopy
from datetime import timedelta
import io
import math
import unittest
from unittest.mock import patch

import kb3_t15_6b_pol_yellow_paired_uncertainty as u
from test_t15_4_pol_rolling_profiles import START
from test_t15_5b_pol_yellow_referee_benchmark import row

def pred(i,week=0,*,split=u.VALID,count=5,base=4.0,ref=5.0,day=0):
    return dict(id=str(i),split=split,y=count,mu_base=base,mu_ref=ref,
                ko=(START+timedelta(weeks=week,days=day)).isoformat())

def cohort(weeks=8,size=8,**kwargs):
    return [pred(w*100+i,w,**kwargs) for w in range(weeks) for i in range(size)]

class StatisticsTests(unittest.TestCase):
    def test_exact_fixed_metrics_and_market_lines(self):
        self.assertEqual(u.METRICS,("NLL","MAE","RMSE","BRIER_3.5","BRIER_4.5","BRIER_5.5",
                                    "LOGLOSS_3.5","LOGLOSS_4.5","LOGLOSS_5.5"))
        self.assertEqual(u.REPS,20000)
        self.assertEqual((u.MIN_WEEKS,u.MIN_N),(7,50))
    def test_all_match_losses_against_score_helpers(self):
        q=pred(1,count=4,base=2,ref=4)
        vals=u.match_losses(q)
        self.assertEqual(vals[0],(u.m.poisson_nll(4,2),u.m.poisson_nll(4,4)))
        self.assertEqual(vals[1:3],[(2,0),(4,0)])
        for k,line in enumerate(u.y.LINES):
            a=u.m.market([q],"mu_base",line);b=u.m.market([q],"mu_ref",line)
            for x,y in zip(vals[3+k],(a[2],b[2])):self.assertAlmostEqual(x,y)
            for x,y in zip(vals[6+k],(a[3],b[3])):self.assertAlmostEqual(x,y)
    def test_utc_iso_week_year_boundary(self):
        q=pred(1);q["ko"]="2025-12-29T00:00:00+00:00"
        self.assertEqual(u.week_key(q),"2026-W01")
    def test_whole_week_and_input_order_deterministic(self):
        rows=[pred(1,0),pred(2,0),pred(3,1),pred(4,3)]
        blocks=u.week_blocks(rows)
        self.assertEqual([x["n"] for x in blocks],[2,1,1])
        self.assertEqual(blocks,u.week_blocks(list(reversed(rows))))
    def test_unequal_week_sizes_match_weighted_and_pooled_rmse(self):
        rows=[pred(0,0,count=5,base=1,ref=5)]+[pred(i,1,count=5,base=4,ref=3) for i in range(1,5)]
        d=u.deltas(u.week_blocks(rows))
        self.assertAlmostEqual(d[1],0) # (-4 + 4*1)/5, not equal-week average
        self.assertAlmostEqual(d[2],math.sqrt(16/5)-math.sqrt(20/5))
        a=u.m.scores(rows,"mu_base");b=u.m.scores(rows,"mu_ref")
        self.assertAlmostEqual(d[0],b["nll"]-a["nll"])
        self.assertAlmostEqual(d[2],b["rmse"]-a["rmse"])
    def test_duplicate_and_mixed_split_rejected(self):
        q=pred(0)
        with self.assertRaisesRegex(u.schema.Stop,"DUPLICATE_PAIRED_MATCH"):u.week_blocks([q,q])
        with self.assertRaisesRegex(u.schema.Stop,"MIXED_SPLIT_BLOCKS"):u.week_blocks([q,pred(1,split=u.RESERVE)])
    def test_bad_loss_inputs_rejected(self):
        for bad in (dict(y=True),dict(y=-1),dict(mu_ref=0),dict(mu_base=float("nan"))):
            with self.assertRaisesRegex(u.schema.Stop,"INVALID_PAIRED_LOSS_INPUT"):
                u.match_losses(dict(pred(0),**bad))
    def test_percentile_interpolation(self):
        self.assertAlmostEqual(u.percentile([0,10,20,30],.25),7.5)
        self.assertEqual(u.percentile([0,10,20,30],1),30)
        with self.assertRaises(u.schema.Stop):u.percentile([],.5)
    def test_cluster_bootstrap_same_seed_and_week_counts(self):
        rows=cohort()
        rows[-1]=dict(rows[-1],mu_ref=2.5)
        a=u.uncertainty(rows,17,reps=200)
        b=u.uncertainty(list(reversed(rows)),17,reps=200)
        self.assertEqual(a,b);self.assertEqual((a["n"],a["weeks"],a["largest_week"]),(64,8,8))
        self.assertTrue(a["interval_available"])
        self.assertLessEqual(a["metrics"]["NLL"]["lo"],a["metrics"]["NLL"]["hi"])
    def test_bootstrap_complete_weeks_and_identical_models(self):
        rows=cohort(base=5,ref=5)
        q=u.uncertainty(rows,17,reps=200)
        for v in q["metrics"].values():
            self.assertEqual(v,dict(delta=0.0,lo=0.0,hi=0.0,week_better=0,week_worse=0,loo_min=0.0,loo_max=0.0))
    def test_small_seven_week_and_fifty_match_guards(self):
        for rows in (cohort(6,10),cohort(7,7)):
            q=u.uncertainty(rows,17,reps=10);self.assertFalse(q["interval_available"])
            self.assertTrue(all(v["lo"] is None and v["hi"] is None for v in q["metrics"].values()))
        q=u.uncertainty(cohort(7,8),17,reps=10);self.assertTrue(q["interval_available"])
    def test_single_week_no_leave_one_out(self):
        q=u.uncertainty(cohort(1,60),22,reps=10)
        self.assertIsNone(q["metrics"]["NLL"]["loo_min"])
        self.assertFalse(q["interval_available"])
    def test_week_sign_and_leave_one_out_influence(self):
        rows=[pred(i,0,count=5,base=1,ref=5) for i in range(10)]
        rows += [pred(100+w,w,count=5,base=5,ref=6) for w in range(1,8)]
        q=u.uncertainty(rows,7,reps=10)["metrics"]["MAE"]
        self.assertEqual((q["week_better"],q["week_worse"]),(1,7))
        self.assertLess(q["delta"],0);self.assertGreater(q["loo_max"],0)
    def test_empty_group_rejected(self):
        with self.assertRaises(u.schema.Stop):u.uncertainty([],1,reps=10)
    def test_descriptive_gate_both_splits_and_no_go(self):
        a=u.uncertainty(cohort(),1,reps=10)
        b=u.uncertainty(cohort(split=u.RESERVE),2,reps=10)
        results={u.VALID:a,u.RESERVE:b}
        self.assertEqual(u.diagnostic_gate(results),"STABLE_DESCRIPTIVE_SIGNAL_FORWARD_ONLY")
        for field in ("hi","loo_max"):
            bad=deepcopy(results);bad[u.VALID]["metrics"]["NLL"][field]=.01
            self.assertEqual(u.diagnostic_gate(bad),"DESCRIPTIVE_SIGNAL_UNCERTAIN_OR_UNSTABLE")
        bad=deepcopy(results);bad[u.RESERVE]["metrics"]["MAE"]["loo_max"]=.001
        self.assertEqual(u.diagnostic_gate(bad),"DESCRIPTIVE_SIGNAL_UNCERTAIN_OR_UNSTABLE")
        bad=deepcopy(results);bad[u.RESERVE]["interval_available"]=False
        self.assertEqual(u.diagnostic_gate(bad),"INSUFFICIENT_WEEK_SUPPORT")
    def test_report_aggregate_only_and_unconditional_no_go(self):
        rows=cohort()+[dict(q,id="reserve"+q["id"]) for q in cohort(split=u.RESERVE)]
        original=u.uncertainty
        with patch.object(u,"uncertainty",side_effect=lambda g,s:original(g,s,reps=10)):
            with redirect_stdout(io.StringIO()) as o:u.report(rows)
        text=o.getvalue()
        self.assertIn("T15_6B_SHARED_ISO_WEEKS_ACROSS_SPLITS 8",text)
        self.assertIn("T15_6B_GATE NO_GO_PROMOTION NO_INDEPENDENT_HOLDOUT NO_PIT",text)
        self.assertIn("T15_6B_STATUS PAIRED_RETROSPECTIVE_DIAGNOSTIC_COMPLETE",text)
        self.assertNotIn("reserve0",text)

class ReplayTests(unittest.TestCase):
    def setUp(self):
        # Actual synthetic T15.5B matrix and DEV fit, with the private receipt
        # verification replaced only by a small, known aggregate cohort.
        self.stack=ExitStack();self.addCleanup(self.stack.close)
        hist=[row(1000+i,24*(i-30),season="2024/2025",sides=(2+i%4,1+i%3),
                  ref="referee_a" if i%2 else "referee_b") for i in range(30)]
        targets=[row(i,24*i,sides=(3+i%3,1+i%2),
                     ref="referee_a" if i%2 else "referee_b") for i in range(200)]
        self.rows=hist+targets;self.add={}
        features=u.r.make_features(self.rows)
        labels={q["id"]:q["values"] for q in self.rows}
        data=u.y.matrix(self.rows,features[u.y.EVENT])
        counts={s:(sum(q["split"]==s for q in data),sum(q["split"]==s for q in data))
                for s in u.y.EXPECTED_SUPPORT}
        self.stack.enter_context(patch.object(u.y,"EXPECTED_TOTAL",(200,200)))
        self.stack.enter_context(patch.object(u.y,"EXPECTED_SUPPORT",counts))
        paired=u.y.pair(data,labels)
        train,cut,scale,beta=u.y.fit(data,paired)
        self.predictions=u.m.predict(paired,scale,beta)
        self.stack.enter_context(patch.object(u.y,"verify_refresh",return_value=(features,labels)))
        values=dict(MATRIX_SHA=u.p.sha(data),FIT_SHA=u.p.sha([scale,beta,cut.isoformat()]),
                    PREDICTIONS_SHA=u.p.sha(self.predictions),FIT_CUTOFF=cut.isoformat(),
                    SCALE_DISPLAY=f"{scale:.8f}",BETA_DISPLAY=f"{beta:.8f}",
                    EXPECTED_FIT=(len(train),sum(v["active"] for v in train),sum(v["ref_n"]>=20 for v in train),
                                  sum(v["split"]==u.DEV for v in paired)-len(train)),
                    EXPECTED_N=len(paired),SIGNAL_EXPECTED=u.y.signal(self.predictions))
        scores={};markets={}
        for s in u.r.SPLITS:
            g=[v for v in self.predictions if v["split"]==s]
            a,b=u.m.scores(g,"mu_base"),u.m.scores(g,"mu_ref")
            scores[s]=(len(g),*(round(v,5) for v in (a["obs"],a["mae"],b["mae"],a["rmse"],b["rmse"],
                                                     a["nll"],b["nll"],a["mean"],b["mean"])))
            if s!=u.DEV:
                parts=[]
                for line in u.y.LINES:
                    a,b=u.m.market(g,"mu_base",line),u.m.market(g,"mu_ref",line)
                    parts.append(tuple(round(v,5) for v in (a[0],a[1],b[1],a[2],b[2],a[3],b[3])))
                markets[s]=tuple(parts)
        values.update(SCORE_EXPECTED=scores,MARKET_EXPECTED=markets)
        for attr,value in values.items():self.stack.enter_context(patch.object(u,attr,value))
    def test_exact_replay_prediction_and_parameter_sha(self):
        self.assertEqual(u.frozen_predictions(self.rows,self.add),self.predictions)
    def test_matrix_wrong_stops_before_fit(self):
        with patch.object(u,"MATRIX_SHA","0"*64),patch.object(u.y,"fit") as fit:
            with self.assertRaisesRegex(u.schema.Stop,"T15_5B_MATRIX_SHA_DRIFT"):
                u.frozen_predictions(self.rows,self.add)
            fit.assert_not_called()
    def test_dev_guard_before_fit(self):
        with patch.object(u,"EXPECTED_FIT",(0,0,0,0)),patch.object(u.y,"fit") as fit:
            with self.assertRaisesRegex(u.schema.Stop,"T15_5B_MATURE_DEV_DRIFT"):
                u.frozen_predictions(self.rows,self.add)
            fit.assert_not_called()
    def test_fit_wrong_stops_before_predictions(self):
        with patch.object(u,"FIT_SHA","0"*64),patch.object(u.m,"predict") as prediction:
            with self.assertRaisesRegex(u.schema.Stop,"T15_5B_FIT_PARAMETERS_SHA_DRIFT"):
                u.frozen_predictions(self.rows,self.add)
            prediction.assert_not_called()
    def test_predictions_wrong_stops_before_score_checks(self):
        with patch.object(u,"PREDICTIONS_SHA","0"*64),patch.object(u,"verify_scores") as scores:
            with self.assertRaisesRegex(u.schema.Stop,"T15_5B_PREDICTIONS_SHA_DRIFT"):
                u.frozen_predictions(self.rows,self.add)
            scores.assert_not_called()
    def test_all_scores_and_markets_fail_closed(self):
        bad=dict(u.SCORE_EXPECTED);bad[u.VALID]=(61,)+(0,)*9
        with patch.object(u,"SCORE_EXPECTED",bad):
            with self.assertRaisesRegex(u.schema.Stop,"T15_5B_SPLIT_COUNT_DRIFT|T15_5B_ALL_SCORE_DRIFT"):
                u.verify_scores(self.predictions)
        bad=dict(u.MARKET_EXPECTED);bad[u.VALID]=((0,)*7,)*3
        with patch.object(u,"MARKET_EXPECTED",bad):
            with self.assertRaisesRegex(u.schema.Stop,"T15_5B_MARKET_SCORE_DRIFT"):u.verify_scores(self.predictions)
    def test_signal_and_rounded_coefficients_checked(self):
        with patch.object(u,"SIGNAL_EXPECTED","wrong"):
            with self.assertRaisesRegex(u.schema.Stop,"T15_5B_SIGNAL_DRIFT"):u.verify_scores(self.predictions)
        with patch.object(u,"BETA_DISPLAY","0.00000000"):
            with self.assertRaisesRegex(u.schema.Stop,"T15_5B_DISPLAYED_FIT_DRIFT"):
                u.frozen_predictions(self.rows,self.add)
    def test_replay_exact_not_rounded_parameters(self):
        # Full digest binds the coefficients, not only their display.
        with patch.object(u.y,"fit",wraps=u.y.fit) as exact:
            u.frozen_predictions(self.rows,self.add)
            self.assertEqual(exact.call_count,1)

if __name__=="__main__":unittest.main()
