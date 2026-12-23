import copy
import math
import unittest
from research.t16.kb3_platt import fit,predict,logit,sigmoid,SCHEMA
from src.kb3_step14_m1_math_calibration import CLASSES,score_predictions

def synthetic():
    # Deliberately underconfident three-class forecasts, balanced by class.
    x=[];y=[]
    for j,c in enumerate(CLASSES):
        for i in range(40):
            q=[.3,.3,.3];q[j]=.4
            x.append(dict(zip(CLASSES,q)))
            y.append(c if i<32 else CLASSES[(j+1+i%2)%3])
    return x,y

class PlattTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.x,cls.y=synthetic()
        cls.m=fit(cls.x,cls.y)
    def test_deterministic(self):
        self.assertEqual(self.m,fit(self.x,self.y))
    def test_fit_converges(self):
        for c in CLASSES:
            self.assertLess(self.m["classes"][c]["gradient_inf"],1e-10)
            self.assertGreater(self.m["classes"][c]["a"],0)
    def test_normalization(self):
        for p in self.x+[{"1":0.,"X":1.,"2":0.},{"1":.001,"X":.499,"2":.5}]:
            q=predict(p,self.m)
            self.assertAlmostEqual(sum(q.values()),1.)
            self.assertTrue(all(0<=v<=1 for v in q.values()))
    def test_label_order(self):
        p=self.x[0]
        self.assertEqual(predict(p,self.m),predict(dict(reversed(list(p.items()))),self.m))
        with self.assertRaises(ValueError):predict({"home":.3,"X":.3,"2":.4},self.m)
    def test_identity(self):
        m=copy.deepcopy(self.m)
        for c in CLASSES:m["classes"][c].update(a=1.,b=0.)
        p={"1":.31,"X":.22,"2":.47}
        for c,q in predict(p,m).items():self.assertAlmostEqual(p[c],q,12)
    def test_bad_probs(self):
        for p in [{"1":.9,"X":.1,"2":.2},{"1":float("nan"),"X":.1,"2":.2},
                  {"1":-.1,"X":.5,"2":.6},{"1":True,"X":0.,"2":0.}]:
            with self.assertRaises(ValueError):predict(p,self.m)
    def test_bad_models(self):
        for field,val in [("schema","wrong"),("production_approved",True),("ridge",0.)]:
            m=copy.deepcopy(self.m);m[field]=val
            with self.assertRaises(ValueError):predict(self.x[0],m)
        for a in [-1.,0.,float("nan")]:
            m=copy.deepcopy(self.m);m["classes"]["1"]["a"]=a
            with self.assertRaises(ValueError):predict(self.x[0],m)
    def test_min_rows(self):
        with self.assertRaises(ValueError):fit(self.x[:99],self.y[:99])
    def test_class_support(self):
        with self.assertRaises(ValueError):fit(self.x,["1"]*len(self.x))
    def test_bad_label(self):
        with self.assertRaises(ValueError):fit(self.x,["?"]+self.y[1:])
    def test_no_mutation(self):
        p=copy.deepcopy(self.x[0]);m=copy.deepcopy(self.m)
        predict(p,m)
        self.assertEqual(p,self.x[0]);self.assertEqual(m,self.m)
    def test_synthetic_nll_improves(self):
        raw=score_predictions(self.x,self.y)["log_loss"]
        cal=score_predictions([predict(p,self.m) for p in self.x],self.y)["log_loss"]
        self.assertLess(cal,raw)
    def test_extreme_math(self):
        self.assertTrue(math.isfinite(logit(0.)))
        self.assertTrue(math.isfinite(logit(1.)))
        self.assertEqual(sigmoid(-1000.),0.)
        self.assertEqual(sigmoid(1000.),1.)
    def test_schema(self):
        self.assertEqual(self.m["schema"],SCHEMA)
        self.assertFalse(self.m["production_approved"])

if __name__=="__main__":unittest.main()
