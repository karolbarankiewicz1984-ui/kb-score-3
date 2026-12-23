from datetime import datetime,timezone,timedelta
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from scripts import kb3_pol_r13_phase_a_execute as e
from scripts import kb3_pol_r13_phase_a_plan as p
from scripts import kb3_pol_r13_contract as c

AT=datetime(2026,12,23,9,0,tzinfo=timezone.utc)
RESET=int(datetime(2026,12,24,tzinfo=timezone.utc).timestamp())
KEY="synthetic_key_not_real"


def header(remaining=999,minute=59,cache="MISS"):
    return [("X-Daily-Quota-Limit","1000"),("X-Daily-Quota-Remaining",str(remaining)),
            ("X-Daily-Quota-Reset",str(RESET)),("X-RateLimit-Limit","60"),
            ("X-RateLimit-Remaining",str(minute)),("X-RateLimit-Reset",str(int(AT.timestamp())+60)),
            ("X-Cache",cache)]


def payload(rows=None):
    if rows is None:
        rows=[dict(id="match_example",competition_id=c.COMPETITION,season_id=p.SEASON,stage="regular",
                   status="scheduled",utc_date="2027-02-01T12:00:00Z",
                   home_team={"id":"team_home"},away_team={"id":"team_away"},score=None)]
    return json.dumps({"data":rows,"meta":{"page":1,"per_page":100,"total":len(rows),
                                          "total_pages":1}}).encode()


