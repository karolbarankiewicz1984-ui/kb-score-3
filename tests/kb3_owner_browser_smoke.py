"""Real Chromium smoke test with synthetic owner data only, no provider calls."""
from datetime import datetime, timedelta, timezone
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import tempfile
import threading
from playwright.sync_api import sync_playwright
from scripts.kb3_owner_ui_server import make_handler

def stamp(d):
    return d.isoformat().replace("+00:00","Z")

def forecast_report(offset, home):
    now=datetime.now(timezone.utc)
    return {"schema":"kb3-owner-forecast-report-v1",
                "updated":stamp(now-timedelta(seconds=offset)),"timezone":"Europe/Warsaw",
                "rows":[{"fixture":"synthetic-fixture","home":home,"away":"synthetic-away",
                "league":"POL","market":"1X2","selection":"1","model":"TEST",
                "kickoff":stamp(now+timedelta(days=1)),
                "generated_at":stamp(now-timedelta(hours=1)),"probability":0.7,
                "evidence":"HOST_VERIFIED","line":None,"odds":None}],
                "accuracy":[],"source_counts":{"frozen":1,"host_verified":1,"settled_verified":0},
                "future_fixtures":1,"row_count":1}

def run():
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/"report.json"
        path.write_text(json.dumps(forecast_report(30,"synthetic-first")),encoding="utf-8")
        with ThreadingHTTPServer(("127.0.0.1",0),make_handler(path)) as server:
            thread=threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            try:
                url=f"http://127.0.0.1:{server.server_port}/index.html"
                with sync_playwright() as pw:
                    browser=pw.chromium.launch(executable_path=os.getenv("KB3_CHROMIUM_PATH"))
                    for width,height in [(1280,800),(390,844)]:
                        context=browser.new_context(viewport={"width":width,"height":height})
                        page=context.new_page()
                        errors=[]
                        page.on("pageerror",lambda e:errors.append(str(e)))
                        path.write_text(json.dumps(forecast_report(30,"synthetic-first")),encoding="utf-8")
                        page.goto(url)
                        page.get_by_role("button",name="Pobierz aktualne dane").click()
                        page.get_by_text("synthetic-first – synthetic-away",exact=True).wait_for()
                        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                        page.locator("#model").select_option("TEST")
                        page.locator("#content").get_by_text("Polska · Ekstraklasa",exact=False).wait_for()
                        path.write_text(json.dumps(forecast_report(10,"synthetic-second")),encoding="utf-8")
                        page.get_by_role("button",name="Pobierz aktualne dane").click()
                        page.get_by_text("synthetic-second – synthetic-away",exact=True).wait_for()
                        path.write_text("{}",encoding="utf-8")
                        page.get_by_role("button",name="Pobierz aktualne dane").click()
                        page.get_by_text("Aktualizacja nieudana:",exact=False).wait_for()
                        page.get_by_text("synthetic-second – synthetic-away",exact=True).wait_for()
                        page.wait_for_function("navigator.serviceWorker.controller !== null")
                        assert page.evaluate("async () => { const keys = await caches.keys(); const requests = (await Promise.all(keys.map(async k => (await (await caches.open(k)).keys()).map(r=>r.url)))).flat(); return requests.length===5 && requests.every(u=>!u.includes('owner-bundle')&&!u.includes('native-panel')) }")
                        context.set_offline(True)
                        page.reload()
                        page.get_by_text("Brak wczytanych danych",exact=True).wait_for()
                        assert not errors,errors
                        context.close()
                    browser.close()
            finally:
                server.shutdown()
                thread.join()
    print("BROWSER_SMOKE_PASS desktop/mobile viewport; synthetic data; static offline cache")

