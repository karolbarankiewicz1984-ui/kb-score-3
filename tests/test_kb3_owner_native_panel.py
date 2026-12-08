import http.client
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import sqlite3
import tempfile
import threading
import unittest

from scripts.kb3_owner_native_panel import project, digest
from scripts.kb3_owner_ui_server import make_handler

PIN="a"*64
ORIGIN="PITCHAPI_NATIVE_RESEARCH"

class NativePanelTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.db=self.root/"models"/PIN/"native.sqlite"
        self.db.parent.mkdir(parents=True)
        self.market={"operator":ORIGIN,"market_version":PIN,"target":"corners",
                     "line":"9.5","selection":"OVER","side":"total","period":"NATIVE_ALL_TWO_HALVES"}
        self.fixture={"scope":"POL","match_id":"m_1","home_id":"t_1","away_id":"t_2",
                      "kickoff_utc":"2026-12-06T16:00:00Z"}
        self.freeze={"market":self.market,"fixture":self.fixture,"research_only":True,
                     "origin":ORIGIN,"odds":None,"bookmaker_compatibility_proven":False,
                     "captured_at_utc":"2026-12-06T10:00:00Z",
                     "probabilities":{m:{"p_win":.6,"p_loss":.4,"p_push":0.0}
                                      for m in ("poisson","negative_binomial")}}
        self.freeze["freeze_sha256"]=digest(self.freeze)
        self.host={"created_at_utc":"2026-12-06T10:01:00Z","payload_sha256":digest(self.freeze)}
        with sqlite3.connect(self.db) as db:
            db.executescript("PRAGMA application_id=1262629712; CREATE TABLE ledger_metadata(origin TEXT); CREATE TABLE freezes(sha256 TEXT,body TEXT,host TEXT); CREATE TABLE settlements(freeze_sha256 TEXT,body TEXT);")
            db.execute("PRAGMA application_id=0x4B423350")
            db.execute("INSERT INTO ledger_metadata VALUES (?)",(ORIGIN,))
            db.execute("INSERT INTO freezes VALUES (?,?,?)",(self.freeze["freeze_sha256"],json.dumps(self.freeze),json.dumps(self.host)))
        self.report={"schema":"kb3-native-owner-cycle-v1","status":"COMPLETE","model_pin":PIN,
                     "as_of":"2026-12-06T11:00:00Z","source_host_utc":"2026-12-06T09:00:00Z",
                     "research_only":True,"bookmaker_compatibility_proven":False,
                     "auto_activation":False,"odds":None,"roi":None,"frozen":1,"settled":0,"pending":1,
                     "provider_api_calls":0,"reviews":[]}
        self.save()
        (self.root/"last-attempt.json").write_text(json.dumps({"status":"FAILED","as_of":"2026-12-06T12:00:00Z","reason":"TEST_FAILURE"}))
    def save(self):
        (self.root/"latest-report.json").write_text(json.dumps(self.report))
    def test_read_only_pending_and_distinct_attempt(self):
        before=self.db.read_bytes()
        p=json.loads(project(self.root))
        self.assertEqual((p["frozen"],p["settled"],p["pending"]),(1,0,1))
        self.assertEqual(p["rows"][0]["probabilities"],self.freeze["probabilities"])
        self.assertEqual(p["last_attempt"]["status"],"FAILED")
        self.assertEqual(p["groups"][0]["settled"],0)
        self.assertEqual(self.db.read_bytes(),before)
    def settle_fixture(self):
        s={"freeze_sha256":self.freeze["freeze_sha256"],"fixture":self.fixture,
           "market":self.market,"research_only":True,"origin":ORIGIN,"count":11,
           "outcome":"WIN","scores":{m:{"brier":.32,"log_loss":.5108256237659907} for m in ("poisson","negative_binomial")},"result_observed_at_utc":"2026-12-06T19:00:00Z",
           "settled_at_utc":"2026-12-06T20:00:00Z"}
        s["settlement_sha256"]=digest(s)
        with sqlite3.connect(self.db) as db:
            db.execute("INSERT INTO settlements VALUES (?,?)",(s["freeze_sha256"],json.dumps(s)))
        self.report.update(as_of="2026-12-06T21:00:00Z",settled=1,pending=0,
            reviews=[{"scope":"POL","field":"corners","line":"9.5","unique_matches":1,
                      "auto_activation":False,"calibration":[],"refit":{"state":"WAITING_FOR_NEW_RESULTS","min_new":30}}])
        self.save()
        return s
    def test_settlement(self):
        s = self.settle_fixture()
        p=json.loads(project(self.root))
        self.assertEqual(p["rows"][0]["count"],11)
        self.assertEqual(p["rows"][0]["scores"],s["scores"])
        self.assertEqual(p["rows"][0]["model_correct"], {"poisson": True, "negative_binomial": True})
        self.assertEqual(p["groups"][0]["refit"]["min_new"],30)
    def test_mismatch_and_tamper(self):
        self.report["frozen"]=2
        self.save()
        with self.assertRaises(ValueError):project(self.root)
        self.report["frozen"]=1
        self.save()
        self.freeze["probabilities"]["poisson"]["p_win"]=.7
        with sqlite3.connect(self.db) as db:
            db.execute("UPDATE freezes SET body=?",(json.dumps(self.freeze),))
        with self.assertRaises(ValueError):project(self.root)
    def test_http_local_only(self):
        server=ThreadingHTTPServer(("127.0.0.1",0),make_handler(None,native_state=self.root))
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        def request(path,headers=None,method="GET"):
            c=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=5)
            try:
                c.request(method,path,headers=headers or {})
                r=c.getresponse()
                return r.status,dict(r.getheaders()),r.read()
            finally:c.close()
        hdr={"X-KB3-Local":"1","Sec-Fetch-Site":"same-origin"}
        self.assertEqual(request("/native.html")[0],200)
        self.assertEqual(request("/native-panel.json")[0],403)
        self.assertEqual(request("/native-panel.json",{**hdr,"Origin":"https://other.invalid"})[0],403)
        status,headers,raw=request("/native-panel.json",hdr)
        self.assertEqual(status,200)
        self.assertEqual(headers["Cache-Control"],"no-store")
        self.assertEqual(json.loads(raw)["frozen"],1)
        self.assertEqual(request("/owner-bundle.json",hdr)[0],503)
        self.assertEqual(request("/private/owner.pem",hdr)[0],404)
        request_path = self.root / "settlement-request"
        self.assertEqual(request("/settlement-request", hdr, "POST")[0],403)
        self.assertFalse(request_path.exists())
        local = {**hdr, "Origin": f"http://127.0.0.1:{server.server_port}"}
        before = self.db.read_bytes()
        self.assertEqual(request("/settlement-request", local, "POST")[0],202)
        self.assertTrue(request_path.is_file())
        inode = request_path.stat().st_ino
        self.assertEqual(request("/settlement-request", local, "POST")[0],202)
        self.assertEqual(request_path.stat().st_ino, inode)
        self.assertEqual(self.db.read_bytes(), before)
        self.report["pending"]=0
        self.save()
        self.assertEqual(request("/native-panel.json",hdr)[0],503)
