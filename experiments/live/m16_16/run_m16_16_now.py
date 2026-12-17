"""m16_16 gates (artifacts/decisions/m16_16_plan.md section 2, deviations m16_16_deviations.md): current-time runs.

G1 prefix invariance (6 nodes x 12 cuts x GPM 2017 / synthetic rain with NaN), G2 default node unchanged (golden
fixtures of m13_1, rain given = GPM branch, NOW_REPLAY2017 = DEMO_I6 payloads, m16_12 live = batch on 3 presets),
G3 live = batch for current-time runs (synthetic Open-Meteo feed lagging 36 h, refetched every 30 min with revised
values, simulator restarted; and NOW_REPLAY2017), G4 clock alignment, G5 first-seen feed, G6 labels of the operator
app (tests/dashboard/test_ops_now.py + test_ops_app.py), G7 no regression (files outside the allowed list unchanged
since BASE in the m16_16 commits; pytest tests/), G8 real feed (--real-feed SOURCE: fetches once from the network;
Quynh's machine), G9 Docker (manual, --g9).

Writes results/m16_16/; --mirror copies JSON/MD to artifacts/results/m16_16/, the gate to artifacts/gates/, the report
to reports/. Sends nothing (dry-run worker, temp folders). Run from the repo root.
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

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[3]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from src.live import check, core, now, now_check, rainfeed  # noqa: E402
from src.live.store import Store  # noqa: E402

OUT, MIRROR, P = Path("results/m16_16"), Path("artifacts/results/m16_16"), "m16_16_"
BASE = "789b25d"
ALLOWED = {"src/iot/simulator/node.py", "src/live/core.py", "src/live/simulator.py", "src/live/__main__.py",
           "src/live/rainfeed.py", "src/live/now.py", "src/live/now_check.py", "src/dashboard/ops.py",
           "src/dashboard/views/live.py", "docker-compose.yml", ".env.example", "tests/dashboard/ops_check.py",
           "tests/dashboard/test_ops_now.py", "tests/live/test_now.py", "experiments/live/m16_16/run_m16_16_now.py",
           "artifacts/decisions/m16_16_plan.md", "artifacts/decisions/m16_16_deviations.md", "CLAUDE.md",
           "README.md", "docs/kien_truc.md", "dashboard/README.md"}
EQ_PRESETS = (core.DEMO, "FAULTS_I20", "MARKOV_I3")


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


def pytest(*args) -> dict:
    cmd = [sys.executable, "-X", "faulthandler", "-m", "pytest", *args, "-q", "-p", "no:cacheprovider"]
    t = time.perf_counter()
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=REPO)
    tail = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else ""
    failed = [ln.split(" ", 1)[1].split(" - ")[0] for ln in r.stdout.splitlines() if ln.startswith("FAILED ")]
    return {"returncode": r.returncode, "summary": tail, "failed": failed, "seconds": round(time.perf_counter() - t)}


# ----------------------------------------------------------------------------- gates
def g1() -> dict:
    r = now_check.g1()
    r["rows"].to_csv(path("g1_prefix_cases.csv"), index=False, lineterminator="\n")
    return {"status": r["status"], "observed": {k: v for k, v in r.items() if k not in ("rows", "status")}}


def g2(d: Path) -> dict:
    sys.path.insert(0, str(REPO / "tests" / "iot"))
    from m13_golden import load_fixtures, run_equivalence  # noqa: PLC0415  the m13_1 fixture check (tests/iot)
    PAR = load_fixtures()[2]
    rows = [int(PAR.index[(PAR["branch"] == "C") & (PAR["site"] == s)][0]) for s in
            ("YenBai_001", "LaiChau_001", "SonLa_001")] + [int(PAR.index[PAR["branch"] == "M"][0])]
    ge = run_equivalence(rows=rows)
    gold = {"returncode": 0 if ge["equal"].all() else 1,
            "summary": f"{int(ge['equal'].sum())}/{len(ge)} fields equal (NaN-aware), {int(ge['exact'].sum())} exact"}
    given = pytest("tests/live/test_now.py", "-k", "given_rain or replay_now_node or rain_mm_checked")
    eq = {}
    for p in EQ_PRESETS:
        st = Store(sqlite(d, f"eq_{p}.sqlite")).ensure_schema()
        r = check.drive(st, core.PRESETS[p]["params"], worker_kw={"log_path": d / "eq.jsonl", "env": {}})
        b = check.batch(core.PRESETS[p]["params"])
        eq[p] = {"bins_equal": check.compare(st, r["run_id"], b)["equal"],
                 "alerts_equal": check.compare_alerts(st, r["run_id"], b)["equal"]}
        st.close()
    ok = gold["returncode"] == 0 and given["returncode"] == 0 and all(v["bins_equal"] and v["alerts_equal"]
                                                                     for v in eq.values())
    return {"status": "PASS" if ok else "FAIL",
            "observed": {"golden": gold["summary"], "given_rain": given["summary"], "m16_12_equal": eq}}


def g3_g4_g5(d: Path) -> tuple:
    runs, clocks, feeds = {}, {}, {}
    for name, preset, days in (("openmeteo_lag36h", "NOW_OPENMETEO", 4.0), ("replay2017", "NOW_REPLAY2017", 2.0)):
        f = d / name
        f.mkdir()
        st = Store(sqlite(f, "live.sqlite")).ensure_schema()
        t = time.perf_counter()
        r = now_check.drive_now(st, f, preset=preset, days=days)
        b = now_check.batch_now(st, r["run_id"])
        eq, al = check.compare(st, r["run_id"], b), check.compare_alerts(st, r["run_id"], b)
        run = st.run(r["run_id"])
        runs[name] = {"preset": preset, "bins": eq, "alerts": al, "node_id": run["node_id"],
                      "rain_provenance": run["rain_provenance"], "t0_utc": str(run["t0_utc"]),
                      "backfill_bins": run["backfill_bins"], "last_bin": run["last_bin_emitted"],
                      "levels": st.states(r["run_id"])["level"].value_counts().to_dict(),
                      "seconds": round(time.perf_counter() - t, 1)}
        clocks[name] = now_check.clock_ok(r["clock"])
        r["clock"].to_csv(path(f"g4_clock_{name}.csv"), index=False, lineterminator="\n")
        feeds[name] = r["feed"]
        st.close()
    g3 = all(v["bins"]["equal"] and v["alerts"]["equal"] for v in runs.values())
    g4 = all(v["ok"] for v in clocks.values())
    fo = feeds["openmeteo_lag36h"]
    g5 = bool(fo and fo["values_first_seen"] and fo["unique_slots"])
    unit = pytest("tests/live/test_now.py", "-k", "merge_first_seen or to_bins or openmeteo_parse or waits_without")
    g5 = g5 and unit["returncode"] == 0
    return ({"status": "PASS" if g3 else "FAIL", "observed": runs},
            {"status": "PASS" if g4 else "FAIL", "observed": clocks},
            {"status": "PASS" if g5 else "FAIL", "observed": {"feed": feeds, "unit_tests": unit["summary"]}})


def g6() -> dict:
    r = pytest("tests/dashboard/test_ops_now.py", "tests/dashboard/test_ops_app.py")
    return {"status": "PASS" if r["returncode"] == 0 else "FAIL", "observed": r}


def g7(skip_tests: bool, known_failing: list) -> dict:
    own = sorted({f for f in git("log", "--no-merges", "--format=", "--name-only", "--grep=^m16_16", f"{BASE}..HEAD")
                  .splitlines() if f})
    dirty = [ln[3:] for ln in git("status", "--porcelain").splitlines() if ln and ln[3:] not in ALLOWED
             and not ln[3:].startswith(("results/", "reports/", "artifacts/results/m16_16", "artifacts/gates/m16_16"))]
    outside = [f for f in own if f not in ALLOWED]
    py = None if skip_tests else pytest("tests/", f"--junitxml={path('pytest.xml')}")
    unexpected = [f for f in (py or {}).get("failed", []) if f not in known_failing]
    ok = not outside and not dirty and (py is None or not unexpected)
    return {"status": "PASS" if ok else "FAIL",
            "observed": {"m16_16_files": own, "outside_allowed": outside, "uncommitted_outside_allowed": dirty,
                         "pytest": py if py else "skipped (--skip-tests)", "known_failing_accepted": known_failing,
                         "unexpected_failures": unexpected}}


def g8(source: str, days: float) -> dict:
    if not source:
        return {"status": "NOT_RUN", "observed": "needs the network (and an Earth Engine login for imerg_ee): "
                                                 "--real-feed imerg_ee on Quynh's machine"}
    try:
        m = rainfeed.update(source, days)
        df = rainfeed.load(source)
    except Exception as e:  # noqa: BLE001
        return {"status": "FAIL", "observed": {"source": source, "error": f"{type(e).__name__}: {e}"}}
    ok = len(df) > 0 and bool((df["mm_h"].dropna() >= 0).all()) and m["lag_h_at_write"] is not None \
        and m["lag_h_at_write"] <= 96
    return {"status": "PASS" if ok else "FAIL",
            "observed": {**m, "mm_h_max": float(df["mm_h"].max()) if len(df) else None,
                         "rain_total_mm_window": float(df["mm_h"].sum() * rainfeed.SOURCES[source]["step_min"] / 60)}}


# ----------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-tests", action="store_true", help="skip the full pytest run")
    ap.add_argument("--known-failing", nargs="*", default=[],
                    help="test ids already failing on main on this machine (m16_13 D8); listed in the result")
    ap.add_argument("--real-feed", default="", choices=["", "openmeteo", "imerg_ee", "gsmap_ee"],
                    help="G8: fetch this source once from the network into results/m16_16")
    ap.add_argument("--real-feed-days", type=float, default=35.0)
    ap.add_argument("--g9", choices=["PASS", "FAIL", "MANUAL_PENDING"], default="MANUAL_PENDING")
    ap.add_argument("--manual-note", default="")
    ap.add_argument("--mirror", action="store_true")
    a = ap.parse_args()
    os.chdir(REPO)
    OUT.mkdir(parents=True, exist_ok=True)
    head = git("rev-parse", "--short", "HEAD")
    gates = {}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:  # Windows: SQLite files may stay open
        d = Path(td)
        gates["G1"] = g1()
        gates["G2"] = g2(d)
        gates["G3"], gates["G4"], gates["G5"] = g3_g4_g5(d)
    gates["G6"] = g6()
    gates["G7"] = g7(a.skip_tests, a.known_failing)
    gates["G8"] = g8(a.real_feed, a.real_feed_days)
    gates["G9"] = {"status": a.g9, "observed": {"note": a.manual_note}, "by": "Quynh, manual (docker compose)"}
    core_g = ("G1", "G2", "G3", "G4", "G5", "G6", "G7")
    if any(gates[g]["status"] == "FAIL" for g in (*core_g, "G8", "G9")):
        overall = "M16_16_FAIL"
    elif a.skip_tests or any(gates[g]["status"] != "PASS" for g in core_g):
        overall = "M16_16_NOT_FINAL"
    elif gates["G8"]["status"] == "PASS" and a.g9 == "PASS":
        overall = "M16_16_PASS"
    else:
        overall = "M16_16_PARTIAL"
    env = {"commit": head, "base": BASE, "python": platform.python_version(), "platform": platform.platform(),
           **{k: metadata.version(k) for k in ("numpy", "pandas", "streamlit", "sqlalchemy", "pyarrow")},
           "database": "SQLite (temp files), test wall clock, AppTest; synthetic rain except G8"}
    write_json("environment.json", env)
    write_json("gate_result.json", {"milestone": "m16_16", "overall": overall, "commit": head, "gates": gates})
    write_text(path("report.md"), report(overall, gates, env))
    print(overall)
    for g, v in gates.items():
        print(f"  {g} {v['status']}")
    if a.mirror:
        MIRROR.mkdir(parents=True, exist_ok=True)
        for f in OUT.glob(P + "*"):
            if f.suffix in (".json", ".md", ".csv"):
                shutil.copy2(f, MIRROR / f.name)
        shutil.copy2(path("gate_result.json"), Path("artifacts") / "gates" / (P + "gate_result.json"))
        Path("reports").mkdir(exist_ok=True)
        shutil.copy2(path("report.md"), Path("reports") / "m16_16_report.md")
    return 0 if overall != "M16_16_FAIL" else 1


def report(overall, gates, env) -> str:
    def st(g):
        return gates[g]["status"]

    g1o, g3o, g4o = gates["G1"]["observed"], gates["G3"]["observed"], gates["G4"]["observed"]
    g8o = gates["G8"]["observed"]
    py = gates["G7"]["observed"]["pytest"]
    lines = [
        "# m16_16 report: chế độ chạy theo giờ hiện tại", "",
        f"Kết luận: **{overall}** · commit `{env['commit']}` (base `{env['base']}`) · plan "
        "`artifacts/decisions/m16_16_plan.md`, deviation `artifacts/decisions/m16_16_deviations.md`.", "",
        "| Gate | Kết quả | Quan sát |", "|---|---|---|",
        f"| G1 PREFIX_INVARIANCE | {st('G1')} | {g1o['n_equal']}/{g1o['n_cases']} trường hợp bằng nhau "
        f"({g1o['n_failed_inside_window']} có nút hỏng trong cửa sổ) |",
        f"| G2 DEFAULT_UNCHANGED | {st('G2')} | fixture vàng: {gates['G2']['observed']['golden']}; mưa cho sẵn: "
        f"{gates['G2']['observed']['given_rain']}; m16_12 live = batch: "
        + ", ".join(f"{p} {'=' if v['bins_equal'] and v['alerts_equal'] else '≠'}"
                    for p, v in gates['G2']['observed']['m16_12_equal'].items()) + " |",
        f"| G3 LIVE_EQUALS_BATCH_NOW | {st('G3')} | "
        + "; ".join(f"{k}: {v['bins']['n_live']} bin {'=' if v['bins']['equal'] else '≠'}, {v['alerts']['n_live']} sự "
                    f"kiện {'=' if v['alerts']['equal'] else '≠'}" for k, v in g3o.items()) + " |",
        f"| G4 CLOCK_ALIGNMENT | {st('G4')} | "
        + "; ".join(f"{k}: {v['n_ticks']} nhịp, trễ {v['lag_h']['min']:.1f}–{v['lag_h']['max']:.1f} giờ"
                    for k, v in g4o.items()) + " |",
        f"| G5 FEED_FIRST_SEEN | {st('G5')} | {gates['G5']['observed']['feed']['openmeteo_lag36h']}; "
        f"{gates['G5']['observed']['unit_tests']} |",
        f"| G6 LABELS | {st('G6')} | {gates['G6']['observed']['summary']} |",
        f"| G7 NO_REGRESSION | {st('G7')} | file ngoài danh sách: {len(gates['G7']['observed']['outside_allowed'])}; "
        "pytest: " + (py["summary"] if isinstance(py, dict) else py) + " |",
        f"| G8 REAL_FEED | {st('G8')} | " + (f"{g8o['source']}: {g8o['n_slots']} ô ({g8o['n_nan']} NaN), mốc "
                                           f"{g8o['front_utc']}, trễ {g8o['lag_h_at_write']} giờ"
                                           if isinstance(g8o, dict) and "n_slots" in g8o else str(g8o)) + " |",
        f"| G9 DOCKER | {st('G9')} | {gates['G9']['observed']['note'] or 'thủ công, máy Quynh'} |",
        "", "**Giới hạn**", "",
        "- Độ ẩm và độ nghiêng vẫn từ nút mô phỏng (SIMULATED_SENSOR); chỉ mưa là số liệu của ngày hiện tại.",
        "- Mưa Open-Meteo là số liệu mô hình thời tiết (WEATHER_MODEL), không phải đo; IMERG trễ khoảng 1,5–2,5 ngày.",
        "- Ngưỡng WSR, W1, W3 được đặt trên mưa GPM lịch sử: mức trên dữ liệu hôm nay chỉ minh họa, không được đánh "
        "giá (không tính phát hiện, lead, báo sai).",
        "- G1–G5 dùng mưa tổng hợp và đồng hồ thử, không qua mạng; G8, G9 chạy trên máy Quynh.",
        "- Prototype thử nghiệm, không phải hệ thống cảnh báo vận hành (invariant 5).", ""]
    return "\n".join(lines)


if __name__ == "__main__":
    sys.exit(main())
