"""Offline-only; fake transport and synthetic in-memory SQLite."""
from contextlib import ExitStack, closing
from datetime import datetime, timezone
from pathlib import Path
import copy
import json
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import kb3_t15_2b1_coverage as b

EPOCH=datetime(2026,12,26,4,tzinfo=timezone.utc).timestamp()
KEY="testKey_123456789"


def catalog(cid,n):
    return {"data":{"id":cid,"seasons":[
        {"id":f"season_{n}{y}","year":f"{y}/{y+1}","events":{"finished":350},
         "data_types":{"team_stats":{"covered_events":349}}} for y in (23,24,25)]}}


class B1Tests(unittest.TestCase):
    def setUp(self):
        stack=ExitStack()
        self.addCleanup(stack.close)
        self.db=stack.enter_context(closing(sqlite3.connect(":memory:",isolation_level=None)))
        self.db.executescript(b.c.SQL)
        self.db.executescript(b.auto.SQL)
        self.db.execute("INSERT INTO settings VALUES ('key_sha',?)",(b.c.digest(KEY.encode()),))
        self.directory=Path(stack.enter_context(tempfile.TemporaryDirectory()))/"b1"
        self.t=EPOCH
        self.calls=[]
        self.remaining=[1000,60]
        self.payload={ep:catalog(cid,i+1) for i,(cid,ep) in enumerate(zip(b.COMPETITIONS.values(),b.COVERAGES))}
        self.payload[b.PROBE]=catalog(b.schema.COMPETITION,0)
        raw=json.dumps(self.payload[b.PROBE]).encode()
        self.polsha=b.c.digest(raw)
        self.db.execute("INSERT INTO raw VALUES(?,?)",(self.polsha,raw))
        self.polrid=self.db.execute("""INSERT INTO receipts(endpoint,sha,raw_sha,recorded_utc,origin,decision)
            VALUES(?,?,?,?,?,?)""",(b.PROBE,self.polsha,self.polsha,b.schema.stamp(EPOCH-10),
            "LEGACY_LOCAL_FILE","ACCEPTED")).lastrowid
        self.db.execute("INSERT INTO checkpoints VALUES(?,?,?)",(b.PROBE,self.polrid,"{}"))
        self.guard={"POL_LOCAL_ACCOUNT_BINDING_PRESENT":True,"POL_LOCAL_PENDING_ATTEMPTS":0,
            "POL_LOCAL_PENDING_PROBES":0,"POL_LOCAL_LATEST_ATTEMPT_HTTP":200,
            "POL_LOCAL_LATEST_PROBE_HTTP":200,"POL_LOCAL_UTC_DAY_RESERVATIONS":0,
            "POL_LOCAL_ROLLING_MINUTE_RESERVATIONS":0,"POL_LOCAL_UTC_DAY_CAP":800,
            "POL_LOCAL_ROLLING_MINUTE_CAP":30}
        stack.enter_context(patch.object(b.pre,"preflight",return_value=self.guard))
        self.prior=stack.enter_context(patch.object(b,"prior_a"))

    def clock(self):
        self.t+=.01
        return self.t

    def send(self,ep,key):
        self.assertEqual(key,KEY)
        self.calls.append(ep)
        self.assertLessEqual(len(self.calls),8)
        self.remaining=[n-1 for n in self.remaining]
        headers=[]
        for prefix,limit,remaining,reset in (
            ("X-Daily-Quota",1000,self.remaining[0],int(EPOCH-EPOCH%86400+86400)),
            ("X-RateLimit",60,self.remaining[1],int(EPOCH)+60)):
            headers += [(prefix+"-"+k,str(v)) for k,v in (
                ("Limit",limit),("Remaining",remaining),("Reset",reset))]
        return 200,headers,json.dumps(self.payload[ep]).encode()

    def run_b(self,send=None):
        return b.run(self.db,self.directory,KEY,send=send or self.send,clock=self.clock)

    def test_complete_scoped_and_pol_untouched(self):
        result=self.run_b()
        self.assertEqual(self.calls,b.ENDPOINTS)
        self.assertEqual(result["status"],"COMPLETE")
        self.assertEqual(result["attempts"],8)
        self.assertEqual(len(result["catalogs"]),7)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM fixtures").fetchone()[0],0)
        self.assertEqual(self.db.execute("SELECT receipt_id FROM checkpoints WHERE endpoint=?",(b.PROBE,)).fetchone(),(self.polrid,))
        self.assertEqual(b.audit(self.db),result)
        self.assertEqual(b.auto.unresolved_attempts(self.db),[])
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM checkpoints").fetchone()[0],8)
        self.assertEqual(self.db.execute("SELECT raw_sha FROM receipts WHERE request_id IS NOT NULL AND endpoint=?",(b.PROBE,)).fetchone(),(None,))

    def test_no_retry_after_success(self):
        self.run_b()
        with self.assertRaisesRegex(b.schema.Stop,"APPROVAL_ALREADY_USED"): self.run_b()
        self.assertEqual(len(self.calls),8)

    def test_b0_changed_blocks(self):
        ep=b.COVERAGES[0]
        self.db.execute("INSERT INTO attempts(endpoint,started,approval_sha) VALUES(?,?,?)",(ep,EPOCH-10,"prior"))
        with self.assertRaisesRegex(b.schema.Stop,"B0_CHANGED"):self.run_b()
        self.assertEqual(self.calls,[])

    def test_audit_dependency_failure(self):
        self.prior.side_effect=b.schema.Stop("A_AUDIT_MISMATCH")
        with self.assertRaisesRegex(b.schema.Stop,"A_AUDIT_MISMATCH"):self.run_b()
        self.assertEqual(self.calls,[])

    def test_insufficient_local(self):
        self.guard["POL_LOCAL_UTC_DAY_RESERVATIONS"]=793
        with self.assertRaisesRegex(b.schema.Stop,"LOCAL_QUOTA_STOP"): self.run_b()
        self.assertEqual(self.calls,[])

    def test_pending_probe(self):
        self.guard["POL_LOCAL_PENDING_PROBES"]=1
        with self.assertRaisesRegex(b.schema.Stop,"LOCAL_ACCOUNT_REVIEW"): self.run_b()
        self.assertEqual(self.calls,[])

    def test_insufficient_provider(self):
        self.remaining=[7,60]
        with self.assertRaisesRegex(b.schema.Stop,"PROVIDER_QUOTA_INSUFFICIENT"):self.run_b()
        self.assertEqual(self.calls,[b.PROBE])

    def test_wrong_competition(self):
        self.payload[b.COVERAGES[0]]["data"]["id"]="competition_other"
        with self.assertRaisesRegex(b.schema.Stop,"CATALOG_COMPETITION_CONFLICT"):self.run_b()
        self.assertEqual(len(self.calls),2)
        self.assertEqual(b.audit(self.db)["catalogs"],{})

    def test_foreign_nested_competition(self):
        self.payload[b.COVERAGES[0]]["data"]["competition_id"]="competition_other"
        with self.assertRaisesRegex(b.schema.Stop,"CATALOG_COMPETITION_CONFLICT"):self.run_b()
        self.assertEqual(len(self.calls),2)

    def test_cross_competition_season_collision(self):
        self.payload[b.COVERAGES[1]]["data"]["seasons"][0]["id"]="season_123"
        with self.assertRaisesRegex(b.schema.Stop,"CROSS_COMPETITION_SEASON_CONFLICT"):self.run_b()
        self.assertEqual(len(self.calls),3)

    def test_missing_season_is_reported_not_invented(self):
        self.payload[b.COVERAGES[0]]["data"]["seasons"].pop()
        result=self.run_b()
        self.assertEqual(result["status"],"COMPLETE")
        self.assertNotIn("2025/2026",result["catalogs"]["BEL"])

    def test_invalid_counts(self):
        self.payload[b.COVERAGES[0]]["data"]["seasons"][0]["events"]["finished"]=1
        with self.assertRaisesRegex(b.schema.Stop,"INVALID_INTEGER"): self.run_b()
        self.assertEqual(len(self.calls),2)

    def test_missing_quota(self):
        def send(ep,key):
            status,h,raw=self.send(ep,key)
            return status,h[:-1],raw
        with self.assertRaisesRegex(b.schema.Stop,"UNKNOWN_RESPONSE_QUOTA"):self.run_b(send)
        self.assertEqual(len(self.calls),1)

    def test_http_failure(self):
        def send(ep,key):
            self.calls.append(ep)
            return 429,[],b"{}"
        with self.assertRaisesRegex(b.schema.Stop,"HTTP_STOP"):self.run_b(send)
        self.assertEqual(len(self.calls),1)
        self.assertEqual(b.used(self.db),1)

    def test_interruption_no_retry(self):
        def send(ep,key):
            self.calls.append(ep)
            raise OSError("interrupted")
        with self.assertRaises(OSError):self.run_b(send)
        self.assertEqual(b.used(self.db),1)
        with self.assertRaisesRegex(b.schema.Stop,"APPROVAL_ALREADY_USED"):self.run_b()
        self.assertEqual(len(self.calls),1)

    def test_credential_withheld(self):
        self.payload[b.COVERAGES[0]]["data"]["note"]=KEY
        with self.assertRaisesRegex(b.schema.Stop,"RESPONSE_BODY_WITHHELD"):self.run_b()
        self.assertFalse(any(KEY.encode() in r[0] for r in self.db.execute("SELECT body FROM raw")))

    def test_corrupted_checkpoint_audit_fails(self):
        self.run_b()
        self.db.execute("UPDATE checkpoints SET normalized='{}' WHERE endpoint=?",(b.COVERAGES[0],))
        with self.assertRaisesRegex(b.schema.Stop,"CATALOG_NORMALIZED_DRIFT"):b.audit(self.db)

    def test_quota_not_decreasing(self):
        def send(ep,key):
            if ep!=b.PROBE:self.remaining=[n+1 for n in self.remaining]
            return self.send(ep,key)
        with self.assertRaisesRegex(b.schema.Stop,"QUOTA_DID_NOT_DECREASE"):self.run_b(send)
        self.assertEqual(len(self.calls),2)

if __name__=="__main__":unittest.main()
