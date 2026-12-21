"""Optional browser acceptance test; CI installs the pinned Playwright runtime."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from tempfile import TemporaryDirectory
from shutil import copytree, copyfile
import json
import os
from playwright.sync_api import sync_playwright, expect
import re

ROOT = Path(__file__).resolve().parents[1]


def check_paper(page, url):
    page.goto(url + "/nanotrade/docs/paper/")
    def value(name, expected):
        expect(page.locator("#" + name)).to_have_text(expected)

    def run():
        page.locator("#run").click()

    value("cash", "£25.00")
    run()
    value("cash", "£25.47")
    value("fees", "£0.03")
    page.fill("#exit", "4")
    run()
    value("lots", "6")
    value("cost", "£6.01")
    page.reload()
    value("profit", "£0.66")
    page.select_option("#mode", "close")
    page.fill("#size", "6")
    page.fill("#sell", "90")
    page.fill("#exit", "6")
    run()
    value("cash", "£25.04")
    value("lots", "0")
    value("profit", "£0.04")
    expect(page.locator("#history details")).to_have_count(3)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    other = page.context.new_page()
    other.goto(page.url)
    run()
    expect(other.locator("#run")).to_be_disabled()
    other.close()
    value("cash", "£25.04")
    page.once("dialog", lambda dialog: dialog.dismiss())
    page.click("#reset")
    value("profit", "£0.04")
    page.once("dialog", lambda dialog: dialog.accept())
    page.click("#reset")
    value("cash", "£25.00")
    page.reload()
    expect(page.locator("#history details")).to_have_count(0)
    page.evaluate("localStorage.setItem('nanotrade.paper.pairs.v1', '[{}]')")
    page.reload()
    expect(page.locator("#run")).to_be_disabled()
    assert page.evaluate("localStorage.getItem('nanotrade.paper.pairs.v1')") == "[{}]"


def main():
    # Mimic the real project Pages path without serving the repository itself.
    webroot = TemporaryDirectory()
    mount = Path(webroot.name) / "nanotrade"
    mount.mkdir()
    copyfile(ROOT / "index.html", mount / "index.html")
    copytree(ROOT / "docs", mount / "docs")
    server = ThreadingHTTPServer(("127.0.0.1", 0),
                                 partial(SimpleHTTPRequestHandler, directory=webroot.name))
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{server.server_port}"
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, executable_path=os.environ.get("NANOTRADE_CHROMIUM_EXECUTABLE"))
            for width, height in [(1280, 900), (393, 852)]:
                context = browser.new_context(viewport={"width": width, "height": height}, color_scheme="light")
                page = context.new_page()
                errors = []
                external = []
                asset_paths = []
                legacy_assets = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                def route_request(route):
                    if not route.request.url.startswith(url + "/"):
                        external.append(route.request.url)
                        route.abort()
                    else:
                        path=route.request.url[len(url):].split("?",1)[0]
                        if path in tuple("/nanotrade/docs/" + name for name in ("styles.css","demo.mjs","engine.mjs","journal.mjs")):
                            legacy_assets.append(path)
                            route.abort()
                        else:
                            if path.startswith("/nanotrade/docs/assets/"):
                                asset_paths.append(path)
                            route.continue_()
                page.route("**/*", route_request)
                page.goto(url + "/nanotrade/")
                expect(page).to_have_url(url + "/nanotrade/")
                expect(page.locator('#observations')).to_have_text('48 observations')
                page.get_by_role("link", name="Documentation", exact=True).click()
                expect(page).to_have_url(url + "/nanotrade/docs/")
                expect(page.get_by_role("heading", name="Documentation", exact=True)).to_be_visible()
                page.get_by_role("link", name="Dashboard", exact=True).click()
                expect(page).to_have_url(url + "/nanotrade/")
                expect(page.locator('#observations')).to_have_text('48 observations')
                # The CSP must prevent even same-origin network fetches.
                assert page.evaluate("""async () => {
                    try { await fetch(location.href); return false; }
                    catch { return true; }
                }"""), "CSP did not block fetch"
                assert page.evaluate("""() => {
                    const s=document.createElement('script');
                    s.textContent='window.__inlineExecuted=true';
                    document.head.append(s);
                    return window.__inlineExecuted!==true;
                }"""), "CSP did not block inline script"
                assert "GBP" in page.locator("#equity").inner_text()
                equity_before = page.locator("#equity").inner_text()
                assert page.locator("#theme").input_value() == "system"
                assert page.evaluate("getComputedStyle(document.documentElement).colorScheme") == "light"
                page.select_option("#theme", "dark")
                assert page.evaluate("getComputedStyle(document.documentElement).colorScheme") == "dark"
                assert page.evaluate("getComputedStyle(document.documentElement).backgroundColor") == "rgb(16, 23, 25)"
                assert page.locator("#equity").inner_text() == equity_before
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                page.select_option("#theme", "light")
                assert page.evaluate("getComputedStyle(document.documentElement).colorScheme") == "light"
                page.emulate_media(color_scheme="dark")
                page.select_option("#theme", "system")
                assert page.evaluate("getComputedStyle(document.documentElement).colorScheme") == "dark"
                # Explicit light overrides operating-system dark preference.
                page.select_option("#theme", "light")
                assert page.evaluate("getComputedStyle(document.documentElement).colorScheme") == "light"
                page.select_option("#theme", "system")
                page.emulate_media(color_scheme="light")
                assert page.locator("#comparison-rows tr").count() == 5
                assert page.locator("#holdout-rows tr").count() == 5
                assert page.locator("#holdout-count").inner_text() == "33 development / 15 holdout"
                page.select_option("#holdout-split", "50")
                assert page.locator("#holdout-count").inner_text() == "24 development / 24 holdout"
                page.get_by_text("Use real recorded market data", exact=True).click()
                assert page.get_by_role("link", name="manual public-data capture workflow").is_visible()
                page.get_by_text("Use real recorded market data", exact=True).click()
                page.select_option("#benchmark", "rebalance")
                page.get_by_role("button", name="Replay snapshots").click()
                assert page.locator("#comparison-rows tr").count() == 5
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                page.select_option("#benchmark", "cash")
                page.fill("#cash", "75")
                page.get_by_role("button", name="Replay snapshots").click()
                assert page.locator("#equity").inner_text() == "75.00 GBP"
                page.get_by_role("button", name="Reset sample").click()
                row = {
                    "symbol": "BTC-GBP", "region": "UK",
                    "timestamp_utc": "2026-01-01T12:00:00Z",
                    "bids": [{"price": "99", "quantity": "1"}],
                    "asks": [{"price": "100", "quantity": "1"}],
                }
                row2 = {**row, "timestamp_utc": "2026-01-01T12:01:00Z"}
                page.locator("#upload").set_input_files({
                    "name": "history.json", "mimeType": "application/json",
                    "buffer": json.dumps([row, row2]).encode(),
                })
                expect(page.locator('#observations')).to_have_text('2 observations')
                assert "Imported history" in page.locator("#source-label").inner_text()
                assert "At least 13" in page.locator("#comparison-rows").inner_text()
                assert "At least 13" in page.locator("#holdout-rows").inner_text()
                page.locator("#upload").set_input_files({
                    "name": "bad.json", "mimeType": "application/json", "buffer": b"[]",
                })
                expect(page.locator('#message')).to_have_class(re.compile(r'\berror\b'))
                assert "previous dataset retained" in page.locator("#message").inner_text()
                assert page.locator("#observations").inner_text() == "2 observations"
                page.get_by_role("button", name="Reset sample").click()
                assert page.locator("#observations").inner_text() == "48 observations"
                page.get_by_role("button", name="Paper journal").click()
                assert page.locator("#journal-source").inner_text() == "Synthetic browser example"
                fixture = (ROOT / "tests/fixtures/synthetic-paper.json").read_bytes()
                page.locator("#journal-upload").set_input_files({
                    "name": "synthetic-paper.json", "mimeType": "application/json",
                    "buffer": fixture,
                })
                expect(page.locator('#journal-source')).to_have_text('Imported local journal')
                assert page.locator("#journal-status").inner_text() == "completed"
                assert page.locator("#journal-count").inner_text() == "3 / 3"
                page.select_option("#theme","dark")
                assert page.evaluate("getComputedStyle(document.documentElement).colorScheme") == "dark"
                assert page.locator("#journal-count").inner_text() == "3 / 3"
                page.select_option("#theme","system")
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                page.locator("#journal-upload").set_input_files({
                    "name": "invalid.json", "mimeType": "application/json", "buffer": b"{}",
                })
                expect(page.locator('#journal-message')).to_have_class(re.compile(r'\berror\b'))
                assert "previous journal retained" in page.locator("#journal-message").inner_text()
                assert page.locator("#journal-source").inner_text() == "Imported local journal"
                page.get_by_role("button", name="Load synthetic example").click()
                assert page.locator("#journal-source").inner_text() == "Synthetic browser example"
                page.get_by_role("button", name="Market replay").click()
                assert page.locator("#quality-span").inner_text() == "47.0 min"
                # Scanner: sample, budget filter, invalid import retention, then real-shape synthetic fixture.
                page.get_by_role("button", name="Market scanner").click()
                expect(page.locator("#scan-count")).to_have_text("5")
                expect(page.locator("#scan-fits")).to_have_text("1")
                page.fill("#scan-budget","7")
                page.get_by_role("button",name="Evaluate budget").click()
                expect(page.locator("#scan-fits")).to_have_text("4")
                page.locator("#scan-affordable").check()
                assert page.locator("#scan-rows tr").count()==4
                page.locator("#scan-upload").set_input_files({"name":"bad.json","mimeType":"application/json","buffer":b'{"x":1,"x":2}'})
                expect(page.locator("#scan-message")).to_have_text(re.compile("Import rejected"))
                expect(page.locator("#scan-fits")).to_have_text("4")
                fixture_scan = (ROOT / "tests/fixtures/public-scan-shape.json").read_bytes()
                page.locator("#scan-upload").set_input_files({"name":"scan.json","mimeType":"application/json","buffer":fixture_scan})
                expect(page.locator("#scan-source")).to_have_text("Imported recorded scan")
                expect(page.locator("#scan-count")).to_have_text("2")
                page.get_by_role("button",name="Reset synthetic example").click()
                expect(page.locator("#scan-source")).to_have_text("Synthetic example")
                page.get_by_role("button",name="Market monitor").click()
                expect(page.locator("#monitor-rounds")).to_have_text("4")
                expect(page.locator("#monitor-quotes")).to_have_text("7 / 8")
                page.select_option("#monitor-market","ETH-GBP")
                expect(page.locator("#monitor-series tr")).to_have_count(4)
                assert "No quote" in page.locator("#monitor-series").inner_text()
                fixture_monitor=(ROOT / "tests/fixtures/synthetic-monitor.json").read_bytes()
                page.locator("#monitor-upload").set_input_files({"name":"monitor.json","mimeType":"application/json","buffer":fixture_monitor})
                expect(page.locator("#monitor-source")).to_have_text("Imported recorded monitor")
                expect(page.locator("#monitor-quotes")).to_have_text("5 / 6")
                page.locator("#monitor-upload").set_input_files({"name":"bad.json","mimeType":"application/json","buffer":b'{}'})
                expect(page.locator("#monitor-message")).to_have_text(re.compile("Import rejected"))
                expect(page.locator("#monitor-quotes")).to_have_text("5 / 6")
                page.get_by_role("button",name="Reset monitor example").click()
                expect(page.locator("#monitor-source")).to_have_text("Synthetic example")
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                page.get_by_role("button",name="Tutorial").click()
                expect(page.locator("#lesson-progress")).to_have_text("Lesson 1 / 6 · 0 correct")
                page.get_by_role("radio",name="Only hypothetical calculations change").check()
                page.get_by_role("button",name="Check answer").click()
                expect(page.locator("#lesson-progress")).to_have_text("Lesson 1 / 6 · 1 correct")
                page.get_by_role("button",name="Next lesson").click()
                expect(page.locator("#lesson-progress")).to_have_text("Lesson 2 / 6 · 1 correct")
                page.get_by_role("button",name="Open market scanner").click()
                expect(page.locator("#scanner-view")).to_be_visible()
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                page.get_by_role("button",name="Market replay").click()
                check_paper(page, url)
                assert not errors, errors
                assert not external, external
                assert not legacy_assets, legacy_assets
                assert {p.rsplit("/",1)[-1] for p in asset_paths} == {"styles.css","demo.mjs","engine.mjs","journal.mjs","scanner.mjs","workbench.mjs","monitor.mjs"}
                assert len({p.rsplit("/",1)[0] for p in asset_paths}) == 1
                context.close()
                print(f"{width}x{height}: dashboard/docs, replay/journal, scanner/tutorial, validation, no overflow or external requests")
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        webroot.cleanup()


if __name__ == "__main__":
    main()
