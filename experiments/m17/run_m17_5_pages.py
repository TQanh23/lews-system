"""m17_5 S7 (services, API) and S8 (Tổng quan <= 3 s), plus the page checks of the agent brief, on the running Docker stack.

  python experiments/m17/run_m17_5_pages.py speed --app D:/lews-app --lab off --out artifacts/results/m17_5/speed_off.json
  python experiments/m17/run_m17_5_pages.py look  --app D:/lews-app --lab on  --shots DIR --out ...
speed: 5 loads, empty cache, one after the other. "First data" = the link to a simulated node: since m17_5 the first table row
can be a district (plan section 6), so ROUTES of run_m17_1_g5.py does not fit. look: the pages, the replay choice, the
acknowledgement (lab on, after run3 was replayed). offline: the pages with every request to another host refused (S5).
Writes nothing but that one acknowledgement.
"""
import argparse
import json
import statistics
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from playwright.sync_api import sync_playwright

WEB = "http://127.0.0.1:8088"
NODE = "document.querySelector('main table a[href^=\"/theo-doi-nut/\"]')"
LIMIT_MS, LOADS = 3000, 5
PAGES = {"/tong-quan": NODE, "/theo-doi-nut": "/Gói nhận/.test(document.querySelector('main')?.innerText ?? '')",
         "/ban-do": "[...document.querySelectorAll('img.leaflet-image-layer')].some(i => i.complete && i.naturalWidth)",
         "/thong-bao": "/\\d+ sự kiện/.test(document.querySelector('main')?.innerText ?? '')",
         "/gioi-thieu": "document.querySelector('main table tbody td')"}
OFF = "Dịch vụ nút thí nghiệm chưa bật"
BLUE = "() => [...document.querySelectorAll('path.leaflet-interactive')].filter(p => p.getAttribute('stroke') === '#1D4ED8').length"


def sh(app, *c):
    return subprocess.run(c, cwd=app, capture_output=True, text=True, encoding="utf-8", check=True).stdout.strip()


def load(b) -> dict:
    ctx = b.new_context(viewport={"width": 1440, "height": 900})  # new context: empty cache
    page = ctx.new_page()
    page.goto(WEB + "/tong-quan", wait_until="domcontentloaded")
    ms = page.wait_for_function(f"() => ({NODE}) ? performance.now() : 0", timeout=30000).json_value()
    dcl = page.evaluate("performance.getEntriesByType('navigation')[0].domContentLoadedEventEnd")
    ctx.close()
    return {"dcl_ms": round(dcl), "data_ms": round(ms)}


def speed(b, a) -> dict:
    runs = [load(b) for _ in range(LOADS)]
    med = statistics.median(r["data_ms"] for r in runs)
    return {"gate": "S8", "lab": a.lab, "limit_ms": LIMIT_MS, "runs": runs, "median_ms": med, "pass": med <= LIMIT_MS}


def look(b, a) -> dict:
    res, page, errors = {}, b.new_page(viewport={"width": 1440, "height": 900}), []
    page.on("pageerror", lambda e: errors.append(str(e)))

    def go(route):
        page.goto(WEB + route)
        page.wait_for_function(f"() => {PAGES[route]}", timeout=30000)
        page.wait_for_timeout(2500)
        return page.locator("main").inner_text()

    a.shots.mkdir(parents=True, exist_ok=True)
    for route in PAGES:
        text = go(route)
        res[route] = {"chars": len(text)}
        page.screenshot(path=a.shots / f"{route[1:]}_{a.lab}.png", full_page=True)
    text = go("/tong-quan")
    res["n_sim_rows"] = page.locator("main table a[href^='/theo-doi-nut/']").count()
    res["lab_row_off"] = OFF in text
    res["alert_bar"] = {r: (go(r), page.get_by_role("alert").count())[1] for r in ("/tong-quan", "/thong-bao")}
    for route in ("/tong-quan", "/ban-do"):  # the replayed week: note, table, blue outlines
        go(route)
        box = page.get_by_label("Tuần")
        before = page.evaluate(BLUE)
        if not box.count():
            res[f"replay{route}"] = "no replay bulletin"
            continue
        box.select_option("replay")
        page.wait_for_timeout(1500)
        t = page.locator("main").inner_text()
        rows = page.get_by_role("table", name="Khu vực có thể sạt trong 7 ngày tới").locator("tbody tr")
        res[f"replay{route}"] = {"note": "Đang phát lại một tuần đã qua" in t, "rows": rows.count(),
                                 "alerted_rows": rows.filter(has_text="có thể sạt").count(),
                                 "blue_now": before, "blue_replay": page.evaluate(BLUE)}
        page.screenshot(path=a.shots / f"{route[1:]}_replay_{a.lab}.png", full_page=True)
    if a.ack:
        go("/tong-quan")
        page.get_by_role("alert").get_by_role("button", name="Xác nhận").first.click()
        page.wait_for_function("() => !document.querySelector('main [role=alert]')", timeout=10000)
        res["after_ack"] = {r: (go(r), page.get_by_role("alert").count())[1] for r in ("/tong-quan", "/thong-bao")}
    res["page_errors"] = errors
    return res


def offline(b, a) -> dict:
    """S5: every request that leaves this machine is refused; the five pages must not need one."""
    page, errors, outside, shown = b.new_page(viewport={"width": 1440, "height": 900}), [], [], {}
    page.on("pageerror", lambda e: errors.append(str(e)))

    def gate(route):
        if route.request.url.startswith((WEB, "data:", "blob:")):
            return route.continue_()
        outside.append(route.request.url)
        return route.abort()

    page.route("**/*", gate)
    for r in PAGES:
        page.goto(WEB + r)
        page.wait_for_function(f"() => {PAGES[r]}", timeout=30000)
        page.wait_for_timeout(1000)
        shown[r] = True
    return {"gate": "S5", "pages": shown, "requests_outside": outside, "page_errors": errors,
            "pass": not outside and not errors}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("what", choices=("speed", "look", "offline"))
    p.add_argument("--app", type=Path, required=True)
    p.add_argument("--lab", choices=("off", "on"), required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--shots", type=Path)
    p.add_argument("--ack", action="store_true", help="look: press Xác nhận on the open lab alert")
    a = p.parse_args()
    services = sorted(sh(a.app, "docker", "compose", "--profile", "lab", "ps", "--services", "--status", "running").split())
    assert ("lab" in services) == (a.lab == "on"), services
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        res = {"speed": speed, "look": look, "offline": offline}[a.what](b, a)
        b.close()
    res = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "lews_app_sha": sh(a.app, "git", "rev-parse", "HEAD"),
           "web_image": sh(a.app, "docker", "inspect", "-f", "{{.Image}}", "lews-app-web-1"), "services": services, **res}
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
