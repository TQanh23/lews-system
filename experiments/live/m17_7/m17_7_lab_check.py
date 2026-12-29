"""m17_7 gate P5: the measured CSVs through the real lab service and the real AI2 service, packet by packet against
m17_7_score_run.py; AI2 off for packets 10-19 of each file only (`mid`); and the alerts with AI2 off and with `forecast: rule` against the code before PR 2 (m17_3).

Run (venv of lews-app): python experiments/live/m17_7/m17_7_lab_check.py --app <lews-app> file.csv ...
Prints counts only; the p of the packets stay in a temporary folder (they derive from the measured CSVs).
"""
import argparse
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
BEFORE = "4ff44a4"  # last commit of lews-app without PR 2: lews/lab is the one of m17_3 / m17_6
PORT, TOL, ACK_AFTER, MID = 8799, 1e-9, 6, range(10, 20)


def worker(mode: str, files: list, out: Path):
    """Inside one version of lews: post every file, acknowledge an alert 6 packets later, write what is stored."""
    from fastapi.testclient import TestClient
    from lews.lab import ai2, clients, service
    ask = ai2.ask
    if mode == "rule":
        cfg = out.with_suffix(".yaml")
        cfg.write_text(service.CONFIG.read_text(encoding="utf-8").replace("forecast: ai", "forecast: rule"), encoding="utf-8")
        service.CONFIG = cfg
    res = {}
    for f in files:
        db = out.with_name(f"{out.stem}_{Path(f).stem}.sqlite")
        c = TestClient(service.create_app(f"sqlite:///{db.as_posix()}"))
        head = {"X-LEWS-Source": f"replay:{hashlib.sha256(Path(f).read_bytes()).hexdigest()[:8]}:2026-12-29T00:00:00Z"}
        since, status = {}, {}
        for i, p in enumerate(clients.read_csv(f)):
            ai2.ask = (lambda *_, **__: None) if mode == "mid" and i in MID else ask
            r = c.post("/api/sensor", json=p, headers=head)
            status[r.status_code] = status.get(r.status_code, 0) + 1
            for a in c.get("/lab-api/alerts").json():
                if a["acked_at"] is None:
                    since[a["alert_id"]] = since.get(a["alert_id"], 0) + 1
                    if since[a["alert_id"]] == ACK_AFTER:
                        c.post(f"/lab-api/alerts/{a['alert_id']}/ack")
        alerts = sorted((a["session_id"], a["packet_seq"], a["change_deg"], a.get("trigger", "RULE"))
                        for a in c.get("/lab-api/alerts").json())
        rows = []
        if mode in ("ai", "off", "mid"):
            with sqlite3.connect(db) as q:  # in order of arrival
                rows = q.execute("SELECT f.session_id - 1, f.packet_seq, f.p, f.source, f.reason FROM lab_forecast f JOIN "
                                 "lab_packet USING (session_id, packet_seq, window_end_ms) ORDER BY received_at, f.packet_seq").fetchall()
        res[Path(f).name] = {"status": status, "alerts": alerts, "rows": rows}
    out.write_text(json.dumps(res), encoding="utf-8")


def run(app: Path, mode: str, files: list, tmp: Path, url: str) -> dict:
    out = tmp / f"{mode}.json"
    env = {**os.environ, "PYTHONPATH": str(app / "backend"), "LEWS_LAB_AI2_URL": url, "LEWS_LAB_CHANNEL": "",
           "LEWS_NOTIFY_SEND": "0", "PYTHONIOENCODING": "utf-8"}
    subprocess.run([sys.executable, __file__, "--worker", mode, "--out", str(out), *map(str, files)], env=env, check=True)
    return json.loads(out.read_text(encoding="utf-8"))


