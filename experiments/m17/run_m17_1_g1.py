"""m17_1 G1 (b): the React app (8088) shows what the Streamlit app (8501) shows, on the same frozen database.

Run after the Docker stack of lews-app has run >= 2 h and `docker compose stop simulator worker`:
  python experiments/m17/run_m17_1_g1.py --app D:/lews-app --out artifacts/results/m17_1/g1b.json
Both pages are read through their visible text with the same patterns. st.dataframe is drawn on a canvas, so its rows
come from the table's own "Download as CSV" button.
--test-db FILE: the same comparison on a copy of the live tables made by simulator + worker, with API (8000), Streamlit
(8501) and `vite preview` (8088) started by hand on that file; for what the measured database does not contain. "Thông báo của nút" was added to the plan's field list by the user
on 2026-12-22. Rows marked `extra` are outside both lists: reported, not part of PASS/FAIL.
"""
import argparse
import contextlib
import csv
import hashlib
import io
import json
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

import httpx
from playwright.sync_api import sync_playwright

OPS, WEB = "http://127.0.0.1:8501", "http://127.0.0.1:8088"
MIN_H = 2.0
NEW_S = 60  # both apps mark a message as new for 60 s: read only after that
BADGE = r"Mức lúc (.+?)\n+(\w+)\n+([^\n]+)"
OVERVIEW = {"Nút có dữ liệu": r"Nút có dữ liệu\s+(\d+ / \d+)", "Mức cao nhất": BADGE + r"\n+mức cao nhất, nút (\S+)",
            "Mất tín hiệu ≥ 1 h": r"Mất tín hiệu ≥ 1 h\s+(\d+)"}
NODE = {"Mô tả nút": r"Nút\s+(\S+) · lớp nhạy cảm (\S+) · (.+?) · QC (\S+)", "Mức": BADGE,
        "Độ ẩm 60 cm": r"Độ ẩm 60 cm\s+([\d.,–-]+)",
        "Luật và cảm biến": r"WSR (bật|tắt) · nghiêng W3 (bật|tắt) · cảm biến (không OK|OK)",
        "Mưa 72 h": r"Mưa 72 h \(mm\)\s+([\d.,–-]+)", "Gói nhận / mất": r"Gói nhận / mất\s+(\d+ / \d+)"}
SILENT = r"Mất tín hiệu nút ([\d.,]+) giờ"
VI_NUMBERS = {"Độ ẩm 60 cm", "Mưa 72 h", "Mất tín hiệu nút"}  # the web app writes 1.234,5


def squash(s) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def fields(text: str, patterns: dict, vi: bool) -> dict:
    out = {}
    for k, p in patterns.items():
        m = re.search(p, text)
        v = " | ".join(squash(g) for g in m.groups()) if m else None
        out[k] = v.replace(".", "").replace(",", ".") if v and vi and k in VI_NUMBERS else v
    return out


def read_fields(page, sel: str, patterns: dict, vi: bool, timeout=90) -> tuple:
    """Poll the page text until every pattern matches; the last reading is returned if one never does."""
    end = time.time() + timeout
    while True:
        text = page.locator(sel).first.inner_text() if page.locator(sel).count() else ""
        f = fields(text, patterns, vi)
        if all(v is not None for v in f.values()) or time.time() > end:
            return f, text
        page.wait_for_timeout(500)


def ops_table(page, i: int) -> list:
    """Rows of the i-th st.dataframe, from its toolbar's CSV download."""
    for attempt in range(5):  # the 2 s fragment refresh can replace the element between hover and click
        try:
            df = page.locator("[data-testid=stDataFrame]").nth(i)
            df.scroll_into_view_if_needed(timeout=5000)
            df.hover(timeout=5000)
            with page.expect_download(timeout=15000) as d:
                page.get_by_role("button", name="Download as CSV").nth(i).click(timeout=5000)
            raw = Path(d.value.path()).read_text(encoding="utf-8-sig")
            return [{k: squash(v) for k, v in r.items() if k} for r in csv.DictReader(io.StringIO(raw, newline=""))]
        except Exception as e:  # noqa: BLE001
            err = e
            page.wait_for_timeout(1000)
    raise RuntimeError(f"cannot read st.dataframe {i}: {err}")


def web_table(page, i: int) -> list:
    t = page.locator("main table").nth(i).evaluate(
        "t => ({h: [...t.tHead.rows[0].cells].map(c => c.textContent),"
        " r: [...t.tBodies[0].rows].map(r => [...r.cells].map(c => c.textContent))})")
    return [{squash(h): squash(c) for h, c in zip(t["h"], r)} for r in t["r"]]


