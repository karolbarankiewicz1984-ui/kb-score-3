"""Synthetic local proof/cache and HTTP isolation tests; no provider data."""
import fcntl
import json
from datetime import datetime,timezone
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from scripts import kb3_owner_research_leaders as t
from scripts.kb3_owner_ui_server import make_handler
from http.server import ThreadingHTTPServer
import http.client
import threading


class R13(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        for d in ("proofs","host-archives","frozen","settled"): (self.root/d).mkdir()
        (self.root/"lock").touch()
        self.at=datetime(2026,12,24,tzinfo=timezone.utc)
        self.manifest={"code_sha":t.R13_CODE,"origin":t.R13_ORIGIN,"research_only":True,
                       "start_utc":"2026-12-20T10:00:00Z","end_utc":"2027-04-11T10:00:00Z",
                       "train":{"ESP":{"fouls":{"candidate":"poisson_last15","line":"24.5",
                                                "train_ids_sha256":"a"*64,"controls":["empirical"]}}}}
        self.pin=t.digest(self.manifest)
        self.patch=patch.object(t,"R13_PIN",self.pin);self.patch.start();self.addCleanup(self.patch.stop)
        self.put("protocol.json",self.manifest)
        proto=self.proof(1,self.pin,"2026-12-20T09:00:00Z")
        p={"p_win":.6,"p_loss":.4,"p_push":0}
        self.body={"schema":"kb3-r13-shadow-freeze-v1","research_only":True,"odds":None,
                   "code_sha":t.R13_CODE,"protocol_host":proto,"train_ids_sha256":"a"*64,
                   "fixture":{"scope":"ESP","match_id":"m_123456","home_id":"t_123456","away_id":"t_654321","kickoff_utc":"2026-12-23T17:00:00Z"},
                   "market":{"operator":t.R13_ORIGIN,"market_version":self.pin,"market_id":"fouls","target":"fouls","side":"total","line":"24.5","selection":"OVER","period":"NATIVE_ALL_TWO_HALVES"},
                   "captured_at_utc":"2026-12-23T12:00:00Z","source_as_of_utc":"2026-12-23T11:00:00Z",
                   "probabilities":{"poisson_last15":p,"empirical":p}}
        self.slot=t.digest(["ESP","m_123456","fouls"])
        self.save_freeze()

    def put(self,path,obj): (self.root/path).write_bytes(t.canonical(obj))
    def proof(self,aid,pin,clock):
        ref=f"github-native-commitment:{aid}:{pin}"
        p={"reference":ref,"created_at_utc":clock,"payload_sha256":pin}
        self.put("proofs/"+t.digest(ref)+".json",{"proof":p,"sha256":t.digest(p)})
        z=self.root/"host-archives"/f"{aid}.zip"
        with zipfile.ZipFile(z,"w") as f: f.writestr("commitments.json",t.canonical([pin]))
        self.put(f"host-archives/{aid}.json",{"artifact_id":aid,"artifact_sha256":t.hexdigest(z.read_bytes()),"host_created_at_utc":clock})
        return p
    def save_freeze(self,host="2026-12-23T12:05:00Z"):
        pin=t.digest(self.body);p=self.proof(2,pin,host)
        self.put("frozen/"+self.slot+".json",{"snapshot":self.body,"snapshot_sha256":pin,"host":p})
    def read(self): return t.collect(self.root,at=self.at)
    def test_correct_read_only(self):
        before={str(p.relative_to(self.root)):p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        d=self.read();self.assertEqual(d["status"]["r13"],"VERIFIED_LOCAL")
        self.assertEqual(d["r13"][0]["probabilities"]["p_win"],.6)
        self.assertFalse(d["r13"][0]["settled"]);self.assertFalse(d["production_approved"])
        self.assertEqual(before,{str(p.relative_to(self.root)):p.read_bytes() for p in self.root.rglob("*") if p.is_file()})
    def test_bad_cache(self):
        (self.root/"host-archives/2.zip").write_bytes(b"bad")
        self.assertEqual(self.read()["status"]["r13"],"UNVERIFIED")
        self.assertEqual(self.read()["r13"],[])
    def test_late_host(self):
        self.save_freeze("2026-12-23T15:00:00Z")
        self.assertEqual(self.read()["status"]["r13"],"UNVERIFIED")
    def test_wrong_market(self):
        self.body["market"]["line"]="25.5";self.save_freeze()
        self.assertEqual(self.read()["status"]["r13"],"UNVERIFIED")
    def test_bad_probability(self):
        self.body["probabilities"]["poisson_last15"]["p_win"]=.9;self.save_freeze()
        self.assertEqual(self.read()["status"]["r13"],"UNVERIFIED")
    def test_busy(self):
        with (self.root/"lock").open("rb") as f:
            fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
            self.assertEqual(self.read()["status"]["r13"],"BUSY_RETRY")
    def test_persisted_settlement_status_only(self):
        b={"schema":"kb3-r13-shadow-settlement-v1","snapshot_sha256":t.digest(self.body),"protocol_sha256":self.pin,
           "fixture":self.body["fixture"],"market":self.body["market"],"research_only":True,
           "settled_at_utc":"2026-12-23T20:01:00Z","scores":{"PRIVATE":"never exposed"}}
        self.put("settled/"+self.slot+".json",{"body":b,"sha256":t.digest(b)})
        out=self.read()["r13"][0];self.assertTrue(out["settled"]);self.assertNotIn("scores",out)
    def test_missing_optional_source(self):
        self.assertEqual(t.collect(step17=self.root/"absent")["status"]["catboost"],"SOURCE_MISSING")
        self.assertEqual(t.collect()["status"]["r13"],"NOT_CONFIGURED")


class Http(unittest.TestCase):
    def test_optional_overlay_and_read_only(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            with patch("scripts.kb3_owner_ui_server.project",return_value=b'{"schema":"kb3-owner-native-panel-v1"}'):
                server=ThreadingHTTPServer(("127.0.0.1",0),make_handler(None,native_state=root,r13_state=root/"r13",read_only=True))
                thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
                def get(path,headers,method="GET"):
                    c=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=5)
                    try:
                        c.request(method,path,headers=headers)
                        r=c.getresponse();return r.status,r.read()
                    finally:c.close()
                try:
                    self.assertEqual(get("/native-panel.json",{})[0],403)
                    status,body=get("/native-panel.json",{"X-KB3-Local":"1"})
                    self.assertEqual(status,200)
                    obj=json.loads(body);self.assertTrue(obj["read_only"])
                    self.assertEqual(obj["research_leaders"]["status"]["r13"],"SOURCE_MISSING")
                    self.assertEqual(get("/settlement-request",{"X-KB3-Local":"1","Origin":f"http://127.0.0.1:{server.server_port}"},"POST")[0],403)
                    self.assertFalse((root/"settlement-request").exists())
                    self.assertEqual(get("/research-leaders.js",{})[0],200)
                finally:server.shutdown();server.server_close();thread.join()


if __name__=="__main__":unittest.main()
