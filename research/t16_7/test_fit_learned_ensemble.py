"""Synthetic, offline regression checks for the single T16.7 protocol."""
import unittest
from research.t16_7 import fit_learned_ensemble as m
from research.t16_6 import audit_fixed_ensemble as a


class Grid(unittest.TestCase):
    def test_grid_size_and_unique(self):
        rows=list(m.grid())
        self.assertEqual(len(rows),1378)
        self.assertEqual(len(set(rows)),len(rows))
        self.assertIn((20,20,20),rows)
        for units in rows:m.validate_units(units)
    def test_order_and_pool(self):
        p={a.M0:{"1":.6,"X":.2,"2":.2},a.ELO:{"1":.3,"X":.3,"2":.4},
           a.CAT:{"1":.2,"X":.2,"2":.6}}
        q=m.predict(p,[30,15,15])
        self.assertAlmostEqual(q["1"],.425);self.assertAlmostEqual(sum(q.values()),1)
        self.assertEqual(q,m.predict(dict(reversed(list(p.items()))),[30,15,15]))
    def test_wrong_grid(self):
        for units in ((0,30,30),(19,20,20),(True,29,30),(20.,20,20),(20,40),(3,3,54+1)):
            with self.subTest(units=units),self.assertRaisesRegex(ValueError,"INVALID_WEIGHT_GRID"):
                m.validate_units(units)
    def test_penalty_zero_for_equal(self):
        self.assertEqual(m.objective([(.2,.2,.2)],(20,20,20))[1],0)
    def test_equal_for_identical_vectors(self):
        units,stats=m.optimize([(.3,.3,.3)]*12)
        self.assertEqual(units,(20,20,20))
        self.assertEqual(stats["grid_n"],1378)
    def test_strong_single_base_reaches_boundary(self):
        units,stats=m.optimize([(.9,.1,.1)]*12)
        self.assertEqual(units,(54,3,3))
        self.assertLess(stats["objective"],stats["equal_objective"])
    def test_model_permutation_symmetry(self):
        u,_=m.optimize([(.8,.3,.1)]*10)
        v,_=m.optimize([(.1,.8,.3)]*10)
        self.assertEqual(v,(u[2],u[0],u[1]))
    def test_repeat(self):
        vectors=[(.4,.1,.2),(.15,.55,.3),(.2,.35,.7)]*10
        self.assertEqual(m.optimize(vectors),m.optimize(vectors))
    def test_missing_and_extra_engine(self):
        p={e:{"1":.3,"X":.3,"2":.4} for e in a.BASES}
        for q in ({**p,"M0_T07":p[a.M0]}, {a.M0:p[a.M0],a.ELO:p[a.ELO]}):
            with self.assertRaisesRegex(ValueError,"EXACT_THREE"):m.predict(q,(20,20,20))
    def test_bad_probs(self):
        p={e:{"1":.3,"X":.3,"2":.4} for e in a.BASES}
        p[a.CAT]={"1":float("nan"),"X":.3,"2":.4}
        with self.assertRaises(ValueError):m.predict(p,(20,20,20))


class Selection(unittest.TestCase):
    def row(self,fid,**kwargs):
        row={"id":fid,"settled":1,"proof":1,"children":2,
             "captured_at_utc":"2026-11-10T09:00:00Z","kickoff_utc":"2026-11-10T15:00:00Z",
             "observed_utc":"2026-11-10T20:00:00Z","settled_utc":"2026-11-10T20:00:00Z",
             "audit_utc":"2026-11-10T10:00:00Z","child_audit":"2026-11-10T10:00:00Z"}
        row.update(kwargs); return row
    def test_excludes_holdout_strict_late_missing(self):
        rows=[self.row("old"),self.row("hold"),self.row("fit"),
              self.row("late",observed_utc="2026-11-24T00:00:00Z"),
              self.row("future",captured_at_utc="2026-11-24T00:00:00Z",kickoff_utc="2026-11-25T00:00:00Z"),
              self.row("missing",children=1)]
        strict,earlier,train,exc=m.selection_rows(rows,{"fit"},{"hold"})
        self.assertEqual(strict,["future"])
        self.assertEqual([r["id"] for r in train],["fit","old"])
        self.assertEqual(exc,{"observed_utc":1})
    def test_equal_inclusive_cutoff_and_late_clock(self):
        rows=[self.row("equal",observed_utc=m.CUTOFF,settled_utc=m.CUTOFF),
              self.row("late",child_audit="2026-11-23T02:47:34Z")]
        _,_,train,exc=m.selection_rows(rows,set(),set())
        self.assertEqual([r["id"] for r in train],["equal"])
        self.assertEqual(exc,{"child_audit":1})
    def test_missing_clock(self):
        _,_,train,exc=m.selection_rows([self.row("noaudit",child_audit=None)],set(),set())
        self.assertEqual(train,[]);self.assertEqual(exc,{"child_audit":1})
    def test_duplicate_id(self):
        with self.assertRaisesRegex(ValueError,"DUPLICATE_TRAIN_ID"):
            m.selection_rows([self.row("same"),self.row("same")],set(),set())


class Support(unittest.TestCase):
    def games(self,n=85):
        return [{"league":"BEL","fixture_id":str(i),"kickoff_utc":("2026-11-07T12:00:00Z" if i%2 else "2026-11-17T12:00:00Z"),
                 "outcome_1x2":m.LABELS[i%3],"predictions":{e:{"p_1x2":{"1":.4,"X":.3,"2":.3}} for e in a.BASES}}
                 for i in range(n)]
    def test_support(self):
        v,c=m.training_vectors(self.games())
        self.assertEqual(len(v),85);self.assertEqual(sum(c.values()),85)
    def test_n79(self):
        with self.assertRaisesRegex(ValueError,"TRAIN_SIZE"):
            m.training_vectors(self.games(79))
    def test_duplicate_fixture(self):
        g=self.games();g[-1]=g[0]
        with self.assertRaisesRegex(ValueError,"DUPLICATE"):
            m.training_vectors(g)
    def test_no_draw(self):
        g=self.games()
        for row in g:
            if row["outcome_1x2"]=="X":row["outcome_1x2"]="1"
        with self.assertRaisesRegex(ValueError,"CLASS_SUPPORT"):
            m.training_vectors(g)
    def test_one_week(self):
        g=self.games()
        for row in g:row["kickoff_utc"]="2026-11-07T12:00:00Z"
        with self.assertRaisesRegex(ValueError,"TRAIN_WEEKS"):
            m.training_vectors(g)


if __name__=="__main__":unittest.main()
