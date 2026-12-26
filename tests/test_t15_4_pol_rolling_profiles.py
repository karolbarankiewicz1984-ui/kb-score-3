"""Synthetic tests only, independent of production DB or provider."""
import unittest
from datetime import datetime, timezone, timedelta
import kb3_t15_4_pol_rolling_profiles as r

START=datetime(2025,9,1,12,tzinfo=timezone.utc)

def match(i,h,ref="referee_a",v=3,*,season=r.SEASON,late=False,legacy=False,detail_late=False):
    ko=START+timedelta(hours=h);m=ko+timedelta(hours=3)
    receipt=m+timedelta(days=400) if late else m
    d=m+timedelta(days=400) if detail_late else receipt
    return {"id":str(i),"ko":ko,"season":season,"ref":ref,
            "stats_clock":(receipt,None if legacy else receipt),
            "detail_clock":(d,None if legacy else d) if ref is not None else None,
            "values":dict(zip(r.FIELDS,(v,2,0)))}

def feature(rows,i,mode=r.MODES[0],field="fouls"):
    return next(f for f in r.make_features(rows)[mode] if f["id"]==str(i))["fields"][field]

class RollingTests(unittest.TestCase):
    def test_target_future_same_kickoff_and_maturity(self):
        rows=[match(1,0,v=8),match(2,5,v=100),match(3,8,v=99),match(4,8,v=900),match(5,20,v=1000)]
        a=feature(rows,3);self.assertEqual(a["ref_n"],1);self.assertEqual(a["ref_mean"],[8,1])
        for i in (1,2,3,4):rows[i]["values"]["fouls"]=0
        self.assertEqual(a,feature(rows,3))
    def test_maturity_boundary(self):
        rows=[match(1,0),match(2,4.49),match(3,4.5)]
        self.assertEqual(feature(rows,2)["ref_n"],0)
        self.assertEqual(feature(rows,3)["ref_n"],1)
    def test_late_old_receipt_excluded_only_observed(self):
        rows=[match(1,0,late=True),match(2,24)]
        self.assertEqual(feature(rows,2)["ref_n"],1)
        self.assertEqual(feature(rows,2,r.MODES[1])["ref_n"],0)
        self.assertEqual(feature(rows,2,r.MODES[1])["league_n"],0)
    def test_late_detail_excludes_ref_not_league(self):
        rows=[match(1,0,detail_late=True),match(2,24)]
        f=feature(rows,2,r.MODES[1]);self.assertEqual((f["ref_n"],f["league_n"]),(0,1))
    def test_unknown_observed_excluded(self):
        rows=[match(1,0,legacy=True),match(2,24)]
        self.assertEqual(feature(rows,2,r.MODES[1])["league_n"],0)
        self.assertEqual(feature(rows,2)["league_n"],1)
    def test_strict_clock_both(self):
        self.assertFalse(r.visible((START+timedelta(hours=1),START),START))
        self.assertFalse(r.visible((START,START+timedelta(hours=1)),START))
        self.assertTrue(r.visible((START,START),START))
    def test_missing_ref_not_pooled(self):
        rows=[match(1,0,ref=None,v=12),match(2,20,ref=None)]
        f=feature(rows,2);self.assertEqual(f["ref_n"],0);self.assertEqual(f["shrunk"],[12,1])
        self.assertIsNone(f["delta"]);self.assertTrue(f["fallback"])
    def test_league_and_shrinkage(self):
        rows=[match(1,0,v=20),match(2,10,ref="referee_b",v=0),match(3,20,ref=None,v=10),match(4,30)]
        f=feature(rows,4);self.assertEqual(f["league_n"],3);self.assertEqual(f["league_mean"],[10,1])
        self.assertEqual(f["shrunk"],[120,11]);self.assertEqual(f["delta"],[10,11])
    def test_windows_and_zero(self):
        rows=[match(i,i*24,v=i) for i in range(12)]
        f=feature(rows,11);self.assertEqual(f["ref_n"],11)
        self.assertEqual(f["last5"],[8,1]);self.assertEqual(f["last10"],[11,2])
        self.assertEqual(feature(rows,11,field="red_cards")["last10"],[0,1])
        self.assertIsNone(feature(rows,4)["last5"])
    def test_missing_field_independent(self):
        rows=[match(1,0),match(2,24)]
        rows[0]["values"]["fouls"]=None
        self.assertEqual(feature(rows,2)["ref_n"],0)
        self.assertEqual(feature(rows,2,field="yellow_cards")["ref_n"],1)
    def test_target_label_availability_not_feature(self):
        rows=[match(1,0),match(2,24)]
        a=r.make_features(rows);rows[1]["values"]["fouls"]=None
        self.assertEqual(a,r.make_features(rows))
        self.assertEqual(r.counts(a[r.MODES[0]],{x["id"]:x["values"] for x in rows},"fouls")["label"],1)
    def test_all_targets_and_season_warmup(self):
        rows=[match(0,-24,season="2024/2025"),match(1,0),match(2,24,ref=None)]
        feats=r.make_features(rows)[r.MODES[0]]
        self.assertEqual([x["id"] for x in feats],["1","2"]);self.assertEqual(feats[0]["fields"]["fouls"]["ref_n"],1)
        self.assertTrue(feats[1]["ref_missing"]);self.assertFalse(any(x["assignment_certified"] for x in feats))
    def test_splits_same_kickoff_and_input_order(self):
        rows=[match(i,i if i!=6 else 5) for i in range(10)]
        s=dict((x["id"],label) for x,label in r.split_targets(rows))
        self.assertEqual(s["5"],s["6"]);self.assertEqual(len(s),10)
        self.assertEqual(r.make_features(rows),r.make_features(list(reversed(rows))))
        self.assertEqual(set(s.values()),set(r.SPLITS))
    def test_duplicate_fails(self):
        with self.assertRaises(r.schema.Stop):r.make_features([match(1,0),match(1,24)])
    def test_observed_requires_past_stat_clock_even_with_detail(self):
        rows=[match(1,0),match(2,24)]
        rows[0]["stats_clock"]=None
        self.assertEqual(feature(rows,2,r.MODES[1])["ref_n"],0)
    def test_no_prior_no_fake_zero(self):
        f=feature([match(1,0)],1)
        self.assertIsNone(f["league_mean"]);self.assertIsNone(f["shrunk"]);self.assertIsNone(f["ref_mean"])
    def test_count_joint_not_confused_with_profile_support(self):
        rows=[match(i,i*24) for i in range(6)]
        rows[5]["values"]["fouls"]=None
        f=r.make_features(rows)[r.MODES[0]]
        c=r.counts(f,{x["id"]:x["values"] for x in rows},"fouls")
        self.assertEqual((c["n5"],c["joint5"],c["label"]),(1,0,5))

if __name__=="__main__":unittest.main()
