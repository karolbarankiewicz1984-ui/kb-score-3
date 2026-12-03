import math
import unittest
from scripts.kb3_p2_native_retro_train import checked_cohort, count_nll, evaluate, FIELDS
from src.kb3_p2_count_research import fit_count_values


def row(n):
    return {"scope":"POL","values":{field:{"home":n,"away":n} for field in FIELDS}}


class NativeRetroTrainTests(unittest.TestCase):
    def test_shared_fit(self):
        fit=fit_count_values([0,2,10])
        self.assertAlmostEqual(fit["mean"],4)
        self.assertGreater(fit["negative_binomial_shape"],0)
        self.assertIsNone(fit_count_values([3,3,3])["negative_binomial_shape"])
        for bad in ([1],[True,1],[-1,2]):
            with self.assertRaises(ValueError):
                fit_count_values(bad)

    def test_no_validation_or_evaluation_leakage(self):
        split={"RETRO_TRAIN":[row(1),row(3),row(4)],"RETRO_VALIDATION":[row(2)],
               "RETRO_EVALUATION":[row(5)]}
        a=evaluate(split)
        split["RETRO_VALIDATION"]=[row(100)]
        split["RETRO_EVALUATION"]=[row(200)]
        b=evaluate(split)
        self.assertEqual(len(a),4)
        self.assertEqual([x["parameters"] for x in a],[x["parameters"] for x in b])
        self.assertNotEqual(a[0]["metrics"],b[0]["metrics"])
        self.assertEqual(a[0]["train_n"],3)

    def test_exact_count_likelihood(self):
        p={"mean":2.0,"negative_binomial_shape":None}
        self.assertAlmostEqual(count_nll(0,p,"poisson"),2.0)
        self.assertAlmostEqual(count_nll(2,p,"poisson"),2-math.log(2))
        self.assertEqual(count_nll(2,p,"negative_binomial"),count_nll(2,p,"poisson"))
        self.assertAlmostEqual(count_nll(0,{"mean":2,"negative_binomial_shape":1},"negative_binomial"),math.log(3))

    def test_unqualified_staging_rejected(self):
        with self.assertRaisesRegex(ValueError,"PRIVATE_COHORT_RECEIPT_MISMATCH"):
            checked_cohort({"schema":"kb3-private-p2-normalized-staging-v1"},{})
