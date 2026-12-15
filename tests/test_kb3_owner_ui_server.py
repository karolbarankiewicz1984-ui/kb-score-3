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

    def test_cloudflare_owner_signature_and_read_only_origin(self):
        import time
        from types import SimpleNamespace
        from unittest.mock import patch
        from cryptography.hazmat.primitives.asymmetric import rsa
        from scripts.kb3_owner_ui_server import CloudflareAccess
        try:
            import jwt
        except ImportError:
            self.skipTest("PyJWT only required for the Access origin")
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        access = CloudflareAccess(host="panel.example.org", team="test", audience="a"*64,
                                  email="owner@example.org")
        claims = {"iss": access.issuer, "sub":"synthetic", "email":access.email,
                  "aud":[access.audience], "exp":int(time.time())+600,
                  "iat":int(time.time()), "type":"app"}
        def signed(**changes):
            return jwt.encode(dict(claims, **changes), key, algorithm="RS256")
        self.server.RequestHandlerClass = make_handler(self.report, access=access)
        auth = {"Host":access.host, "X-Forwarded-Proto":"https", "X-KB3-Local":"1",
                "Cf-Access-Jwt-Assertion": signed()}
        with patch.object(access.keys, "get_signing_key_from_jwt", return_value=SimpleNamespace(key=key.public_key())):
            for path in ("/", "/owner-bundle.json", "/native.html"):
                self.assertEqual(self.request(path)[0],403)
                self.assertEqual(self.request(path,auth)[0],200)
                tokens = [signed(email="other@example.org"), signed(iss="other"),
                          signed(aud="other"), signed(exp=1), signed(type="org"),
                          jwt.encode(claims, rsa.generate_private_key(public_exponent=65537,key_size=2048),
                                     algorithm="RS256")]
                for token in tokens:
                    self.assertEqual(self.request(path,{**auth,"Cf-Access-Jwt-Assertion":token})[0],403)
                for header in ("Origin","Host","X-Forwarded-Proto"):
                    self.assertEqual(self.request(path,{**auth,header:"other"})[0],403)
            self.assertEqual(self.request("/settlement-request", auth, "POST")[0],403)
            self.assertEqual(self.request("/owner-bundle.json", auth)[1]["Cache-Control"],"no-store")

    def test_existing_readonly_review_must_match_report(self):
        from unittest.mock import patch
        from scripts.kb3_owner_ui_server import load_bundle
        self.report.write_text(json.dumps({"schema":"kb3-owner-forecast-report-v1",
            "source":{"main_revision":"a"*40, "receipt_file_sha256":"b"*64}}))
        review = {"source_snapshot":{"receipt_file_sha256":"b"*64}}
        with patch("scripts.kb3_owner_ui_server.existing_audit", return_value=review) as audit:
            self.assertEqual(json.loads(load_bundle(self.report, follow_audit=True))["audit"], review)
            audit.assert_called_once_with("a"*40)
            review["source_snapshot"]["receipt_file_sha256"] = "c"*64
            with self.assertRaisesRegex(ValueError,"AUDIT_REPORT_REVISION_DRIFT"):
                load_bundle(self.report, follow_audit=True)
