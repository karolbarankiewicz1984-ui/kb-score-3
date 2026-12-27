"""Offline rare-event paired bootstrap and frozen-replay guards."""
from contextlib import ExitStack, redirect_stdout
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import io
import math
import unittest
from unittest.mock import patch

import kb3_t15_6c_pol_red_paired_uncertainty as u

c=u.c
START=datetime(2026,2,16,tzinfo=timezone.utc)

def match(i,week=0,*,y=0,active=True,b=.25,r=.20,split=u.VALID):
    return dict(id=str(i),split=split,ko=(START+timedelta(weeks=week)).isoformat(),
                y=y,active=active,mu_base=b,mu_ref=r)

def sample(split=u.VALID,*,weeks=8,size=8,positive_weeks=None):
    if positive_weeks is None:positive_weeks=set(range(weeks))
    return [match(w*size+i,w,y=int(w in positive_weeks and i==0),
                  b=.3,r=.7 if w in positive_weeks and i==0 else .15,split=split)
            for w in range(weeks) for i in range(size)]

class BootstrapTests(unittest.TestCase):
    def test_loss_vectors_match_actual_poisson_and_binary_scores(self):
        group=[match(1,y=0,b=.1,r=.2),match(2,y=2,b=.2,r=.5)]
        a,b=c.market(group,"mu_base",.5),c.market(group,"mu_ref",.5)
        s,t=c.m.scores(group,"mu_base"),c.m.scores(group,"mu_ref")
        actual=u.deltas(u.week_blocks(group))
        expected=(b[3]-a[3],b[2]-a[2],t["nll"]-s["nll"],t["mae"]-s["mae"],t["rmse"]-s["rmse"])
        for x,y in zip(actual,expected):self.assertAlmostEqual(x,y,places=14)

    def test_utc_iso_week_year_boundary(self):
        q=match(1);q["ko"]="2025-12-29T00:00:00+00:00"
        self.assertEqual(u.week_key(q),"2026-W01")
        q["ko"]="2026-01-04T23:59:59Z"
        self.assertEqual(u.week_key(q),"2026-W01")
        q["ko"]="2026-01-05T00:00:00+00:00"
        self.assertEqual(u.week_key(q),"2026-W02")
        q["ko"]="2026-01-04T23:00:00-01:00"
        with self.assertRaises(c.schema.Stop):u.week_key(q)

    def test_sizes_and_rmse_are_match_weighted(self):
        group=[match(1,0,y=0,b=.1,r=.25)]+[match(i,1,y=1,b=.5,r=.9) for i in range(2,12)]
        blocks=u.week_blocks(group)
        self.assertEqual([x["n"] for x in blocks],[1,10])
        d=u.deltas(blocks)[-1]
        expect=math.sqrt((.25**2+10*.1**2)/11)-math.sqrt((.1**2+10*.5**2)/11)
        self.assertAlmostEqual(d,expect)
        self.assertNotAlmostEqual(d,sum(u.deltas([b])[-1] for b in blocks)/2)

    def test_weeks_order_invariant_and_class_counts(self):
        group=sample()
        blocks=u.week_blocks(group)
        self.assertEqual(blocks,u.week_blocks(list(reversed(group))))
        self.assertEqual(sum(b["pos"] for b in blocks),8)
        self.assertEqual(sum(b["neg"] for b in blocks),56)
        self.assertEqual(sum(b["ap"] for b in blocks),8)
        self.assertEqual(sum(b["an"] for b in blocks),56)

    def test_duplicate_mixed_or_dev_rows_stop(self):
        a,b=match(1),match(2,split=u.RESERVE)
        for group in ([a,a],[a,b],[match(3,split=u.DEV)],[]):
            with self.assertRaises(c.schema.Stop):u.week_blocks(group)

    def test_invalid_loss_inputs_stop(self):
        for key,bad in (("y",-1),("y",True),("mu_base",0),("mu_ref",math.nan),("active",1)):
            q=match(1);q[key]=bad
            with self.assertRaises(c.schema.Stop):u.match_losses(q)

    def test_percentile_interpolation(self):
        self.assertAlmostEqual(u.percentile([0,10],.025),.25)
        self.assertAlmostEqual(u.percentile([0,10],.975),9.75)
        self.assertEqual(u.percentile([5],.5),5)

    def test_deterministic_paired_samples_and_no_fit(self):
        group=sample()
        with patch.object(c.m,"fit",side_effect=AssertionError("no refit")):
            a=u.uncertainty(group,17,reps=100)
            b=u.uncertainty(list(reversed(group)),17,reps=100)
        self.assertEqual(a,b);self.assertEqual(a["reps"],100)
        self.assertEqual(a["positive_weeks"],8);self.assertEqual(a["loo_count"],8)
        self.assertEqual(a["loo_adequate"],8)
        self.assertEqual(a["degenerate"],0)
        self.assertTrue(all(v["hi"]<0 for v in a["metrics"].values()))

    def test_rare_no_event_resamples_retained_and_flagged(self):
        # Five positives concentrated into ONE week, enough full-split class
        # support. Bootstrap MUST retain zero-positive replicates.
        group=sample(positive_weeks={0})
        for i in range(1,5):group[i]["y"]=1
        self.assertTrue(c.eval_eligible(group))
        a=u.uncertainty(group,42,reps=300)
        self.assertTrue(a["interval_available"])
        self.assertEqual(a["reps"],300)
        self.assertGreater(a["zero_pos"],0)
        self.assertEqual(a["zero_neg"],0)
        self.assertEqual(a["degenerate"],a["zero_pos"])
        self.assertGreaterEqual(a["below_floors"],a["degenerate"])
        self.assertEqual(a["positive_weeks"],1)
        self.assertEqual(a["loo_adequate"],7)
        self.assertEqual(u.diagnostic_gate({u.VALID:a,u.RESERVE:a}),"RARE_EVENT_SUPPORT_FRAGILE")

    def test_sparse_split_skips_intervals_and_does_not_fit(self):
        for group in (sample(weeks=6,size=10),sample(weeks=7,size=7),
                      sample(positive_weeks=set()),sample(positive_weeks={0,1,2,3})):
            a=u.uncertainty(group,42,reps=50)
            self.assertFalse(a["interval_available"])
            self.assertEqual(a["reps"],0)
            self.assertTrue(all(v["lo"] is None and v["hi"] is None for v in a["metrics"].values()))
            self.assertEqual(u.diagnostic_gate({u.VALID:a,u.RESERVE:a}),"INSUFFICIENT_WEEK_OR_CLASS_SUPPORT")

    def test_active_class_support_not_only_total_events(self):
        group=sample()
        for v in group:
            if v["y"]:v["active"]=False
        self.assertFalse(u.uncertainty(group,42,reps=50)["interval_available"])

    def test_class_ll_and_calibration_agree_with_full_scores(self):
        group=sample()
        a=u.uncertainty(group,42,reps=20)
        n=a["n"];pos=a["class_ll"]["POS"];neg=a["class_ll"]["NEG"]
        expected=(pos[0]*(pos[2]-pos[1])+neg[0]*(neg[2]-neg[1]))/n
        self.assertAlmostEqual(expected,a["metrics"][u.PRIMARY]["delta"])
        obs,b,r,bb,rr=a["calibration"]
        self.assertAlmostEqual(obs,8/64)
        self.assertAlmostEqual(bb,b-obs);self.assertAlmostEqual(rr,r-obs)

    def test_loo_can_reverse_point_signal(self):
        group=sample()
        # Many adverse weeks and a single strongly favourable one.
        for v in group:
            v["mu_base"]=.25
            v["mu_ref"]=.26 if not v["y"] else .24
        for v in group[:8]:v["mu_ref"]=.9 if v["y"] else .04
        a=u.uncertainty(group,42,reps=300)
        self.assertLess(a["metrics"][u.PRIMARY]["delta"],0)
        self.assertGreater(a["metrics"][u.PRIMARY]["loo_max"],0)
        self.assertEqual(u.diagnostic_gate({u.VALID:a,u.RESERVE:a}),"DESCRIPTIVE_RED_EVENT_SIGNAL_UNCERTAIN_OR_UNSTABLE")

    def test_gate_requires_both_splits_and_guard_metrics(self):
        a=u.uncertainty(sample(),7,reps=50)
        self.assertEqual(u.diagnostic_gate({u.VALID:a,u.RESERVE:a}),"STABLE_DESCRIPTIVE_RED_EVENT_SIGNAL_FORWARD_ONLY")
        for field,key,val in ((u.PRIMARY,"hi",0),(u.PRIMARY,"loo_max",.01),
                              ("BRIER_0.5","loo_max",.01),("NLL","loo_max",.01)):
            b=deepcopy(a);b["metrics"][field][key]=val
            self.assertEqual(u.diagnostic_gate({u.VALID:a,u.RESERVE:b}),"DESCRIPTIVE_RED_EVENT_SIGNAL_UNCERTAIN_OR_UNSTABLE")
        b=deepcopy(a);b["degenerate"]=2;b["reps"]=50
        self.assertEqual(u.diagnostic_gate({u.VALID:a,u.RESERVE:b}),"RARE_EVENT_SUPPORT_FRAGILE")
        with self.assertRaises(c.schema.Stop):u.diagnostic_gate({u.VALID:a})

    def test_no_15_scoring_and_no_promote_even_with_stable_signal(self):
        predictions=sample(u.VALID)+sample(u.RESERVE)
        original=c.probability
        def probability(mu,line):
            self.assertEqual(line,.5)
            return original(mu,line)
        orig=u.uncertainty
        with patch.object(c,"probability",side_effect=probability),patch.object(u,"uncertainty",side_effect=lambda g,s:orig(g,s,reps=100)):
            with redirect_stdout(io.StringIO()) as out:u.report(predictions)
        s=out.getvalue()
        self.assertEqual(s.count("SPARSE_DIAGNOSTIC_NOT_SCORED"),2)
        self.assertIn("STABLE_DESCRIPTIVE_RED_EVENT_SIGNAL_FORWARD_ONLY",s)
        self.assertIn("T15_6C_GATE NO_GO_PROMOTION NO_INDEPENDENT_HOLDOUT NO_PIT",s)
        self.assertIn("T15_6C_STATUS PAIRED_RETROSPECTIVE_DIAGNOSTIC_COMPLETE",s)
        self.assertIn("T15_6C_WEEK_SUPPORT",s)
        self.assertIn("T15_6C_CALIBRATION_IN_LARGE",s)

