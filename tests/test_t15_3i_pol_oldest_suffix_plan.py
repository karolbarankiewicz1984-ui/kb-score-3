"""Offline recovery plan tests using actual synthetic H prefix ledger."""
from copy import deepcopy
from contextlib import redirect_stdout
from unittest.mock import patch
import io
import unittest

import kb3_t15_3i_pol_oldest_suffix_plan as i
import test_t15_3h_pol_oldest_season_execute as ht

class RecoveryTests(unittest.TestCase):
    def setUp(self):
        f=ht.BatchTests(methodName="test_exact317_with_13_probes_and_readonly")
        self.addCleanup(f.doCleanups);f.setUp();self.f=f
        # The exact owner-observed aggregates: 19 IDs, 13 distinct, five
        # repeated, one appearing three times; all 19 yellow/red.
        refids=list(range(13))+[0,1,2,3,4,0]
        for t,r in zip(f.plan["targets"][:19],refids):
            f.payload[t["endpoint"]]["data"]["referee_id"]="referee_%d"%r
        f.remaining=683
        def stop(ep,key):
            if len(f.calls)==20:
                f.calls.append(ep);return 0,[],b""
            return f.send(ep,key)
        with self.assertRaisesRegex(i.schema.Stop,"HTTP_STOP"):f.execute(stop)
        self.assertEqual(len(f.calls),21)
        f.epoch+=65
        self.db=f.db;self.store=f.store;self.now=i.h.pilot.now_utc(f.clock())
        self.failed=f.plan["targets"][19]
        self.last=i.h.arows(self.db)[-1]
        r=self.last
        self.reviewed=f.bad+[(r[0],r[1],r[4],r[5],r[6],r[3],r[8])]
        self.by=self.inventory(self.db,self.now,self.reviewed)[0]
        # H's synthetic fixture uses a non-standard marker directory; point
        # the recovery planner at that exact real one-use marker.
        self._patch(i.h,"DIRNAME",f.directory.name)
        self._patch(i.b.auto,"unresolved_attempts",self.reviewed)
        self._patch(i.a,"make_plan",side_effect=self.inventory)
        self._patch(i.c,"transport",side_effect=AssertionError("network forbidden"))

    def _patch(self,obj,name,value=None,**kwargs):
        p=patch.object(obj,name,**kwargs) if kwargs else patch.object(obj,name,return_value=value)
        if name=="DIRNAME":p=patch.object(obj,name,value)
        m=p.start();self.addCleanup(p.stop);return m
    def inventory(self,db,now,bad):
        by,_,_,_=self.f.inventory(db,now,bad)
        r=next(r for r in by[i.h.planner.TARGET] if r["target"]==self.failed)
        r.update(prior_detail_history=True,eligible=False)
        return by,[],self.f.plan["source_anchor"],True
    def plan(self):return i.make_plan(self.db,self.store,self.now)
    def test_exact_suffix_and_budget(self):
        by,p,state,day,minute,ok=self.plan()
        self.assertEqual(p["targets"],self.f.plan["targets"][20:])
        self.assertEqual(len(p["targets"]),284)
        self.assertEqual(p["batch_detail_sizes"],[25]*11+[9])
        self.assertEqual(p["max_http_attempts"],296)
        self.assertEqual(p["attempted_original"]+p["max_http_attempts"],317)
        self.assertEqual(p["source_anchor"]["excluded"]["endpoint"],self.failed["endpoint"])
        self.assertEqual((day,minute,ok),(True,True,True))
        self.assertEqual(len(self.f.calls),21)
        self.assertEqual(p["source_anchor"]["reviewed_exclusions"],self.reviewed)
        self.assertEqual(len(p["source_anchor"]["accepted_receipts"]),20)
    def test_readonly_and_deterministic_digest(self):
        before=self.f.path.read_bytes()
        first=i.read_plan(self.store,self.now)
        second=i.read_plan(self.store,self.now)
        self.assertEqual(i.p.sha(first[1]),i.p.sha(second[1]))
        self.assertEqual(self.f.path.read_bytes(),before)
        self.assertEqual(len(self.f.calls),21)
        with redirect_stdout(io.StringIO()) as out:i.report(*first)
        self.assertIn("T15_3I_AUTHORIZED_HTTP 0",out.getvalue())
        self.assertIn("BLOCKED_SEPARATE_SCOPED_GUARD_APPROVAL_REQUIRED",out.getvalue())
        self.assertNotIn("match_",out.getvalue())
        self.assertNotIn("referee_",out.getvalue())
    def test_unrelated_unresolved_blocks(self):
        with patch.object(i.b.auto,"unresolved_attempts",return_value=self.reviewed+[(999,)]):
            with self.assertRaisesRegex(i.schema.Stop,"OTHER_UNRESOLVED_HISTORY_REVIEW_REQUIRED"):self.plan()
    def test_pending_probe_blocks(self):
        with patch.object(i.b.auto,"unresolved_probes",return_value=[(999,)]):
            with self.assertRaisesRegex(i.schema.Stop,"OTHER_UNRESOLVED_HISTORY_REVIEW_REQUIRED"):self.plan()
    def test_failed_raw_or_http_drift(self):
        self.db.execute("UPDATE receipts SET status=503 WHERE id=?",(self.last[3],))
        with self.assertRaisesRegex(i.schema.Stop,"H_TRANSPORT_FAILURE_DRIFT"):self.plan()
    def test_failed_receipt_payload_digest_drift(self):
        self.db.execute("UPDATE receipts SET sha=? WHERE id=?",("0"*64,self.last[3]))
        with self.assertRaisesRegex(i.schema.Stop,"H_TRANSPORT_FAILURE_DRIFT"):self.plan()
    def test_failed_endpoint_not_retried(self):
        self.db.execute("INSERT INTO attempts(endpoint,started,approval_sha) VALUES(?,?,?)",
                        (self.failed["endpoint"],self.f.clock(),"unexpected"))
        with self.assertRaisesRegex(i.schema.Stop,"H_FAILED_ENDPOINT_HISTORY_DRIFT"):self.plan()
    def test_suffix_attempt_elsewhere_blocks(self):
        target=self.f.plan["targets"][20]
        self.db.execute("INSERT INTO attempts(endpoint,started,approval_sha) VALUES(?,?,?)",
                        (target["endpoint"],self.f.clock(),"unexpected"))
        with self.assertRaisesRegex(i.schema.Stop,"DETAIL_ALREADY_OBSERVED"):self.plan()
    def test_failed_inventory_restoration_rejects_drift(self):
        by=deepcopy(self.by)
        r=next(r for r in by[i.h.planner.TARGET] if r["target"]==self.failed)
        r["prior_detail_history"]=False
        with self.assertRaisesRegex(i.schema.Stop,"H_FAILED_INVENTORY_DRIFT"):
            i.verify_stopped_inventory(by,self.f.plan,i.h.audit_receipts(self.db,self.f.plan)["accepted"],self.f.fp,self.f.fr)
    def test_non_target_drift(self):
        by=deepcopy(self.by);by["2025/2026"][0]["ref_id"]="referee_changed"
        with self.assertRaisesRegex(i.schema.Stop,"NON_TARGET_INVENTORY_DRIFT"):
            i.verify_stopped_inventory(by,self.f.plan,i.h.audit_receipts(self.db,self.f.plan)["accepted"],self.f.fp,self.f.fr)
    def test_local_headroom_wait(self):
        ordinary=self.f.preflight(self.db,self.now)
        ordinary.update(POL_LOCAL_UTC_DAY_RESERVATIONS=505,POL_LOCAL_ROLLING_MINUTE_RESERVATIONS=5)
        with patch.object(i.b.pre,"preflight",return_value=ordinary):
            out=self.plan()
            self.assertEqual(out[-3:],(False,False,False))
    def test_latest_attempt_mismatch_wait(self):
        self.db.execute("INSERT INTO attempts(endpoint,started,approval_sha) VALUES(?,?,?)",
                        ("/v1/matches/match_unrelated",self.f.clock(),"unrelated"))
        self.assertFalse(self.plan()[-1])
    def test_scope_and_order_refuse_substitution(self):
        hp=deepcopy(self.f.plan);hp["targets"][20],hp["targets"][21]=hp["targets"][21],hp["targets"][20]
        source={"excluded":{"endpoint":self.failed["endpoint"]}}
        with self.assertRaisesRegex(i.schema.Stop,"UNTOUCHED_SUFFIX_CHANGED"):
            i.select(self.by,hp,source)
    def test_partition_cannot_expand(self):
        with self.assertRaisesRegex(i.schema.Stop,"H_SUFFIX_BATCH_CAP_DRIFT"):
            i.partition([None]*285)

if __name__=="__main__":unittest.main()
