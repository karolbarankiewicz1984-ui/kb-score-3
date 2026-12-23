import contextlib
import io
import json
import socket
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import kb3_eng_count_benchmark as bench
from scripts import kb3_eng_count_preflight as prep
from src.kb3_rolling_count_comparison import compare
from test_kb3_eng_count_preflight import samples


class EngBenchmarkTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cohort,cls.counts,cls.public=samples()

    def setUp(self):
        patches=(patch.object(prep,"COHORT_SHA",prep.sha(self.cohort)),
                 patch.object(prep,"COUNTS_SHA",prep.sha(self.counts)),
                 patch.object(socket,"getaddrinfo",side_effect=AssertionError("NETWORK FORBIDDEN")))
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.receipt=bench.encoded(prep.preflight(self.cohort,self.counts,self.public))
        p=patch.object(bench,"PREFLIGHT_SHA",prep.sha(self.receipt))
        p.start()
        self.addCleanup(p.stop)

    def inputs(self, public=None, receipt=None):
        return bench.review_inputs(self.cohort,self.counts,public or self.public,receipt or self.receipt)

    def test_exact_common_sample_and_oriented_features(self):
        cohorts=self.inputs()
        sample=cohorts["public_schedule"]
        self.assertEqual(set(sample),set(prep.LINES))
        for phase in bench.PHASES:
            ids=[r.mid for r in sample["fouls"][phase]]
            self.assertTrue(ids)
            self.assertTrue(all([r.mid for r in sample[f][phase]]==ids for f in prep.LINES))
        row=sample["fouls"]["TRAIN"][0]
        self.assertEqual(set(row.features),{5,10,15})
        self.assertTrue(all(len(v)==4 for v in row.features.values()))
        self.assertTrue(all(9<=n<=10 for values in row.features.values() for n in values))

    def test_reference_outcome_conflict_does_not_change_primary_sample(self):
        primary=self.inputs()["public_schedule"]
        public=dict(self.public)
        lines=public[prep.SEASONS[1]].decode().splitlines()
        cols=lines[0].split(",")
        cells=lines[1].split(",")
        cells[cols.index("HF")]="99"
        lines[1]=",".join(cells)
        public[prep.SEASONS[1]]=("\n".join(lines)+"\n").encode()
        receipt=bench.encoded(prep.preflight(self.cohort,self.counts,public))
        with patch.object(bench,"PREFLIGHT_SHA",prep.sha(receipt)):
            alt=self.inputs(public,receipt)
        self.assertEqual(primary,alt["public_schedule"])
        self.assertLess(len(alt["public_value_agreement"]["fouls"]["TRAIN"]),
                        len(primary["fouls"]["TRAIN"]))

    def test_preflight_pin_and_recomputation(self):
        with self.assertRaisesRegex(ValueError,"ACCEPTED_PREFLIGHT_SHA_MISMATCH"):
            self.inputs(receipt=self.receipt+b" ")
        altered=json.loads(self.receipt)
        altered["native_matches"]=1139
        raw=bench.encoded(altered)
        with patch.object(bench,"PREFLIGHT_SHA",prep.sha(raw)):
            with self.assertRaisesRegex(ValueError,"PREFLIGHT_RECOMPUTE_MISMATCH"):
                self.inputs(receipt=raw)

    def test_approval_and_single_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/"benchmark"
            calls=[]
            def fake(field,line,parts):
                calls.append((field,line,parts))
                return {"test":"mock"}
            with self.assertRaisesRegex(ValueError,"EXPLICIT_NATIVE_RESEARCH_ACCEPTANCE_MISSING"):
                bench.launch(self.cohort,self.counts,self.public,self.receipt,out,"wrong",fake)
            self.assertFalse(out.exists())
            with patch.object(bench,"summaries",return_value={}):
                with contextlib.redirect_stdout(io.StringIO()):
                    r=bench.launch(self.cohort,self.counts,self.public,self.receipt,out,bench.RESEARCH_ACCEPTANCE,fake)
            self.assertTrue((out/"benchmark.started").exists())
            self.assertTrue((out/"benchmark.json").exists())
            self.assertEqual(len(calls),8)
            self.assertFalse(r["training_allowed"])
            self.assertFalse(r["protected_test_accessed"])
            self.assertFalse(r["ninety_minute_independent_evidence"])
            with self.assertRaisesRegex(ValueError,"BENCHMARK_OUTPUT_ALREADY_EXISTS"):
                bench.launch(self.cohort,self.counts,self.public,self.receipt,out,bench.RESEARCH_ACCEPTANCE,fake)

    def test_real_shared_comparison_train_only(self):
        parts=self.inputs()["public_schedule"]["fouls"]
        r=compare("fouls","24.5",parts)
        self.assertEqual(r["train_n"],len(parts["TRAIN"]))
        self.assertEqual(r["phases"]["HOLDOUT"]["n"],len(parts["HOLDOUT"]))
        self.assertIn(r["rolling_nomination_from_validation"],r["phases"]["VALIDATION"]["variants"])
        self.assertEqual(len(r["phases"]["HOLDOUT"]["variants"]),9)
        self.assertGreaterEqual(r["phases"]["HOLDOUT"]["variants"]["poisson"]["log_loss"],0)
        wrapped={"results":{"public_schedule":{"fouls":r}}}
        summary=bench.summaries(wrapped)
        self.assertEqual(summary["public_schedule"]["fouls"]["n"][0],r["train_n"])


if __name__=="__main__":
    unittest.main()
