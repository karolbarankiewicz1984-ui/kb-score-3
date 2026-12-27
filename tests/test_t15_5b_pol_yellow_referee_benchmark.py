"""T15.5B synthetic regression and receipt/temporal guards."""
from contextlib import redirect_stdout, ExitStack
from copy import deepcopy
from datetime import timedelta
from fractions import Fraction
import io
import math
import unittest
from unittest.mock import patch

import kb3_t15_5b_pol_yellow_referee_benchmark as y
from test_t15_4_pol_rolling_profiles import match, START
import test_t15_4b_pol_rolling_profiles_refresh as rt
import test_t15_3l_pol_oldest_suffix_execute as lt

def row(i,h,sides=(3,2),ref="referee_a",home="team_a",away="team_b",season=y.r.SEASON):
    q=match(i,h,ref=ref,season=season)
    q["values"][y.FIELD]=sum(sides) if sides is not None else None
    q.update(home=home,away=away,sides=sides)
    return q

def matrix(rows):
    return y.matrix(rows,y.r.make_features(rows)[y.EVENT])

def target(rows,i):
    return next(v for v in matrix(rows) if v["id"]==str(i))

def history():
    return [row(100,-48,season="2024/2025"),row(101,-24,season="2024/2025",sides=(3,5))]

def fitted(i,split=y.DEV,base=4.5,z=.2,label=5,active=True,ko=START-timedelta(days=1)):
    return dict(id=str(i),split=split,base=base,z=z,y=label,active=active,ko=ko.isoformat(),ref_n=20 if active else 0)

class MatrixTests(unittest.TestCase):
    def test_native_yellow_not_fouls(self):
        rows=history()+[row(1,0)]
        a=target(rows,1)
        for q in rows:q["values"]["fouls"]=999
        self.assertEqual(a,target(rows,1))
        self.assertEqual(a["ref_n"],2)
        self.assertAlmostEqual(a["base"],6.5)
    def test_no_future_or_same_kickoff_leak(self):
        rows=history()+[row(1,0),row(2,24),row(3,24),row(4,48)]
        a=target(rows,2)
        for q in rows[3:]:
            q["sides"]=(80,90);q["values"][y.FIELD]=170
        self.assertEqual(a,target(rows,2))
    def test_missing_target_label_does_not_change_feature(self):
        rows=history()+[row(1,0),row(2,24)]
        a=matrix(rows)
        rows[-1]["sides"]=None;rows[-1]["values"][y.FIELD]=None
        self.assertEqual(a,matrix(rows))
    def test_maturity_exact_boundary(self):
        rows=[row(100,-48,season="2024/2025"),row(1,0),row(2,4.49)]
        self.assertEqual(target(rows,2)["ref_n"],1)
        rows[2]["ko"]=START+timedelta(hours=4.5)
        self.assertEqual(target(rows,2)["ref_n"],2)
    def test_minimum_two_and_missing_ref_fall_back_exactly(self):
        rows=[row(100,-24,season="2024/2025"),row(1,0),row(2,24,ref=None),row(3,48,ref="referee_b")]
        data=matrix(rows)
        self.assertTrue(all(not q["active"] and q["z"]==0 for q in data))
        self.assertTrue(all(q["mu_base"]==q["mu_ref"] for q in y.m.predict(data,1.3,1.2)))
    def test_team_baseline_without_ref_and_ratio(self):
        rows=history()+[row(1,0,ref="referee_b",sides=(1,1)),row(2,24)]
        a=target(rows,2)
        q=y.r.make_features(rows)[y.EVENT][-1]["fields"][y.FIELD]
        self.assertAlmostEqual(a["z"],math.log(float(Fraction(*q["shrunk"])/Fraction(*q["league_mean"]))))
        rows[-1]["ref"]="referee_b"
        self.assertEqual(a["base"],target(rows,2)["base"])
    def test_side_sum_missing_and_invalid_fail(self):
        for sides in ((2,9),None,(True,4),(-1,6)):
            rows=history()+[row(1,0)]
            rows[-1]["sides"]=sides
            with self.assertRaisesRegex(y.schema.Stop,"YELLOW_SIDE_SUM_DRIFT"):
                matrix(rows)
    def test_team_identity_conflict(self):
        rows=history()+[row(1,0,home="team_a",away="team_a")]
        with self.assertRaisesRegex(y.schema.Stop,"TEAM_ID_CONFLICT"):matrix(rows)
    def test_order_deterministic(self):
        rows=history()+[row(1,0),row(2,24)]
        self.assertEqual(matrix(rows),matrix(list(reversed(rows))))
    def test_missing_prior_fails_closed(self):
        with self.assertRaisesRegex(y.schema.Stop,"LEAGUE_PRIOR_DRIFT"):matrix([row(1,0)])
    def test_fixed_pair_rows_and_no_imputation(self):
        rows=history()+[row(1,0),row(2,24,sides=None),row(3,48)]
        data=matrix(rows)
        labels={q["id"]:q["values"] for q in rows}
        expected={s:(0,sum(v["split"]==s and labels[v["id"]][y.FIELD] is not None for v in data)) for s in y.r.SPLITS}
        with patch.object(y,"EXPECTED_TOTAL",(3,2)),patch.object(y,"EXPECTED_SUPPORT",expected):
            pairs=y.pair(data,labels)
        self.assertEqual([q["id"] for q in pairs],["1","3"])
        self.assertEqual(len(data),3)
    def test_earlier_total_without_ref_still_in_prior(self):
        rows=history()+[row(1,0,ref=None,sides=(2,2)),row(2,24)]
        self.assertEqual(target(rows,2)["ref_n"],2)
        self.assertAlmostEqual(target(rows,2)["base"],17/3)

