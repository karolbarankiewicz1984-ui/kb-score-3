"""Offline rare-event, temporal, snapshot and matched-pair guard tests."""
from contextlib import redirect_stdout, ExitStack
from copy import deepcopy
from datetime import timedelta
import io
import math
import unittest
from unittest.mock import patch

import kb3_t15_5c_pol_red_referee_benchmark as c
from test_t15_4_pol_rolling_profiles import match, START
import test_t15_3l_pol_oldest_suffix_execute as lt

def row(i,h,sides=(0,0),ref="referee_a",home="team_a",away="team_b",season=c.r.SEASON):
    q=match(i,h,ref=ref,season=season)
    q["values"][c.FIELD]=sum(sides) if sides is not None else None
    q.update(home=home,away=away,sides=sides)
    return q

def history():
    return [row(100,-48,season="2024/2025"),row(101,-24,season="2024/2025",sides=(0,1))]

def matrix(rows):
    return c.matrix(rows,c.r.make_features(rows)[c.EVENT])

def target(rows,i):
    return next(v for v in matrix(rows) if v["id"]==str(i))

def obs(i,split=c.DEV,y=0,active=True,ko=START-timedelta(days=1),base=.3,z=.1):
    return dict(id=str(i),split=split,y=y,active=active,ko=ko.isoformat(),base=base,
                z=z if active else 0.,ref_n=20 if active else 0)

def dev():
    return [obs(i,y=int(i%5==0)) for i in range(120)]

class MatrixTests(unittest.TestCase):
    def test_native_red_independent_of_other_labels(self):
        rows=history()+[row(1,0)]
        a=target(rows,1)
        for q in rows:q["values"]["yellow_cards"]=100;q["values"]["fouls"]=200
        self.assertEqual(a,target(rows,1))
        self.assertEqual(a["ref_n"],2);self.assertAlmostEqual(a["base"],.5)
    def test_zero_is_valid_label_and_floor(self):
        rows=[row(100,-48,season="2024/2025"),row(101,-24,season="2024/2025"),row(1,0)]
        a=target(rows,1)
        self.assertEqual(a["ref_n"],2);self.assertEqual(a["base"],c.FLOOR);self.assertEqual(a["z"],0.)
    def test_team_baseline_without_ref(self):
        rows=history()+[row(1,0,ref="referee_b",sides=(2,0)),row(2,24)]
        a=target(rows,2);rows[-1]["ref"]="referee_b"
        self.assertEqual(a["base"],target(rows,2)["base"])
    def test_no_ref_or_low_support_exact_fallback(self):
        rows=[row(100,-24,season="2024/2025"),row(1,0),row(2,24,ref=None),row(3,48,ref="referee_b")]
        data=matrix(rows)
        self.assertTrue(all(not q["active"] and q["z"]==0 for q in data))
        self.assertTrue(all(q["mu_base"]==q["mu_ref"] for q in c.m.predict(data,1.3,1.2)))
    def test_no_future_or_same_kickoff_leak(self):
        rows=history()+[row(1,0),row(2,24),row(3,24),row(4,48)]
        a=target(rows,2)
        for q in rows[3:]:q["sides"]=(80,90);q["values"][c.FIELD]=170
        self.assertEqual(a,target(rows,2))
    def test_maturity_exact_boundary(self):
        rows=[row(100,-48,season="2024/2025"),row(1,0),row(2,4.49)]
        self.assertEqual(target(rows,2)["ref_n"],1)
        rows[2]["ko"]=START+timedelta(hours=4.5)
        self.assertEqual(target(rows,2)["ref_n"],2)
    def test_missing_target_label_does_not_change_feature(self):
        rows=history()+[row(1,0),row(2,24)]
        a=matrix(rows);rows[-1]["sides"]=None;rows[-1]["values"][c.FIELD]=None
        self.assertEqual(a,matrix(rows))
    def test_bad_red_side_sum_fails(self):
        for sides in ((1,9),None,(True,0),(-1,1)):
            rows=history()+[row(1,0)];rows[-1]["sides"]=sides
            with self.assertRaisesRegex(c.schema.Stop,"RED_SIDE_SUM_DRIFT"):matrix(rows)
    def test_order_deterministic(self):
        rows=history()+[row(1,0),row(2,24)]
        self.assertEqual(matrix(rows),matrix(list(reversed(rows))))
    def test_missing_prior_fails(self):
        with self.assertRaisesRegex(c.schema.Stop,"LEAGUE_PRIOR_DRIFT"):matrix([row(1,0)])
    def test_pair_zero_retained_missing_not_imputed(self):
        rows=history()+[row(1,0),row(2,24,sides=None),row(3,48,sides=(1,0))]
        data=matrix(rows);labels={q["id"]:q["values"] for q in rows}
        expected={s:(0,sum(v["split"]==s and labels[v["id"]][c.FIELD] is not None for v in data)) for s in c.r.SPLITS}
        with patch.object(c,"EXPECTED_TOTAL",(3,2)),patch.object(c,"EXPECTED_SUPPORT",expected):
            pairs=c.pair(data,labels)
        self.assertEqual([(v["id"],v["y"]) for v in pairs],[("1",0),("3",1)])

