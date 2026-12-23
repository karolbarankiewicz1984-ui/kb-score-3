"""Loopback-only KB3 panel. Reads snapshots and signals the existing local writer."""
import argparse
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import re
import sqlite3
import subprocess
import sys
import webbrowser
from pathlib import Path
from scripts.kb3_owner_ui_bundle import read, private_path, MAX

from scripts.kb3_owner_native_panel import project

ROOT = Path(__file__).resolve().parents[1]
SHELL = ROOT / "ui" / "owner-panel"
STATIC = {"/":"index.html", "/index.html":"index.html", "/sw.js":"sw.js",
          "/native.html":"native.html", "/panel-common.js":"panel-common.js",
          "/research-leaders.js":"research-leaders.js",
          "/manifest.webmanifest":"manifest.webmanifest", "/icon.svg":"icon.svg"}
TYPES = {".html":"text/html; charset=utf-8", ".js":"text/javascript; charset=utf-8",
         ".webmanifest":"application/manifest+json", ".svg":"image/svg+xml"}

@lru_cache(maxsize=1)
def existing_audit(revision):
    from scripts.kb3_review_postfit_readonly import review
    if not isinstance(revision, str) or not re.fullmatch("[a-f0-9]{40}", revision):
        raise ValueError("MISSING_AUDIT_REVISION")
    return review(main_revision=revision)


def load_bundle(report, audit=None, teams=None, *, follow_audit=False):
    value = {"schema":"kb3-owner-bundle-v1",
             "report":read(report,"kb3-owner-forecast-report-v1"),
             "audit":read(audit,"kb3-readonly-holdout-weekly-research-v1") if audit else None,
             "team_map":read(teams,"kb3-owner-team-map-v1") if teams and Path(teams).is_file() else None}
    if follow_audit:
        source = value["report"]["source"]
        value["audit"] = existing_audit(source["main_revision"])
        if source["receipt_file_sha256"] != value["audit"]["source_snapshot"]["receipt_file_sha256"]:
            raise ValueError("AUDIT_REPORT_REVISION_DRIFT")
    raw = json.dumps(value,ensure_ascii=False,allow_nan=False,separators=(",",":")).encode()
    if len(raw)>MAX:
        raise ValueError("BUNDLE_TOO_LARGE")
    return raw

class CloudflareAccess:
    """Optional read-only origin for one Cloudflare Access application and owner."""

    def __init__(self, *, host, team, audience, email):
        import jwt
        if not (re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+", host)
                and re.fullmatch(r"[a-z0-9-]+", team)
                and re.fullmatch(r"[a-f0-9]{64}", audience)
                and re.fullmatch(r"[^@\s]+@[^@\s]+", email)):
            raise ValueError("INVALID_ACCESS_SETTINGS")
        self.host = host
        self.email = email.casefold()
        self.audience = audience
        self.issuer = f"https://{team}.cloudflareaccess.com"
        self.keys = jwt.PyJWKClient(self.issuer + "/cdn-cgi/access/certs", timeout=5)

    def authorized(self, headers):
        import jwt
        def single(name):
            values = headers.get_all(name, [])
            return values[0] if len(values) == 1 else None
        if (single("Host") != self.host or single("X-Forwarded-Proto") != "https"
                or headers.get_all("Origin", []) not in ([], ["https://" + self.host])):
            return False
        token = single("Cf-Access-Jwt-Assertion")
        if not token or len(token) > 16384:
            return False
        try:
            key = self.keys.get_signing_key_from_jwt(token)
            claims = jwt.decode(token, key.key, algorithms=["RS256"], issuer=self.issuer,
                                audience=self.audience,
                                options={"require": ["exp", "iat", "sub", "email"]})
            return (claims.get("type") == "app" and isinstance(claims["email"], str)
                    and claims["email"].casefold() == self.email)
        except (jwt.PyJWTError, OSError, TypeError, ValueError):
            return False


