"""m17_3 gates A1-A5 (artifacts/decisions/m17_3_lab_alert_plan.md, section 4): the test alert of the real lab node.

  python experiments/m17/run_m17_3.py --app D:/lews-app --live-db <a live.sqlite to copy>     A1, A3, A4, first half of A5
  python experiments/m17/run_m17_3.py --app D:/lews-app --docker                              A2, second half of A5
The CSVs of Hoàng Khắc Anh Nhật are read from <app>/backend/results/lab/ (never in git); another SHA256 stops the script.
--docker: the stack runs without any profile, with the images of the measured commit; `lab` is turned on for A2 and off again
at the end. No service of this script gets both keys of a real message, and none reads .env (the Docker one does: checked).
A6 (real node) comes later; its entry in the gate file is kept by a rerun.
"""
import argparse
import csv
import hashlib
import json
import os
import re
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from run_m17_2_lab import FORBIDDEN, LIVE, counts, get, off_s, run, vn

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "artifacts" / "gates" / "m17_3_gate_result.json"
TIME_TOL_S = 1.0
# plan, section 4: file -> (SHA256, packet, Vietnam time of the only alert)
RUNS = {"run1_2112.csv": ("6f8b1457009b15bea7a044cf639a7db69a7f8e61c153857ddb9209d1ecba4907", None),
        "run2_2212.csv": ("ee4269879d175b2bfb8cc81cc9f8682214812687fcb4e31579b047c4af1fb530", (52, "15:51:52")),
        "run3_2212.csv": ("ef0dff0576d99d38bf9ba73e249cebd758f8c1d8bb053674ed27e7b9637d11dd", (13, "16:28:56")),
        "run4_2312.csv": ("8eb5c9bc5bc1acc27cc5dd90933de638f0f72e754a859d58819f76ff111ce6d7", (10, "17:01:43")),
        "run5_2312.csv": ("1e9da75fad5d08189c263361415bc44469de1ccff4e1354197bc785baaaffe34", (17, "17:26:30")),
        "run6_2412.csv": ("735c08d5e0e527625818eb7d934d6565a2d0aae5a8a6707ed997b7af84bf93ab", (7, "14:44:58")),
        "run7_2412.csv": ("e958ca05e3cac11f6d2b34aae992f6c4b41f160011e1986b283648d44af87d7e", (7, "15:20:16"))}
IMPORTS = {"lews.db.migrate", "lews.notify.notifier"}
LEVELS = re.compile(r"\b(NORMAL|ADVISORY|WATCH|WARNING|DANGER)\b")
FAKE_SMS = {"SMSGW_USERNAME": "gate", "SMSGW_PASSWORD": "gate", "SMSGW_PHONES": "+000000000"}


def check_sha(folder: Path) -> dict:
    got = {n: hashlib.sha256((folder / n).read_bytes()).hexdigest() for n in RUNS}
    bad = {n: h for n, h in got.items() if h != RUNS[n][0]}
    if bad:
        sys.exit(f"STOP: SHA256 differs from the plan: {bad}")
    return got


@contextmanager
def http_server(answer):
    """answer(method, path) -> JSON body; counts the requests."""
    hits = []

    class H(BaseHTTPRequestHandler):
        def reply(self):
            hits.append(f"{self.command} {self.path}")
            body = json.dumps(answer(self.command, self.path)).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        do_GET = do_POST = reply

        def log_message(self, *_):
            pass
    s = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{s.server_port}", hits
    finally:
        s.shutdown()
        s.server_close()


