"""m17_1 G5 (speed) and the running-stack part of G4 (labels), on the live Docker stack of lews-app after >= 2 h.

  python experiments/m17/run_m17_1_g5.py --app D:/lews-app --out artifacts/results/m17_1/g5.json
  python experiments/m17/run_m17_1_g5.py --app D:/lews-app --out artifacts/results/m17_1/g4_run2.json --only-g4
G5: 200 sequential warm calls per endpoint (API port 8000), then the production build through nginx (8088), empty
cache, 5 loads per route. G4: banner, forbidden words and status label of every route, forbidden words in the served
files. Nothing runs in parallel: a second load would change the latencies. The thresholds are those of the plan.
"""
import argparse
import gzip
import json
import re
import statistics
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx
import numpy as np
import psutil
from playwright.sync_api import sync_playwright

API, WEB = "http://127.0.0.1:8000", "http://127.0.0.1:8088"
N, LOADS, MIN_H = 200, 5, 2.0
DCL_MS, DATA_MS, JS_KB = 1500, 3000, 450
FORBIDDEN = ("realtime", "real-time", "real time", "emergency", "evacuat", "báo động", "sơ tán", "khẩn cấp",
             "ai_score", "r7")
# route -> JS condition "the first data are on the page"
ROUTES = {"/tong-quan": "document.querySelector('main table tbody tr')",
          "/theo-doi-nut": "/Gói nhận \\/ mất\\s+\\d+ \\/ \\d+/.test(document.querySelector('main')?.innerText ?? '')",
          "/ban-do": "[...document.querySelectorAll('img.leaflet-image-layer')].some(i => i.complete && i.naturalWidth)",
          "/thong-bao": "/\\d+ sự kiện/.test(document.querySelector('main')?.innerText ?? '')",
          "/gioi-thieu": "document.querySelector('main table tbody td')"}


def uptime_h(app: Path) -> dict:
    out = {}
    for s in ("simulator", "worker", "api", "web", "db"):
        cid = subprocess.run(["docker", "compose", "ps", "-q", s], cwd=app, capture_output=True, text=True,
                             check=True).stdout.strip()
        if not cid:
            sys.exit(f"{s} is not running")
        t = json.loads(subprocess.run(["docker", "inspect", cid], capture_output=True, text=True,
                                      check=True).stdout)[0]["State"]["StartedAt"]
        out[s] = round((datetime.now(timezone.utc) - datetime.fromisoformat(t[:19] + "+00:00")).total_seconds() / 3600, 3)
    return out


def code(app: Path) -> dict:
    """Commit of the checkout and image of the running web container."""
    def out(*c):
        return subprocess.run(c, cwd=app, capture_output=True, text=True, check=True).stdout.strip()
    return {"lews_app_sha": out("git", "rev-parse", "HEAD"), "dirty": bool(out("git", "status", "--porcelain")),
            "web_image": out("docker", "inspect", "-f", "{{.Image}}", "lews-app-web-1")}


