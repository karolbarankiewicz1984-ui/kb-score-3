"""Offline checks for T16.8; no source archive or real outcome rows used."""
import copy
import json
import unittest
from unittest.mock import patch

from research.t16_8 import audit_learned_ensemble as t


class Pins(unittest.TestCase):
    def setUp(self):
        self.e={k:json.loads(p.read_text()) for k,p in t.EVIDENCE_PATHS.items()}

    def test_exact_pins(self):
        self.assertEqual(t.verify_inputs(self.e),[13,20,27])

    def test_missing_evidence(self):
        self.e.pop("selection")
        with self.assertRaisesRegex(ValueError,"EVIDENCE_SET"): t.verify_inputs(self.e)

    def test_each_modified_input(self):
        for k in t.PINS:
            with self.subTest(k=k):
                e=copy.deepcopy(self.e); e[k]["tampered"]=True
                with self.assertRaisesRegex(ValueError,"EVIDENCE_PIN_"+k): t.verify_inputs(e)

    def test_cannot_change_candidate_weights(self):
        self.e["candidate"]["weight_units"]=[12,20,28]
        # Even with an artificial re-pin the fixed original rule and lineage refuse drift.
        pins=dict(t.PINS,candidate=t.a.sha(self.e["candidate"]))
        self.e["fit-report"]["candidate_sha256"]=pins["candidate"]
        pins["fit-report"]=t.a.sha(self.e["fit-report"])
        with patch.object(t,"PINS",pins),self.assertRaisesRegex(ValueError,"FIXED_WEIGHT_PIN"):
            t.verify_inputs(self.e)

    def test_promotion_flag_rejected(self):
        self.e["candidate"]["production_approved"]=True
        pins=dict(t.PINS,candidate=t.a.sha(self.e["candidate"]))
        self.e["fit-report"]["candidate_sha256"]=pins["candidate"]
        pins["fit-report"]=t.a.sha(self.e["fit-report"])
        with patch.object(t,"PINS",pins),self.assertRaisesRegex(ValueError,"RESEARCH_ONLY_FLAGS"):
            t.verify_inputs(self.e)

    def test_input_rejection_before_db_access(self):
        self.e["candidate"]["weight_units"]=[20,20,20]
        with patch.object(t.a,"load_meta") as query:
            with self.assertRaisesRegex(ValueError,"EVIDENCE_PIN_candidate"): t.audit(None,self.e)
            query.assert_not_called()


class Scope(unittest.TestCase):
    def setUp(self):
        self.ids=["e"+str(i) for i in range(160)]
        self.train=["t"+str(i) for i in range(85)]

    def check(self,ids=None,train=None,forbidden=None,fit=None,hold=None):
        ids=self.ids if ids is None else ids
        train=self.train if train is None else train
        # Synthetic pins to test guard independently from the real fixed hashes.
        with patch.object(t,"EVAL_PIN",t.a.sha(ids)),patch.object(t,"TRAIN_PIN",t.a.sha(train)):
            t.check_scope(ids,train,set(ids) if forbidden is None else forbidden,fit or set(),hold or set())

    def test_scope_accepts_disjoint(self): self.check()
    def test_duplicate_eval(self):
        with self.assertRaisesRegex(ValueError,"EVAL_MEMBERSHIP"): self.check(ids=self.ids[:-1]+self.ids[:1])
    def test_training_overlap(self):
        with self.assertRaisesRegex(ValueError,"EVAL_OVERLAP"): self.check(train=self.train[:-1]+self.ids[:1])
    def test_protected_overlap(self):
        with self.assertRaisesRegex(ValueError,"EVAL_OVERLAP"): self.check(hold={self.ids[0]})
    def test_fit100_overlap(self):
        with self.assertRaisesRegex(ValueError,"EVAL_OVERLAP"): self.check(fit={self.ids[0]})
    def test_subset_required(self):
        with self.assertRaisesRegex(ValueError,"EVAL_OVERLAP"): self.check(forbidden=set(self.ids[:-1]))
    def test_exact_real_pin_required(self):
        with self.assertRaisesRegex(ValueError,"EVAL_MEMBERSHIP"):
            t.check_scope(self.ids,self.train,set(self.ids),set(),set())


class Diagnostics(unittest.TestCase):
    def setUp(self):
        p={t.a.M0:{"1":.6,"X":.2,"2":.2},t.a.ELO:{"1":.3,"X":.3,"2":.4},
           t.a.CAT:{"1":.4,"X":.4,"2":.2}}
        p[t.a.MIX]=t.a.mix(p)
        p[t.a.PRIOR]=dict(t.a.PRIOR_P)
        self.games=[{"league":"BEL","fixture_id":"synthetic","kickoff_utc":"2026-12-01T12:00:00Z",
                    "outcome_1x2":"1","predictions":{k:{"p_1x2":v} for k,v in p.items()}}]
        s=t.a.summary(self.games)
        self.old={"scores":s,"per_league":{"BEL":s},"per_week":{"2026-W49":s},
                  "diversity":t.a.diversity(self.games),"outcome_counts":{"1":1}}

    def test_fixed_formula_preserves_bases(self):
        old=copy.deepcopy(self.games[0]["predictions"])
        with patch.object(t.m,"optimize",side_effect=AssertionError("NO_FIT")):
            t.add_candidate(self.games,[13,20,27])
        p=self.games[0]["predictions"][t.LEARNED]["p_1x2"]
        self.assertAlmostEqual(p["1"],(13*.6+20*.3+27*.4)/60)
        self.assertAlmostEqual(sum(p.values()),1)
        self.assertEqual({k:v for k,v in self.games[0]["predictions"].items() if k!=t.LEARNED},old)

    def test_no_repeat_on_row(self):
        t.add_candidate(self.games,[13,20,27])
        with self.assertRaisesRegex(ValueError,"PREEXISTING"): t.add_candidate(self.games,[13,20,27])

    def test_five_baselines_parity(self): t.check_baselines(self.games,self.old)

    def test_parity_rejects_changed_metric(self):
        self.old["scores"][t.a.CAT]["log_loss"]+=.01
        with self.assertRaisesRegex(ValueError,"BASELINE_PARITY"): t.check_baselines(self.games,self.old)

    def test_all_methods_scored_same_n(self):
        t.add_candidate(self.games,[13,20,27])
        scores=t.score(self.games)
        self.assertEqual(set(scores),set(t.METHODS))
        self.assertTrue(all(v["n"]==1 for v in scores.values()))
        d=t.deltas(scores)
        self.assertAlmostEqual(d[t.a.CAT]["log_loss"],scores[t.LEARNED]["log_loss"]-scores[t.a.CAT]["log_loss"])

    def test_insufficient_weeks_ci(self):
        t.add_candidate(self.games,[13,20,27])
        self.assertIsNone(t.a.paired_ci(self.games,t.LEARNED,t.a.CAT,"log_loss")["ci95"])


if __name__=="__main__":
    unittest.main()
