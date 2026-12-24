"""m17_2 gates L1, L2, L3, L5 (artifacts/decisions/m17_2_lab_node_plan.md): the real lab service of lews-app over HTTP on a
temporary SQLite file, fed with the three measured CSVs of Hoàng Khắc Anh Nhật (not in git: <app>/backend/results/lab/).

  python experiments/m17/run_m17_2_lab.py --app D:/lews-app-lab --live-db <a live.sqlite to copy> [--only L1 L2 L3]
The lab tables are put into a COPY of a live database, so L3 can count the six live_* tables before and after.
L4 (Docker) is run_m17_2_l4.py, L6 (real node) comes later; their entries in the gate file are kept by a rerun.
"""
import argparse
import csv
import hashlib
import json
import os
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

OUT = Path(__file__).resolve().parents[2] / "artifacts" / "gates" / "m17_2_gate_result.json"
LIVE = ("live_run", "live_packet", "live_rain", "live_state", "live_alert", "live_service")
FORBIDDEN = re.compile(r"backend/lews/(api|live|ai|fusion|temporal|iot|notify|engine)/|backend/tests/api/openapi\.json")
SHA = {"run1_2112.csv": "6f8b1457009b15bea7a044cf639a7db69a7f8e61c153857ddb9209d1ecba4907",
       "run2_2212.csv": "ee4269879d175b2bfb8cc81cc9f8682214812687fcb4e31579b047c4af1fb530",
       "run3_2212.csv": "ef0dff0576d99d38bf9ba73e249cebd758f8c1d8bb053674ed27e7b9637d11dd"}
# plan, appendix B: per session (packets, lost, [(packet, start, end, max change)]), Vietnam time by the node clock
EXPECT = {"run1_2112.csv": [(23, 31, []), (39, 2, [])],
          "run2_2212.csv": [(89, 0, [(52, "15:51:52", "15:52:12", 0.901), (80, "15:56:32", "15:56:42", 0.416)])],
          "run3_2212.csv": [(31, 0, [(13, "16:28:56", "16:31:36", 5.403)])]}
TIME_TOL_S, MOISTURE_TOL, MAX_TOL = 1.0, 1e-4, 0.0005


def get(url):
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(url, timeout=10) as r:
        return json.load(r)


def vn(iso: str) -> datetime:
    return datetime.fromisoformat(iso).astimezone(timezone(timedelta(hours=7)))


def off_s(iso: str, clock: str) -> float:
    t = vn(iso)
    h, m, s = map(int, clock.split(":"))
    return abs((t - t.replace(hour=h, minute=m, second=s, microsecond=0)).total_seconds())


def counts(db, tables):
    with sqlite3.connect(db) as c:
        return {t: c.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in tables}


def run(cmd, cwd):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.returncode, (r.stdout + r.stderr).strip()


def gate_l1(url, clients, files):
    out, ok, sources = [], True, {}
    for f in files:
        res = clients.replay(f, url, speed=1e9)
        sources[f.name] = res["source"]
        mine = [s for s in get(f"{url}/lab-api/sessions") if s["source"] == res["source"]][::-1]
        det = [get(f"{url}/lab-api/sessions/{s['session_id']}") for s in mine]
        with open(f, encoding="utf-8-sig", newline="") as fh:
            sent = {(int(r["soilRawMean"]), float(r["soilMoistureRelativePct"])) for r in csv.DictReader(fh)}
        by_adc = dict(sent)
        dev = max(abs(m - by_adc[a]) for d in det for a, m in zip(d["soil_adc"], d["moisture_pct"]))
        good = len(det) == len(EXPECT[f.name]) and dev <= MOISTURE_TOL * 1.0001 and len(by_adc) == len(sent)
        for d, (n, lost, eps) in zip(det, EXPECT[f.name]):
            good &= (d["n_packets"], d["n_lost"], len(d["episodes"])) == (n, lost, len(eps))
            for e, (seq, a, b, m) in zip(d["episodes"], eps):
                good &= e["packet_seq"] == seq and abs(e["max_change_deg"] - m) <= MAX_TOL
                good &= off_s(e["start_utc"], a) <= TIME_TOL_S and off_s(e["end_utc"], b) <= TIME_TOL_S
        ok &= good
        out.append({"file": f.name, "pass": good, "answers": {k: v for k, v in res.items() if k != "source"},
                    "moisture_max_dev_pct": dev,
                    "sessions": [{"packets": d["n_packets"], "lost": d["n_lost"],
                                  "max_tilt_change_deg": max(c for c in d["tilt_change"] if c is not None),
                                  "moisture_mismatch": d["moisture_mismatch"],
                                  "episodes": [{"packet": e["packet_seq"], "start_vn": vn(e["start_utc"]).strftime("%H:%M:%S.%f")[:-3],
                                                "end_vn": vn(e["end_utc"]).strftime("%H:%M:%S.%f")[:-3],
                                                "max_deg": round(e["max_change_deg"], 3)} for e in d["episodes"]]}
                                 for d in det]})
    return {"pass": bool(ok), "files": out}, sources


