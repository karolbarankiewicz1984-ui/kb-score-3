import copy
import math
import unittest
from research.t16.kb3_isotonic import fit,predict,mapped,_pav,_fit_class
from src.kb3_step14_m1_math_calibration import CLASSES

def synthetic():
    ps=[];ys=[]
    for j,c in enumerate(CLASSES):
        for i in range(40):
            q=[.29-i*.001,.29-i*.001,.29-i*.001];q[j]=1-sum(q[k] for k in range(3) if k!=j)
            ps.append(dict(zip(CLASSES,q)))
            ys.append(c if i<32 else CLASSES[(j+1+i%2)%3])
    return ps,ys

class IsotonicTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.x,cls.y=synthetic();cls.m=fit(cls.x,cls.y)
    def test_pav_example(self):
        for a,b in zip(_pav([.4,.2,.6],[1,1,1]),[.3,.3,.6]):self.assertAlmostEqual(a,b)
    def test_pav_weighted(self):
        for v in _pav([.8,.2,.6],[1,3,1])[:2]:self.assertAlmostEqual(v,.35)
    def test_pav_invalid(self):
        for t,w in [([.2],[0]),([float("nan")],[1]),([.1,.2],[1]),([],[])]:
            with self.assertRaises(ValueError):_pav(t,w)
    def test_ties_not_split(self):
        m=_fit_class([.1]*18+[.2]*20+[.3]*21+[.4]*22+[.5]*19,[0,1]*50)
        self.assertEqual(sum(b["count"] for b in m["bins"]),100)
        self.assertTrue(all(b["count"]>=20 for b in m["bins"]))
        self.assertTrue(all(a["max_score"]<b["min_score"] for a,b in zip(m["bins"],m["bins"][1:])))
    def test_insufficient_score_support(self):
        self.assertRaises(ValueError,_fit_class,[.3]*100,[0,1]*50)
    def test_deterministic(self):
        self.assertEqual(self.m,fit(self.x,self.y))
    def test_reorder_rows(self):
        self.assertEqual(self.m,fit(list(reversed(self.x)),list(reversed(self.y))))
    def test_class_support(self):
        self.assertRaises(ValueError,fit,self.x,["1"]*len(self.x))
    def test_min_rows(self):
        self.assertRaises(ValueError,fit,self.x[:99],self.y[:99])
    def test_invalid_outcome(self):
        self.assertRaises(ValueError,fit,self.x,["?"]+self.y[1:])
    def test_group_bounds(self):
        for c in CLASSES:
            b=self.m["classes"][c]["bins"]
            self.assertTrue(3<=len(b)<=5)
            self.assertEqual(sum(i["count"] for i in b),len(self.x))
            self.assertTrue(all(i["count"]>=20 for i in b))
    def test_map_monotonic_and_clipped(self):
        for c in CLASSES:
            b=self.m["classes"][c]["bins"]
            vals=[mapped(i/1000,b) for i in range(1001)]
            self.assertTrue(all(a<=z+1e-14 for a,z in zip(vals,vals[1:])))
            self.assertEqual(mapped(0,b),b[0]["fitted"])
            self.assertEqual(mapped(1,b),b[-1]["fitted"])
    def test_normalization(self):
        for p in self.x+[{"1":0.,"X":1.,"2":0.},{"1":.001,"X":.499,"2":.5}]:
            q=predict(p,self.m)
            self.assertAlmostEqual(sum(q.values()),1.)
            self.assertTrue(all(0<=v<=1 for v in q.values()))
    def test_bad_probs(self):
        for p in [{"1":.9,"X":.1,"2":.2},{"1":float("nan"),"X":.1,"2":.2},
                  {"1":-.1,"X":.5,"2":.6},{"1":True,"X":0.,"2":0.},{"1":.4,"X":.6}]:
            self.assertRaises(ValueError,predict,p,self.m)
    def test_bad_models(self):
        for field,val in [("schema","wrong"),("production_approved",True),("shrink",2.)]:
            m=copy.deepcopy(self.m);m[field]=val
            self.assertRaises(ValueError,predict,self.x[0],m)
        m=copy.deepcopy(self.m);m["classes"]["1"]["bins"][0]["fitted"]=-1.
        self.assertRaises(ValueError,predict,self.x[0],m)
        m=copy.deepcopy(self.m);m["classes"]["1"]["bins"][0]["count"]-=1
        self.assertRaises(ValueError,predict,self.x[0],m)
    def test_pav_drift(self):
        m=copy.deepcopy(self.m);m["classes"]["1"]["bins"][-1]["fitted"]+=.01
        self.assertRaises(ValueError,predict,self.x[0],m)
    def test_no_mutation(self):
        p=copy.deepcopy(self.x[0]);m=copy.deepcopy(self.m)
        predict(p,m)
        self.assertEqual(p,self.x[0]);self.assertEqual(m,self.m)
    def test_class_order(self):
        p=self.x[0]
        self.assertEqual(predict(p,self.m),predict(dict(reversed(list(p.items()))),self.m))
    def test_shrink(self):
        for c in CLASSES:
            for i in self.m["classes"][c]["bins"]:
                self.assertAlmostEqual(i["target"],(i["empirical_rate"]+i["center"])/2)
    def test_research_only(self):
        self.assertFalse(self.m["production_approved"])
if __name__=="__main__":unittest.main()
