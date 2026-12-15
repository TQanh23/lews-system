"""m16_12 gates (artifacts/decisions/m16_12_plan.md section 2): the live loop vs the batch run, restart, latency.

Run from the repo root:  python experiments/live/m16_12/run_m16_12_live.py [--db URL] [--g5-seconds 75]
--db: database of the gate runs (default LEWS_DB_URL, else a new SQLite file in results/m16_12/); the official G5 is
on PostgreSQL (plan section 2). Writes results/m16_12/ (gate result, environment, runs, latency, report) and mirrors
them to artifacts/results/m16_12/, the gate result to artifacts/gates/ and the report to reports/.
G1-G3 drive the simulator and the worker on a test clock (no sleep); G5 runs both services as processes on the real
clock (1 simulated hour per second) for --g5-seconds after the backfill. Never sends anything (dry-run, own log).
G4 (docker compose, one command) and G6 (real SMS) are manual on Quynh's machine: pass what was seen with
--g4 / --g6 PASS|FAIL and --manual-note; MANUAL_PENDING by default.
"""
import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
import time
from importlib import metadata
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, os.getcwd())
from src.live import check, core  # noqa: E402
from src.live.store import Store  # noqa: E402
from src.live.worker import Worker  # noqa: E402

P = "m16_12_"
OUT = Path("results") / "m16_12"
MIRROR = Path("artifacts") / "results" / "m16_12"
BASE = "a9231bf"
SEED = 17
PROTECTED = ["src/iot", "src/temporal", "src/fusion", "src/notify", "config/warning_config.yaml",
             "config/notify_config.yaml", "config/simulator_v1.yaml", "db/migrations/001_init.sql",
             "db/migrations/002_views.sql", "db/migrations/003_mv_node_part.sql", "db/migrations/004_model_score.sql",
             "src/dashboard/data.py", "src/dashboard/charts.py", "src/dashboard/ui.py", "src/dashboard/repository.py",
             "src/dashboard/sim_runner.py", "src/dashboard/views/map.py", "src/dashboard/views/node.py",
             "src/dashboard/views/replay.py", "src/dashboard/views/about.py", "src/dashboard/views/simulate.py",
             "artifacts/results/m16_1", "artifacts/results/m16_5", "artifacts/results/m16_7", "src/db"]
G5_P95_S = 5.0


def path(name):
    return OUT / (P + name)


def write_text(p, text):
    Path(p).write_text(text, encoding="utf-8", newline="\n")


def write_json(name, obj):
    write_text(path(name), json.dumps(obj, indent=2, ensure_ascii=False, default=str) + "\n")


def git(*a):
    return subprocess.run(["git", *a], capture_output=True, text=True).stdout.strip()


def g1_g3(st, log_path):
    rng = np.random.default_rng(SEED)
    rows, alerts = [], []
    for name, pre in core.PRESETS.items():
        b = check.batch(pre["params"])
        t = time.time()
        r = check.drive(st, pre["params"], backfill_days=pre["backfill_days"], seed=int(rng.integers(1 << 30)),
                        worker_kw={"log_path": log_path, "env": {}})
        c, a = check.compare(st, r["run_id"], b), check.compare_alerts(st, r["run_id"], b)
        rows.append({"gate": "G1", "preset": name, "run_id": r["run_id"], "steps": r["steps"],
                     "seconds": round(time.time() - t, 1), **c})
        alerts.append({"gate": "G2", "preset": name, "run_id": r["run_id"], **a})
    # G3: the worker object replaced at a random bin (restart), and a worker that dies between writing bins and
    # handling their events (crash), on DEMO_I6
    pre = core.PRESETS[core.DEMO]
    b = check.batch(pre["params"])
    g3 = []
    k = int(rng.integers(2600, 8000))
    r = check.drive(st, pre["params"], backfill_days=pre["backfill_days"], restart_at_bin=k,
                    seed=int(rng.integers(1 << 30)), worker_kw={"log_path": log_path, "env": {}})
    g3.append({"variant": f"restart at bin {k}", "run_id": r["run_id"], "restarted": r["restarted"],
               "states": check.compare(st, r["run_id"], b), "alerts": check.compare_alerts(st, r["run_id"], b)})
    orig, calls = Worker.alerts, {"n": 0}

    def crash_once(self, run, nf, written):
        calls["n"] += 1
        if calls["n"] == 5:
            raise RuntimeError("worker killed between state write and alerts (gate G3)")
        return orig(self, run, nf, written)

    Worker.alerts = crash_once
    try:
        r = check.drive(st, pre["params"], backfill_days=pre["backfill_days"], seed=int(rng.integers(1 << 30)),
                        worker_kw={"log_path": log_path, "env": {}})
    finally:
        Worker.alerts = orig
    g3.append({"variant": "crash after the 5th state write, before its alerts", "run_id": r["run_id"],
               "restarted": calls["n"] > 5, "states": check.compare(st, r["run_id"], b),
               "alerts": check.compare_alerts(st, r["run_id"], b)})
    return rows, alerts, g3