class Report:
    def __init__(self):
        self.rows = []

    def add(self, page, field, ops, web, source="plan", required=True):
        ok = ops == web and not (required and ops is None)
        row = {"page": page, "field": field, "source": source, "equal": ok}
        if isinstance(ops, list):
            row |= {"n_ops": len(ops), "n_web": len(web)}
            if not ok:
                row["first_diffs"] = [{"row": i, "ops": a, "web": b} for i, (a, b) in enumerate(
                    zip(ops + [None] * len(web), web + [None] * len(ops))) if a != b][:5]
        else:
            row |= {"ops": ops, "web": web}
        self.rows.append(row)
        print("OK  " if ok else "DIFF", source, page, field, "" if ok else json.dumps(row, ensure_ascii=False)[:800])


def frozen(app: Path) -> dict:
    """simulator and worker must be stopped after >= 2 h of uninterrupted running."""
    out = {}
    for s in ("simulator", "worker"):
        cid = subprocess.run(["docker", "compose", "ps", "-a", "-q", s], cwd=app, capture_output=True, text=True,
                             check=True).stdout.strip()
        i = json.loads(subprocess.run(["docker", "inspect", cid], capture_output=True, text=True, check=True).stdout)[0]
        t0, t1 = (datetime.fromisoformat(i["State"][k][:19] + "+00:00") for k in ("StartedAt", "FinishedAt"))
        out[s] = {"running": i["State"]["Running"], "started": t0.isoformat(), "finished": t1.isoformat(),
                  "hours": round((t1 - t0).total_seconds() / 3600, 3), "restart_count": i["RestartCount"]}
        if i["State"]["Running"] or out[s]["hours"] < MIN_H:
            sys.exit(f"{s} must be stopped after >= {MIN_H} h: {out[s]}")
    last = max(datetime.fromisoformat(v["finished"]) for v in out.values())
    time.sleep(max(0.0, NEW_S + 10 - (datetime.now(timezone.utc) - last).total_seconds()))
    return out


def snapshot(c: httpx.Client) -> dict:
    hidden = c.get("/api/alerts", params={"limit": 1}).raise_for_status().json()["total"]
    return {"alerts_without_history": hidden, "nodes": c.get("/api/nodes").raise_for_status().json(),
            "alerts": c.get("/api/alerts", params={"include_backfill": "true", "limit": 1}).raise_for_status()
            .json()["total"]}


def compare(ops, web, ids: list, rep: Report):
    ops.goto(f"{OPS}/")  # default page of st.navigation: its url_path is not served
    web.goto(f"{WEB}/tong-quan")
    a, _ = read_fields(ops, "[data-testid=stMain]", OVERVIEW, False)
    b, _ = read_fields(web, "main", OVERVIEW, True)
    for k in OVERVIEW:
        rep.add("Tổng quan", k, a[k], b[k])
    ops.locator("[data-testid=stDataFrame]").first.wait_for()
    rep.add("Tổng quan", "bảng nút", ops_table(ops, 0), web_table(web, 0))
    ops.get_by_text("Thông báo gần nhất").wait_for()
    ops.wait_for_timeout(1500)
    web.wait_for_timeout(1500)
    rep.add("Tổng quan", "Thông báo gần nhất",
            ops_table(ops, 1) if ops.locator("[data-testid=stDataFrame]").count() > 1 else [],
            web_table(web, 1) if web.locator("main table").count() > 1 else [], "extra")

    for nid in ids:
        ops.goto(f"{OPS}/theo-doi-nut?node={quote(nid)}")
        web.goto(f"{WEB}/theo-doi-nut/{quote(nid)}")
        a, ta = read_fields(ops, "[data-testid=stMain]", NODE, False)
        b, tb = read_fields(web, "main", NODE, True)
        name = f"Theo dõi nút {nid}"
        for k in NODE:
            rep.add(name, k, a[k], b[k])
        s = {"Mất tín hiệu nút": SILENT}
        rep.add(name, "Mất tín hiệu nút", *(fields(t, s, vi)["Mất tín hiệu nút"] for t, vi in ((ta, False), (tb, True))),
                "extra", required=False)
        empty = "Chưa có thông báo cho nút này."
        ops.locator("[data-testid=stDataFrame]").or_(ops.get_by_text(empty)).first.wait_for()
        web.wait_for_function("e => document.querySelector('main table tbody tr') || "
                              "document.querySelector('main').innerText.includes(e)", arg=empty)
        web.wait_for_timeout(6000)  # one poll: the empty text also shows while the messages load
        rep.add(name, "Thông báo của nút", ops_table(ops, 0) if ops.locator("[data-testid=stDataFrame]").count() else [],
                web_table(web, 0) if web.locator("main table").count() else [], "user")

    ops.goto(f"{OPS}/thong-bao")
    web.goto(f"{WEB}/thong-bao")
    count = {"số sự kiện": r"(\d+) sự kiện"}
    for on in (False, True):
        if on:
            ops.get_by_text("Hiện cả đoạn lịch sử").click()
            web.get_by_label("Hiện cả đoạn lịch sử").check()
            ops.wait_for_timeout(5000)
            web.wait_for_timeout(5000)
        a, _ = read_fields(ops, "[data-testid=stMain]", count, False)
        b, _ = read_fields(web, "main", count, False)
        name = f"Thông báo (đoạn lịch sử {'bật' if on else 'tắt'})"
        rep.add(name, "số sự kiện", a["số sự kiện"], b["số sự kiện"])
        more = web.get_by_role("button", name=re.compile("Tải thêm|Đang tải"))
        while more.count():
            if more.is_enabled():
                more.click()
            web.wait_for_timeout(200)
        rep.add(name, "bảng sự kiện", ops_table(ops, 0) if a["số sự kiện"] not in (None, "0") else [],
                web_table(web, 0) if b["số sự kiện"] not in (None, "0") else [], "extra")


