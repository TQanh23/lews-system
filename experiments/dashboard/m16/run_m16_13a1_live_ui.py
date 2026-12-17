"""m16_13 A1 gates (artifacts/decisions/m16_13_a1_plan.md section 2): "cập nhật liên tục" indicators of the operator app.

Run from the repo root:  python experiments/dashboard/m16/run_m16_13a1_live_ui.py [--mirror]
A1-G1..G3: tests/dashboard/test_ops_a1.py (JUnit), mapped by test name. A1-G4: the m16_13 gate G1-G6 rerun into
results/m16_13a1/m16_13_rerun/ (results/m16_13/ is not touched) and pytest tests/dashboard + tests/live.
Writes results/m16_13a1/; --mirror copies the gate result and report to artifacts/results/m16_13a1/, artifacts/gates/
and reports/. Sends nothing.
"""
import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

P = "m16_13a1_"
OUT = Path("results") / "m16_13a1"
MIRROR = Path("artifacts") / "results" / "m16_13a1"
GATES = {"A1-G1": "test_a1_g1_", "A1-G2": "test_a1_g2_", "A1-G3": "test_a1_g3_"}


def path(name):
    return OUT / (P + name)


def write_text(p, text):
    Path(p).write_text(text, encoding="utf-8", newline="\n")


def git(*a):
    return subprocess.run(["git", *a], capture_output=True, text=True).stdout.strip()


def pytest(args, junit) -> dict:
    r = subprocess.run([sys.executable, "-X", "faulthandler", "-m", "pytest", *args, "-q", "-p", "no:cacheprovider",
                        f"--junitxml={junit}"], capture_output=True, text=True)
    cases = []
    if Path(junit).exists():
        for tc in ET.parse(junit).getroot().iter("testcase"):
            bad = tc.find("failure") is not None or tc.find("error") is not None
            cases.append({"name": tc.get("name"), "ok": not bad and tc.find("skipped") is None,
                          "skipped": tc.find("skipped") is not None})
    tail = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else ""
    return {"returncode": r.returncode, "summary": tail, "cases": cases}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mirror", action="store_true")
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    head = git("rev-parse", "--short", "HEAD")
    t = pytest(["tests/dashboard/test_ops_a1.py"], path("pytest_a1.xml"))
    gates = {}
    for g, prefix in GATES.items():
        cs = [c for c in t["cases"] if c["name"].startswith(prefix)]
        gates[g] = {"status": "PASS" if cs and all(c["ok"] for c in cs) else "FAIL",
                    "observed": {"tests": cs}}
    rerun = OUT / "m16_13_rerun"
    r = subprocess.run([sys.executable, "experiments/dashboard/m16/run_m16_13_ops.py", "--skip-tests", "--out",
                        str(rerun)], capture_output=True, text=True)
    g13 = json.loads((rerun / "m16_13_gate_result.json").read_text(encoding="utf-8"))["gates"] \
        if (rerun / "m16_13_gate_result.json").exists() else {}
    core = {g: g13.get(g, {}).get("status", "MISSING") for g in ("G1", "G2", "G3", "G4", "G5", "G6")}
    env = json.loads((rerun / "m16_13_environment.json").read_text(encoding="utf-8")) \
        if (rerun / "m16_13_environment.json").exists() else {}
    suite = pytest(["tests/dashboard", "tests/live"], path("pytest_dashboard_live.xml"))
    failed = [c["name"] for c in suite["cases"] if not c["ok"] and not c["skipped"]]
    known = {"test_districts_match_lsa2_8_summary"}  # m16_13 D8, fixed on main by m16_11 D3 (PR #6)
    ok4 = all(v == "PASS" for v in core.values()) and not [f for f in failed if f not in known]
    gates["A1-G4"] = {"status": "PASS" if ok4 else "FAIL",
                      "observed": {"m16_13_gates": core, "m16_13_returncode": r.returncode,
                                   "open_files_at_temp_cleanup": env.get("open_files_at_temp_cleanup"),
                                   "pytest_dashboard_live": suite["summary"], "failed": failed}}
    overall = "M16_13_A1_PASS" if all(v["status"] == "PASS" for v in gates.values()) else "M16_13_A1_FAIL"
    res = {"milestone": "m16_13_a1", "overall": overall, "commit": head, "python": platform.python_version(),
           "platform": platform.platform(), "gates": gates}
    write_text(path("gate_result.json"), json.dumps(res, indent=2, ensure_ascii=False) + "\n")
    rows = "\n".join(f"| {g} | {v['status']} |" for g, v in gates.items())
    write_text(path("report.md"), "\n".join([
        "# m16_13 A1 report: chỉ báo cập nhật liên tục trên app vận hành", "",
        f"Kết luận: **{overall}** · commit `{head}` · plan `artifacts/decisions/m16_13_a1_plan.md`.", "",
        "| Gate | Kết quả |", "|---|---|", rows, "",
        f"A1-G4: m16_13 G1–G6 {core}; pytest tests/dashboard + tests/live: {suite['summary']}; file còn mở khi xoá "
        f"thư mục tạm: {env.get('open_files_at_temp_cleanup')}.", "",
        "**Giới hạn**", "",
        "- Kiểm bằng AppTest trên SQLite, không qua trình duyệt; hiệu ứng chấm nhấp nháy và thông báo nổi xem trên "
        "trình duyệt khi demo.",
        "- \"Cập nhật liên tục\" là dữ liệu nút mô phỏng phát tua nhanh, không phải giờ thật ngoài hiện trường.", ""]))
    print(overall)
    for g, v in gates.items():
        print(f"  {g} {v['status']}")
    if a.mirror:
        MIRROR.mkdir(parents=True, exist_ok=True)
        for n in ("gate_result.json", "report.md"):
            shutil.copy2(path(n), MIRROR / (P + n))
        shutil.copy2(path("gate_result.json"), Path("artifacts") / "gates" / (P + "gate_result.json"))
        Path("reports").mkdir(exist_ok=True)
        shutil.copy2(path("report.md"), Path("reports") / "m16_13a1_report.md")
    return 0 if overall.endswith("PASS") else 1


if __name__ == "__main__":
    sys.path.insert(0, os.getcwd())
    sys.exit(main())