def native_run():
    from test_kb3_owner_native_panel import NativePanelTest
    fixture=NativePanelTest("test_read_only_pending_and_distinct_attempt")
    fixture.setUp()
    import sqlite3
    from scripts.kb3_owner_native_panel import digest
    extra=json.loads(json.dumps(fixture.freeze))
    extra["market"].update(target="fouls",line="24.5")
    extra.pop("freeze_sha256")
    extra["freeze_sha256"]=digest(extra)
    host={**fixture.host,"payload_sha256":digest(extra)}
    with sqlite3.connect(fixture.db) as db:
        db.execute("INSERT INTO freezes VALUES (?,?,?)",(extra["freeze_sha256"],json.dumps(extra),json.dumps(host)))
    fixture.report["frozen"]=2
    fixture.report["pending"]=2
    fixture.save()
    m0 = fixture.root/"owner-report.json"
    m0_report = forecast_report(1, "synthetic M0")
    m0_report["source_counts"]["settled_verified"] = 1
    metric = {"n": 1, "top1_accuracy": 1, "brier_sum3": .14, "log_loss": .36,
              "top1_ece_10bins": .3, "reliability_top1": [
                  {"count": 1, "mean_confidence": .7, "observed_top1_accuracy": 1}]}
    m0_report["m0_settlement_audit"] = {
        "as_of": m0_report["updated"], "model": "TEST", "overall": metric, "leagues": {"POL": metric},
        "readiness": {"fit_minimum": 100, "holdout_minimum": 50, "missing_to_fit": 99,
                      "missing_post_fit_holdout": 50, "post_fit_newly_created_settled_verified": 0,
                      "gate16": "PENDING"}}
    m0.write_text(json.dumps(m0_report))
    try:
        with ThreadingHTTPServer(("127.0.0.1",0),make_handler(m0,native_state=fixture.root)) as server:
            thread=threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            try:
                url=f"http://127.0.0.1:{server.server_port}/native.html"
                with sync_playwright() as pw:
                    browser=pw.chromium.launch(executable_path=os.getenv("KB3_CHROMIUM_PATH"))
                    for width,height in [(1280,800),(390,844),(320,700)]:
                        with sqlite3.connect(fixture.db) as db:
                            db.execute("DELETE FROM settlements")
                        fixture.report.update(settled=0, pending=2, reviews=[], as_of="2026-12-06T11:00:00Z")
                        fixture.save()
                        (fixture.root / "settlement-request").unlink(missing_ok=True)
                        context=browser.new_context(viewport={"width":width,"height":height})
                        page=context.new_page()
                        errors=[]
                        page.on("pageerror",lambda e:errors.append(str(e)))
                        page.goto(url)
                        page.get_by_text("Odczytano lokalną migawkę.",exact=True).wait_for()
                        page.get_by_text("Ostatnia próba: FAILED",exact=False).wait_for()
                        page.get_by_role("button",name="Historia").click()
                        page.get_by_role("heading",name="t_1 – t_2").wait_for()
                        page.get_by_text("Oczekiwanie na pierwszą diagnozę kolejki",exact=True).first.wait_for()
                        assert page.get_by_role("heading",name="t_1 – t_2").count()==1
                        assert page.locator(".market-row").count()==2
                        page.locator("#model").select_option("poisson")
                        assert page.locator(".market-row td").count()==6
                        page.locator("#minimum").fill("90")
                        page.get_by_text("Brak zapisów zgodnych z filtrami.",exact=True).wait_for()
                        page.locator("#minimum").fill("0")
                        page.locator("#team-file").set_input_files({"name":"teams.json","mimeType":"application/json","buffer":json.dumps({"schema":"kb3-owner-team-map-v1","source":"synthetic fixture","teams":[{"league":"POL","id":"t_1","name":"Synthetic Home"}]}).encode()})
                        page.get_by_role("heading",name="Synthetic Home – t_2").wait_for()
                        page.locator("#model").select_option("")
                        page.get_by_role("button",name="Audyt", exact=True).click()
                        page.get_by_text("Poisson · trafność wyboru strony: brak danych · n=0",exact=True).first.wait_for()
                        page.get_by_role("button",name="Kalibracja").click()
                        page.get_by_text("Liczba rozliczeń: 0 / 100",exact=False).first.wait_for()
                        fixture.report["pending"]=0
                        fixture.save()
                        page.get_by_role("button",name="Pobierz aktualne dane").click()
                        page.get_by_text("Odczyt nieudany:",exact=False).wait_for()
                        page.get_by_text("Liczba rozliczeń: 0 / 100",exact=False).first.wait_for()
                        page.get_by_role("button", name="Rozlicz zaległe").click()
                        page.get_by_text("Żądanie zapisane.", exact=False).wait_for()
                        assert (fixture.root / "settlement-request").exists()
                        fixture.settle_fixture()
                        fixture.report["pending"] = 1
                        fixture.save()
                        page.get_by_role("button", name="Pobierz aktualne dane").click()
                        page.get_by_text("Liczba rozliczeń: 1 / 100", exact=False).first.wait_for()
                        page.get_by_role("button", name="Historia").click()
                        page.locator("#settlement").select_option("settled")
                        page.get_by_text("Wynik: 11 · powyżej · Rozliczono:", exact=False).wait_for()
                        assert page.get_by_text("Trafiona", exact=True).count() == 2
                        assert page.locator(".market-row td.hit").count() == 2
                        assert page.locator(".market-row td.prob-preferred").count() == 2
                        assert page.locator(".market-row thead th[scope=col]").count() == 4
                        assert page.evaluate("""() => [...document.querySelectorAll(".market-row th, .market-row td")].every(e => e.scrollWidth <= e.clientWidth+1)""")
                        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                        assert page.locator(".market-row").count() == 1
                        page.locator("#settlement").select_option("pending")
                        assert page.locator(".market-row").count() == 1
                        assert page.get_by_text("Oczekiwanie na pierwszą diagnozę kolejki", exact=True).count() == 1
                        assert page.locator("#model").bounding_box()["width"] >= 210
                        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                        page.get_by_role("button", name="Audyt", exact=True).click()
                        page.get_by_text("ECE (10 przedziałów)", exact=False).first.wait_for()
                        page.get_by_role("link", name="Panel M0", exact=False).click()
                        page.get_by_role("heading", name="synthetic M0 – synthetic-away").wait_for()
                        page.get_by_role("button", name="Audyt", exact=True).click()
                        page.get_by_role("heading", name="M0 · audyt źródłowy").wait_for()
                        page.get_by_role("img", name="Kalibracja:", exact=False).wait_for()
                        page.get_by_role("button", name="Kalibracja").click()
                        page.get_by_text("GATE16: PENDING", exact=False).wait_for()
                        page.get_by_role("link", name="Rynki pozabramkowe A8/A9").click()
                        page.get_by_text("Odczytano lokalną migawkę.",exact=True).wait_for()
                        assert not errors,errors
                        context.close()
                    browser.close()
            finally:
                server.shutdown()
                thread.join()
    finally:
        fixture.doCleanups()
    print("NATIVE_BROWSER_SMOKE_PASS desktop/mobile; synthetic; previous snapshot retained")