def host() -> dict:
    return {"ram_free_mb": psutil.virtual_memory().available // 2**20, "cpu_percent": psutil.cpu_percent(1.0)}


def latency(c: httpx.Client, path: str, limit_ms: float) -> dict:
    for _ in range(5):  # warm
        c.get(path).raise_for_status()
    ms = []
    for _ in range(N):
        t = time.perf_counter()
        r = c.get(path)
        ms.append((time.perf_counter() - t) * 1000)
        r.raise_for_status()
    p50, p95 = (round(float(np.percentile(ms, q)), 1) for q in (50, 95))
    out = {"path": path, "n": N, "p50_ms": p50, "p95_ms": p95, "max_ms": round(max(ms), 1), "limit_ms": limit_ms,
           "bytes": len(r.content), "pass": p95 <= limit_ms}
    print(out)
    return out


def load_page(b, route: str) -> dict:
    ctx = b.new_context(viewport={"width": 1440, "height": 900})  # new context: empty cache
    page = ctx.new_page()
    page.goto(WEB + route, wait_until="domcontentloaded")
    data = page.wait_for_function(f"() => ({ROUTES[route]}) ? performance.now() : 0", timeout=30000).json_value()
    dcl = page.evaluate("performance.getEntriesByType('navigation')[0].domContentLoadedEventEnd")
    ctx.close()
    return {"dcl_ms": round(dcl), "data_ms": round(data)}


def js_kb(c: httpx.Client) -> dict:
    names = re.findall(r'(?:src|href)="(/assets/[^"]+\.js)"', c.get("/").text)
    sent = zipped = 0
    for n in names:
        with c.stream("GET", n, headers={"Accept-Encoding": "gzip"}) as r:
            sent += sum(len(x) for x in r.iter_raw())
        zipped += len(gzip.compress(c.get(n).content, 9))
    kb = round(sent / 1000, 1)
    return {"files": names, "sent_by_nginx_kb": kb, "gzip9_kb": round(zipped / 1000, 1), "limit_kb": JS_KB,
            "pass": bool(names) and kb <= JS_KB}


def labels(b, c: httpx.Client) -> dict:
    mode = c.get("/api/status").json()["mode"]
    routes = {}
    page = b.new_page()
    for route in ROUTES:
        page.goto(WEB + route)
        page.wait_for_function(f"() => {ROUTES[route]}", timeout=30000)
        page.wait_for_timeout(1500)
        text = page.locator("body").inner_text()
        banner = page.get_by_role("note").first.inner_text()
        routes[route] = {"forbidden": [w for w in FORBIDDEN if w in text.lower()],
                         "banner_ok": "mô phỏng" in banner and "không phải cảnh báo chính thức" in banner,
                         "live_label": "Đang cập nhật liên tục" in text,
                         "weather_model": "mô hình thời tiết" in text.lower()}
        print(route, routes[route])
    page.close()
    html = c.get("/").text
    served = {}
    for n in ["/"] + re.findall(r'(?:src|href)="(/assets/[^"]+\.(?:js|css))"', html):
        t = c.get(n).text
        served[n] = [{"word": w, "context": t[max(m.start() - 40, 0):m.end() + 40]} for w in FORBIDDEN
                     for m in re.finditer(re.escape(w), t, re.I)]
    need_model = mode in ("now", "mixed")
    ok = all(not r["forbidden"] and r["banner_ok"] and r["live_label"] and (r["weather_model"] or not need_model)
             for r in routes.values())
    return {"mode": mode, "routes": routes, "routes_pass": ok, "served_file_hits": served}


def save(out: Path, res: dict):
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--app", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--dry", action="store_true", help="before 2 h: try the script, never a gate result")
    p.add_argument("--only-g4", action="store_true", help="labels only; needs a running stack, not 2 h")
    a = p.parse_args()
    up = uptime_h(a.app)
    if a.only_g4:
        with httpx.Client(base_url=WEB, timeout=30) as web, sync_playwright() as pw:
            b = pw.chromium.launch()
            g4 = labels(b, web)
            b.close()
        other = sorted({h["word"] for v in g4["served_file_hits"].values() for h in v} - {"r7"})
        # "r7" in the minified files: reviewed by hand and listed in m17_1_deviations.md, the pattern stays
        save(a.out, {"gate": "G4", "status": "PASS" if g4["routes_pass"] and not other else "FAIL",
                     "at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "code": code(a.app),
                     "uptime_h": up, "n_r7_hits_in_served_files": sum(map(len, g4["served_file_hits"].values())),
                     "other_words_in_served_files": other, **g4})
        print("G4", "PASS" if g4["routes_pass"] and not other else "FAIL", g4["mode"], {
            k: [h["context"] for h in v] for k, v in g4["served_file_hits"].items() if v})
        return
    if not a.dry and min(up["simulator"], up["worker"]) < MIN_H:
        sys.exit(f"needs >= {MIN_H} h of running: {up}")
    before = host()
    with httpx.Client(base_url=API, timeout=30) as api, httpx.Client(base_url=WEB, timeout=30) as web, \
            sync_playwright() as pw:
        ids = [n["node_id"] for n in api.get("/api/nodes").raise_for_status().json()]
        # the node with the largest 60-day answer is the worst case
        nid = max(ids, key=lambda i: len(api.get(f"/api/nodes/{i}/states", params={"days": 60}).raise_for_status().content))
        ep = [latency(api, path, lim) for path, lim in (
            ("/api/status", 200), ("/api/nodes", 200), ("/api/alerts?limit=50", 200),
            (f"/api/nodes/{nid}/states?days=14", 500), (f"/api/nodes/{nid}/states?days=60", 1000))]
        b = pw.chromium.launch()
        pages = {}
        for route in ROUTES:
            runs = [load_page(b, route) for _ in range(LOADS)]
            med = {k: statistics.median(r[k] for r in runs) for k in ("dcl_ms", "data_ms")}
            pages[route] = {"runs": runs, "median": med, "pass": med["dcl_ms"] <= DCL_MS and med["data_ms"] <= DATA_MS}
            print(route, pages[route])
        js = js_kb(web)
        g4 = labels(b, web)
        b.close()
    ok = all(e["pass"] for e in ep) and all(x["pass"] for x in pages.values()) and js["pass"]
    res = {"dry": a.dry, "at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "code": code(a.app),
           "uptime_h": up, "host_before": before, "host_after": host(),
           "G5": {"status": "DRY" if a.dry else "PASS" if ok else "FAIL", "endpoints": ep, "pages": pages, "js": js,
                  "page_limits_ms": {"dcl": DCL_MS, "data": DATA_MS}},
           "G4_running_stack": g4}
    save(a.out, res)
    print("G5", res["G5"]["status"], "| js", js, "| G4 routes", g4["routes_pass"], "| served hits",
          {k: [(h["word"], h["context"]) for h in v] for k, v in g4["served_file_hits"].items() if v})


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