def self_check():
    t = "Nút có dữ liệu\n\n2 / 3\nMức lúc 22/12/2026 13:00\nWARNING\nCảnh báo\nmức cao nhất, nút YB_1\nMất tín hiệu ≥ 1 h\n0"
    assert fields(t, OVERVIEW, True) == {"Nút có dữ liệu": "2 / 3", "Mất tín hiệu ≥ 1 h": "0",
                                         "Mức cao nhất": "22/12/2026 13:00 | WARNING | Cảnh báo | YB_1"}
    m = {"Mưa 72 h": NODE["Mưa 72 h"]}
    assert fields("Mưa 72 h (mm)\n1.234", m, True) == fields("Mưa 72 h (mm)\n1234", m, False) == {"Mưa 72 h": "1234"}
    r = Report()
    with contextlib.redirect_stdout(io.StringIO()):  # two expected DIFF lines
        r.add("t", "missing on both", None, None)
        r.add("t", "row lost", [{"a": "1"}, {"a": "2"}], [{"a": "1"}])
    assert [x["equal"] for x in r.rows] == [False, False] and r.rows[1]["first_diffs"][0]["row"] == 1


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--app", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--dry", action="store_true", help="try the readers on the running stack: never a gate result")
    p.add_argument("--test-db", type=Path, help="SQLite file the three services read (see the module text)")
    a = p.parse_args()
    run = {"test_db_sha256": hashlib.sha256(a.test_db.read_bytes()).hexdigest()} if a.test_db else \
        {} if a.dry else frozen(a.app)
    rep = Report()
    with httpx.Client(base_url=WEB, timeout=30) as c, sync_playwright() as pw:
        before = snapshot(c)
        b = pw.chromium.launch()
        size = {"width": 1600, "height": 1200}
        ops = b.new_page(viewport=size)
        # headless Chromium cannot open the save dialog that Streamlit prefers; without it the CSV is a plain download
        ops.add_init_script("window.showSaveFilePicker = undefined")
        compare(ops, b.new_page(viewport=size), [n["node_id"] for n in before["nodes"]], rep)
        b.close()
        same_db = snapshot(c) == before
    gate = [r for r in rep.rows if r["source"] != "extra"]
    n_diff = sum(not r["equal"] for r in gate)
    history = before["alerts"] - before["alerts_without_history"]
    sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=a.app, capture_output=True, text=True, check=True).stdout.strip()
    res = {"gate": "G1b on a test database" if a.test_db else "G1b", "lews_app_sha": sha, "dry": a.dry, "status": "DRY" if a.dry else "PASS" if same_db and n_diff == 0 else "FAIL",
           "at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "containers": run,
           "database_unchanged_during_reading": same_db, "n_compared": len(gate), "n_diff": n_diff,
           "n_table_rows_compared": {f"{r['page']}: {r['field']}": r["n_ops"] for r in rep.rows if "n_ops" in r},
           "n_historical_messages": history,
           "historical_checkbox": "NOT_TESTED (no historical message in this database)" if history == 0 else "TESTED",
           "n_extra_diff": sum(not r["equal"] for r in rep.rows) - n_diff, "rows": rep.rows}
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print({k: v for k, v in res.items() if k != "rows"})


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    self_check()
    main()
