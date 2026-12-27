"""Offline-only tests of the real writer/guards, with temp archive and fake transport."""
from contextlib import closing
from datetime import timedelta
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import kb3_t15_7b_pol_referee_forward_executor as b
import test_t15_7a_pol_referee_forward_plan as t

a, c, wire, auto = b.a, b.c, b.wire, b.auto
KEY = "synthetic_key_123"
D_AT = c.utc("2026-12-26T12:00:00Z").timestamp()

class Clock:
    def __init__(self, when):
        self.epoch = when.timestamp()
    def __call__(self):
        self.epoch += .01
        return self.epoch
    def advance(self, seconds):
        self.epoch += seconds


def quota(epoch, day_remaining=900, minute_remaining=55):
    return {"day":{"limit":1000,"remaining":day_remaining,"reset":wire.day_window(epoch)[1]},
            "minute":{"limit":60,"remaining":minute_remaining,"reset":int(epoch//60)*60+60}}


def headers(q, cache="MISS"):
    out = [(wire.QUOTA_HEADERS[w][k], str(v)) for w, fields in q.items() for k,v in fields.items()]
    if cache is not None:
        out.append(("X-Cache",cache))
    return out


class WriterTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.store=Path(tmp.name)/"soccer-data";self.store.mkdir(mode=0o700)
        self.key=self.store.parent/"soccer-data.key";self.key.write_text(KEY);self.key.chmod(0o600)
        self.dbfile=self.store/"history.sqlite"
        with closing(sqlite3.connect(self.dbfile)) as db, db:
            db.executescript(wire.SQL+auto.SQL)
            for table in ("raw","attempts","receipts","checkpoints","fixtures","settings"):
                for action in ("UPDATE","DELETE"):
                    db.execute(f"CREATE TRIGGER {table}_no_{action} BEFORE {action} ON {table} "
                               "BEGIN SELECT RAISE(ABORT,'IMMUTABLE_HISTORY'); END")
            # Real old A audit against the exact synthetic list bytes and receipts.
            oldfolder=self.store/a.old.DIRNAME;oldfolder.mkdir(mode=0o700)
            start=t.LIST_AT-timedelta(seconds=2);probe_at=t.LIST_AT-timedelta(seconds=1)
            plan={"authorized_attempts":0,"max_proposed_attempts":2,"probe_path":a.old.PROBE,
                  "list_path":a.old.LIST,"retry":False,"pagination":False}
            sig=a.old.digest(a.old.canonical({"owner_approval_commit":a.old.APPROVAL_REF,
                     "plan_commit":a.old.PLAN_REF,"plan":plan}).encode())
            b.write_once(oldfolder/"approval.json",{"approval_ref":a.old.APPROVAL_REF,
                        "plan_ref":a.old.PLAN_REF,"owner_authorized_attempts":2,"approval_sha":sig,
                        "plan":plan,"started_utc":start.isoformat()})
            raw=json.dumps({"data":[t.row(),t.row(id="match_synthetic2",
                    utc_date=(t.KICK+timedelta(hours=2)).isoformat())],
                    "meta":{"page":1,"per_page":100,"total":2,"total_pages":1}}).encode()
            self.listsha=wire.digest(raw)
            db.execute("INSERT INTO raw VALUES(?,?)",(self.listsha,raw))
            q={"day":{"remaining":998},"minute":{"remaining":58}}
            for i,ep,name,at,obs,digest in ((1,a.old.PROBE,"probe.json",start,probe_at,"f"*64),
                                            (2,a.old.LIST,"list.json",probe_at,t.LIST_AT,self.listsha)):
                proof={"attempt_id":i,"http":200,"decision":"ACCEPTED","started_utc":at.isoformat(),
                       "observed_utc":obs.isoformat(),"body_complete":True,"body_sha256":digest,"quota":q}
                if i==2:
                    proof.update(body_bytes_read=len(raw),safe_headers=[["x-cache","MISS"]],
                       status="CANDIDATE_DISCOVERY_ONLY",candidate={"match_id":t.MID,
                       "kickoff_utc":t.KICK.isoformat(),"cutoff_utc":t.F.cutoff.isoformat(),
                       "home":t.H,"away":t.A})
                b.write_once(oldfolder/name,proof)
                db.execute("INSERT INTO attempts VALUES(?,?,?,?)",(i,ep,at.timestamp(),sig))
                self.insert_receipt(db,ep,i,obs.isoformat(),q,origin=a.old.ORIGIN,digest=digest,
                                    rawsha=None if i==1 else digest,source=a.old.DIRNAME+"/"+name)
            self.candidate=c.Candidate(t.F,t.LIST_AT,self.listsha)
            self.plan_sha=a.digest(a.build_plan(self.candidate))
            cov=json.dumps({"data":{"id":a.old.COMPETITION,"seasons":[{"year":"2026/2027",
                        "id":a.SEASON,"events":{"finished":160},
                        "data_types":{"team_stats":{"covered_events":160}}}]}}).encode()
            covsha=wire.digest(cov)
            db.execute("INSERT INTO raw VALUES(?,?)",(covsha,cov))
            covrid=self.insert_receipt(db,a.pre.COVERAGE_ENDPOINT,None,t.LIST_AT.isoformat(),
                                      None,digest=covsha,rawsha=covsha)
            db.execute("INSERT INTO checkpoints VALUES(?,?,?)",(a.pre.COVERAGE_ENDPOINT,covrid,"{}"))
            db.execute("INSERT INTO settings VALUES('key_sha',?)",(wire.digest(KEY.encode()),))
            # Six exact, already reviewed failures. D marker proves precisely this list.
            for n in range(6):
                ep="/v1/matches/match_old"+str(n)
                aid=db.execute("INSERT INTO attempts(endpoint,started,approval_sha) VALUES(?,?,?)",
                               (ep,D_AT-1000+n,"old")).lastrowid
                self.insert_receipt(db,ep,aid,b.stamp(D_AT-1000+n),None,status=0,decision="HTTP_STOP")
            reviewed=[list(x) for x in auto.unresolved_attempts(db)]
            dplan={"probe":a.pre.COVERAGE_ENDPOINT,"targets":[{"endpoint":"/v1/matches/match_hist"+str(i)}
                       for i in range(275)],"prior_anchor":{"reviewed_exclusions":reviewed}}
            dgrant={"synthetic":"T15.3D"};dsha=b.sha(dgrant)
            folder=self.store/b.D_DIR;folder.mkdir(mode=0o700)
            b.write_once(folder/"approval.json",{"approval":dgrant,"approval_sha":dsha,
                   "plan":dplan,"plan_sha256":b.sha(dplan)})
            seq=[]
            for i in range(0,275,25):
                seq.append(dplan["probe"]);seq += [v["endpoint"] for v in dplan["targets"][i:i+25]]
            for i,ep in enumerate(seq):
                at=D_AT+i
                aid=db.execute("INSERT INTO attempts(endpoint,started,approval_sha) VALUES(?,?,?)",
                               (ep,at,dsha)).lastrowid
                self.insert_receipt(db,ep,aid,b.stamp(at),quota(at))
            db.execute("INSERT INTO auto_probes(started) VALUES(?)",(D_AT-900,))
            db.execute("INSERT INTO auto_probe_results VALUES(1,?,200,'ACCEPTED',?)",
                   (D_AT-899,json.dumps(quota(D_AT-899))))
            db.commit()
        self.dbfile.chmod(0o600)
        for obj,name,value in ((a,"EXPECTED_LIST_SHA",self.listsha),(a,"EXPECTED_MATCH",t.MID),
                                (b,"PLAN_SHA",self.plan_sha),(b,"PLAN_D_REF",b.sha(dplan)),
                                (b,"D_APPROVAL_SHA",dsha)):
            p=patch.object(obj,name,value);p.start();self.addCleanup(p.stop)
        self.grants={}
        for slot in a.SLOTS:
            lo,hi=a.slot_window(t.F,slot)
            self.grants[slot]={"slot":slot,"plan_sha256":self.plan_sha,"max_attempts":b.CAPS[slot],
                 "owner_approval":"synthetic only","approval_ref":"a"*40,"from_utc":lo.isoformat(),
                 "through_utc":(hi or lo+timedelta(days=1)).isoformat()}
        self.calls=[]
        self.ref="referee_syn1"
        self.finished_ref="referee_syn1"
        self.clock=Clock(t.EARLY)
        self.mode=None

    def insert_receipt(self,db,ep,aid,when,q,*,origin="LIVE_GET",digest="f"*64,rawsha=None,
                       source=None,status=200,decision="ACCEPTED"):
        return db.execute("""INSERT INTO receipts(endpoint,sha,raw_sha,recorded_utc,observed_utc,
                origin,status,decision,request_id,quota,source_file)
                VALUES(?,?,?,?,?,?,?,?,?,?,?)""",(ep,digest,rawsha,when,when,origin,status,
                decision,aid,json.dumps(q) if q else None,source)).lastrowid

    def send(self,ep,key):
        self.assertEqual(key,KEY)
        self.calls.append(ep)
        with closing(sqlite3.connect(self.dbfile)) as db, db:
            # Reservation committed before every send, no receipt yet.
            last=db.execute("SELECT id,endpoint FROM attempts ORDER BY id DESC LIMIT 1").fetchone()
            self.assertEqual(last[1],ep)
            self.assertIsNone(db.execute("SELECT id FROM receipts WHERE request_id=?",(last[0],)).fetchone())
        q=quota(self.clock.epoch,900-len(self.calls),55-len(self.calls))
        status=200;cache="MISS"
        if ep==a.old.PROBE:
            payload={"data":[{"id":"competition_some"}]}
        elif ep.endswith("/stats"):
            payload={"data":t.stats()}
        elif self.clock.epoch>=t.RESULT.timestamp():
            payload={"data":t.row("finished",ref=self.finished_ref)}
        else:
            payload={"data":t.row(ref=self.ref)}
        if self.mode=="HTTP" and ep==a.old.PROBE:status=503
        if self.mode=="HIT" and ep!=a.old.PROBE:cache="HIT"
        if self.mode=="MISSING_CACHE" and ep!=a.old.PROBE:cache=None
        if self.mode=="DUP_CACHE" and ep!=a.old.PROBE:cache="MISS"
        if self.mode=="SHIFT" and ep!=a.old.PROBE:
            payload={"data":t.row(utc_date=(t.KICK+timedelta(hours=1)).isoformat())}
        if self.mode=="CREDENTIAL" and ep!=a.old.PROBE:payload["token"]=KEY
        if self.mode=="BAD_QUOTA" and ep!=a.old.PROBE:q=quota(self.clock.epoch,999,59)
        if self.mode=="LOW_QUOTA" and ep==a.old.PROBE:q=quota(self.clock.epoch,0,0)
        if self.mode=="CONFLICT" and ep!=a.old.PROBE:payload["data"]["referee_id"]="referee_other"
        raw=json.dumps(payload).encode()
        hdr=headers(q,cache)
        if self.mode=="DUP_CACHE" and ep!=a.old.PROBE:hdr.append(("x-cache","MISS"))
        if self.mode=="LATE_RESPONSE" and ep!=a.old.PROBE:self.clock.advance(3600*48)
        if self.mode=="CRASH":raise RuntimeError("synthetic transport abort")
        return status,hdr,raw

    def run_slot(self,slot,at=None):
        self.clock=Clock(at or {"EARLY":t.EARLY,"FINAL":t.FINAL,"RESULT":t.RESULT}[slot])
        with patch.object(b,"AUTHORIZATIONS",self.grants):
            return b.run_slot(self.store,slot,send=self.send,clock=self.clock)

    def audit(self,slot,at=t.RESULT):
        with patch.object(b,"AUTHORIZATIONS",self.grants):
            return b.audit_existing(self.store,slot,at)

    def count(self):
        with closing(sqlite3.connect(self.dbfile)) as db, db:
            return db.execute("SELECT COUNT(*) FROM receipts WHERE origin=?",(b.ORIGIN,)).fetchone()[0]

    def test_readiness_read_only_actual_sql_and_files(self):
        before=self.dbfile.read_bytes()
        files=sorted(str(p.relative_to(self.store)) for p in self.store.rglob("*"))
        state=b.readiness(self.store,t.NOW)
        self.assertEqual(state["POL_LOCAL_PENDING_ATTEMPTS"],0)
        self.assertEqual(before,self.dbfile.read_bytes())
        self.assertEqual(files,sorted(str(p.relative_to(self.store)) for p in self.store.rglob("*")))
        self.assertFalse(self.calls)

    def test_no_authorization_before_any_access(self):
        with self.assertRaisesRegex(c.Rejected,"SLOT_NOT_OWNER_AUTHORIZED"):
            b.run_slot(Path("/no/such/store"),"EARLY",send=self.send,clock=self.clock)
        self.assertFalse(self.calls)

    def test_early_then_final_result_shared_ledger_no_checkpoints(self):
        early=self.run_slot("EARLY")
        self.ref="referee_syn2"
        final=self.run_slot("FINAL")
        result=self.run_slot("RESULT")
        self.assertEqual(early["ref_id"],"referee_syn1")
        self.assertEqual(final["ref_id"],"referee_syn2")
        self.assertEqual(result["frozen_ref_id"],"referee_syn2")
        self.assertEqual(result["assignment_relation"],"CHANGED")
        self.assertEqual(result["fields"],{"fouls":[12,9],"yellow_cards":[0,1],"red_cards":None})
        self.assertEqual(len(self.calls),7)
        self.assertEqual(self.count(),7)
        self.assertEqual(self.audit("RESULT",t.RESULT+timedelta(seconds=30)),result)
        with closing(sqlite3.connect(self.dbfile)) as db, db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM checkpoints WHERE endpoint LIKE '%match_synthetic%'").fetchone()[0],0)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM receipts WHERE origin=? AND raw_sha IS NOT NULL",(b.ORIGIN,)).fetchone()[0],4)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM receipts WHERE origin=? AND endpoint=?",
                                        (b.ORIGIN,"/v1/matches/"+t.MID)).fetchone()[0],3)

    def test_missing_final_no_fallback(self):
        self.run_slot("EARLY")
        self.ref=None
        final=self.run_slot("FINAL")
        self.assertIsNone(final["ref_id"])
        self.assertFalse(final["assignment_candidate"])
        self.assertEqual(final["early_to_final"],"FINAL_ID_UNAVAILABLE")
        self.assertIsNone(self.run_slot("RESULT")["frozen_ref_id"])

    def test_before_window_zero_calls(self):
        with self.assertRaisesRegex(c.Rejected,"SLOT_WINDOW_CLOSED"):
            self.run_slot("EARLY",t.NOW)
        self.assertFalse(self.calls)
        self.assertFalse((self.store/a.DIRNAME).exists())

    def test_late_final_zero_calls(self):
        self.run_slot("EARLY")
        with self.assertRaisesRegex(c.Rejected,"SLOT_WINDOW_CLOSED"):
            self.run_slot("FINAL",t.KICK)
        self.assertEqual(len(self.calls),2)

    def test_early_duplicate_no_retry(self):
        self.run_slot("EARLY")
        with self.assertRaisesRegex(c.Rejected,"SLOT_ALREADY_USED"):
            self.run_slot("EARLY")
        self.assertEqual(len(self.calls),2)

    def test_final_without_early_stops_before_transport(self):
        with self.assertRaises(OSError):
            self.run_slot("FINAL")
        self.assertFalse(self.calls)

    def test_other_r13_target_attempt_no_duplicate(self):
        with closing(sqlite3.connect(self.dbfile)) as db, db:
            aid=db.execute("INSERT INTO attempts(endpoint,started,approval_sha) VALUES(?,?,?)",
                    ("/v1/matches/"+t.MID,D_AT+300,"r13")).lastrowid
            self.insert_receipt(db,"/v1/matches/"+t.MID,aid,b.stamp(D_AT+300),quota(D_AT+300))
        with self.assertRaisesRegex(c.Rejected,"EXISTING_TARGET_EVIDENCE_REVIEW_REQUIRED"):
            self.run_slot("EARLY")
        self.assertFalse(self.calls)

    def test_other_r13_stats_checkpoint_no_duplicate(self):
        with closing(sqlite3.connect(self.dbfile)) as db, db:
            rid=self.insert_receipt(db,"/v1/matches/"+t.MID+"/stats",None,b.stamp(D_AT+300),None)
            db.execute("INSERT INTO checkpoints VALUES(?,?,?)",("/v1/matches/"+t.MID+"/stats",rid,"{}"))
        with self.assertRaisesRegex(c.Rejected,"EXISTING_TARGET_EVIDENCE_REVIEW_REQUIRED"):
            self.run_slot("EARLY")
        self.assertFalse(self.calls)

    def test_wrong_account_stops_no_calls(self):
        self.key.write_text("different_key")
        with self.assertRaisesRegex(c.Rejected,"DIFFERENT_ACCOUNT_KEY"):
            self.run_slot("EARLY")
        self.assertFalse(self.calls)

    def test_unreviewed_failure_stops_even_when_latest_http_ok(self):
        with closing(sqlite3.connect(self.dbfile)) as db, db:
            for n,status in ((1,503),(2,200)):
                ep="/v1/matches/match_other"+str(n)
                aid=db.execute("INSERT INTO attempts(endpoint,started,approval_sha) VALUES(?,?,?)",
                    (ep,D_AT+400+n,"other")).lastrowid
                self.insert_receipt(db,ep,aid,b.stamp(D_AT+400+n),quota(D_AT+400+n),
                                    status=status,decision="ACCEPTED" if status==200 else "HTTP_STOP")
        with self.assertRaisesRegex(c.Rejected,"OTHER_UNRESOLVED_HISTORY_REVIEW_REQUIRED"):
            self.run_slot("EARLY")
        self.assertFalse(self.calls)

    def test_local_minute_headroom_includes_auto_probes(self):
        with closing(sqlite3.connect(self.dbfile)) as db, db:
            for i in range(29):
                at=t.EARLY.timestamp()-20+i/10
                pid=db.execute("INSERT INTO auto_probes(started) VALUES(?)",(at,)).lastrowid
                db.execute("INSERT INTO auto_probe_results VALUES(?,?,200,'ACCEPTED',?)",
                           (pid,at,json.dumps(quota(at))))
        with self.assertRaisesRegex(c.Rejected,"LOCAL_QUOTA_STOP"):
            self.run_slot("EARLY")
        self.assertFalse(self.calls)

    def rejected(self,mode,expected_calls=2):
        self.mode=mode
        with self.assertRaises(c.Rejected):
            self.run_slot("EARLY")
        self.assertEqual(len(self.calls),expected_calls)
        self.assertFalse((self.store/a.DIRNAME/"EARLY"/"seal.json").exists())
        self.assertFalse((self.store/a.DIRNAME/"EARLY"/"snapshot.json").exists())
        with self.assertRaises(c.Rejected):
            self.run_slot("EARLY")
        self.assertEqual(len(self.calls),expected_calls)

    def test_http_failure_no_retry(self):self.rejected("HTTP",1)
    def test_low_quota_no_second_request(self):self.rejected("LOW_QUOTA",1)
    def test_cache_hit_rejected(self):self.rejected("HIT")
    def test_missing_cache_rejected(self):self.rejected("MISSING_CACHE")
    def test_duplicate_cache_rejected(self):self.rejected("DUP_CACHE")
    def test_fixture_changed_rejected(self):self.rejected("SHIFT")
    def test_conflicting_ref_id_rejected(self):self.rejected("CONFLICT")
    def test_bad_quota_rejected(self):self.rejected("BAD_QUOTA")
    def test_late_response_rejected(self):self.rejected("LATE_RESPONSE")
    def test_credential_body_not_retained(self):
        self.rejected("CREDENTIAL")
        with closing(sqlite3.connect(self.dbfile)) as db, db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM receipts WHERE origin=? AND raw_sha IS NOT NULL",
                                       (b.ORIGIN,)).fetchone()[0],0)
            self.assertFalse(any(KEY.encode() in r[0] for r in db.execute("SELECT body FROM raw")))

    def test_transport_crash_reservation_persists_no_retry(self):
        self.mode="CRASH"
        with self.assertRaises(RuntimeError):self.run_slot("EARLY")
        with closing(sqlite3.connect(self.dbfile)) as db, db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM attempts a LEFT JOIN receipts r ON r.request_id=a.id WHERE r.id IS NULL").fetchone()[0],1)
        self.assertEqual(len(self.calls),1)
        with self.assertRaises(c.Rejected):self.run_slot("EARLY")
        self.assertEqual(len(self.calls),1)

    def test_snapshot_fsync_crosses_cutoff_no_seal(self):
        self.run_slot("EARLY")
        write=b.write_once
        def delayed(path,value):
            write(path,value)
            if path.name=="snapshot.json":
                self.clock.advance(60*20)
        with patch.object(b,"write_once",side_effect=delayed):
            with self.assertRaisesRegex(c.Rejected,"SLOT_WINDOW_CLOSED"):
                self.run_slot("FINAL")
        folder=self.store/a.DIRNAME/"FINAL"
        self.assertTrue((folder/"snapshot.json").exists())
        self.assertFalse((folder/"seal.json").exists())
        with self.assertRaises(OSError):self.audit("FINAL")

    def test_tampered_snapshot_rejected_before_next_call(self):
        self.run_slot("EARLY")
        path=self.store/a.DIRNAME/"EARLY"/"snapshot.json"
        value=b.read_private(path);value["projection"]["ref_id"]="referee_changed"
        path.write_text(json.dumps(value))
        with self.assertRaisesRegex(c.Rejected,"SNAPSHOT_SEAL_DRIFT"):
            self.run_slot("FINAL")
        self.assertEqual(len(self.calls),2)

    def test_shared_lock_busy(self):
        with b.account(self.store):
            with self.assertRaisesRegex(c.Rejected,"COLLECTOR_ALREADY_RUNNING"):
                self.run_slot("EARLY")
        self.assertFalse(self.calls)

    def test_readiness_rejects_existing_forward_ledger(self):
        self.run_slot("EARLY")
        with self.assertRaises(c.Rejected):
            b.readiness(self.store,t.FINAL)
        self.assertEqual(len(self.calls),2)

    def test_read_only_audit_does_not_change_archive(self):
        value=self.run_slot("EARLY")
        before=self.dbfile.read_bytes()
        self.assertEqual(self.audit("EARLY"),value)
        self.assertEqual(before,self.dbfile.read_bytes())

    def test_r13_reuse_final_only_before_cutoff_no_query(self):
        self.run_slot("EARLY");self.run_slot("FINAL")
        before=self.dbfile.read_bytes()
        with patch.object(b,"AUTHORIZATIONS",self.grants):
            candidate, receipts=b.r13_receipts(self.store,"FINAL",t.FINAL+timedelta(seconds=30))
            evidence=c.verify_pre_match(candidate,receipts[0],(t.FINAL+timedelta(seconds=30)).isoformat())
            self.assertEqual(evidence.detail_sha,receipts[0].digest)
            with self.assertRaisesRegex(c.Rejected,"R13_FREEZE_CUTOFF_PASSED"):
                b.r13_receipts(self.store,"FINAL",t.KICK)
        self.assertEqual(len(self.calls),4)
        self.assertEqual(self.dbfile.read_bytes(),before)

    def test_r13_result_source_not_automatic_settlement(self):
        self.run_slot("EARLY");self.run_slot("FINAL");self.run_slot("RESULT")
        with patch.object(b,"AUTHORIZATIONS",self.grants):
            candidate, receipts=b.r13_receipts(self.store,"RESULT",t.RESULT+timedelta(seconds=30))
        self.assertEqual([r.resource for r in receipts],["details","stats"])
        # Stats fixture contains no total_shots. R13 has an independent
        # exact-field gate; a referee observation is not a settled shot forecast.
        pre=c.PreMatchEvidence(candidate,t.FINAL,"f"*64)
        with self.assertRaises(c.Rejected):
            c.verify_result(pre,*receipts,(t.RESULT+timedelta(seconds=30)).isoformat())
        self.assertEqual(len(self.calls),7)

    def test_receipt_proof_modified_no_reuse(self):
        self.run_slot("EARLY")
        path=self.store/a.DIRNAME/"EARLY"/"receipt-1.json"
        value=b.read_private(path);value["x_cache"]="HIT"
        path.write_text(json.dumps(value))
        with self.assertRaises(c.Rejected):self.run_slot("FINAL")
        self.assertEqual(len(self.calls),2)

    def test_historical_marker_drift_no_transport(self):
        path=self.store/b.D_DIR/"approval.json"
        value=b.read_private(path);value["plan"]["prior_anchor"]["reviewed_exclusions"]=[]
        path.write_text(json.dumps(value))
        with self.assertRaisesRegex(c.Rejected,"T15_3D_MARKER_DRIFT"):
            self.run_slot("EARLY")
        self.assertFalse(self.calls)

    def test_grant_invalid_cap(self):
        self.grants["EARLY"]["max_attempts"]=3
        with self.assertRaisesRegex(c.Rejected,"GRANT_DRIFT"):
            self.run_slot("EARLY")
        self.assertFalse(self.calls)

    def test_grant_window_outside_candidate_rejected(self):
        self.grants["EARLY"]["through_utc"]=t.KICK.isoformat()
        with self.assertRaisesRegex(c.Rejected,"GRANT_WINDOW_INVALID"):
            self.run_slot("EARLY")
        self.assertFalse(self.calls)

if __name__=="__main__":unittest.main()
