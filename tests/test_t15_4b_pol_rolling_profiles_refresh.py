"""Offline baseline restoration, temporal guard and actual synthetic L ledger."""
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import timedelta
import io
import unittest
from unittest.mock import patch

import kb3_t15_4b_pol_rolling_profiles_refresh as x
import test_t15_4_pol_rolling_profiles as rt
import test_t15_3l_pol_oldest_suffix_execute as lt

class RefreshTests(unittest.TestCase):
    def setUp(self):
        # 25 new historical matches; backfill ID observed long after target
        # cutoff. Include one retained historical referee, and a missing target.
        self.rows=[rt.match(100+i,-24*(26-i),season="2024/2025",v=i+1,detail_late=True)
                   for i in range(25)]
        self.rows.append(rt.match(199,-24,season="2024/2025",v=3))
        self.rows.extend(rt.match(i,i*24,ref=None if i==6 else "referee_a",v=i+3) for i in range(8))
        self.add={q["id"]:(q["season"],q["ref"]) for q in self.rows[:25]}
        before=x.r.make_features(x.restore_baseline(self.rows,self.add))
        self.patch(x,"BASELINE_SHA",new={m:x.p.sha(before[m]) for m in x.MODES})
        self.patch(x,"TARGETS",new=8)
        self.patch(x,"SPLIT_COUNTS",new=tuple(sum(q["split"]==s for q in before[x.MODES[0]]) for s in x.SPLITS))
        self.patch(x,"EXPECTED_TARGET_LABELS",new=(8,8,8))
    def patch(self,obj,name,**kwargs):
        p=patch.object(obj,name,**kwargs);p.start();self.addCleanup(p.stop)
    def test_baseline_restore_no_mutation(self):
        copy=deepcopy(self.rows)
        old=x.restore_baseline(self.rows,self.add)
        self.assertEqual(self.rows,copy)
        self.assertTrue(all(q["ref"] is None and q["detail_clock"] is None for q in old[:25]))
        self.assertEqual([q["values"] for q in old],[q["values"] for q in self.rows])
        self.assertEqual(old[25:],self.rows[25:])
    def test_compare_increased_proxy_and_unchanged_observed(self):
        before,after,labels=x.compare(self.rows,self.add)
        b,a=before[x.MODES[0]][0],after[x.MODES[0]][0]
        self.assertEqual((b["fields"]["fouls"]["ref_n"],a["fields"]["fouls"]["ref_n"]),(1,26))
        self.assertEqual(b["fields"]["fouls"]["league_mean"],a["fields"]["fouls"]["league_mean"])
        self.assertEqual(before["OBSERVED_HISTORY"],after["OBSERVED_HISTORY"])
        old=x.counts(before["EVENT_PROXY"],labels,"yellow_cards")
        new=x.counts(after["EVENT_PROXY"],labels,"yellow_cards")
        self.assertEqual((old["joint20"],new["joint20"]),(0,7))
        self.assertEqual(new["missing_ref"],1)
        self.assertEqual([x.identity(q) for q in before["EVENT_PROXY"]],
                         [x.identity(q) for q in after["EVENT_PROXY"]])
    def test_both_original_hashes_must_match(self):
        for mode in x.MODES:
            bad=dict(x.BASELINE_SHA);bad[mode]="0"*64
            with patch.object(x,"BASELINE_SHA",bad):
                with self.assertRaisesRegex(x.schema.Stop,"T15_4_BASELINE_FEATURE_SHA_DRIFT"):
                    x.compare(self.rows,self.add)
    def test_wrong_backfill_identity_or_season_fails(self):
        for replace in (("2024/2025","referee_wrong"),("2025/2026","referee_a")):
            bad=dict(self.add);bad["100"]=replace
            with self.assertRaisesRegex(x.schema.Stop,"BACKFILL_IDENTITY_OR_OBSERVATION_CLOCK_DRIFT"):
                x.restore_baseline(self.rows,bad)
    def test_no_backdating_or_missing_observed_clock(self):
        for clock in ((self.rows[0]["ko"],self.rows[0]["ko"]),
                      (self.rows[0]["detail_clock"][0],None),None):
            bad=deepcopy(self.rows);bad[0]["detail_clock"]=clock
            with self.assertRaisesRegex(x.schema.Stop,"BACKFILL_IDENTITY_OR_OBSERVATION_CLOCK_DRIFT"):
                x.restore_baseline(bad,self.add)
    def test_missing_target_and_duplicate_fail(self):
        with self.assertRaisesRegex(x.schema.Stop,"BACKFILL_TARGET_MISSING"):
            x.restore_baseline(self.rows[1:],self.add)
        with self.assertRaisesRegex(x.schema.Stop,"DUPLICATE_FIXTURE"):
            x.restore_baseline(self.rows+[self.rows[0]],self.add)
    def test_last_target_label_never_changes_features(self):
        before,after,labels=x.compare(self.rows,self.add)
        modified=deepcopy(self.rows);modified[-1]["values"]["yellow_cards"]=None
        with patch.object(x,"EXPECTED_TARGET_LABELS",(8,7,8)):
            b2,a2,labels2=x.compare(modified,self.add)
        self.assertEqual(before,b2);self.assertEqual(after,a2)
        self.assertEqual(x.counts(a2["EVENT_PROXY"],labels2,"yellow_cards")["joint20"],6)
    def test_invalid_cohort_split_or_labels_fails(self):
        for obj,value,error in (("SPLIT_COUNTS",(1,1,6),"TARGET_OR_SPLIT_DRIFT"),
                                ("EXPECTED_TARGET_LABELS",(8,7,8),"TARGET_LABEL_COUNT_DRIFT")):
            with patch.object(x,obj,value):
                with self.assertRaisesRegex(x.schema.Stop,error):x.compare(self.rows,self.add)
    def test_output_is_aggregate_and_repeatable(self):
        args=x.compare(self.rows,self.add)
        with redirect_stdout(io.StringIO()) as o:x.report(self.rows,self.add,*args)
        t=o.getvalue()
        self.assertIn("T15_4B_STATUS READ_ONLY_PROFILE_REFRESH_COMPLETE",t)
        self.assertIn("T15_4B_OBSERVED_HISTORY_UNCHANGED True",t)
        self.assertIn("T15_4B_PREMATCH_ASSIGNMENT_CERTIFIED 0",t)
        self.assertNotIn("referee_a",t)
        self.assertEqual(args,x.compare(list(reversed(self.rows)),self.add))
    def test_new_history_only_added_when_field_exact(self):
        rows=deepcopy(self.rows);rows[0]["values"]["fouls"]=None
        old=x.r.make_features(x.restore_baseline(rows,self.add))
        with patch.object(x,"BASELINE_SHA",{m:x.p.sha(old[m]) for m in x.MODES}):
            _,after,_=x.compare(rows,self.add)
        first=after["EVENT_PROXY"][0]["fields"]
        self.assertEqual(first["fouls"]["ref_n"],25)
        self.assertEqual(first["yellow_cards"]["ref_n"],26)