class FitTests(unittest.TestCase):
    def cohort(self):
        t=[fitted(i,z=z,label=k) for i,(z,k) in enumerate([(-.25,3),(.25,6)]*55)]
        t.append(fitted(500,ko=START-timedelta(hours=4)))
        t.append(fitted(501,split=y.VALID,ko=START))
        t.append(fitted(502,split=y.RESERVE,ko=START+timedelta(days=1)))
        return t
    def test_dev_only_and_maturity_cutoff(self):
        rows=self.cohort()
        train,cut,s,b=y.fit(rows,rows)
        self.assertEqual(len(train),110);self.assertEqual(cut,START-timedelta(minutes=90))
        self.assertAlmostEqual(s,1);self.assertGreater(b,0)
        self.assertTrue(all(q["split"]==y.DEV for q in train))
    def test_validation_labels_cannot_change_fit(self):
        rows=self.cohort();before=y.fit(rows,rows)[1:]
        rows[-1]["y"]=99;rows[-2]["y"]=0
        self.assertEqual(before,y.fit(rows,rows)[1:])
    def test_small_dev_guard(self):
        rows=self.cohort()[30:]
        with self.assertRaisesRegex(y.schema.Stop,"INSUFFICIENT_MATURE_YELLOW_DEV_SUPPORT"):y.fit(rows,rows)
    def test_active_guard(self):
        rows=self.cohort()
        for v in rows[:40]:v.update(active=False,z=0,ref_n=0)
        with self.assertRaisesRegex(y.schema.Stop,"INSUFFICIENT_MATURE_YELLOW_DEV_SUPPORT"):y.fit(rows,rows)
    def test_signal_requires_both_splits(self):
        q=[dict(split=s,y=6,mu_base=4,mu_ref=6) for s in (y.VALID,y.RESERVE)]
        self.assertEqual(y.signal(q),"CONSISTENT_DESCRIPTIVE_SIGNAL_FOR_UNCERTAINTY")
        q[-1]["mu_ref"]=1
        self.assertEqual(y.signal(q),"NO_CONSISTENT_DESCRIPTIVE_SIGNAL")
    def test_fixed_market_lines_and_metrics(self):
        self.assertEqual(y.LINES,(3.5,4.5,5.5))
        self.assertAlmostEqual(y.m.over_probability(1,.5),1-math.exp(-1))
        g=[dict(y=4,mu_base=2,mu_ref=4)]
        self.assertLess(y.m.scores(g,"mu_ref")["nll"],y.m.scores(g,"mu_base")["nll"])
        self.assertEqual(y.m.market(g,"mu_ref",3.5)[0],1)
        self.assertEqual(y.m.market(g,"mu_ref",4.5)[0],0)
    def test_aggregate_report_and_hashes(self):
        rows=self.cohort();train,cut,s,b=y.fit(rows,rows)
        pred=y.m.predict(rows,s,b)
        with redirect_stdout(io.StringIO()) as out:y.report({}, {}, rows,rows,train,cut,s,b,pred)
        text=out.getvalue()
        self.assertIn("T15_5B_STATUS RETROSPECTIVE_DIAGNOSTIC_COMPLETE",text)
        self.assertIn("T15_5B_PAIRED_PREDICTIONS_SHA256",text)
        self.assertIn("T15_5B_OBSERVED_HISTORY_FIT False PREMATCH_ASSIGNMENT_CERTIFIED 0",text)
        self.assertNotIn("'id'",text)

