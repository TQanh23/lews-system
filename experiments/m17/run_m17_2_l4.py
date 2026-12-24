"""m17_2 gate L4 (artifacts/decisions/m17_2_lab_node_plan.md): the Docker stack of lews-app started as before, without the
profiles `lab` and `lab-bridge`. The five old pages work, the new page says the service is off.

  python experiments/m17/run_m17_2_l4.py --app D:/lews-app [--replay D:/lews-app/backend/results/lab/run3_2212.csv]
--replay then turns `lab` on without restarting `web` and plays run 3 into the PostgreSQL of the stack (D10); `lab` must be
off and stays on afterwards. A compose override (port of `db`) goes in COMPOSE_FILE.
"""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

import httpx
from playwright.sync_api import sync_playwright
from run_m17_2_lab import SHA, run, save

WEB = "http://127.0.0.1:8088"
SERVICES = {"db", "loader", "ops", "api", "simulator", "rainfeed", "web", "worker", "ai", "ai_shadow"}
API = ("/api/health", "/api/status", "/api/nodes", "/api/alerts?limit=50")
EMPTY = "Dịch vụ đã bật, chưa nhận gói tin nào."
RUN3 = [["13", "16:28:56", "16:31:36", "5,40"]]  # plan, appendix B, as the page writes it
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


def web_started(app) -> str:
    return run(["docker", "inspect", "-f", "{{.Id}} {{.State.StartedAt}}", "lews-app-web-1"], app)[1]


def lab_on(browser, client, app, file) -> dict:
    """One page stays open from "service off" to the replayed episode: it is never reloaded."""
    assert hashlib.sha256(file.read_bytes()).hexdigest() == SHA["run3_2212.csv"], "other file than the plan's run 3"
    sys.path.insert(0, str(app / "backend"))
    from lews.lab import clients
    web, page, errors, loads = web_started(app), browser.new_page(), [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    # not "framenavigated": the router rewrites the address once without loading anything
    page.on("request", lambda r: loads.append(r.url) if r.resource_type == "document" else None)
    page.goto(WEB + "/nut-that")
    page.get_by_role("alert").wait_for(timeout=30000)
    code, out = run(["docker", "compose", "--profile", "lab", "up", "-d"], app)
    assert code == 0, out
    page.get_by_text(EMPTY).wait_for(timeout=60000)  # fails if the database already has a lab session
    post = client.post("/lab-api/sessions").status_code
    sent = clients.replay(file, speed=10)
    page.wait_for_timeout(5000)  # the page asks every 2 s
    rows = [r.locator("td").all_inner_texts() for r in page.locator("main table tbody tr").all()]
    text = page.locator("main").inner_text()
    levels = LEVELS.findall(page.locator("body").inner_text())
    page.close()
    same_web = web == web_started(app)
    return {"pass": rows == RUN3 and post == 403 and same_web and len(loads) == 1 and not errors and not levels
            and {k: v for k, v in sent.items() if k != "source"} == {"ok": 31}, "empty_text_shown": True, "episodes": rows,
            "packets_line": next((x for x in text.splitlines() if re.fullmatch(r"\d+ / \d+", x)), None),
            "answers": sent, "post_through_nginx": post, "web_not_restarted": same_web, "page_loads": len(loads),
            "page_errors": errors, "levels": levels}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--app", type=Path, required=True)
    p.add_argument("--replay", type=Path)
    a = p.parse_args()
    app = a.app.resolve()
    with httpx.Client(base_url=WEB, timeout=30) as c, sync_playwright() as pw:
        b = pw.chromium.launch()
        res = {"stack": stack(app), "api": {u: c.get(u).status_code for u in API},
               "old_pages": {r: old_page(b, r) for r in ROUTES}, "new_page": new_page(b),
               "lab_api_get": c.get("/lab-api/sessions").status_code}
        if a.replay:
            res["lab_on"] = lab_on(b, c, app, a.replay)
        b.close()
    ok = (res["stack"]["pass"] and set(res["api"].values()) == {200} and res["new_page"]["pass"]
          and all(v["pass"] for v in res["old_pages"].values()) and res["lab_api_get"] == 502
          and res.get("lab_on", {"pass": True})["pass"])
    print(json.dumps(res, ensure_ascii=False, indent=1))
    save({"L4": {"pass": ok, **res}}, app)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