class ReplayTests(unittest.TestCase):
    def setUp(self):
        # Exact owner-like support sizes; synthetic label/probability contents.
        # Last DEV is deliberately too recent, does not take part in fit.
        rows=[]
        for j,split in enumerate((u.DEV,u.VALID,u.RESERVE)):
            n,pos,neg,active,ap,an=u.EXPECTED_SUPPORT[split][0]
            for i in range(n):
                y=2 if split==u.DEV and i<2 else int(i<pos)
                ko=START+timedelta(days=(i-184 if j==0 else (i+j*70-70)))
                if split==u.DEV and i==n-1:ko=START-timedelta(hours=2)
                on=i<active
                if split==u.DEV and i in (active-1,n-1):on=not on
                rows.append(dict(id=f"{j}:{i}",split=split,ko=ko.isoformat(),y=y,active=on,
                                 base=.14+(i%7)*.016,z=((i%5)-2)/10 if on else 0.,ref_n=20 if on else 0))
        data=[{k:v for k,v in q.items() if k!="y"} for q in rows]
        train,cut=c.training_rows(data,rows)
        self.assertEqual(c.distribution(train),u.MATURE_DEV)
        scale,beta=c.m.fit(train);pred=c.m.predict(rows,scale,beta)
        self.rows=rows;self.data=data;self.train=train;self.pred=pred;self.cut=cut
        scores={};markets={}
        for split in (u.DEV,u.VALID,u.RESERVE):
            g=[v for v in pred if v["split"]==split]
            a,b=c.m.scores(g,"mu_base"),c.m.scores(g,"mu_ref")
            scores[split]=(a["obs"],a["mae"],b["mae"],a["rmse"],b["rmse"],
                           a["nll"],b["nll"],a["mean"],b["mean"])
            if split!=u.DEV:
                a,b=c.market(g,"mu_base",.5),c.market(g,"mu_ref",.5)
                markets[split]=(a[0],a[1],b[1],a[2],b[2],a[3],b[3])
        st=ExitStack();self.addCleanup(st.close)
        for name,value in dict(MATRIX_SHA=c.p.sha(data),
                              FIT_SHA=c.p.sha([scale,beta,cut.isoformat()]),
                              PREDICTIONS_SHA=c.p.sha(pred),
                              FIT_CUTOFF=cut.isoformat(),SCALE_DISPLAY=f"{scale:.8f}",
                              BETA_DISPLAY=f"{beta:.8f}",SCORE_EXPECTED=scores,MARKET_EXPECTED=markets,
                              SIGNAL_EXPECTED=c.diagnostic_signal(pred)).items():
            st.enter_context(patch.object(u,name,value))
        st.enter_context(patch.object(c,"verify_refresh",return_value=({c.EVENT:[]},{})))
        st.enter_context(patch.object(c,"matrix",return_value=data))
        st.enter_context(patch.object(c,"pair",return_value=rows))

    def test_exact_replay_once_and_only_mature_dev(self):
        with patch.object(c.m,"fit",wraps=c.m.fit) as f:
            self.assertEqual(u.frozen_predictions([],{}),self.pred)
            f.assert_called_once_with(self.train)
            self.assertEqual(len(f.call_args.args[0]),183)
            self.assertTrue(all(v["split"]==u.DEV for v in f.call_args.args[0]))

    def test_matrix_drift_stops_before_fit(self):
        with patch.object(u,"MATRIX_SHA","wrong"),patch.object(c.m,"fit") as f:
            with self.assertRaisesRegex(c.schema.Stop,"MATRIX_SHA_DRIFT"):u.frozen_predictions([],{})
            f.assert_not_called()

    def test_fit_drift_even_same_rounded_display(self):
        with patch.object(u,"FIT_SHA","wrong"),patch.object(c.m,"predict") as f:
            with self.assertRaisesRegex(c.schema.Stop,"FIT_PARAMETERS_SHA_DRIFT"):u.frozen_predictions([],{})
            f.assert_not_called()

    def test_prediction_drift_stops(self):
        with patch.object(u,"PREDICTIONS_SHA","wrong"):
            with self.assertRaisesRegex(c.schema.Stop,"PREDICTIONS_SHA_DRIFT"):u.frozen_predictions([],{})

    def test_label_support_drift_stops_before_fit(self):
        self.rows[0]["y"]=0
        with patch.object(c.m,"fit") as f:
            with self.assertRaisesRegex(c.schema.Stop,"RARE_SUPPORT_DRIFT"):u.frozen_predictions([],{})
            f.assert_not_called()

    def test_maturity_drift_stops_before_fit(self):
        with patch.object(u,"FIT_CUTOFF","wrong"),patch.object(c.m,"fit") as f:
            with self.assertRaisesRegex(c.schema.Stop,"MATURE_DEV_DRIFT"):u.frozen_predictions([],{})
            f.assert_not_called()

    def test_rounded_score_drift_independently_stops(self):
        expected=deepcopy(u.MARKET_EXPECTED)
        expected[u.VALID]=tuple([0.0]+list(expected[u.VALID][1:]))
        with patch.object(u,"MARKET_EXPECTED",expected):
            with self.assertRaisesRegex(c.schema.Stop,"MARKET_SCORE_DRIFT"):u.frozen_predictions([],{})

    def test_duplicate_pair_stops(self):
        self.rows[-1]["id"]=self.rows[0]["id"]
        with self.assertRaisesRegex(c.schema.Stop,"PAIR_DRIFT"):u.frozen_predictions([],{})

    def test_main_fails_closed_before_report(self):
        with patch.object(c,"read",return_value=([],{})),patch.object(u,"frozen_predictions",side_effect=c.schema.Stop("PIN_DRIFT")),patch.object(u,"report") as report:
            with redirect_stdout(io.StringIO()) as out:
                with self.assertRaisesRegex(SystemExit,"1"):u.main()
            report.assert_not_called()
            self.assertIn("T15_6C_STOP PIN_DRIFT",out.getvalue())
            self.assertNotIn("COMPLETE",out.getvalue())

if __name__=="__main__":unittest.main()