def make_handler(report, audit=None, teams=None, native_state=None, *, access=None, follow_audit=False,
                 r13_state=None, step17_ledger=None, read_only=False):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass
        def reply(self, status, data, kind="text/plain; charset=utf-8"):
            self.send_response(status)
            self.send_header("Content-Type",kind)
            self.send_header("Content-Length",str(len(data)))
            self.send_header("Cache-Control","no-store")
            self.send_header("X-KB3-Bytes", str(len(data)))
            if access is not None:
                self.send_header("Strict-Transport-Security", "max-age=86400")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("X-Frame-Options","DENY")
            self.send_header("Referrer-Policy","no-referrer")
            self.send_header("Cross-Origin-Resource-Policy","same-origin")
            self.send_header("Content-Security-Policy","frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(data)
        def valid_host(self):
            if access is not None:
                return access.authorized(self.headers)
            port=self.server.server_port
            host=self.headers.get("Host","")
            allowed={f"127.0.0.1:{port}",f"localhost:{port}"}
            origin=self.headers.get("Origin")
            return host in allowed and (origin is None or origin == f"http://{host}")

        def local_client(self):
            return (self.headers.get("X-KB3-Local") == "1"
                    and self.headers.get("Sec-Fetch-Site", "") in ("", "same-origin"))

        def do_POST(self):
            if (read_only or access is not None or not self.valid_host() or not self.local_client()
                    or self.headers.get("Origin") != "http://" + self.headers.get("Host", "")):
                self.reply(403, b"Forbidden")
                return
            if self.path != "/settlement-request":
                self.reply(404, b"Not found")
                return
            if self.headers.get("Content-Length", "0") != "0" or "Transfer-Encoding" in self.headers:
                self.reply(400, b"Unexpected request body")
                return
            if native_state is None:
                self.reply(503, b"Native state unavailable")
                return
            try:
                state = private_path(native_state)
                with (state / "settlement-request").open("xb"):
                    pass
            except FileExistsError:
                pass
            except (OSError, ValueError):
                self.reply(503, b"Native queue unavailable")
                return
            self.reply(202, b"Queued")

        def do_GET(self):
            if not self.valid_host():
                self.reply(403, b"Forbidden")
                return
            if self.path in ("/owner-bundle.json","/native-panel.json"):
                if not self.local_client():
                    self.reply(403,b"Forbidden")
                    return
                try:
                    if self.path=="/native-panel.json":
                        if native_state is None:
                            self.reply(503,b"Native snapshot unavailable")
                            return
                        body=project(native_state)
                        if teams is not None or r13_state is not None or step17_ledger is not None or read_only:
                            value=json.loads(body)
                            try:
                                value["team_map"]=read(teams,"kb3-owner-team-map-v1") if teams is not None else None
                            except (OSError,ValueError,TypeError):
                                value["team_map"]=None
                            if r13_state is not None or step17_ledger is not None:
                                from scripts.kb3_owner_research_leaders import collect
                                value["research_leaders"]=collect(r13_state,step17_ledger)
                            if read_only:
                                value["read_only"]=True
                            body=json.dumps(value,ensure_ascii=False,allow_nan=False).encode()
                            if len(body)>MAX:
                                raise ValueError("BUNDLE_TOO_LARGE")
                    else:
                        if report is None:
                            self.reply(503,b"M0 snapshot unavailable")
                            return
                        body=load_bundle(report,audit,teams,follow_audit=follow_audit)
                except (OSError,ValueError,TypeError,KeyError,sqlite3.Error):
                    self.reply(503,b"Private snapshot unavailable")
                    return
                self.reply(200,body,"application/json; charset=utf-8")
                return
            if self.path not in STATIC:
                self.reply(404,b"Not found")
                return
            path=SHELL/STATIC[self.path]
            try:
                raw=path.read_bytes()
            except OSError:
                self.reply(404,b"Not found")
                return
            self.reply(200,raw,TYPES[path.suffix])
    return Handler

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report",type=Path)
    parser.add_argument("--native-state",type=Path,help="private A8/A9 snapshots and queue signal")
    review = parser.add_mutually_exclusive_group()
    review.add_argument("--audit",type=Path)
    review.add_argument("--follow-audit",action="store_true",help="read existing HOLDOUT review at report revision")
    parser.add_argument("--teams",type=Path)
    parser.add_argument("--r13-state",type=Path,help="read existing R13 host-attested freezes only")
    parser.add_argument("--step17-ledger",type=Path,help="read immutable archived Step17 SQLite only")
    parser.add_argument("--read-only",action="store_true",help="disable settlement requests")
    parser.add_argument("--port",type=int,default=8765)
    parser.add_argument("--follow-report",action="store_true",help="start the existing private report reader every 30 minutes")
    parser.add_argument("--cloudflare-access", type=Path, help="owner-only HTTPS settings outside checkout")
    parser.add_argument("--open",action="store_true",help="open the panel in the default browser")
    args=parser.parse_args()
    if not args.report and not args.native_state:
        parser.error("--report or --native-state required")
    if (args.follow_report or args.follow_audit) and not args.report:
        parser.error("Following M0 requires --report")
    report=private_path(args.report) if args.report else None
    native=private_path(args.native_state) if args.native_state else None
    audit=private_path(args.audit) if args.audit else None
    teams=private_path(args.teams) if args.teams else None
    r13=private_path(args.r13_state) if args.r13_state else None
    step17=private_path(args.step17_ledger) if args.step17_ledger else None
    if (r13 or step17) and not native:
        parser.error("Research leaders require --native-state")
    if args.read_only and args.follow_report:
        parser.error("Read-only panel cannot start report generation")
    access = None
    if args.cloudflare_access:
        config = json.loads(private_path(args.cloudflare_access).read_bytes())
        access = CloudflareAccess(**config)
    with ThreadingHTTPServer(("127.0.0.1",args.port),make_handler(report,audit,teams,native,access=access,follow_audit=args.follow_audit,
                          r13_state=r13,step17_ledger=step17,read_only=args.read_only)) as server:
        child=None
        try:
            if args.follow_report:
                child=subprocess.Popen([sys.executable,"-m","scripts.kb3_owner_report","--out",str(report),"--follow"],cwd=ROOT)
            page="native.html" if native and not report else "index.html"
            url=f"http://127.0.0.1:{server.server_port}/{page}"
            if access:
                url = f"https://{access.host}/{page}"
            print("KB3:",url,flush=True)
            if args.open:
                webbrowser.open(url)
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            if child is not None and child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()

if __name__=="__main__":
    main()
