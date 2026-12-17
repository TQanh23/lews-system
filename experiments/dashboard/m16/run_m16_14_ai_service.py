"""m16_14 gates (artifacts/decisions/m16_14_plan.md section 2): R7 as a separate AI service, shadow on the live node.

G1 model identity (real R7: SHA256, feature_names_in_, tau; /model over HTTP), G2 service = in-process on the m16_7
run (m14_7 run_rows -> POST /predict vs Models7.predict vs m16_7_series p, |d| <= 1e-12), G3 feature port (synthetic
series vs the m14_5 script, and the 5 measured nodes of the G2 run), G4 isolation (DEMO_I6 and FAULTS_I20: no AI /
service up / down / 500 / too slow -> live_state and live_alert equal; scores once per hour, catch-up), G5 domain and
separation (tests/ai/test_page_and_separation.py + OUT_OF_DOMAIN on every live row), G6 latency (1-row POST p95 <= 1 s),
G7 no regression (protected files of m16_12 and m16_13 unchanged since BASE except the new migration 006; pytest
tests/; m16_12 live = batch on 3 presets), G8 docker (manual, --g8).

--stub: a stand-in model (cloud; no real R7): G1, G2 and G3b are NOT_RUN and the label is at best M16_14_NOT_FINAL.
Writes results/m16_14/; --mirror copies JSON/MD to artifacts/results/m16_14/, the gate to artifacts/gates/, the report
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

from src.ai import features as fx  # noqa: E402
from src.ai import model as mdl  # noqa: E402
from src.ai import shadow as sh  # noqa: E402
from src.ai.client import Client  # noqa: E402
from src.ai.service import create_app  # noqa: E402
from src.live import check, core  # noqa: E402
from src.live.store import Store  # noqa: E402
from tests.ai import ai_check  # noqa: E402

OUT, MIRROR, P = Path("results/m16_14"), Path("artifacts/results/m16_14"), "m16_14_"
BASE = "371b7eb"
PROTECTED = sorted(set(
    # m16_12 gate
    ["src/iot", "src/temporal", "src/fusion", "src/notify", "config/warning_config.yaml", "config/notify_config.yaml",
     "config/simulator_v1.yaml", "db/migrations/001_init.sql", "db/migrations/002_views.sql",
     "db/migrations/003_mv_node_part.sql", "db/migrations/004_model_score.sql", "src/dashboard/data.py",
     "src/dashboard/charts.py", "src/dashboard/ui.py", "src/dashboard/repository.py", "src/dashboard/sim_runner.py",
     "src/dashboard/views/map.py", "src/dashboard/views/node.py", "src/dashboard/views/replay.py",
     "src/dashboard/views/about.py", "src/dashboard/views/simulate.py", "artifacts/results/m16_1",
     "artifacts/results/m16_5", "artifacts/results/m16_7", "src/db"]
    # m16_13 gate
    + ["src/live/core.py", "src/live/worker.py", "src/live/clock.py", "src/live/check.py", "db/migrations", "config",
       "src/dashboard/maplayers.py", "artifacts/results/m16_11", "artifacts/results/lsa2_8"]
    # m16_14 plan section 0: the live store (PR #7) and the operator app
    + ["src/live/store.py", "src/live/simulator.py", "src/dashboard/ops.py", "src/dashboard/ops_app.py",
       "src/dashboard/ops_views", "artifacts/results/m14_7", "artifacts/results/m14_8"]))
ALLOWED_NEW = {"db/migrations/006_ai_score.sql"}
M16_7_RUN, M16_7_NODE = "TT_ROSETTA3_Ks1_B2p_150_ET0_2025", 0
PRESETS = (core.DEMO, "FAULTS_I20")
EQ_PRESETS = (core.DEMO, "FAULTS_I20", "MARKOV_I3")
TOL = 1e-12  # m16_7 D10: R7 was saved with n_jobs=-1 -> predict_proba may differ in the last bits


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


# ----------------------------------------------------------------------------- G1, G2, G3b (real model)
def g1(bundle, url) -> dict:
    man = json.loads(Path(mdl.MANIFEST).read_text(encoding="utf-8"))
    sel = json.loads(Path(mdl.SELECTED).read_text(encoding="utf-8"))
    card = Client(url).model()
    obs = {"files": bundle.files, "manifest_files": man["models"]["R7"]["files"],
           "manifest_sha256": bundle.manifest_sha256, "n_features": len(bundle.features),
           "feature_names_equal_manifest": all(list(m.feature_names_in_) == man["training_table"]["predictor_columns"]
                                               for m in bundle.models),
           "features_equal_m14_5": bundle.features == fx.FEATURES, "tau": bundle.tau,
           "tau_selected": sel["Q14_7a"]["R7"]["tau"], "http_model_card_equal": card["model_sha256"] ==
           bundle.model_sha256 and card["features"] == bundle.features and card["tau"] == bundle.tau}
    ok = (obs["feature_names_equal_manifest"] and obs["features_equal_m14_5"] and obs["tau"] == obs["tau_selected"]
          and [f["sha256"] for f in bundle.files] == [f["sha256"] for f in obs["manifest_files"]]
          and obs["http_model_card_equal"] and obs["n_features"] == 21)
    return {"status": "PASS" if ok else "FAIL", "observed": obs}


def m14_7_nodes():
    """The m16_7 run of m14_7 (plan G2): node rows of run_rows (noiseless + 5 measured) and its hourly rain."""
    from src.dashboard import sim_runner as sr
    m7, ctx = sr.hydrus_modules(), sr.hydrus_context()
    runs = sr.hydrus_runs()
    t = runs[runs["name"] == M16_7_RUN].iloc[0].to_dict()
    o = m7.obs_of(t["split"], [t["name"]])[t["name"]]
    nodes = m7.M5.run_rows(t, o, ctx, m7.K_NODES, noiseless=True)[0]
    rain_h, r72 = m7.M5.run_rain(t, len(o), ctx)
    return m7, nodes, rain_h, r72


def g2_g3b(url) -> tuple:
    m7, nodes, rain_h, r72 = m14_7_nodes()
    # G3b: the port on the 5 measured nodes
    port = {}
    for s in nodes:
        if s["mode"] != "measured":
            continue
        got = fx.node_features(s["X"], rain_h, r72)
        port[int(s["k"])] = bool(np.array_equal(got.to_numpy(), s["F"][fx.FEATURES].to_numpy(), equal_nan=True)
                                 and list(got.columns) == fx.FEATURES)
    g3b = {"status": "PASS" if len(port) == m7.K_NODES and all(port.values()) else "FAIL", "observed": port}
    # G2: service vs in-process vs the m16_7 pack
    s = next(s for s in nodes if s["mode"] == "measured" and s["k"] == M16_7_NODE)
    F = s["F"]
    c = Client(url, timeout=300)
    parts = [c.predict(F.iloc[i:i + 5000], mdl.IN_DOMAIN_SOURCE) for i in range(0, len(F), 5000)]  # MAX_ROWS
    r = {**parts[0], "p": [x for q in parts for x in q["p"]], "alarm": [x for q in parts for x in q["alarm"]]}
    p_svc = np.asarray(r["p"], dtype=np.float64)
    p_in = m7.Models7(new=True, h5=False).predict(F, ["R7"])["R7"]
    ser = pd.read_parquet(REPO / "artifacts" / "results" / "m16_7" / "m16_7_series.parquet")
    p_pack = ser["p"].dropna().to_numpy(np.float64)
    n = min(len(p_svc), len(p_pack))
    d_in = float(np.max(np.abs(p_svc - p_in)))
    d_pack = float(np.max(np.abs(p_svc[:n] - p_pack[:n]))) if n else None
    a_svc = np.asarray(r["alarm"], bool)
    obs = {"run": M16_7_RUN, "node_k": M16_7_NODE, "hours": int(len(p_svc)), "pack_hours": int(len(p_pack)),
           "max_abs_diff_inprocess": d_in, "max_abs_diff_pack": d_pack, "tol": TOL,
           "alarms_equal_inprocess": bool(np.array_equal(a_svc, p_in >= r["tau"])),
           "alarms_equal_pack": bool(np.array_equal(a_svc[:n], ser["r7_alarm"][ser["p"].notna()].to_numpy(bool)[:n])),
           "domain": r["domain"], "n_alarm_hours": int(a_svc.sum())}
    ok = (d_in <= TOL and d_pack is not None and d_pack <= TOL and len(p_svc) == len(p_pack)
          and obs["alarms_equal_inprocess"] and obs["alarms_equal_pack"] and r["domain"] == mdl.DOMAIN_IN)
    return {"status": "PASS" if ok else "FAIL", "observed": obs}, g3b


# ----------------------------------------------------------------------------- G3a (synthetic, any machine)
def g3a() -> dict:
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/ai/test_features.py"],
                       capture_output=True, text=True, cwd=REPO)
    tail = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[-300:]
    return {"status": "PASS" if r.returncode == 0 and "skipped" not in tail else "FAIL", "observed": tail}


# ----------------------------------------------------------------------------- G4 isolation
def g4(d: Path, app_factory) -> dict:
    out = {}
    for preset in PRESETS:
        params = core.PRESETS[preset]["params"]
        res = {}
        st0 = sh.ensure_schema(Store(sqlite(d, f"{preset}_none.sqlite")))
        r0 = ai_check.drive(st0, params, worker_kw={"log_path": d / f"{preset}_none.jsonl", "env": {}})
        base = ai_check.frames(st0, r0["run_id"])
        n_hours = (int(st0.run(r0["run_id"])["last_bin_emitted"]) + 1) // 6
        for mode in ("up", "down", "500", "slow"):
            st = sh.ensure_schema(Store(sqlite(d, f"{preset}_{mode}.sqlite")))
            srv, port, broken = None, None, None
            if mode == "up":
                srv = ai_check.serve(app_factory())
                url = srv.url
            elif mode == "down":
                port = ai_check.free_port()
                url = f"http://127.0.0.1:{port}"
            else:
                broken, url = ai_check.broken_server(mode)
            shadow = sh.Shadow(st, Client(url, timeout=0.5 if mode == "slow" else 30), log=lambda *_: None)
            t = time.perf_counter()
            r = ai_check.drive(st, params, shadow=shadow, worker_kw={"log_path": d / f"{preset}_{mode}.jsonl", "env": {}},
                               step_bins=(20, 400) if mode in ("up", "down") else (200, 800))
            secs = round(time.perf_counter() - t, 1)
            eq = ai_check.frames_equal(ai_check.frames(st, r["run_id"]), base)
            if mode != "up":
                eq["step_bins_note"] = "larger wall steps than the baseline: the chain does not depend on them (G1 m16_12)"
            n_during = len(sh.scores(st, r["run_id"]))
            hb = str(st.services().set_index("service").loc["ai_shadow", "detail"])
            caught = None
            if mode == "down":  # the service comes back on the same port: every hour scored once
                srv = ai_check.serve(app_factory(), port=port)
                shadow.step()
                shadow.step()
                sc = sh.scores(st, r["run_id"])
                caught = {"n": len(sc), "duplicates": int(sc["hour_k"].duplicated().sum())}
            if srv:
                if mode == "up":
                    shadow.step()
                srv.stop()
            if broken:
                broken.shutdown()
            sc = sh.scores(st, r["run_id"])
            res[mode] = {"chain_equal": eq["equal"], "compare": eq, "scores_during_run": n_during,
                         "scores_end": len(sc), "hours": n_hours, "heartbeat": hb[:120], "seconds": secs,
                         "caught_up": caught, "domains": sorted(set(sc["domain"])) if len(sc) else []}
            if mode == "up":
                ok_scores = len(sc) == n_hours and hb.startswith("AI_OK")
            elif mode == "down":
                ok_scores = (n_during == 0 and hb.startswith("AI_DOWN") and caught["n"] == n_hours
                             and caught["duplicates"] == 0)
            else:
                ok_scores = n_during == 0 and hb.startswith("AI_DOWN")
            res[mode]["ok"] = bool(eq["equal"] and ok_scores)
        out[preset] = res
    ok = all(v["ok"] for r in out.values() for v in r.values())
    return {"status": "PASS" if ok else "FAIL", "observed": out}


# ----------------------------------------------------------------------------- G5, G6, G7
def g5(g4_obs) -> dict:
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
                        "tests/ai/test_page_and_separation.py"], capture_output=True, text=True, cwd=REPO)
    tail = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[-300:]
    doms = {f"{p}:{m}": v["domains"] for p, res in g4_obs.items() for m, v in res.items() if v["domains"]}
    ok = r.returncode == 0 and doms and all(d == [mdl.DOMAIN_OUT] for d in doms.values())
    return {"status": "PASS" if ok else "FAIL", "observed": {"pytest": tail, "live_domains": doms}}


def g6(url) -> dict:
    rng = np.random.default_rng(17)
    F = pd.DataFrame(rng.normal(25, 3, size=(1, 21)), columns=fx.FEATURES).astype(np.float32)
    c = Client(url, timeout=30)
    c.predict(F, "warm-up")
    ts = []
    for _ in range(200):
        t = time.perf_counter()
        c.predict(F, sh.LIVE_SOURCE)
        ts.append(time.perf_counter() - t)
    q = {k: round(float(np.percentile(ts, v)) * 1000, 2) for k, v in (("median_ms", 50), ("p95_ms", 95), ("max_ms", 100))}
    return {"status": "PASS" if q["p95_ms"] <= 1000 else "FAIL", "observed": {**q, "n": 200, "rows": 1,
                                                                             "machine": platform.platform()}}


def pytest_all() -> dict:
    cmd = [sys.executable, "-X", "faulthandler", "-m", "pytest", "tests/", "-q", "-p", "no:cacheprovider",
           f"--junitxml={path('pytest.xml')}"]
    t = time.perf_counter()
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=REPO)
    tail = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else ""
    failed = [ln.split(" ", 1)[1].split(" - ")[0] for ln in r.stdout.splitlines() if ln.startswith("FAILED ")]
    return {"returncode": r.returncode, "summary": tail, "failed": failed, "seconds": round(time.perf_counter() - t)}


def g7(d: Path, skip_tests: bool, known_failing: list) -> dict:
    # D4: only the files of the m16_14 commits (subject "m16_14..."); main moved after BASE (#7, #8 merged)
    diff = sorted({f for f in git("log", "--no-merges", "--format=", "--name-only", "--grep=^m16_14", f"{BASE}..HEAD",
                                  "--", *PROTECTED).splitlines() if f})
    dirty = [ln for ln in git("status", "--porcelain", "--", *PROTECTED).splitlines() if ln]
    changed = [f for f in diff if f not in ALLOWED_NEW]
    eq = {}
    for p in EQ_PRESETS:
        st = Store(sqlite(d, f"eq_{p}.sqlite")).ensure_schema()
        r = check.drive(st, core.PRESETS[p]["params"], worker_kw={"log_path": d / "eq.jsonl", "env": {}})
        b = check.batch(core.PRESETS[p]["params"])
        eq[p] = {"bins_equal": check.compare(st, r["run_id"], b)["equal"],
                 "alerts_equal": check.compare_alerts(st, r["run_id"], b)["equal"]}
    py = None if skip_tests else pytest_all()
    unexpected = [f for f in (py or {}).get("failed", []) if f not in known_failing]
    ok = (not changed and not dirty and all(v["bins_equal"] and v["alerts_equal"] for v in eq.values())
          and (py is None or not unexpected))
    return {"status": "PASS" if ok else "FAIL",
            "observed": {"protected_changed_vs_base": changed, "allowed_new": sorted(set(diff) & ALLOWED_NEW),
                         "protected_uncommitted": dirty, "m16_12_equal": eq,
                         "pytest": py if py else "skipped (--skip-tests)", "known_failing_accepted": known_failing,
                         "unexpected_failures": unexpected}}


# ----------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stub", action="store_true", help="stand-in model (no real R7 here): G1, G2, G3b NOT_RUN")
    ap.add_argument("--skip-tests", action="store_true", help="skip the full pytest run (label NOT_FINAL)")
    ap.add_argument("--known-failing", nargs="*", default=[],
                    help="test ids already failing on main on this machine (m16_13 D8); listed in the result")
    ap.add_argument("--g8", choices=["PASS", "FAIL", "MANUAL_PENDING"], default="MANUAL_PENDING")
    ap.add_argument("--manual-note", default="")
    ap.add_argument("--mirror", action="store_true")
    a = ap.parse_args()
    os.chdir(REPO)
    OUT.mkdir(parents=True, exist_ok=True)
    head = git("rev-parse", "--short", "HEAD")
    gates = {}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:  # Windows: SQLite files may stay open
        d = Path(td)
        if a.stub:
            sys.path.insert(0, str(REPO))
            from tests.ai.conftest import make_stub
            paths = make_stub(d / "stub")
            factory = lambda: create_app(lambda: mdl.load(**paths))  # noqa: E731
        else:
            factory = create_app
        t = time.perf_counter()
        srv = ai_check.serve(factory())
        load_s = round(time.perf_counter() - t, 2)
        try:
            health = Client(srv.url).health()
            if a.stub:
                for g in ("G1", "G2", "G3b"):
                    gates[g] = {"status": "NOT_RUN", "observed": "stand-in model (--stub); runs on Quynh's machine"}
            else:
                gates["G1"] = g1(mdl.load(), srv.url)
                gates["G2"], gates["G3b"] = g2_g3b(srv.url)
            gates["G3a"] = g3a()
            gates["G6"] = g6(srv.url)
        finally:
            srv.stop()
        gates["G4"] = g4(d, factory)
        gates["G5"] = g5(gates["G4"]["observed"])
        gates["G7"] = g7(d, a.skip_tests, a.known_failing)
    gates["G8"] = {"status": a.g8, "observed": {"note": a.manual_note}, "by": "Quynh, manual (docker compose)"}
    core_g = ("G1", "G2", "G3a", "G3b", "G4", "G5", "G6", "G7")
    if any(gates[g]["status"] == "FAIL" for g in core_g) or a.g8 == "FAIL":
        overall = "M16_14_FAIL"
    elif a.stub or a.skip_tests or any(gates[g]["status"] != "PASS" for g in core_g):
        overall = "M16_14_NOT_FINAL"
    else:
        overall = "M16_14_PASS" if a.g8 == "PASS" else "M16_14_PARTIAL"
    env = {"commit": head, "base": BASE, "python": platform.python_version(), "platform": platform.platform(),
           "model": "stand-in (--stub)" if a.stub else "R7 of m14_7 (results/m14_7/models)",
           "service_start_s": load_s, "health": health,
           **{k: metadata.version(k) for k in ("scikit-learn", "joblib", "fastapi", "uvicorn", "numpy", "pandas",
                                               "streamlit", "sqlalchemy")},
           "database": "SQLite (temp files), AppTest, uvicorn on 127.0.0.1"}
    write_json("environment.json", env)
    write_json("gate_result.json", {"milestone": "m16_14", "overall": overall, "commit": head, "gates": gates})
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
        shutil.copy2(path("report.md"), Path("reports") / "m16_14_report.md")
    return 0 if overall != "M16_14_FAIL" else 1


def report(overall, gates, env) -> str:
    def st(g):
        return gates[g]["status"]

    g4o = gates["G4"]["observed"]
    g4_line = "; ".join(f"{p}: " + ", ".join(f"{m} {'=' if v['chain_equal'] else '≠'} ({v['scores_end']}/{v['hours']} giờ)"
                                              for m, v in r.items()) for p, r in g4o.items())
    g2 = gates["G2"]["observed"]
    g2_line = (f"{g2['hours']} giờ, |Δ| trong tiến trình {g2['max_abs_diff_inprocess']:.1e}, so gói m16_7 "
               f"{g2['max_abs_diff_pack']:.1e}" if isinstance(g2, dict) else g2)
    py = gates["G7"]["observed"]["pytest"]
    lines = [
        "# m16_14 report: R7 tách thành service AI riêng, chạy song song trên nút trực tiếp", "",
        f"Kết luận: **{overall}** · commit `{env['commit']}` (base `{env['base']}`) · mô hình: {env['model']} · plan "
        "`artifacts/decisions/m16_14_plan.md`, deviation `artifacts/decisions/m16_14_deviations.md`.", "",
        "| Gate | Kết quả | Quan sát |", "|---|---|---|",
        f"| G1 MODEL_IDENTITY | {st('G1')} | " + (f"SHA256 file = manifest, 21 tên đặc trưng khớp, τ = "
                                               f"{gates['G1']['observed']['tau']}" if st('G1') != "NOT_RUN"
                                               else "chưa chạy (mô hình giả)") + " |",
        f"| G2 SERVICE_EQUALS_INPROCESS | {st('G2')} | {g2_line} |",
        f"| G3 FEATURE_PORT | {st('G3a')} / {st('G3b')} | tổng hợp: {gates['G3a']['observed']}; 5 nút m14_7: "
        f"{gates['G3b']['observed']} |",
        f"| G4 ISOLATION | {st('G4')} | {g4_line} |",
        f"| G5 DOMAIN_AND_SEPARATION | {st('G5')} | {gates['G5']['observed']['pytest']}; miền: "
        + ", ".join(sorted({d for v in gates['G5']['observed']['live_domains'].values() for d in v})) + " |",
        f"| G6 LATENCY | {st('G6')} | 1 dòng qua HTTP: trung vị {gates['G6']['observed']['median_ms']} ms, p95 "
        f"{gates['G6']['observed']['p95_ms']} ms |",
        f"| G7 NO_REGRESSION | {st('G7')} | file bảo vệ đổi: {len(gates['G7']['observed']['protected_changed_vs_base'])}"
        f" (mới được phép: {', '.join(gates['G7']['observed']['allowed_new']) or '–'}); m16_12 live = batch: "
        + ", ".join(f"{p} {'=' if v['bins_equal'] and v['alerts_equal'] else '≠'}"
                    for p, v in gates['G7']['observed']['m16_12_equal'].items())
        + "; pytest: " + (py["summary"] if isinstance(py, dict) else py) + " |",
        f"| G8 DOCKER | {st('G8')} | {gates['G8']['observed']['note'] or 'thủ công, máy Quynh'} |",
        "", "**Giới hạn**", "",
        "- Nút trực tiếp (bể chứa m13_1, mưa GPM/Markov, giá trị payload 0,1 %) nằm ngoài miền huấn luyện của R7: điểm "
        "R7 trên nút này chỉ minh họa kiến trúc, không được đánh giá và không tính lead, phát hiện hay báo sai.",
        "- R7 không đi vào mức, `live_state`, `live_alert` hay thông báo; WSR là luật quyết định.",
        "- G4 chạy trên SQLite với đồng hồ thử, không qua Docker; G8 kiểm tra Docker thủ công.",
        "- Prototype thử nghiệm trên dữ liệu mô phỏng, không phải hệ thống cảnh báo vận hành (invariant 5).", ""]
    return "\n".join(lines)


if __name__ == "__main__":
    sys.exit(main())
