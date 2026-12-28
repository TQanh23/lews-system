"""m17_6 gate B4 (artifacts/decisions/m17_6_lab_ai2_plan.md, section 4): AI2 in shadow on the Docker stack.

  python experiments/m17/run_m17_6_docker.py --app D:/lews-app --shots <folder>
The stack of the measured commit already runs with --profile lab, under its own project, volume and image tags:
COMPOSE_PROJECT_NAME and COMPOSE_FILE name it. The lab tables must be empty. Steps, in the order of the plan: replay run8 with
AI2 on (counts, red bar, picture at double resolution), stop lab_ai2 (text within 10 s, "Xác nhận" works, run6 = one alert at
packet 7), remove the profile (the five old pages). Writes B4 into the gate file; run_m17_6_ai2.py then sets the label.
"""
import argparse
import hashlib
import json
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from playwright.sync_api import sync_playwright

from run_m17_2_l4 import OFF, ROUTES, WEB
from run_m17_2_lab import get, run
from run_m17_6_ai2 import GATE, RUNS

LAB = "http://127.0.0.1:8700"
AI2_OFF = "Dịch vụ AI2 chưa bật hoặc không trả lời"
COUNTS = ["Normal: 14 gói", "Warning: 15 gói", "Critical: 7 gói"]


def services(app) -> dict:
    code, out = run(["docker", "compose", "--profile", "lab", "ps", "-a", "--format", "json"], app)
    assert code == 0, out
    rows = [json.loads(s) for s in out.splitlines() if s.startswith("{")]
    return {x["Service"]: x["Health"] or f"{x['State']} {x['ExitCode']}" for x in rows}


def new_alerts(known: set) -> list:
    return [{"packet": a["packet_seq"], "change_deg": round(a["change_deg"], 3), "mode": a["mode"], "message": a["message_status"],
             "alert_id": a["alert_id"]} for a in get(f"{LAB}/lab-api/alerts") if a["alert_id"] not in known]


def ack(page) -> float:
    page.get_by_role("button", name="Xác nhận").click()
    t0 = time.time()
    page.get_by_role("alert").wait_for(state="detached", timeout=10000)
    return round(time.time() - t0, 2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", type=Path, required=True)
    ap.add_argument("--shots", type=Path, required=True)
    a = ap.parse_args()
    folder = a.app / "backend" / "results" / "lab"
    for n in ("run8_2512", "run6_2412"):
        assert hashlib.sha256((folder / f"{n}.csv").read_bytes()).hexdigest() == RUNS[n][0], n
    sys.path.insert(0, str(a.app / "backend"))
    from lews.lab import clients
    assert get(f"{LAB}/lab-api/sessions") == [], "the lab tables are not empty"
    res, ok = {"services": services(a.app)}, {}
    ok["lab_ai2_healthy"] = res["services"].get("lab_ai2") == res["services"].get("lab") == "healthy"
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        page = b.new_page(viewport={"width": 1280, "height": 1000}, device_scale_factor=2)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(WEB + "/nut-that")
        bar, panel = page.get_by_role("alert"), page.get_by_role("region", name="AI2 chạy song song (thử nghiệm)")

        t = threading.Thread(target=lambda: res.update(run8=clients.replay(folder / "run8_2512.csv", LAB, speed=20)))
        t.start()
        bar.wait_for(timeout=60000)
        t.join()
        page.wait_for_timeout(5000)  # the page asks every 2 s: it has seen the last packet
        res["run8_alerts"] = new_alerts(set())
        res["ai2_counts"] = [x.strip() for x in panel.get_by_role("listitem").all_inner_texts()]
        res["ai2_last"], res["red_bar"] = panel.locator("p").first.inner_text(), bar.inner_text()
        page.screenshot(path=str(a.shots / "m17_6_nut_that_ai2.png"), full_page=True)
        ok["run8"] = res["ai2_counts"] == COUNTS and len(res["run8_alerts"]) == 1 and "thử nghiệm" in res["red_bar"]

        t0 = time.time()
        code, out = run(["docker", "compose", "--profile", "lab", "stop", "lab_ai2"], a.app)
        assert code == 0, out
        res["stop_command_s"], t1 = round(time.time() - t0, 1), time.time()
        panel.get_by_text(AI2_OFF).wait_for(timeout=60000)
        res["off_text_after_stop_s"] = round(time.time() - t1, 1)
        res["red_bar_with_ai2_off"] = bar.count() == 1
        res["ack_s"] = ack(page)
        known = {x["alert_id"] for x in get(f"{LAB}/lab-api/alerts")}
        res["run6"] = clients.replay(folder / "run6_2412.csv", LAB, speed=1e9)
        bar.wait_for(timeout=10000)
        res["run6_alerts"] = new_alerts(known)
        page.wait_for_timeout(3000)
        page.screenshot(path=str(a.shots / "m17_6_ai2_off.png"), full_page=True)
        res["ack_run6_s"] = ack(page)
        ok["ai2_off"] = (res["off_text_after_stop_s"] <= 10 and res["red_bar_with_ai2_off"]
                         and [x["packet"] for x in res["run6_alerts"]] == [7] and panel.get_by_text(AI2_OFF).count() == 1)
        page.close()

        code, out = run(["docker", "compose", "--profile", "lab", "rm", "-sf", "lab", "lab_ai2"], a.app)
        assert code == 0, out
        res["old_pages"] = {}
        for route, ready in ROUTES.items():
            page = b.new_page()
            page.on("pageerror", lambda e: errors.append(str(e)))
            t0 = time.time()
            page.goto(WEB + route)
            page.wait_for_function(f"() => {ready}", timeout=30000)
            res["old_pages"][route] = {"first_data_s": round(time.time() - t0, 2),
                                       "banner": "mô phỏng" in page.get_by_role("note").first.inner_text()}
            page.close()
        page = b.new_page()
        page.goto(WEB + "/nut-that")
        page.get_by_text(OFF[0]).wait_for(timeout=30000)
        res["services_without_profile"], res["page_errors"] = services(a.app), errors
        ok["without_profile"] = all(v["banner"] for v in res["old_pages"].values()) and not errors
        b.close()
    res["lews_app"], res["worktree_dirty"] = run(["git", "rev-parse", "HEAD"], a.app)[1], run(["git", "status", "--porcelain"], a.app)[1]
    res["run_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    old = json.loads(GATE.read_text(encoding="utf-8"))
    old["gates"]["B4"] = {"pass": all(ok.values()), "steps": ok, **res}
    GATE.write_text(json.dumps(old, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(old["gates"]["B4"], ensure_ascii=False, indent=1))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
