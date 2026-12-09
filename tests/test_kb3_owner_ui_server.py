import http.client
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
import threading
import unittest
from scripts.kb3_owner_ui_server import make_handler

class OwnerServerTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.report=Path(self.tmp.name)/"report.json"
        self.report.write_text(json.dumps({"schema":"kb3-owner-forecast-report-v1","updated":"first"}))
        self.server=ThreadingHTTPServer(("127.0.0.1",0),make_handler(self.report))
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()
    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.tmp.cleanup()
    def request(self,path,headers=None,method="GET"):
        c=http.client.HTTPConnection("127.0.0.1",self.server.server_port,timeout=5)
        try:
            c.request(method,path,headers=headers or {})
            r=c.getresponse()
            return r.status,dict(r.getheaders()),r.read()
        finally:
            c.close()
    def test_static(self):
        status,headers,raw=self.request("/index.html")
        self.assertEqual(status,200)
        self.assertIn(b"KB Score 3.0",raw)
        self.assertEqual(headers["X-Frame-Options"],"DENY")
    def test_private_refresh(self):
        hdr={"X-KB3-Local":"1","Sec-Fetch-Site":"same-origin"}
        status,headers,raw=self.request("/owner-bundle.json",hdr)
        self.assertEqual(status,200)
        self.assertEqual(headers["Cache-Control"],"no-store")
        self.assertEqual(json.loads(raw)["report"]["updated"],"first")
        self.report.write_text(json.dumps({"schema":"kb3-owner-forecast-report-v1","updated":"second"}))
        self.assertEqual(json.loads(self.request("/owner-bundle.json",hdr)[2])["report"]["updated"],"second")
    def test_cross_origin_denied(self):
        for hdr in ({},{"X-KB3-Local":"1","Origin":"https://other.invalid"},
                    {"X-KB3-Local":"1","Host":"other.invalid"},
                    {"X-KB3-Local":"1","Sec-Fetch-Site":"cross-site"}):
            self.assertEqual(self.request("/owner-bundle.json",hdr)[0],403)
        self.assertEqual(self.request("/owner-bundle.json",method="OPTIONS")[0],501)
    def test_paths_denied(self):
        for p in ("/../report.json","/report.json","/owner-bundle.json?x=1","/private/","/%2e%2e/report.json"):
            self.assertEqual(self.request(p,{"X-KB3-Local":"1"})[0],404)
    def test_bad_snapshot(self):
        self.report.write_text("{}")
        self.assertEqual(self.request("/owner-bundle.json",{"X-KB3-Local":"1"})[0],503)