class RareEventTests(unittest.TestCase):
    def test_distribution_uses_match_occurrence_not_card_total(self):
        rows=[obs(1,y=0),obs(2,y=2),obs(3,y=1,active=False),obs(4,y=0,active=False)]
        self.assertEqual(c.distribution(rows),(4,2,2,2,1,1))
        self.assertEqual(c.distribution(rows,1.5),(4,1,3,2,1,1))
    def test_dev_guard_event_and_nonevent_and_active_classes(self):
        rows=dev();self.assertTrue(c.dev_eligible(rows))
        for mode in ("zero","all","too_few","inactive_pos","inactive_neg"):
            q=deepcopy(rows)
            if mode=="zero":
                for v in q:v["y"]=0
            elif mode=="all":
                for v in q:v["y"]=1
            elif mode=="too_few":
                for i,v in enumerate(q):v["y"]=int(i<14)
            elif mode=="inactive_pos":
                for v in q:
                    if v["y"]>0:v["active"]=False
            else:
                for v in q:
                    if not v["y"]:v["active"]=False
            self.assertFalse(c.dev_eligible(q),mode)
    def test_maturity_dev_only(self):
        rows=dev()+[obs(501,ko=START-timedelta(hours=4)),obs(502,split=c.VALID,ko=START),
                    obs(503,split=c.RESERVE,ko=START+timedelta(days=1))]
        train,cut=c.training_rows(rows,rows)
        self.assertEqual(len(train),120);self.assertEqual(cut,START-timedelta(minutes=90))
        f=c.m.fit(train)
        rows[-1]["y"]=99;rows[-2]["y"]=50
        self.assertEqual(c.m.fit(c.training_rows(rows,rows)[0]),f)
    def test_eval_minimum_classes_and_active(self):
        rows=[obs(i,y=int(i<5)) for i in range(20)]
        self.assertTrue(c.eval_eligible(rows))
        self.assertFalse(c.eval_eligible(rows,1.5))
        rows[0]["active"]=False;rows[1]["active"]=False;rows[2]["active"]=False
        self.assertFalse(c.eval_eligible(rows))
    def test_probability_rare_event_stability(self):
        for mu in (.000001,.01,.3,1,5,50):
            self.assertAlmostEqual(c.probability(mu,.5),1-math.exp(-mu),places=13)
            self.assertAlmostEqual(c.probability(mu,1.5),1-math.exp(-mu)*(1+mu),places=13)
            self.assertGreaterEqual(c.probability(mu,.5),c.probability(mu,1.5))
        self.assertGreater(c.probability(1e-8,1.5),0)
        for mu in (0,-1,float("nan")):
            with self.assertRaises(c.schema.Stop):c.probability(mu,.5)
    def test_primary_event_scoring_matches_manual(self):
        q=[dict(obs(0,y=0),mu_base=.5),dict(obs(1,y=2),mu_base=.5)]
        observed,mean,brier,ll=c.market(q,"mu_base",.5)
        self.assertEqual(observed,.5)
        a=1-math.exp(-.5)
        self.assertAlmostEqual(mean,a);self.assertAlmostEqual(brier,(a*a+(1-a)**2)/2)
        self.assertAlmostEqual(ll,-(math.log(a)+math.log(1-a))/2)
    def diagnostic(self,improve=True):
        return [dict(obs(i+100*j,split=s,y=int(i<10)),
                     mu_base=.5,mu_ref=(.8 if i<10 else .1) if improve else (0.1 if i<10 else .8))
                for j,s in enumerate((c.VALID,c.RESERVE)) for i in range(20)]
    def test_signal_both_diagnostics_and_sparse(self):
        good=self.diagnostic()
        self.assertEqual(c.diagnostic_signal(good),"CONSISTENT_DESCRIPTIVE_RED_EVENT_SIGNAL_FOR_UNCERTAINTY")
        bad=self.diagnostic(False)
        self.assertEqual(c.diagnostic_signal(bad),"NO_CONSISTENT_DESCRIPTIVE_RED_EVENT_SIGNAL")
        for q in good:
            if q["split"]==c.RESERVE:q["y"]=0
        self.assertEqual(c.diagnostic_signal(good),"INSUFFICIENT_DIAGNOSTIC_EVENT_SUPPORT")
    def test_sparse_15_not_scored(self):
        pred=self.diagnostic()+[dict(v,mu_base=.5,mu_ref=.5) for v in dev()]
        with redirect_stdout(io.StringIO()) as out:c.report_scores([],pred,[],START,1.,.1,pred)
        text=out.getvalue()
        self.assertEqual(text.count("SPARSE_DIAGNOSTIC_NOT_SCORED"),2)
        self.assertIn("T15_5C_PAIRED_PREDICTIONS_SHA256",text)
    def test_sparse_dev_feasibility_completes_without_fit(self):
        jj=[dict(v,y=0) for v in dev()]+[obs(900,split=c.VALID,ko=START),obs(901,split=c.RESERVE,ko=START+timedelta(days=1))]
        with patch.object(c,"verify_refresh",return_value=({c.EVENT:[]},{})),patch.object(c,"matrix",return_value=jj), \
             patch.object(c,"pair",return_value=jj),patch.object(c.m,"fit") as fit:
            with redirect_stdout(io.StringIO()) as out:c.run([], {})
            fit.assert_not_called()
        self.assertIn("T15_5C_STATUS READ_ONLY_FEASIBILITY_COMPLETE_NO_FIT",out.getvalue())
        self.assertIn("T15_5C_SIGNAL INSUFFICIENT_MATURE_DEV_EVENT_SUPPORT",out.getvalue())
    def test_full_synthetic_red_pipeline(self):
        # Actual feature, pairing, mature-DEV fit and reporting; mock only
        # exact owner receipt verification and expected synthetic cohort counts.
        hist=[row(1000+i,24*(i-30),season="2024/2025",sides=(0,int(i%3==0)),
                  ref="referee_a" if i%2 else "referee_b") for i in range(30)]
        targets=[row(i,24*i,sides=(int(i%5==0),0),
                     ref="referee_a" if i%2 else "referee_b") for i in range(200)]
        rows=hist+targets;features=c.r.make_features(rows)
        labels={q["id"]:q["values"] for q in rows}
        expected={s:c.support_tuple([q for q in features[c.EVENT] if q["split"]==s],labels)
                  for s in c.r.SPLITS}
        with patch.object(c,"verify_refresh",return_value=(features,labels)), \
             patch.object(c,"EXPECTED_SUPPORT",expected),patch.object(c,"EXPECTED_TOTAL",c.support_tuple(features[c.EVENT],labels)):
            with redirect_stdout(io.StringIO()) as out:c.run(rows,{})
        self.assertIn("T15_5C_STATUS RETROSPECTIVE_DIAGNOSTIC_COMPLETE",out.getvalue())
        self.assertIn("T15_5C_FIT_PARAMETERS_SHA256",out.getvalue())
        self.assertIn("T15_5C_PAIRED_PREDICTIONS_SHA256",out.getvalue())
        self.assertIn("SPARSE_DIAGNOSTIC_NOT_SCORED",out.getvalue())
    def test_no_production_gate_even_if_positive_signal(self):
        with redirect_stdout(io.StringIO()) as out:c.finish("RETROSPECTIVE_DIAGNOSTIC_COMPLETE")
        self.assertIn("NO_GO_PROMOTION NO_INDEPENDENT_HOLDOUT NO_PIT",out.getvalue())

