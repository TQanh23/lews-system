"""m16_13 gates (artifacts/decisions/m16_13_plan.md section 3): operator app vs dev app.

Run from the repo root:  python experiments/dashboard/m16/run_m16_13_ops.py [--skip-tests] [--g8 PASS|FAIL]
                         [--manual-note "..."] [--mirror]
G1 page lists (AST of both apps), G2 every operator page on an empty and a filled SQLite database (AppTest), G3 static
read-only check + row counts unchanged, G4 values on Tổng quan / Thông báo = the live tables, G5 honest label, G6
simulator autostart, G7 pytest tests/ + the m16_12 live-vs-batch check on the 3 presets + no diff on the protected
files since BASE. G8 (docker compose, two ports) is manual on Quynh's machine: --g8 PASS|FAIL, MANUAL_PENDING by
default. Writes results/m16_13/; --mirror copies them to artifacts/results/m16_13/, the gate result to
artifacts/gates/ and the report to reports/. Never sends anything (dry-run, own logs in a temp folder).
"""
import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
from importlib import metadata
from pathlib import Path

sys.path.insert(0, os.getcwd())
sys.path.insert(0, os.path.join(os.getcwd(), "tests", "dashboard"))
import ops_check as C  # noqa: E402  tests/dashboard/ops_check.py
from src.live import check, core  # noqa: E402
from src.live.store import Store  # noqa: E402

P = "m16_13_"
OUT = Path("results") / "m16_13"
MIRROR = Path("artifacts") / "results" / "m16_13"
BASE = "e76a956"
PROTECTED = ["src/iot", "src/temporal", "src/fusion", "src/notify", "src/db", "src/live/core.py", "src/live/worker.py",
             "src/live/clock.py", "src/live/check.py", "db/migrations", "config", "src/dashboard/data.py",
             "src/dashboard/charts.py", "src/dashboard/ui.py", "src/dashboard/repository.py",
             "src/dashboard/sim_runner.py", "src/dashboard/maplayers.py", "src/dashboard/views/map.py",
             "src/dashboard/views/node.py", "src/dashboard/views/replay.py", "src/dashboard/views/about.py",
             "src/dashboard/views/simulate.py", "artifacts/results/m16_1", "artifacts/results/m16_5",
             "artifacts/results/m16_7", "artifacts/results/m16_11", "artifacts/results/lsa2_8"]
PRESETS = (core.DEMO, "FAULTS_I20", "MARKOV_I3")
OPENED = []  # m16_13 A1: every Store of the gate, closed before the temp folder goes (Windows WinError 32)


def opened(st):
    OPENED.append(st)
    return st


def close_all(d: Path) -> list:
    """Close every Store of the gate and the ones the operator app cached in this process (AppTest runs the pages
    here), then list the files under d still open by this process (Linux /proc; [] elsewhere)."""
    from src.dashboard import ops
    for st in OPENED:
        st.close()
    for name in ("empty.sqlite", "filled.sqlite"):  # the databases the pages were opened on
        ops._store(sqlite(d, name)).close()
    ops._store.clear()
    still = []
    fd = Path("/proc/self/fd")
    if fd.exists():
        for x in fd.iterdir():
            try:
                t = os.readlink(x)
            except OSError:
                continue
            if t.startswith(str(d)):
                still.append(t)
    return still


def path(name):
    return OUT / (P + name)


def write_text(p, text):
    Path(p).write_text(text, encoding="utf-8", newline="\n")


def write_json(name, obj):
    write_text(path(name), json.dumps(obj, indent=2, ensure_ascii=False, default=str) + "\n")


def git(*a):
    return subprocess.run(["git", *a], capture_output=True, text=True).stdout.strip()


def sqlite(d: Path, name: str) -> str:
    return f"sqlite:///{(d / name).as_posix()}"