def clean_env(**extra) -> dict:
    keep = {k: v for k, v in os.environ.items() if not k.startswith(("LEWS_", "SMSGW_", "ZALO_"))}
    return {**keep, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8", **extra}


@contextmanager
def service(app: Path, db: Path, **env):
    """The real service on a SQLite file; yields (url, function that reads its output)."""
    assert not (env.get("LEWS_LAB_CHANNEL") in ("sms", "zalo") and env.get("LEWS_NOTIFY_SEND")), "both keys: never in a gate"
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    log = db.with_suffix(".log")
    with open(log, "w", encoding="utf-8") as f:
        p = subprocess.Popen([sys.executable, "-m", "lews.lab", "serve", "--port", str(port)], cwd=app / "backend",
                             env=clean_env(LEWS_LAB_DB_URL=f"sqlite:///{db.as_posix()}", **env), stdout=f, stderr=subprocess.STDOUT)
        try:
            for _ in range(150):
                try:
                    get(f"http://127.0.0.1:{port}/lab-api/health")
                    break
                except OSError:
                    time.sleep(0.2)
            yield f"http://127.0.0.1:{port}", lambda: log.read_text(encoding="utf-8")
        finally:
            p.terminate()
            p.wait(10)


def short(a: dict) -> dict:
    return {"alert_id": a["alert_id"], "session_id": a["session_id"], "mode": a["mode"], "packet": a["packet_seq"],
            "time_vn": vn(a["ts_utc"]).strftime("%H:%M:%S.%f")[:-3], "change_deg": round(a["change_deg"], 3),
            "message": a["message_status"], "acked": a["acked_at"] is not None}


def messages(text: str) -> int:
    return text.count("[dry-run ->")


def gate_a1(url, clients, folder) -> dict:
    out = []
    for name, (_, want) in RUNS.items():
        res = clients.replay(folder / name, url, speed=1e9)
        sids = [s["session_id"] for s in get(f"{url}/lab-api/sessions") if s["source"] == res["source"]]
        got = [a for a in get(f"{url}/lab-api/alerts") if a["session_id"] in sids]
        per_session = max((sum(a["session_id"] == i for a in got) for i in sids), default=0)
        good = per_session <= 1 and len(got) == (want is not None) and all(a["mode"] == "REPLAY" and not a["acked_at"] for a in got)
        if good and want:
            good = got[0]["packet_seq"] == want[0] and off_s(got[0]["ts_utc"], want[1]) <= TIME_TOL_S
        out.append({"file": name, "pass": good, "expected": want, "answers": {k: v for k, v in res.items() if k != "source"},
                    "sessions": len(sids), "max_alerts_per_session": per_session, "alerts": [short(a) for a in got]})
    return {"pass": all(f["pass"] for f in out), "files": out}


def records(path: Path) -> list:
    """CSV rows as GET /api/sensor/history of server.js gives them (numbers, times in ISO with Z)."""
    def value(k, v):
        if k in ("time", "receivedAt", "aiPredictedAt") and v:
            return v.replace(" ", "T") + "Z"
        try:
            return json.loads(v)
        except ValueError:
            return v or None
    with open(path, encoding="utf-8-sig", newline="") as f:
        return [{k: value(k, v) for k, v in r.items()} for r in csv.DictReader(f)]


def bridge_run(app, tmp, name, rows) -> dict:
    """The real bridge against a stand-in of server.js that already holds `rows`."""
    with http_server(lambda *_: rows) as (src, hits), service(app, tmp / f"{name}.sqlite", LEWS_LAB_CHANNEL="dry_run") as (url, log):
        b = subprocess.Popen([sys.executable, "-m", "lews.lab", "bridge", "--source", src, "--service", url], cwd=app / "backend",
                             env=clean_env(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            end = time.time() + 40
            while time.time() < end and sum(s["n_packets"] for s in get(f"{url}/lab-api/sessions")) < len(rows):
                time.sleep(0.3)
            polls = len(hits)
            while len(hits) < polls + 3:  # three more polls: nothing late, nothing twice
                time.sleep(0.3)
        finally:
            b.terminate()
            b.wait(10)
        ss = get(f"{url}/lab-api/sessions")
        return {"packets_in_server_js": len(rows), "packets_stored": sum(s["n_packets"] for s in ss), "sessions": len(ss),
                "episodes": sum(len(get(f"{url}/lab-api/sessions/{s['session_id']}")["episodes"]) for s in ss),
                "alerts": [short(a) for a in get(f"{url}/lab-api/alerts")], "messages": messages(log())}


def gate_a3(app, tmp, folder) -> dict:
    rows = records(folder / "run7_2412.csv")
    newest = max(datetime.fromisoformat(r["receivedAt"]) for r in rows)
    age = (datetime.now(timezone.utc) - newest).total_seconds()
    old = bridge_run(app, tmp, "a3_old", rows)
    # control: the same packets moved to now (packet 7 received 60 s ago) must alert, or "0 alerts" above proves nothing
    move = datetime.now(timezone.utc) - timedelta(seconds=60) - datetime.fromisoformat(next(r for r in rows if r["packetSeq"] == 7)["receivedAt"])
    fresh = [{**r, "receivedAt": (datetime.fromisoformat(r["receivedAt"]) + move).isoformat().replace("+00:00", "Z")} for r in rows]
    fresh = [r for r in fresh if datetime.fromisoformat(r["receivedAt"]) <= datetime.now(timezone.utc)]
    control = bridge_run(app, tmp, "a3_control", fresh)
    ok = (age > 120 and old["packets_stored"] == len(rows) == 35 and old["episodes"] > 0 and not old["alerts"] and old["messages"] == 0
          and [a["packet"] for a in control["alerts"]] == [7] and control["messages"] == 1)
    return {"pass": ok, "server_js": "stand-in (plan, section 4)", "age_of_newest_packet_s": round(age), "old_packets": old,
            "control_same_packets_now": control}


def gate_a4(app, tmp, clients, folder) -> dict:
    out = {}
    with http_server(lambda *_: {"id": "gate", "state": "Pending"}) as (sms, hits):
        cfg = {"dry_run": {"LEWS_LAB_CHANNEL": "dry_run"},
               "sms_without_LEWS_NOTIFY_SEND": {"LEWS_LAB_CHANNEL": "sms", "SMSGW_URL": sms, **FAKE_SMS},
               "LEWS_NOTIFY_SEND_without_channel": {"LEWS_NOTIFY_SEND": "1", "SMSGW_URL": sms, **FAKE_SMS}}
        for name, env in cfg.items():
            with service(app, tmp / f"a4_{name}.sqlite", **env) as (url, log):
                for p in clients.read_csv(folder / "run6_2412.csv"):
                    clients.send(url, p)  # as the radio sends them
                time.sleep(1)
                live, printed = get(f"{url}/lab-api/alerts"), messages(log())
                clients.replay(folder / "run6_2412.csv", url, speed=1e9)
                time.sleep(1)
                both = get(f"{url}/lab-api/alerts")
                out[name] = {"live_alerts": [short(a) for a in live], "messages_after_live": printed,
                             "replay_alerts": [short(a) for a in both if a["mode"] == "REPLAY"], "messages_after_replay": messages(log())}
        requests = len(hits)
    ok = requests == 0
    for name, r in out.items():
        n = 0 if name == "LEWS_NOTIFY_SEND_without_channel" else 1
        ok &= ([(a["mode"], a["message"]) for a in r["live_alerts"]] == [("LIVE", "DRY_RUN" if n else "OFF")]
               and [(a["mode"], a["message"]) for a in r["replay_alerts"]] == [("REPLAY", "OFF")]
               and r["messages_after_live"] == r["messages_after_replay"] == n)
    return {"pass": ok, "configurations": out, "requests_to_the_sms_gateway": requests}


def gate_a5_apart(app, live_before, live_after) -> dict:
    code, text = run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "backend/tests/architecture"], app)
    _, names = run(["git", "diff", "--name-only", "origin/main...HEAD"], app)
    _, dirty = run(["git", "status", "--porcelain"], app)
    bad = [n for n in (names + "\n" + dirty).splitlines() if FORBIDDEN.search(n)]
    imports = [f"{p.relative_to(app).as_posix()}: {m}" for p in (app / "backend" / "lews" / "lab").glob("*.py")
               for m in re.findall(r"(?:from|import) (lews\.[\w.]+)", p.read_text(encoding="utf-8")) if not m.startswith("lews.lab")]
    ok = (code == 0 and not bad and live_before == live_after and sum(live_before.values()) > 0
          and {i.split(": ")[1] for i in imports} == IMPORTS)
    return {"pass": ok, "architecture_tests": text.splitlines()[-1], "lab_imports_outside_lab": imports,
            "forbidden_files_changed": bad, "live_rows_before": live_before, "live_rows_after": live_after}


# ------------------------------------------------------------------ Docker: A2, second half of A5

def gate_a5_off(app, browser, client) -> dict:
    import run_m17_2_l4 as l4
    res = {"stack": l4.stack(app), "api": {u: client.get(u).status_code for u in l4.API},
           "old_pages": {r: l4.old_page(browser, r) for r in l4.ROUTES}, "new_page": l4.new_page(browser),
           "lab_api_get": client.get("/lab-api/sessions").status_code}
    ok = (res["stack"]["pass"] and set(res["api"].values()) == {200} and res["new_page"]["pass"] and res["lab_api_get"] == 502
          and all(v["pass"] for v in res["old_pages"].values()))
    return {"pass": ok, **res}


SOUND = """() => { const A = window.AudioContext; window.beeps = []; window.AudioContext = class extends A {
  constructor() { super(); window.ctx = this }
  createBufferSource() { const s = super.createBufferSource(), a = s.start.bind(s), b = s.stop.bind(s)
    s.start = () => { window.beeps.push('start'); a() }; s.stop = () => { window.beeps.push('stop'); b() }; return s } } }"""


def gate_a2(app, browser, client, clients, folder, shots) -> dict:
    lab = "http://127.0.0.1:8700"
    file, (seq, clock) = folder / "run6_2412.csv", RUNS["run6_2412.csv"][1]
    channel = run(["docker", "compose", "exec", "-T", "lab", "python", "-c",
                   "from lews.lab import message; print(message.channel())"], app)[1].splitlines()[-1]
    assert channel == "None", "the lab service of the stack has a message channel: turn it off for the gate"
    page, errors, out = browser.new_page(viewport={"width": 1280, "height": 1100}), [], {"message_channel": channel, "rounds": []}
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.add_init_script(f"({SOUND})()")
    page.goto("http://127.0.0.1:8088/nut-that")
    page.get_by_role("button", name="Bật âm báo").click()
    page.wait_for_timeout(3000)
    bar, ok = page.get_by_role("alert"), True
    out["bar_before"] = bar.count()
    for n in (1, 2):
        known = {a["alert_id"] for a in get(f"{lab}/lab-api/alerts")}
        answer = {}
        t = threading.Thread(target=lambda: answer.update(clients.replay(file, lab, speed=20)))
        t.start()
        bar.wait_for(timeout=60000)
        t.join()
        page.wait_for_timeout(5000)  # the page asks every 2 s: it has seen the last packet
        s = get(f"{lab}/lab-api/sessions")[0]
        d = get(f"{lab}/lab-api/sessions/{s['session_id']}")
        new = [a for a in get(f"{lab}/lab-api/alerts") if a["alert_id"] not in known]
        text, body = bar.inner_text() if bar.count() else "", page.locator("body").inner_text()
        page.screenshot(path=str(shots / f"a2_round{n}.png"))
        r = {"answers": {k: v for k, v in answer.items() if k != "source"}, "new_alerts": [short(a) for a in new],
             "last_tilt_deg": round(d["tilt_deg"][-1], 3), "last_change_deg": round(d["tilt_change"][-1], 3),
             "state_on_page": page.get_by_role("status").first.inner_text().strip(), "bar_after_the_run": text,
             "levels_on_page": LEVELS.findall(body), "beeps_while_open": page.evaluate("window.beeps.slice()"),
             "sound_state": page.evaluate("window.ctx.state")}
        page.get_by_role("button", name="Xác nhận").click()
        t0 = time.time()
        bar.wait_for(state="detached", timeout=10000)
        r["bar_gone_after_ack_s"] = round(time.time() - t0, 2)
        r["acked_in_service"] = next(a["acked_at"] for a in get(f"{lab}/lab-api/alerts") if a["alert_id"] == new[0]["alert_id"]) is not None
        r["beeps_after_ack"] = page.evaluate("window.beeps.slice()")
        page.wait_for_timeout(5000)
        r["bar_stays_gone"] = bar.count() == 0
        r["pass"] = (r["answers"] == {"ok": 41} and len(new) == 1 and new[0]["session_id"] == s["session_id"]
                     and new[0]["packet_seq"] == seq and off_s(new[0]["ts_utc"], clock) <= TIME_TOL_S
                     and 3.7 <= round(d["tilt_deg"][-1], 1) <= 3.9 and d["tilt_change"][-1] < 0.3
                     and f"(gói {seq})" in text and "phát lại dữ liệu đo" in text and not r["levels_on_page"]
                     and r["acked_in_service"] and r["bar_stays_gone"]
                     and r["beeps_while_open"] == ["start", "stop"] * (n - 1) + ["start"] and r["beeps_after_ack"] == ["start", "stop"] * n)
        ok &= r["pass"]
        out["rounds"].append(r)
    page.close()
    ack = f"/lab-api/alerts/{out['rounds'][0]['new_alerts'][0]['alert_id']}/ack"
    out["other_writes_through_nginx"] = {f"{m} {u}": client.request(m, u).status_code for m, u in (
        ("POST", "/lab-api/sessions"), ("POST", "/lab-api/alerts"), ("POST", "/lab-api/alerts/x/ack"), ("DELETE", ack), ("PUT", ack), ("GET", ack))}
    out["page_errors"] = errors
    ok &= out["bar_before"] == 0 and not errors and set(out["other_writes_through_nginx"].values()) == {403}
    return {"pass": bool(ok), **out}


def docker_gates(app, clients, folder, shots) -> dict:
    import httpx
    from playwright.sync_api import sync_playwright
    with httpx.Client(base_url="http://127.0.0.1:8088", timeout=30) as c, sync_playwright() as pw:
        b = pw.chromium.launch()
        off = gate_a5_off(app, b, c)
        code, text = run(["docker", "compose", "--profile", "lab", "up", "-d", "--wait", "lab"], app)
        assert code == 0, text
        try:
            a2 = gate_a2(app, b, c, clients, folder, shots)
        finally:
            run(["docker", "compose", "--profile", "lab", "rm", "-sf", "lab"], app)
            b.close()
    return {"A2": a2, "A5_docker": off}


def save(parts: dict, app: Path):
    """Put these parts into the gate file, keep the others, recompute A5 and the label."""
    _, sha = run(["git", "rev-parse", "HEAD"], app)
    _, dirty = run(["git", "status", "--porcelain"], app)
    stamp = {"lews_app": sha, "worktree_clean": not dirty, "run_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    old = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {"milestone": "m17_3", "gates": {}}
    g = old["gates"]
    for k, v in parts.items():
        v = {**v, **stamp}
        if k.startswith("A5_"):
            a5 = g.setdefault("A5", {"pass": False})
            a5[k[3:]] = v
            a5["pass"] = all(a5.get(x, {}).get("pass", False) for x in ("apart", "docker"))
        else:
            g[k] = v
    old["gates"] = g = dict(sorted(g.items()))
    done = {k for k in g if g[k]["pass"]}
    first5 = {f"A{i}" for i in range(1, 6)}
    old["label"] = ("INCOMPLETE" if not first5 <= set(g) or not {"apart", "docker"} <= set(g["A5"]) else "M17_3_FAIL" if len(done) < len(g)
                    else "M17_3_PASS" if "A6" in done else "M17_3_REPLAY_ONLY")
    OUT.write_text(json.dumps(old, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({k: v["pass"] for k, v in parts.items()}), old["label"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", type=Path, required=True)
    ap.add_argument("--live-db", type=Path)
    ap.add_argument("--docker", action="store_true")
    ap.add_argument("--shots", type=Path, default=Path(tempfile.gettempdir()))
    a = ap.parse_args()
    app = a.app.resolve()
    folder = app / "backend" / "results" / "lab"
    print("SHA256 of the 7 files equal the plan:", len(check_sha(folder)) == 7)
    sys.path.insert(0, str(app / "backend"))
    from lews.lab import clients
    assert Path(clients.__file__).resolve().is_relative_to(app), clients.__file__
    if a.docker:
        parts = docker_gates(app, clients, folder, a.shots)
    else:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
            tmp = Path(t)
            db = tmp / "a1.sqlite"
            src, dst = sqlite3.connect(f"file:{a.live_db.resolve().as_posix()}?mode=ro", uri=True), sqlite3.connect(db)
            src.backup(dst)
            src.close(), dst.close()
            before = counts(db, LIVE)
            with service(app, db) as (url, _):
                parts = {"A1": gate_a1(url, clients, folder)}
            after = counts(db, LIVE)
            parts["A3"] = gate_a3(app, tmp, folder)
            parts["A4"] = gate_a4(app, tmp, clients, folder)
            parts["A5_apart"] = gate_a5_apart(app, before, after)
    save(parts, app)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