class PinTests(unittest.TestCase):
    def test_all_four_frozen_hashes_and_support(self):
        # Synthetic refresh, small cohort and explicit late clocks; patch only
        # owner-specific expectations, exercise actual compare + verify.
        fixture=rt.RefreshTests(methodName="test_baseline_restore_no_mutation")
        self.addCleanup(fixture.doCleanups);fixture.setUp()
        rows,add=fixture.rows,fixture.add
        _,f,labels=y.x.compare(rows,add)
        with ExitStack() as st:
            st.enter_context(patch.object(y,"EXPECTED_HASHES",{m:y.p.sha(f[m]) for m in y.x.MODES}))
            # Synthetic observations are not all zero; use zero observed and
            # patch compare return just for independently testing the pins.
            fake=deepcopy(f)
            for q in fake[y.OBSERVED]:
                q["fields"][y.FIELD]["league_n"]=q["fields"][y.FIELD]["ref_n"]=0
            st.enter_context(patch.object(y.x,"compare",return_value=({},fake,labels)))
            st.enter_context(patch.dict(y.EXPECTED_HASHES,{y.OBSERVED:y.p.sha(fake[y.OBSERVED])}))
            st.enter_context(patch.object(y,"IDENTITY_SHA",y.p.sha([y.x.identity(q) for q in fake[y.EVENT]])))
            st.enter_context(patch.object(y,"LABEL_SHA",y.p.sha([[q["id"],labels[q["id"]]] for q in fake[y.EVENT]])))
            st.enter_context(patch.object(y,"EXPECTED_SUPPORT",{s:y.support_tuple([q for q in fake[y.EVENT] if q["split"]==s],labels) for s in y.x.SPLITS}))
            st.enter_context(patch.object(y,"EXPECTED_TOTAL",y.support_tuple(fake[y.EVENT],labels)))
            self.assertEqual(y.verify_refresh(rows,add),(fake,labels))
            for mode in y.x.MODES:
                with patch.dict(y.EXPECTED_HASHES,{mode:"0"*64}):
                    with self.assertRaisesRegex(y.schema.Stop,"T15_4B_FEATURE_SHA_DRIFT"):y.verify_refresh(rows,add)
            for attr,error in (("IDENTITY_SHA","TARGET_IDENTITY_SHA_DRIFT"),("LABEL_SHA","TARGET_LABEL_SHA_DRIFT")):
                with patch.object(y,attr,"0"*64):
                    with self.assertRaisesRegex(y.schema.Stop,error):y.verify_refresh(rows,add)
            with patch.object(y,"EXPECTED_TOTAL",(0,)*6):
                with self.assertRaisesRegex(y.schema.Stop,"T15_4B_TOTAL_SUPPORT_DRIFT"):y.verify_refresh(rows,add)
    def test_native_receipt_materialize_and_pin(self):
        q=row(1,0)
        by={q["season"]:[{"target":{"fixture":{"id":"1","home":"team_a","away":"team_b"},"endpoint":"x","stats_sha256":"pin"}}]}
        data={"overview":{y.FIELD:{"all":{"home":3,"away":2},"first_half":{"home":1,"away":1},"second_half":{"home":2,"away":1}}}}
        with patch.object(y.b.b0,"receipt",return_value=({"data":data},)),patch.object(y.p,"raw_sha",return_value="pin"):
            y.attach_sides(None,by,[q]);self.assertEqual(q["sides"],(3,2))
        with patch.object(y.b.b0,"receipt",return_value=({"data":data},)),patch.object(y.p,"raw_sha",return_value="wrong"):
            with self.assertRaisesRegex(y.schema.Stop,"YELLOW_RECEIPT_DRIFT"):y.attach_sides(None,by,[q])
        data["overview"][y.FIELD]["second_half"]["home"]=99
        with patch.object(y.b.b0,"receipt",return_value=({"data":data},)),patch.object(y.p,"raw_sha",return_value="pin"):
            with self.assertRaisesRegex(y.schema.Stop,"YELLOW_PERIOD_DRIFT"):y.attach_sides(None,by,[q])
    def test_actual_synthetic_ledger_snapshot_no_writes_or_http(self):
        f=lt.ExecuteTests(methodName="test_exact_296_cumulative318_and_readonly_audit")
        self.addCleanup(f.doCleanups);f.setUp()
        self.assertEqual(f.execute()["status"],"COMPLETE")
        before=f.f.path.read_bytes();calls=list(f.f.calls)
        def sides(db,by,rows):
            self.assertEqual(db.execute("PRAGMA query_only").fetchone(),(1,))
            self.assertEqual(sum(map(len,by.values())),918)
            self.assertEqual(rows,["synthetic"])
        with patch.object(y.l,"DIRNAME",f.directory.name),patch.object(y.x,"verify_complete"), \
             patch.object(y.x,"verify_inventory"),patch.object(y.r,"materialize",return_value=["synthetic"]), \
             patch.object(y,"attach_sides",side_effect=sides):
            rows,add=y.read(f.k.store,y.l.pilot.now_utc(f.f.clock()))
            self.assertEqual(rows,["synthetic"]);self.assertEqual(len(add),607)
        self.assertEqual(f.f.path.read_bytes(),before);self.assertEqual(f.f.calls,calls)

if __name__=="__main__":unittest.main()
