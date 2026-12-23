"""Opt-in browser smoke test with synthetic fixtures only (Playwright + Chromium)."""
import functools
from datetime import datetime,timedelta,timezone
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
import json
import os
from pathlib import Path
import threading
from playwright.sync_api import sync_playwright

root=Path(__file__).resolve().parents[1]/"ui/owner-panel"
class Handler(SimpleHTTPRequestHandler):
    def log_message(self,*a): pass
server=ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Handler,directory=str(root)))
thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
now=datetime.now(timezone.utc)
stamp=lambda dt: dt.isoformat()
f={"league":"ESP","fixture":"m_123456","home":"t_123456","away":"t_654321","kickoff":stamp(now+timedelta(days=2)),
   "market":"fouls","line":"24.5","outcome":None,"generated_at":stamp(now)}
p={"p_win":.6,"p_loss":.4,"p_push":0}
r={**f,"probabilities":{"poisson":p,"negative_binomial":p}}
lead={k:f[k] for k in ("league","fixture","home","away","kickoff","market","line","generated_at")}
lead.update(model="poisson_last15",probabilities={"p_win":.7,"p_loss":.3,"p_push":0},host_at=stamp(now),freeze_sha256="a"*64,settled=False)
cat={k:f[k] for k in ("league","fixture","home","away","kickoff","generated_at")}
cat.update(model="CATBOOST_NO_XG",market="1X2_90MIN",p_1x2={"1":.5,"X":.3,"2":.2},m0_p_1x2={"1":.4,"X":.3,"2":.3},host_at=stamp(now),freeze_sha256="b"*64)
data={"schema":"kb3-owner-native-panel-v1","research_only":True,"bookmaker_compatibility_proven":False,"as_of":stamp(now),"source_host_utc":stamp(now),
      "frozen":1,"settled":0,"pending":1,"provider_api_calls":0,"rows":[r],"groups":[],"read_only":True,
      "research_leaders":{"schema":"kb3-owner-research-leaders-v1","research_only":True,"production_approved":False,"r13":[lead],"catboost":[cat],"status":{"r13":"VERIFIED_LOCAL","catboost":"VERIFIED_LOCAL"}}}
def route(route):
    raw=json.dumps(data).encode()
    route.fulfill(status=200,headers={"Content-Type":"application/json","X-KB3-Bytes":str(len(raw))},body=raw)
try:
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv("KB3_CHROMIUM"),args=["--no-sandbox"])
        for width,scheme in [(320,"light"),(390,"light"),(390,"dark"),(1280,"light")]:
            page=browser.new_page(viewport={"width":width,"height":850},color_scheme=scheme)
            errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
            page.route("**/native-panel.json",route)
            page.goto(f"http://127.0.0.1:{server.server_port}/native.html")
            page.wait_for_selector("tr.research-leader")
            assert page.locator("tr.research-leader").count()==2
            assert page.locator(".market-row").first.locator("tbody tr").count()==3
            color=page.locator("tr.research-leader td").first.evaluate("(e)=>getComputedStyle(e).color")
            assert color==("rgb(255, 154, 167)" if scheme=="dark" else "rgb(164, 25, 43)"),color
            assert page.locator("#settle").is_hidden()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            page.select_option("#leader-mode","original")
            assert page.locator("tr.research-leader").count()==0
            assert page.locator(".market-row").first.locator("tbody tr").count()==2
            page.select_option("#leader-mode","leaders")
            assert page.locator("tr.research-leader").count()==2
            assert page.locator(".market-row").first.locator("tbody tr").count()==1
            page.select_option("#leader-mode","all")
            assert page.locator("tr.research-leader").count()==2
            assert not errors,errors
            print("T16_10_MOBILE_PASS",width,scheme,color)
            page.close()
        browser.close()
finally:server.shutdown();server.server_close();thread.join()