def https_run():
    """TLS loopback simulates the tunnel. Signed Access checks run in server tests."""
    import ssl
    import subprocess
    from test_kb3_owner_native_panel import NativePanelTest
    from types import SimpleNamespace
    fixture = NativePanelTest("test_read_only_pending_and_distinct_attempt")
    fixture.setUp()
    try:
        report = fixture.root/"m0.json"
        report.write_text(json.dumps(forecast_report(2, "TLS-test")))
        teams = fixture.root/"team-map.json"
        teams.write_text(json.dumps({"schema":"kb3-owner-team-map-v1","source":"synthetic",
                         "teams":[{"league":"POL","id":"t_1","name":"TLS Home"}]}))
        cert, key = fixture.root/"cert", fixture.root/"key"
        subprocess.run(["openssl","req","-x509","-newkey","ec","-pkeyopt","ec_paramgen_curve:prime256v1",
                        "-nodes","-days","1","-subj","/CN=localhost","-keyout",str(key),"-out",str(cert)],
                       check=True, capture_output=True)
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.load_cert_chain(cert,key)
        access = SimpleNamespace(authorized=lambda h: h.get("X-Test-Owner") == "synthetic")
        handler = make_handler(report, teams=teams, native_state=fixture.root, access=access)
        with ThreadingHTTPServer(("127.0.0.1",0), handler) as server:
            server.socket = tls.wrap_socket(server.socket,server_side=True)
            thread = threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            try:
                url = f"https://127.0.0.1:{server.server_port}/"
                with sync_playwright() as pw:
                    browser = pw.chromium.launch(executable_path=os.getenv("KB3_CHROMIUM_PATH"))
                    for width in (320,390,1280):
                        ctx = browser.new_context(ignore_https_errors=True, viewport={"width":width,"height":810},
                                                  extra_http_headers={"X-Test-Owner":"synthetic"})
                        page = ctx.new_page()
                        errors = []
                        page.on("pageerror",lambda e: errors.append(str(e)))
                        page.goto(url)
                        page.get_by_text("TLS-test – synthetic-away",exact=True).wait_for()
                        for tab in ("history","audit","calibration","system","forecast"):
                            selector = page.locator(f'[data-tab="{tab}"]')
                            selector.click()
                            assert selector.get_attribute("aria-selected") == "true"
                        page.goto(url+"native.html")
                        page.get_by_text("Odczytano prywatną migawkę.",exact=True).wait_for()
                        assert page.locator("#settle").is_hidden()
                        for tab in ("history","audit","calibration","forecast"):
                            selector = page.locator(f'[data-tab="{tab}"]')
                            selector.click()
                            assert "active" in selector.get_attribute("class")
                            if tab == "history":
                                page.get_by_role("heading",name="TLS Home – t_2").wait_for()
                        assert not errors, errors
                        ctx.close()
                    browser.close()
            finally:
                server.shutdown()
                thread.join()
    finally:
        fixture.doCleanups()
    print("HTTPS_LOOPBACK_ALL_TABS_PASS 320/390/1280")


if __name__=="__main__":
    run()
    native_run()
    https_run()