def gate_l2(url, clients, files, sources, db):
    before, answers = counts(db, ("lab_session", "lab_packet")), {}
    for f in files:
        for p in clients.read_csv(f):
            a = clients.send(url, p, sources[f.name])
            answers[a] = answers.get(a, 0) + 1
    after = counts(db, ("lab_session", "lab_packet"))
    order = [(p["packetSeq"], p["windowEndMillis"]) for p in clients.read_csv(files[0])]
    i23 = next(i for i, (s, _) in enumerate(order) if s == 23)
    i19 = next(i for i, (s, _) in enumerate(order) if s == 19)
    with sqlite3.connect(db) as c:
        sid = [c.execute("SELECT p.session_id FROM lab_packet p JOIN lab_session s USING (session_id) WHERE s.source = ? "
                         "AND p.packet_seq = ? AND p.window_end_ms = ?", (sources[files[0].name], *order[i])).fetchone()[0]
               for i in (i19, i23)]
    ok = before == after and set(answers) == {"duplicate"} and i19 > i23 and sid[0] == sid[1]
    return {"pass": ok, "rows_before": before, "rows_after": after, "answers": answers,
            "run1_packet19_arrives_after_23": i19 > i23, "same_session": sid[0] == sid[1]}


def gate_l3(app, live_before, live_after):
    code, text = run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "backend/tests/architecture"], app)
    _, names = run(["git", "diff", "--name-only", "origin/main...HEAD"], app)
    _, dirty = run(["git", "status", "--porcelain"], app)
    bad = [n for n in (names + "\n" + dirty).splitlines() if FORBIDDEN.search(n)]
    imports = [f"{p.relative_to(app).as_posix()}: {m}" for p in (app / "backend" / "lews" / "lab").glob("*.py")
               for m in re.findall(r"(?:from|import) (lews\.[\w.]+)", p.read_text(encoding="utf-8")) if not m.startswith("lews.lab")]
    ok = code == 0 and not bad and live_before == live_after and {i.split(": ")[1] for i in imports} == {"lews.db.migrate"}
    return {"pass": ok, "architecture_tests": text.splitlines()[-1], "lab_imports_outside_lab": imports,
            "forbidden_files_changed": bad, "live_rows_before": live_before, "live_rows_after": live_after}


def gate_l5(app):
    npx = shutil.which("npx")
    code, text = run([npx, "vitest", "run", "src/lib/labels.test.ts", "src/pages/LabPage.test.tsx"], app / "frontend")
    text = re.sub(r"\x1b\[[\d;]*m", "", text)
    return {"pass": code == 0, "vitest": [x.strip() for x in text.splitlines() if re.match(r"\s*(Test Files|Tests)\s", x)]}


def save(gates, app):
    """Put these gates into the gate file, keep the others, recompute the label."""
    _, sha = run(["git", "rev-parse", "HEAD"], app)
    _, dirty = run(["git", "status", "--porcelain"], app)
    stamp = {"lews_app": sha, "worktree_clean": not dirty, "run_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    old = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {"milestone": "m17_2", "gates": {}}
    old["gates"].update({k: {**g, **stamp} for k, g in gates.items()})
    g = old["gates"] = dict(sorted(old["gates"].items()))
    done = {k for k in g if g[k]["pass"]}
    old["label"] = ("M17_2_FAIL" if len(done) < len(g) else "M17_2_PASS" if done == {f"L{i}" for i in range(1, 7)}
                    else "M17_2_REPLAY_ONLY" if done >= {f"L{i}" for i in range(1, 6)} else "INCOMPLETE")
    OUT.write_text(json.dumps(old, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(old, ensure_ascii=False, indent=1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", type=Path, required=True)
    ap.add_argument("--live-db", type=Path, required=True)
    ap.add_argument("--only", nargs="*", default=["L1", "L2", "L3", "L5"])
    a = ap.parse_args()
    app = a.app.resolve()
    sys.path.insert(0, str(app / "backend"))
    from lews.lab import clients
    files = [app / "backend" / "results" / "lab" / n for n in EXPECT]
    for f in files:
        assert hashlib.sha256(f.read_bytes()).hexdigest() == SHA[f.name], f"{f.name}: other file than the plan's"
    gates = {}
    if set(a.only) & {"L1", "L2", "L3"}:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            db = Path(tmp) / "gate.sqlite"
            with sqlite3.connect(f"file:{a.live_db.resolve().as_posix()}?mode=ro", uri=True) as src, sqlite3.connect(db) as dst:
                src.backup(dst)
            src.close(), dst.close()
            before = counts(db, LIVE)
            with socket.socket() as s:
                s.bind(("127.0.0.1", 0))
                port = s.getsockname()[1]
            url = f"http://127.0.0.1:{port}"
            svc = subprocess.Popen([sys.executable, "-m", "lews.lab", "serve", "--port", str(port)], cwd=app / "backend",
                                   env={**os.environ, "LEWS_LAB_DB_URL": f"sqlite:///{db.as_posix()}"},
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                for _ in range(150):
                    try:
                        get(f"{url}/lab-api/health")
                        break
                    except OSError:
                        time.sleep(0.2)
                gates["L1"], sources = gate_l1(url, clients, files)
                gates["L2"] = gate_l2(url, clients, files, sources, db)
            finally:
                svc.terminate()
                svc.wait(10)
            gates["L3"] = gate_l3(app, before, counts(db, LIVE))
    if "L5" in a.only:
        gates["L5"] = gate_l5(app)
    save({k: g for k, g in gates.items() if k in a.only}, app)


if __name__ == "__main__":
    main()