class ReceiptTests(unittest.TestCase):
    def test_red_exact_receipt_period_and_pin(self):
        q=row(1,0,sides=(0,1))
        by={q["season"]:[{"target":{"fixture":{"id":"1","home":"team_a","away":"team_b"},"endpoint":"x","stats_sha256":"pin"}}]}
        data={"overview":{c.FIELD:{"all":{"home":0,"away":1},
                     "first_half":{"home":0,"away":0},"second_half":{"home":0,"away":1}}}}
        with patch.object(c.b.b0,"receipt",return_value=({"data":data},)),patch.object(c.p,"raw_sha",return_value="pin"):
            c.attach_sides(None,by,[q]);self.assertEqual(q["sides"],(0,1))
        with patch.object(c.b.b0,"receipt",return_value=({"data":data},)),patch.object(c.p,"raw_sha",return_value="wrong"):
            with self.assertRaisesRegex(c.schema.Stop,"RED_RECEIPT_DRIFT"):c.attach_sides(None,by,[q])
        data["overview"][c.FIELD]["second_half"]["away"]=99
        with patch.object(c.b.b0,"receipt",return_value=({"data":data},)),patch.object(c.p,"raw_sha",return_value="pin"):
            with self.assertRaisesRegex(c.schema.Stop,"RED_PERIOD_DRIFT"):c.attach_sides(None,by,[q])
    def test_frozen_hash_verifier_and_red_support(self):
        rows=history()+[row(1,0),row(2,24),row(3,48)]
        f=c.r.make_features(rows);labels={q["id"]:q["values"] for q in rows}
        # Verify red support only, delegating full SHA to unchanged T15.5B.
        for q in f[c.OBSERVED]:q["fields"][c.FIELD]["league_n"]=q["fields"][c.FIELD]["ref_n"]=0
        expected={s:c.support_tuple([q for q in f[c.EVENT] if q["split"]==s],labels) for s in c.r.SPLITS}
        with patch.object(c.y,"verify_refresh",return_value=(f,labels)) as prior, \
             patch.object(c,"EXPECTED_SUPPORT",expected),patch.object(c,"EXPECTED_TOTAL",c.support_tuple(f[c.EVENT],labels)):
            self.assertEqual(c.verify_refresh(rows,{}),(f,labels))
            prior.assert_called_once_with(rows,{})
            with patch.object(c,"EXPECTED_TOTAL",(0,)*6):
                with self.assertRaisesRegex(c.schema.Stop,"T15_4B_RED_TOTAL_SUPPORT_DRIFT"):c.verify_refresh(rows,{})
    def test_actual_synthetic_ledger_snapshot_no_writes_or_http(self):
        f=lt.ExecuteTests(methodName="test_exact_296_cumulative318_and_readonly_audit")
        self.addCleanup(f.doCleanups);f.setUp()
        self.assertEqual(f.execute()["status"],"COMPLETE")
        before=f.f.path.read_bytes();calls=list(f.f.calls)
        def sides(db,by,rows):
            self.assertEqual(db.execute("PRAGMA query_only").fetchone(),(1,))
            self.assertEqual(sum(map(len,by.values())),918)
            self.assertEqual(rows,["synthetic"])
        with patch.object(c.l,"DIRNAME",f.directory.name),patch.object(c.x,"verify_complete"), \
             patch.object(c.x,"verify_inventory"),patch.object(c.r,"materialize",return_value=["synthetic"]), \
             patch.object(c,"attach_sides",side_effect=sides):
            rows,add=c.read(f.k.store,c.l.pilot.now_utc(f.f.clock()))
            self.assertEqual(rows,["synthetic"]);self.assertEqual(len(add),607)
        self.assertEqual(f.f.path.read_bytes(),before);self.assertEqual(f.f.calls,calls)

if __name__=="__main__":unittest.main()