class TestExecutor(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/"history.sqlite"
        self.path.touch(mode=0o600)
        self.store=Path(self.tmp.name)
        self.evidence=self.store/e.DIRNAME
        self.db=sqlite3.connect(self.path,isolation_level=None)
        self.db.executescript("""
        CREATE TABLE raw(sha TEXT PRIMARY KEY,body BLOB);
        CREATE TABLE receipts(id INTEGER PRIMARY KEY,endpoint TEXT,sha TEXT,raw_sha TEXT,
            recorded_utc TEXT,observed_utc TEXT,file_mtime_utc TEXT,origin TEXT,status INTEGER,
            decision TEXT,request_id INTEGER UNIQUE,quota TEXT,source_file TEXT,retry_not_before REAL);
        CREATE TABLE checkpoints(endpoint TEXT PRIMARY KEY,receipt_id INTEGER,normalized TEXT);
        CREATE TABLE fixtures(match_id TEXT PRIMARY KEY,normalized TEXT);
        CREATE TABLE attempts(id INTEGER PRIMARY KEY,endpoint TEXT,started REAL,approval_sha TEXT);
        CREATE TABLE settings(name TEXT PRIMARY KEY,value TEXT);
        CREATE TABLE auto_probes(id INTEGER PRIMARY KEY,started REAL);
        CREATE TABLE auto_probe_results(probe_id INTEGER PRIMARY KEY,status INTEGER);
        """)
        raw=json.dumps({"data":{"id":c.COMPETITION,"seasons":[
            {"id":p.SEASON,"year":"26/27","events":{"finished":160},
             "data_types":{"team_stats":{"covered_events":160}}}]}}).encode()
        sha=sha256(raw).hexdigest()
        self.db.execute("INSERT INTO raw VALUES(?,?)",(sha,raw))
        self.db.execute("INSERT INTO attempts VALUES(1,'old',?,'old')",(AT.timestamp()-86400,))
        self.db.execute("""INSERT INTO receipts(id,endpoint,sha,raw_sha,recorded_utc,decision,request_id,status)
                           VALUES(1,?,?,?,?, 'ACCEPTED',1,200)""",
                        (e.pre.COVERAGE_ENDPOINT,sha,sha,"2026-12-16T21:57:26Z"))
        self.db.execute("INSERT INTO checkpoints VALUES(?,1,'{}')",(e.pre.COVERAGE_ENDPOINT,))
        self.db.execute("INSERT INTO auto_probes VALUES(1,?)",(AT.timestamp()-86400,))
        self.db.execute("INSERT INTO auto_probe_results VALUES(1,200)")
        self.db.execute("INSERT INTO settings VALUES('key_sha',?)",(sha256(KEY.encode()).hexdigest(),))
        self.sent=[]
        self.now=AT

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def send(self,endpoint,key):
        self.assertEqual(key,KEY)
        self.sent.append(endpoint)
        # Each network call must have a durable reservation visible via another connection.
        with sqlite3.connect(self.path) as other:
            self.assertEqual(e.attempt_count(other),len(self.sent))
        if len(self.sent)==1:
            return 200,header(),b'{"data":[]}'
        return 200,header(998,58),payload()

    def execute(self,send=None,clock=None):
        return e.run(self.db,self.evidence,KEY,send=send or self.send,clock=clock or (lambda:self.now))

    def test_candidate_and_exact_two(self):
        r=self.execute()
        self.assertEqual(r["POL_PHASE_A_ATTEMPTS"],2)
        self.assertEqual(r["POL_PHASE_A_STATUS"],"CANDIDATE_DISCOVERY_ONLY")
        self.assertEqual(self.sent,[p.PROBE,p.plan()["list_path"]])
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM fixtures").fetchone()[0],0)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM checkpoints").fetchone()[0],1)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM receipts WHERE origin=?",(e.ORIGIN,)).fetchone()[0],2)
        list_receipt=json.loads((self.evidence/"list.json").read_text())
        self.assertEqual(list_receipt["candidate"]["match_id"],"match_example")
        self.assertNotIn(KEY,str(list_receipt))

    def test_duplicate_run_stops(self):
        self.execute()
        with self.assertRaises((c.Rejected,FileExistsError)):
            self.execute()
        self.assertEqual(len(self.sent),2)

    def test_probe_429_stops(self):
        with self.assertRaisesRegex(c.Rejected,"PROBE_REVIEW_REQUIRED"):
            self.execute(lambda *x:(429,[],b"{}"))
        self.assertEqual(e.attempt_count(self.db),1)
        self.assertEqual(self.db.execute("SELECT status FROM receipts WHERE origin=?",(e.ORIGIN,)).fetchone()[0],429)

    def test_probe_missing_quota_stops(self):
        with self.assertRaisesRegex(c.Rejected,"PROBE_REVIEW_REQUIRED"):
            self.execute(lambda *x:(200,[],b"{}"))
        self.assertEqual(e.attempt_count(self.db),1)

    def test_expired_before_list_stops(self):
        def send(endpoint,key):
            ans=self.send(endpoint,key)
            self.now=AT+timedelta(seconds=61)
            return ans
        with self.assertRaisesRegex(c.Rejected,"PROBE_REVIEW_REQUIRED"):
            self.execute(send)
        self.assertEqual(len(self.sent),1)

    def test_after_list_reservation_expiry_no_send(self):
        def clock():
            # Once the durable list reservation exists, simulate a delay past
            # the probe quota's reset before the network function is called.
            return AT+timedelta(seconds=61) if e.attempt_count(self.db)==2 else AT
        with self.assertRaisesRegex(c.Rejected,"PROBE_EXPIRED_BEFORE_SEND"):
            self.execute(clock=clock)
        self.assertEqual(len(self.sent),1)
        self.assertEqual(e.attempt_count(self.db),2)

    def test_account_lock_held_by_other_fd(self):
        with e.account(self.store):
            with self.assertRaisesRegex(c.Rejected,"COLLECTOR_ALREADY_RUNNING"):
                with e.account(self.store):
                    self.fail("second lock acquired")

    def test_empty_list_wait(self):
        def send(endpoint,key):
            ans=self.send(endpoint,key)
            return ans if len(self.sent)==1 else (200,header(998,58),payload([]))
        self.assertEqual(self.execute(send)["POL_PHASE_A_STATUS"],"WAIT_NO_ELIGIBLE_FIXTURE")
        self.assertEqual(len(self.sent),2)

    def test_stale_list_not_retained(self):
        def send(endpoint,key):
            ans=self.send(endpoint,key)
            return ans if len(self.sent)==1 else (200,header(998,58,"STALE"),payload())
        with self.assertRaisesRegex(c.Rejected,"LIST_REVIEW_REQUIRED"):
            self.execute(send)
        self.assertEqual(len(self.sent),2)
        row=self.db.execute("SELECT decision,raw_sha FROM receipts WHERE origin=? ORDER BY id DESC LIMIT 1",(e.ORIGIN,)).fetchone()
        self.assertEqual(row,("LIST_FRESHNESS_UNVERIFIED",None))

    def test_list_quota_inconsistent(self):
        def send(endpoint,key):
            ans=self.send(endpoint,key)
            return ans if len(self.sent)==1 else (200,header(),payload())
        with self.assertRaisesRegex(c.Rejected,"LIST_REVIEW_REQUIRED"):
            self.execute(send)
        self.assertEqual(len(self.sent),2)

    def test_pending_attempt_stops_before_transport(self):
        self.db.execute("INSERT INTO attempts VALUES(2,'unresolved',?,'other')",(AT.timestamp()-100,))
        with self.assertRaisesRegex(c.Rejected,"ACCOUNT_HISTORY_REVIEW_REQUIRED"):
            self.execute()
        self.assertEqual(len(self.sent),0)

    def test_crash_no_retry(self):
        def crash(*args):
            raise RuntimeError("simulated interruption")
        with self.assertRaises(RuntimeError):
            self.execute(crash)
        self.assertEqual(e.attempt_count(self.db),1)
        with self.assertRaises(c.Rejected):
            self.execute()
        self.assertEqual(len(self.sent),0)

    def test_approval_expired_zero_send(self):
        self.now=datetime(2026,12,24,tzinfo=timezone.utc)
        with self.assertRaisesRegex(c.Rejected,"PLAN_EXPIRED_OR_NOT_STARTED"):
            self.execute()
        self.assertEqual(len(self.sent),0)

    def test_key_binding(self):
        keyfile=self.store/"key"
        keyfile.write_text(KEY)
        keyfile.chmod(0o600)
        self.assertEqual(e.bound_key(self.db,keyfile),KEY)
        keyfile.write_text("different_fake_key")
        with self.assertRaisesRegex(c.Rejected,"DIFFERENT_ACCOUNT_KEY"):
            e.bound_key(self.db,keyfile)

    def test_credential_response_not_retained(self):
        raw=json.loads(payload())
        raw["token"]="fake_secret"
        def send(endpoint,key):
            ans=self.send(endpoint,key)
            return ans if len(self.sent)==1 else (200,header(998,58),json.dumps(raw).encode())
        with self.assertRaisesRegex(c.Rejected,"LIST_REVIEW_REQUIRED"):
            self.execute(send)
        row=self.db.execute("SELECT decision,raw_sha FROM receipts WHERE origin=? ORDER BY id DESC LIMIT 1",(e.ORIGIN,)).fetchone()
        self.assertEqual(row,("CREDENTIAL_FIELD_WITHHELD",None))

if __name__=="__main__":
    unittest.main()