def g5(st, url, seconds):
    """Both services as processes on the real clock; DEMO_I6 at 1 simulated hour per second."""
    env = {**os.environ, "PYTHONUNBUFFERED": "1", "LEWS_NOTIFY_SEND": "0"}
    logs = open(path("g5_services.log"), "w", encoding="utf-8", newline="\n")
    procs = [subprocess.Popen([sys.executable, "-m", "src.live", "--db", url, s], env=env, stdout=logs, stderr=logs)
             for s in ("simulator", "worker")]
    pre = core.PRESETS[core.DEMO]
    try:
        rid = st.request_run(pre["params"], 1.0, pre["backfill_days"], preset=core.DEMO)
        t_end = time.time() + 60
        while time.time() < t_end and st.run(rid)["status"] == "REQUESTED":
            time.sleep(0.5)
        run = st.run(rid)
        goal = int(run["backfill_bins"] or 0) + int(seconds * 6)
        t_end = time.time() + seconds + 60
        while time.time() < t_end and st.run(rid)["last_bin_written"] < goal:
            time.sleep(1)
        st.request_stop(rid)
        t_end = time.time() + 30
        while time.time() < t_end and not st.run(rid)["worker_done"]:
            time.sleep(0.5)
    finally:
        for p in procs:
            p.terminate()
        for p in procs:
            p.wait(timeout=15)
        logs.close()
    run = st.run(rid)
    lat = check.latency(st, rid, min_bin=int(run["backfill_bins"]))
    return rid, run, lat


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=os.environ.get("LEWS_DB_URL"))
    ap.add_argument("--g5-seconds", type=float, default=75.0)
    ap.add_argument("--skip-tests", action="store_true")
    ap.add_argument("--g4", choices=["PASS", "FAIL", "MANUAL_PENDING"], default="MANUAL_PENDING",
                    help="result of the manual G4 check (docker compose, one command)")
    ap.add_argument("--g6", choices=["PASS", "FAIL", "MANUAL_PENDING"], default="MANUAL_PENDING",
                    help="result of the manual G6 check (real SMS during a live run)")
    ap.add_argument("--manual-note", default="", help="what was seen in G4/G6 (run id, phone, time)")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    url = args.db or f"sqlite:///{(OUT / ('gate_' + time.strftime('%Y%m%d_%H%M%S') + '.sqlite')).as_posix()}"
    st = Store(url).ensure_schema()
    dialect = st.engine.dialect.name
    log_path = path("gate_send_log.jsonl")

    g1, g2, g3 = g1_g3(st, log_path)
    pd.DataFrame(g1).to_csv(path("g1_states.csv"), index=False, lineterminator="\n")
    pd.DataFrame(g2).to_csv(path("g2_alerts.csv"), index=False, lineterminator="\n")
    rid5, run5, lat = g5(st, url, args.g5_seconds)
    p1, p2 = lat["packet_to_state_s"]["p95"], lat["state_to_alert_s"]["p95"]
    g5_ok = p1 is not None and p1 <= G5_P95_S and (p2 is None or p2 <= G5_P95_S) and lat["state_to_alert_s"]["n"] > 0

    if args.skip_tests:
        tests = {"status": "NOT_RUN", "pytest": "--skip-tests"}
    else:
        t = subprocess.run([sys.executable, "-m", "pytest", "tests/", "-q", "-p", "no:cacheprovider"],
                           capture_output=True, text=True)
        tail = [x for x in t.stdout.strip().splitlines() if x.strip()]
        failed = [x for x in tail if x.startswith("FAILED")]
        tests = {"status": "PASS" if t.returncode == 0 else "FAIL", "pytest": tail[-1] if tail else "",
                 "failed": failed}
    diff = git("diff", "--stat", BASE, "--", *PROTECTED)
    app_diff = git("diff", "--numstat", BASE, "--", "src/dashboard/app.py")

    gates = {
        "G1_CAUSAL_EQUAL": {"status": "PASS" if all(r["equal"] for r in g1) else "FAIL", "db": dialect,
                            "runs": g1, "compared": list(core.COMPARE)},
        "G2_ALERTS_EQUAL": {"status": "PASS" if all(a["equal"] for a in g2) else "FAIL", "runs": g2},
        "G3_RESTART_SAFE": {"status": "PASS" if all(x["restarted"] and x["states"]["equal"] and x["alerts"]["equal"]
                                                    for x in g3) else "FAIL", "variants": g3},
        "G4_ONE_COMMAND": {"status": args.g4, "note": args.manual_note, "how": "docker compose up -d --build; page Trực tiếp; Bắt đầu "
                                                               "DEMO_I6; run reaches FINISHED"},
        "G5_LATENCY": {"status": ("PASS" if g5_ok else "FAIL") + ("" if dialect == "postgresql" else "_INDICATIVE"),
                       "db": dialect, "run_id": rid5, "threshold_p95_s": G5_P95_S, "speed_h_per_s": 1.0,
                       "seconds_after_backfill": args.g5_seconds, "bins_written": run5["last_bin_written"] + 1,
                       **lat, "machine": platform.platform()},
        "G6_REAL_SMS": {"status": args.g6, "note": args.manual_note, "how": "LEWS_NOTIFY_SEND=1, LEWS_LIVE_CHANNEL=sms in .env; tick "
                                                           "'Gửi tin thật' and start DEMO_I6; phone receives WARNING"},
        "G7_NO_REGRESSION": {"status": "PASS" if tests["status"] == "PASS" and diff == "" else
                             ("FAIL" if tests["status"] != "NOT_RUN" or diff else "NOT_RUN"),
                             "tests": tests, "base": BASE, "protected_paths": PROTECTED, "diff_stat": diff,
                             "app_py_numstat": app_diff},
    }
    core_ok = all(gates[g]["status"] == "PASS" for g in ("G1_CAUSAL_EQUAL", "G2_ALERTS_EQUAL", "G3_RESTART_SAFE",
                                                         "G7_NO_REGRESSION"))
    allpass = core_ok and all(gates[g]["status"] == "PASS" for g in ("G4_ONE_COMMAND", "G5_LATENCY", "G6_REAL_SMS"))
    hard_fail = any(gates[g]["status"] == "FAIL" for g in ("G1_CAUSAL_EQUAL", "G2_ALERTS_EQUAL", "G3_RESTART_SAFE",
                                                            "G7_NO_REGRESSION"))
    overall = ("M16_12_PASS" if allpass else "M16_12_PARTIAL" if core_ok else "M16_12_FAIL" if hard_fail
               else "M16_12_NOT_FINAL")  # NOT_FINAL: G7 not run (--skip-tests), only for a check run
    write_json("gate_result.json", {"milestone": "m16_12", "overall_status": overall, "gates": gates,
                                    "presets": {k: v["params"] for k, v in core.PRESETS.items()}})
    pk = ("pandas", "numpy", "SQLAlchemy", "psycopg", "streamlit", "pyarrow", "PyYAML")
    versions = {}
    for q in pk:
        try:
            versions[q] = metadata.version(q)
        except metadata.PackageNotFoundError:
            versions[q] = None
    write_json("environment.json", {"python": sys.version, "platform": platform.platform(), "packages": versions,
                                    "git_head": git("rev-parse", "HEAD"), "db": dialect,
                                    "cpu_count": os.cpu_count()})
    write_text(path("report.md"), report(overall, gates))
    MIRROR.mkdir(parents=True, exist_ok=True)
    Path("reports").mkdir(exist_ok=True)
    for f in ("gate_result.json", "environment.json", "report.md", "g1_states.csv", "g2_alerts.csv"):
        shutil.copyfile(path(f), MIRROR / (P + f))
    shutil.copyfile(path("report.md"), Path("reports") / (P + "report.md"))
    shutil.copyfile(path("gate_result.json"), Path("artifacts") / "gates" / (P + "gate_result.json"))
    print(json.dumps({"overall": overall, **{k: g["status"] for k, g in gates.items()}}, indent=1))