def check(app: Path, files: list, ai2_dir: Path) -> dict:
    import pandas as pd
    url = f"http://127.0.0.1:{PORT}"
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        tmp = Path(t)
        subprocess.run(["git", "-C", str(app), "archive", "-o", str(tmp / "old.tar"), BEFORE, "backend/lews", "backend/config",
                        "backend/db", "backend/packs/lab_ai2"], check=True)
        with tarfile.open(tmp / "old.tar") as tar:
            tar.extractall(tmp / "old", filter="data")
        env = {**os.environ, "PYTHONPATH": str(app / "backend"), "LEWS_LAB_AI2_DIR": str(ai2_dir), "PYTHONIOENCODING": "utf-8"}
        srv = subprocess.Popen([sys.executable, "-m", "lews.lab", "ai2", "--port", str(PORT)], env=env,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for _ in range(60):
                try:
                    urllib.request.urlopen(url + "/health", timeout=2)
                    break
                except OSError:
                    time.sleep(1)
            else:
                raise SystemExit("AI2 service did not start")
            live = run(app, "ai", files, tmp, url)
            mid = run(app, "mid", files, tmp, url)
        finally:
            srv.terminate()
        off = run(app, "off", files, tmp, "no-scheme")
        rule = run(app, "rule", files, tmp, "no-scheme")
        old = run(tmp / "old", "m17_3", files, tmp, "no-scheme")
        subprocess.run([sys.executable, str(HERE / "m17_7_score_run.py"), "--app", str(app), "--ai2-dir", str(ai2_dir),
                        "--out", str(tmp / "ref.csv"), *map(str, files)], check=True, stdout=subprocess.DEVNULL, env=env)
        ref = pd.read_csv(tmp / "ref.csv")
        res = {}
        for f in files:
            n = f.name
            got = pd.DataFrame(live[n]["rows"], columns=["session", "packetSeq", "p", "source", "reason"])
            m = ref[ref["file"] == n].merge(got, on=["session", "packetSeq"], how="outer", suffixes=("_ref", ""), indicator=True)
            both = m["p"].notna() & m["p_ref"].notna()
            ai = got[got["source"] == "AI"]
            res[n] = {"sha256": hashlib.sha256(f.read_bytes()).hexdigest(), "status": live[n]["status"], "packets": len(got), "ai": len(ai),
                      "rule_reasons": got["reason"].value_counts().to_dict(), "p_max": round(float(ai["p"].max()), 3),
                      "unmatched": int((m["_merge"] != "both").sum()), "source_differs": int((m["source"] != m["source_ref"]).sum()),
                      "p_error_max": float((m["p"] - m["p_ref"])[both].abs().max()),
                      "alerts": live[n]["alerts"], "alerts_m17_3": old[n]["alerts"],
                      "off_all_rule": {r[3] for r in off[n]["rows"]} == {"RULE"},
                      "off_equals_m17_3": off[n]["alerts"] == old[n]["alerts"], "rule_equals_m17_3": rule[n]["alerts"] == old[n]["alerts"]}
            r = res[n]
            seen = {tuple(x[:2]): x for x in live[n]["rows"]}
            off_now = [x for x in mid[n]["rows"] if x[4] == "AI2_OFF"]
            r["mid_off_packets"] = len(off_now)
            r["mid_only_those"] = len(off_now) == len(MID) and all(x[3] == "RULE" for x in off_now) and all(
                x[3:] == seen[tuple(x[:2])][3:] and (x[2] is None or abs(x[2] - seen[tuple(x[:2])][2]) <= TOL)
                for x in mid[n]["rows"] if x[4] != "AI2_OFF")
            r["pass"] = (r["unmatched"] == r["source_differs"] == 0 and r["p_error_max"] <= TOL and r["off_all_rule"] and r["mid_only_those"]
                         and r["off_equals_m17_3"] and r["rule_equals_m17_3"])
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", type=Path, nargs="+")
    ap.add_argument("--app", type=Path)
    ap.add_argument("--ai2-dir", type=Path)
    ap.add_argument("--worker")
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    if a.worker:
        return worker(a.worker, a.files, a.out)
    res = check(a.app, a.files, a.ai2_dir or a.app / "backend" / "results" / "lab" / "ai2")
    for n, r in res.items():
        print("PASS" if r["pass"] else "FAIL", n, {k: v for k, v in r.items() if k not in ("sha256", "pass")})
    sys.exit(not all(r["pass"] for r in res.values()))


if __name__ == "__main__":
    main()