def pages(d: Path) -> dict:
    """G2-G5 on an empty and on a filled database (DEMO_I6 + FAULTS_I20 driven on the test clock)."""
    out = {"empty": {}, "filled": {}}
    url_e = sqlite(d, "empty.sqlite")
    st_e = opened(Store(url_e).ensure_schema())
    url_f = sqlite(d, "filled.sqlite")
    st_f = opened(Store(url_f).ensure_schema())
    for p in (core.DEMO, "FAULTS_I20"):
        check.drive(st_f, core.PRESETS[p]["params"], worker_kw={"log_path": d / "log.jsonl", "env": {}})
    g4 = {}
    for kind, url, st in (("empty", url_e, st_e), ("filled", url_f, st_f)):
        os.environ["LEWS_LIVE_DB_URL"] = url
        for view in C.OPS_VIEWS:
            before = C.row_counts(st)
            t = time.perf_counter()
            at = C.render(view)
            out[kind][view] = {"exception": [str(e.value)[:300] for e in at.exception],
                               "seconds": round(time.perf_counter() - t, 2),
                               "rows_unchanged": C.row_counts(st) == before, "label": C.honest_label(at)}
            if kind == "filled" and view == C.OPS_VIEWS[0]:
                g4["overview"] = C.overview_values(at, st)
        if kind == "filled":
            g4["alerts"] = C.alerts_values(C.render("ops_views/alerts.py", ops_backfill=True), st)
            nodes = {}
            for nid, run in C.latest_runs(st).items():
                at = C.render("ops_views/node.py", ops_node=nid)
                body = "\n".join(t for _, t in C.texts(at))
                nodes[nid] = f">{st.last_state(run['run_id'])['level']}<" in body and not at.exception
            g4["node_page"] = {"nodes": nodes, "ok": bool(nodes) and all(nodes.values())}
    os.environ.pop("LEWS_LIVE_DB_URL", None)
    return {"pages": out, "g4": g4}


def m16_12_equal(d: Path) -> dict:
    """G7 part: the live loop still equals the batch run (m16_12 G1/G2) on the 3 presets after the m16_13 changes."""
    out = {}
    for p in PRESETS:
        st = opened(Store(sqlite(d, f"eq_{p}.sqlite")).ensure_schema())
        r = check.drive(st, core.PRESETS[p]["params"], worker_kw={"log_path": d / "log.jsonl", "env": {}})
        b = check.batch(core.PRESETS[p]["params"])
        c, a = check.compare(st, r["run_id"], b), check.compare_alerts(st, r["run_id"], b)
        out[p] = {"bins_equal": c["equal"], "alerts_equal": a["equal"], "n_bins": c.get("n_live", c.get("n"))}
    return out