class OwnerAnchorTests(unittest.TestCase):
    def completion(self):
        # Actual support distribution matching 284 accepted owner rows,
        # 19 distinct, 14 with >=10, missing 2 yellow pairs among high support.
        rows=[]
        for i in range(19):
            n=18 if i<6 else 17 if i<14 else 8
            for z in range(n):
                rows.append({"shape":"ID","ref_id":"referee_%d"%i,
                    "fields":{"fouls":False,"yellow_cards":not(i==0 and z<2),"red_cards":True}})
        self.assertEqual(len(rows),284)
        return {"status":"COMPLETE","attempts":296,"probes":12,"completed_batches":12,
                 "last_http":200,"last_accepted":True,"accepted":rows,
                 "quota":{"day":{"remaining":367},"minute":{"remaining":50}}}
    def test_owner_completion_exact(self):
        out=self.completion();x.verify_complete(out,None,list(range(8)))
        for key,value in (("attempts",295),("last_http",0),("completed_batches",11)):
            bad=dict(out);bad[key]=value
            with self.assertRaisesRegex(x.schema.Stop,"T15_3L_OWNER_COMPLETION_DRIFT"):
                x.verify_complete(bad,None,list(range(8)))
        with self.assertRaisesRegex(x.schema.Stop,"T15_3L_OWNER_COMPLETION_DRIFT"):
            x.verify_complete(out,{"stage":"DNS"},list(range(8)))
    def test_exact_backfill_sets_and_overlap_rejected(self):
        def pack(season,n,offset):
            return {"targets":[{"fixture":{"id":str(offset+i),"season":season}} for i in range(n)]},[
                {"ref_id":"referee_a"} for _ in range(n)]
        fp,fr=pack("2024/2025",304,1000);hp,ha=pack("2023/2024",19,2000)
        lp,la=pack("2023/2024",284,3000)
        self.assertEqual(len(x.added_identities(fp,fr,hp,ha,lp,la)),607)
        lp["targets"][0]["fixture"]["id"]="2000"
        with self.assertRaisesRegex(x.schema.Stop,"BACKFILL_IDENTITY_DRIFT"):
            x.added_identities(fp,fr,hp,ha,lp,la)
    def test_readonly_snapshot_actual_synthetic_l_receipts(self):
        # Earlier fixtures emulate historic rows; materialization itself is
        # reused unchanged from T15.4. Only owner-specific aggregate guards
        # are stubbed here; exact L/J/H/F ledger/inventory restores run.
        f=lt.ExecuteTests(methodName="test_exact_296_cumulative318_and_readonly_audit")
        self.addCleanup(f.doCleanups);f.setUp()
        out=f.execute()
        self.assertEqual(out["status"],"COMPLETE")
        before=f.f.path.read_bytes();calls=list(f.f.calls)
        def verify(out,diag,bad):
            self.assertEqual(out["attempts"],296);self.assertEqual(len(out["accepted"]),284)
            self.assertIsNone(diag);self.assertEqual(len(bad),8)
        def materialize(db,by,now):
            self.assertEqual(db.execute("PRAGMA query_only").fetchone(),(1,))
            self.assertEqual(sum(map(len,by.values())),918)
            return ["synthetic"]
        with patch.object(x.l,"DIRNAME",f.directory.name), \
             patch.object(x,"verify_complete",side_effect=verify), \
             patch.object(x,"verify_inventory"), \
             patch.object(x.r,"materialize",side_effect=materialize):
            rows,add=x.read_snapshot(f.k.store,x.l.pilot.now_utc(f.f.clock()))
            self.assertEqual(rows,["synthetic"]);self.assertEqual(len(add),607)
        self.assertEqual(f.f.path.read_bytes(),before)
        self.assertEqual(f.f.calls,calls)

if __name__=="__main__":unittest.main()
