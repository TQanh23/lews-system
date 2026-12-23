"""m17_2 gate L4 (artifacts/decisions/m17_2_lab_node_plan.md): the Docker stack of lews-app started as before, without the
profiles `lab` and `lab-bridge`. The five old pages work, the new page says the service is off.

  python experiments/m17/run_m17_2_l4.py --app D:/lews-app
"""
import argparse
import json
import re
import sys
from pathlib import Path

import httpx
from playwright.sync_api import sync_playwright
from run_m17_2_lab import run, save

WEB = "http://127.0.0.1:8088"
SERVICES = {"db", "loader", "ops", "api", "simulator", "rainfeed", "web", "worker", "ai", "ai_shadow"}
API = ("/api/health", "/api/status", "/api/nodes", "/api/alerts?limit=50")
OFF = ("Dịch vụ nút thí nghiệm chưa bật", "docker compose --profile lab up -d")
LEVELS = re.compile(r"\b(NORMAL|WATCH|WARNING|DANGER)\b")
# route -> JS condition "the first data are on the page", same as m17_1 G5
ROUTES = {"/tong-quan": "document.querySelector('main table tbody tr')",
          "/theo-doi-nut": "/Gói nhận \\/ mất\\s+\\d+ \\/ \\d+/.test(document.querySelector('main')?.innerText ?? '')",
          "/ban-do": "[...document.querySelectorAll('img.leaflet-image-layer')].some(i => i.complete && i.naturalWidth)",
          "/thong-bao": "/\\d+ sự kiện/.test(document.querySelector('main')?.innerText ?? '')",
          "/gioi-thieu": "document.querySelector('main table tbody td')"}


def stack(app) -> dict:
    code, out = run(["docker", "compose", "ps", "-a", "--format", "json"], app)
    assert code == 0, out
    got = {}
    for x in map(json.loads, filter(lambda s: s.startswith("{"), out.splitlines())):
        ok = x["ExitCode"] == 0 if x["Service"] == "loader" else x["State"] == "running" and x["Health"] in ("", "healthy")
        got[x["Service"]] = {"state": x["State"], "health": x["Health"], "exit": x["ExitCode"], "ok": ok}
    return {"services": got, "pass": set(got) == SERVICES and all(v["ok"] for v in got.values())}


def old_page(browser, route) -> dict:
    page, errors, lab_calls = browser.new_page(), [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda r: lab_calls.append(r.url) if "/lab-api/" in r.url else None)
    page.goto(WEB + route)
    page.wait_for_function(f"() => {ROUTES[route]}", timeout=30000)
    page.wait_for_timeout(1500)
    banner = page.get_by_role("note").first.inner_text()
    page.close()
    ok = not errors and not lab_calls and "mô phỏng" in banner and "không phải cảnh báo chính thức" in banner
    return {"pass": ok, "page_errors": errors, "lab_calls": lab_calls}


def new_page(browser) -> dict:
    page, errors = browser.new_page(), []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(WEB + "/nut-that")
    page.get_by_role("alert").wait_for(timeout=30000)
    text = page.locator("body").inner_text()
    page.close()
    levels = LEVELS.findall(text)
    return {"pass": all(s in text for s in OFF) and not errors and not levels, "page_errors": errors, "levels": levels}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--app", type=Path, required=True)
    app = p.parse_args().app.resolve()
    with httpx.Client(base_url=WEB, timeout=30) as c, sync_playwright() as pw:
        b = pw.chromium.launch()
        res = {"stack": stack(app), "api": {u: c.get(u).status_code for u in API},
               "old_pages": {r: old_page(b, r) for r in ROUTES}, "new_page": new_page(b),
               "lab_api_get": c.get("/lab-api/sessions").status_code}
        b.close()
    ok = (res["stack"]["pass"] and set(res["api"].values()) == {200} and res["new_page"]["pass"]
          and all(v["pass"] for v in res["old_pages"].values()) and res["lab_api_get"] == 502)
    print(json.dumps(res, ensure_ascii=False, indent=1))
    save({"L4": {"pass": ok, **res}}, app)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