def pytest_all() -> dict:
    junit = OUT / (P + "pytest.xml")
    cmd = [sys.executable, "-X", "faulthandler", "-m", "pytest", "tests/", "-q", "-p", "no:cacheprovider",
           f"--junitxml={junit}"]
    t = time.perf_counter()
    r = subprocess.run(cmd, capture_output=True, text=True)
    tail = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else ""
    failed = [ln.split(" ", 1)[1].split(" - ")[0] for ln in r.stdout.splitlines() if ln.startswith("FAILED ")]
    return {"returncode": r.returncode, "summary": tail, "failed": failed, "seconds": round(time.perf_counter() - t)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-tests", action="store_true", help="skip the full pytest run (label NOT_FINAL)")
    ap.add_argument("--g8", choices=["PASS", "FAIL", "MANUAL_PENDING"], default="MANUAL_PENDING")
    ap.add_argument("--manual-note", default="")
    ap.add_argument("--mirror", action="store_true")
    ap.add_argument("--out", help="output folder (default results/m16_13; the A1 gate uses its own, no --mirror)")
    a = ap.parse_args()
    global OUT
    if a.out:
        OUT = Path(a.out)
    OUT.mkdir(parents=True, exist_ok=True)
    head = git("rev-parse", "--short", "HEAD")
    gates = {}
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        g1 = {"ops": C.pages_of(C.OPS_APP), "dev": C.pages_of(C.DEV_APP)}
        gates["G1"] = {"status": "PASS" if g1["ops"] == C.OPS_PAGES and g1["dev"] == C.DEV_PAGES else "FAIL",
                       "observed": g1}
        pg = pages(d)
        flat = [(k, v, r) for k, vs in pg["pages"].items() for v, r in vs.items()]
        gates["G2"] = {"status": "PASS" if all(not r["exception"] for _, _, r in flat) else "FAIL",
                       "observed": {f"{k}:{v}": {"exception": r["exception"], "seconds": r["seconds"]}
                                    for k, v, r in flat}}
        stat = C.static_read_only()
        gates["G3"] = {"status": "PASS" if stat["ok"] and all(r["rows_unchanged"] for _, _, r in flat) else "FAIL",
                       "observed": {"static": stat, "rows_unchanged": {f"{k}:{v}": r["rows_unchanged"]
                                                                       for k, v, r in flat}}}
        gates["G4"] = {"status": "PASS" if all(x["ok"] for x in pg["g4"].values()) else "FAIL", "observed": pg["g4"]}
        gates["G5"] = {"status": "PASS" if all(r["label"]["ok"] for _, _, r in flat) else "FAIL",
                       "observed": {f"{k}:{v}": r["label"] for k, v, r in flat}}
        k = {"n": 0}

        def make():
            k["n"] += 1
            return opened(Store(sqlite(d, f"auto{k['n']}.sqlite")).ensure_schema())
        g6 = C.autostart_scenario(make)
        gates["G6"] = {"status": "PASS" if g6["ok"] else "FAIL", "observed": g6}
        eq = m16_12_equal(d)
        open_at_cleanup = close_all(d)
    # A1-D3: only the m16_13 commits count; other milestones merged after BASE (m16_11 D2/D3, PR #6) may touch
    # protected files legitimately. Every m16_13 commit message starts with "m16_13".
    own = git("log", "--format=%H", "--no-merges", "--grep=^m16_13", f"{BASE}..HEAD").split()
    diff = sorted({f for c in own for f in git("diff-tree", "--no-commit-id", "--name-only", "-r", c, "--",
                                                  *PROTECTED).splitlines()})
    other = git("diff", "--name-only", BASE, "HEAD", "--", *PROTECTED).splitlines()
    dirty = git("status", "--porcelain", "--", *PROTECTED).splitlines()
    py = None if a.skip_tests else pytest_all()
    g7_ok = (not diff and not dirty and all(v["bins_equal"] and v["alerts_equal"] for v in eq.values())
             and (py is None or py["returncode"] == 0))
    gates["G7"] = {"status": "PASS" if g7_ok else "FAIL",
                   "observed": {"protected_diff_vs_base": diff, "m16_13_commits": len(own),
                                "protected_changed_by_other_milestones": sorted(set(other) - set(diff)),
                                "protected_uncommitted": dirty, "m16_12_equal": eq,
                                "pytest": py if py else "skipped (--skip-tests)"}}
    gates["G8"] = {"status": a.g8, "observed": {"note": a.manual_note}, "by": "Quynh, manual"}
    core_ok = all(gates[g]["status"] == "PASS" for g in ("G1", "G2", "G3", "G4", "G5", "G6", "G7"))
    if not core_ok:
        overall = "M16_13_FAIL"
    elif a.skip_tests:
        overall = "M16_13_NOT_FINAL"
    else:
        overall = "M16_13_PASS" if a.g8 == "PASS" else "M16_13_PARTIAL"
    env = {"open_files_at_temp_cleanup": open_at_cleanup, "commit": head, "base": BASE, "python": platform.python_version(), "platform": platform.platform(),
           "streamlit": metadata.version("streamlit"), "pandas": metadata.version("pandas"),
           "sqlalchemy": metadata.version("sqlalchemy"), "database": "SQLite (temp files), AppTest; no server"}
    write_json("environment.json", env)
    write_json("gate_result.json", {"milestone": "m16_13", "overall": overall, "commit": head, "gates": gates})
    write_text(path("report.md"), report(overall, gates, env))
    print(overall)
    for g, v in gates.items():
        print(f"  {g} {v['status']}")
    if a.mirror:
        MIRROR.mkdir(parents=True, exist_ok=True)
        for f in OUT.glob(P + "*"):
            if f.suffix in (".json", ".md"):
                shutil.copy2(f, MIRROR / f.name)
        shutil.copy2(path("gate_result.json"), Path("artifacts") / "gates" / (P + "gate_result.json"))
        Path("reports").mkdir(exist_ok=True)
        shutil.copy2(path("report.md"), Path("reports") / "m16_13_report.md")
    return 0 if core_ok else 1


def report(overall, gates, env) -> str:
    g2 = gates["G2"]["observed"]
    secs = sorted(v["seconds"] for v in g2.values())
    eq = gates["G7"]["observed"]["m16_12_equal"]
    py = gates["G7"]["observed"]["pytest"]
    lines = [
        "# m16_13 report: app vận hành tách khỏi app dev", "",
        f"Kết luận: **{overall}** · commit `{env['commit']}` (base `{env['base']}`) · plan "
        "`artifacts/decisions/m16_13_plan.md`, deviation `artifacts/decisions/m16_13_deviations.md`.", "",
        "| Gate | Kết quả | Quan sát |", "|---|---|---|",
        f"| G1 OPS_PAGES | {gates['G1']['status']} | vận hành: "
        + ", ".join(t for t, _ in gates["G1"]["observed"]["ops"]) + "; dev: "
        + ", ".join(t for t, _ in gates["G1"]["observed"]["dev"]) + " |",
        f"| G2 PAGES_RENDER | {gates['G2']['status']} | {len(g2)} lần mở (4 trang × CSDL rỗng/đầy), "
        f"0 lỗi; AppTest {secs[len(secs) // 2]:.1f} s trung vị |",
        f"| G3 READ_ONLY | {gates['G3']['status']} | import cấm: {len(gates['G3']['observed']['static']['forbidden_imports'])}"
        f", gọi hàm ghi: {len(gates['G3']['observed']['static']['write_calls'])}; số dòng các bảng live không đổi |",
        f"| G4 VALUES_FROM_STORE | {gates['G4']['status']} | Tổng quan "
        f"{len(gates['G4']['observed']['overview'].get('rows', []))} nút khớp `live_state`; Thông báo "
        f"{gates['G4']['observed']['alerts']['n_page']}/{gates['G4']['observed']['alerts']['n_db']} dòng `live_alert` |",
        f"| G5 HONEST_LABEL | {gates['G5']['status']} | banner SIMULATED_SENSOR trên mọi trang; không từ cấm; "
        "\"mô phỏng\" chỉ trong banner và dòng nguồn (D1: trừ cột nội dung tin) |",
        f"| G6 AUTOSTART | {gates['G6']['status']} | khởi động 1 lần chạy, không thêm khi đang chạy, thêm sau FINISHED, "
        "không thêm sau STOPPED, thêm khi dịch vụ khởi động lại |",
        f"| G7 NO_REGRESSION | {gates['G7']['status']} | m16_12 live = batch: "
        + ", ".join(f"{p} {'=' if v['bins_equal'] and v['alerts_equal'] else '≠'}" for p, v in eq.items())
        + f"; file bảo vệ đổi: {len(gates['G7']['observed']['protected_diff_vs_base'])}; pytest: "
        + (py["summary"] if isinstance(py, dict) else py) + " |",
        f"| G8 ONE_COMMAND | {gates['G8']['status']} | {gates['G8']['observed']['note'] or 'thủ công, máy Quynh'} |",
        "", "**Giới hạn**", "",
        "- App vận hành đọc dữ liệu của nút mô phỏng (SIMULATED_SENSOR) phát theo đồng hồ tua nhanh; không có nút thật.",
        "- Vị trí nút trên bản đồ là vị trí minh hoạ theo lớp nhạy cảm, không phải vị trí lắp đặt.",
        "- G2–G5 chạy bằng AppTest trên SQLite, không qua trình duyệt; thời gian mở trang thật đo khi chạy m16_8.",
        "- Prototype thử nghiệm, không phải hệ thống cảnh báo vận hành (invariant 5).", ""]
    return "\n".join(lines)


if __name__ == "__main__":
    sys.exit(main())