def fmt(x):
    return "–" if x is None else f"{x:.2f}"


def report(overall, gates):
    g1, g2, g3, g5_, g7 = (gates[k] for k in ("G1_CAUSAL_EQUAL", "G2_ALERTS_EQUAL", "G3_RESTART_SAFE", "G5_LATENCY",
                                             "G7_NO_REGRESSION"))
    lines = [f"# m16_12: hệ thống chạy trực tiếp đầu-cuối · `{overall}`", "",
             "Plan: `artifacts/decisions/m16_12_plan.md`. Prototype thử nghiệm trên dữ liệu nút mô phỏng "
             "(SIMULATED_SENSOR), mưa GPM 2017 (HISTORICAL_REMOTE_SENSING) hoặc Markov (SIMULATED); thông báo là tin "
             "thử nghiệm cho người vận hành, không phải cảnh báo.", "",
             "| Gate | Kết quả |", "|---|---|"]
    lines += [f"| {k} | `{g['status']}` |" for k, g in gates.items()]
    lines += ["", "## G1 và G2: vòng trực tiếp bằng xử lý theo lô", "",
              f"Cơ sở dữ liệu: `{g1['db']}`. Mỗi lần chạy, simulator và worker chạy trên đồng hồ thử với bước tua "
              "ngẫu nhiên 20–400 bin (seed 17), nên worker thấy tiền tố bị cắt ở bin bất kỳ. So từng bin với "
              f"`sim_runner.run_simulation` cùng tham số, cột {', '.join(g1['compared'])} (NaN = NaN, không dung sai).",
              "", "| Kịch bản | Bin trực tiếp / lô | Bin lệch | Sự kiện trực tiếp / lô | Tin sau backfill |",
              "|---|---|---|---|---|"]
    for r, a in zip(g1["runs"], g2["runs"]):
        bad = sum(r[c] for c in core.COMPARE)
        lines.append(f"| {r['preset']} | {r['n_live']} / {r['n_batch']} | {bad} | {a['n_live']} / {a['n_batch']} | "
                     f"{a['n_notify_after_backfill']} |")
    lines += ["", "## G3: khởi động lại worker", ""]
    for v in g3["variants"]:
        lines.append(f"- {v['variant']}: bin bằng lô `{v['states']['equal']}`, sự kiện bằng lô "
                     f"`{v['alerts']['equal']}`, gửi trùng {v['alerts']['duplicate_deliveries']}.")
    a, b = g5_["packet_to_state_s"], g5_["state_to_alert_s"]
    lines += ["", "## G5: độ trễ (đồng hồ thật, 1 giờ mô phỏng mỗi giây)", "",
              f"Cơ sở dữ liệu `{g5_['db']}`, máy `{g5_['machine']}`, {g5_['seconds_after_backfill']:.0f} s sau backfill, "
              f"chỉ tính bin sau backfill. Ngưỡng p95 ≤ {g5_['threshold_p95_s']:.0f} s.", "",
              "| Đoạn | n | trung vị (s) | p95 (s) | max (s) |", "|---|---|---|---|---|",
              f"| gói nhận → bin ghi | {a['n']} | {fmt(a['median'])} | {fmt(a['p95'])} | {fmt(a['max'])} |",
              f"| bin ghi → tin xử lý xong | {b['n']} | {fmt(b['median'])} | {fmt(b['p95'])} | {fmt(b['max'])} |",
              "", "Độ trễ đo trên một máy, không phải độ trễ của mạng LoRa hay nhà mạng SMS.",
              "", "## G7", "", f"Test: `{g7['tests'].get('pytest', '')}`. "
              f"Diff các file không được sửa so với `{g7['base']}`: {'rỗng' if not g7['diff_stat'] else g7['diff_stat']}.",
              "", "## Thủ công", "", "G4 (một lệnh Docker Compose) và G6 (SMS thật) chạy trên máy Quynh theo prompt "
              "`/mnt/project-files/prompts/m16_12_live_prompt.md`.", ""]
    return "\n".join(lines)


if __name__ == "__main__":
    main()
