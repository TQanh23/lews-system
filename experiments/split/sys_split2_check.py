"""sys_split2 gates G1, G2, G5, G6 (artifacts/decisions/sys_split2_plan.md section 3). Run from the lews-system repo:
    python experiments/split/sys_split2_check.py <lews-app checkout> <lews-system checkout at tag pre-split-2026-12-17>
G1: every .py of lews-app with an origin at the tag equals rewrite(origin) (sys_split2_build.RULES), except the files in
EDITED (hand edits of plan 2.3-2.6 and deviations D1-D5, listed with their reason). G2: no import of src / experiments /
lews_ui from backend, no string path into artifacts/ or satelite_data/ outside docstrings and comments. G5: lews-app
lews.engine.batch.run_states(p) == tag src.dashboard.sim_runner.run_simulation(p)["states"] cell for cell (NaN == NaN)
for every non-"now" preset of lews.live.core.PRESETS. G6: every file of backend/packs/ equals its origin byte for byte.
Writes sys_split2_gate_result.json next to this script's --out (default: results/sys_split2/).
G1, G2 and G6 read the committed files (git ls-files + git cat-file at HEAD) of both checkouts, not the working trees
(local gate 2026-12-18, deviations D2/D3): a .venv inside the checkout is not scanned, and core.autocrlf cannot turn
the LF blobs of the tag into CRLF files. Uncommitted changes are therefore not checked; the result records whether
either working tree was dirty. G5 imports both working trees (the CSV readers normalise line endings via sha256_lf).
"""
import ast
import difflib
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sys_split2_build as B  # noqa: E402

NEW = {"backend/lews/engine/batch.py": "plan 2.4: run_states, lines of sim_runner.run_simulation copied (G5)",
       "backend/lews/packs/__init__.py": "new package docstring"}
EDITED = {
    "backend/lews/iot/simulator/params.py": "D1: CONFIG_PATH anchored on backend/ (REPO)",
    "backend/lews/iot/ingestion/contract_v2.py": "D1: CONTRACT_PATH, REGISTRY_PATH anchored on backend/",
    "backend/lews/iot/simulator/node.py": "D1: SCENARIOS_PATH next to node.py",
    "backend/lews/iot/simulator/rain.py": "D1: GPM paths of simulator_v1.yaml read relative to backend/",
    "backend/lews/packs/data.py": "D2: m16_11 static PNG prefix src/dashboard/static/ -> frontend/lews_ui/static/",
    "backend/lews/live/check.py": "D3: batch() = lews.engine.batch.run_states (sim_runner is dev)",
    "backend/lews/live/core.py": "D3: comment naming the old module",
    "backend/lews/live/__main__.py": "plan 2.5: `up` starts the operator app from frontend/, no --dev",
    "frontend/lews_ui/ops_app.py": "plan 2.5: sys.path gets backend/ and frontend/; docstring",
    "frontend/lews_ui/ops_views/about.py": "plan 2.5: source paths shown on the about page (backend/...)",
    "backend/tests/architecture/test_layers.py": "plan 2.6: layers of lews + lews_ui, backend never imports frontend",
    "frontend/tests/ops_check.py": "plan 2.6: paths of frontend/lews_ui; dev app constants removed",
    "frontend/tests/test_ops_app.py": "plan 2.6: dev app pages assertion removed (dev app stays in lews-system)",
    "backend/tests/packs/test_data.py": "D4: test_limits_are_verbatim stays in lews-system (dev about page)",
    "backend/tests/db/test_schema.py": "D5: CLAUDE.md read from the repo root (ROOT is backend/)",
}


def origin_of(rel: str):
    for src, dst in B.MOVES:
        if rel == dst or rel.startswith(dst + "/"):
            return src + rel[len(dst):]
    return None


def _git(repo: Path, *args) -> bytes:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, check=True).stdout


def tracked(repo: Path) -> set:
    """Paths committed at HEAD (posix, relative to the repo root)."""
    return {x.decode("utf-8") for x in _git(repo, "ls-tree", "-r", "-z", "--name-only", "HEAD").split(b"\0") if x}


def blob(repo: Path, rel: str) -> bytes:
    """Bytes of rel as committed at HEAD (no checkout filter, so no CRLF conversion)."""
    return _git(repo, "cat-file", "blob", f"HEAD:{rel}")


def text(repo: Path, rel: str) -> str:
    return blob(repo, rel).decode("utf-8")


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def g1(app: Path, tag: Path) -> dict:
    equal, edited, bad = [], {}, []
    at_tag = tracked(tag)
    for rel in sorted(r for r in tracked(app) if r.endswith(".py")):
        if rel in NEW:
            continue
        o = origin_of(rel)
        if o is None or o not in at_tag:
            bad.append(f"{rel}: no origin at the tag")
            continue
        want = B.rewrite(text(tag, o))
        got = text(app, rel)
        if want == got:
            equal.append(rel)
            if rel in EDITED:
                bad.append(f"{rel}: listed in EDITED but equal")
            continue
        d = [x for x in difflib.unified_diff(want.splitlines(), got.splitlines(), lineterm="", n=0)
             if x[:1] in "+-" and not x.startswith(("+++", "---"))]
        if rel in EDITED:
            edited[rel] = {"reason": EDITED[rel], "changed_lines": len(d)}
        else:
            bad.append(f"{rel}: differs from rewrite(origin) ({len(d)} lines) and is not in EDITED")
    missing = [r for r in EDITED if r not in edited and r not in equal]
    bad += [f"{r}: in EDITED but missing" for r in missing]
    return {"pass": not bad, "n_equal": len(equal), "edited": edited, "new": NEW, "problems": bad}


def _docstring_ids(tree):
    out = set()
    for n in ast.walk(tree):
        if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.body \
                and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant):
            out.add(id(n.body[0].value))
    return out


def g2(app: Path) -> dict:
    bad = []
    for rel in sorted(r for r in tracked(app) if r.endswith(".py") and r.startswith(("backend/", "frontend/"))):
        tree = ast.parse(text(app, rel))
        docs = _docstring_ids(tree)
        for n in ast.walk(tree):
            names = ([a.name for a in n.names] if isinstance(n, ast.Import)
                     else [n.module or ""] if isinstance(n, ast.ImportFrom) and n.level == 0 else [])
            for m in names:
                top = m.split(".")[0]
                if top in ("src", "experiments") or (rel.startswith("backend/") and top == "lews_ui"):
                    bad.append(f"{rel}:{n.lineno} imports {m}")
            if rel.startswith("backend/tests/architecture/"):  # names the banned packages on purpose
                continue
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs:
                v = n.value
                if v in ("artifacts", "satelite_data", "experiments") or v.startswith(("artifacts/", "satelite_data/",
                                                                                       "experiments/")):
                    bad.append(f"{rel}:{n.lineno} path string {v[:60]!r}")
    return {"pass": not bad, "problems": bad}


def g5(app: Path, tag: Path) -> dict:
    code = r'''
import json, sys
import numpy as np, pandas as pd
sys.path[:0] = [sys.argv[1] + "/backend", sys.argv[2]]
from lews.live import core
from lews.engine import batch
from src.dashboard import sim_runner
out = {}
for name, p in core.PRESETS.items():
    if p.get("mode") == "now":
        out[name] = "skipped: mode now (no batch counterpart)"
        continue
    a = batch.run_states(p)
    b = sim_runner.run_simulation(p)["states"]
    cols_a, cols_b = list(a.columns), list(b.columns)
    bad = [] if cols_a == cols_b and len(a) == len(b) else ["shape/columns"]
    if not bad:
        for c in cols_a:
            x, y = a[c].reset_index(drop=True), b[c].reset_index(drop=True)
            same = (x.isna() & y.isna()) | (x == y)
            if not bool(same.all()):
                bad.append(f"{c}: {int((~same).sum())}")
    out[name] = {"rows": int(len(a)), "columns": len(cols_a), "mismatch": bad}
print(json.dumps(out))
'''
    r = subprocess.run([sys.executable, "-c", code, str(app), str(tag)], cwd=tag, capture_output=True, text=True)
    if r.returncode:
        return {"pass": False, "problems": [r.stderr[-2000:]]}
    res = json.loads(r.stdout.strip().splitlines()[-1])
    ok = all(isinstance(v, str) or not v["mismatch"] for v in res.values())
    return {"pass": ok and any(not isinstance(v, str) for v in res.values()), "presets": res}


def g6(app: Path, tag: Path) -> dict:
    bad, n = [], 0
    at_tag = tracked(tag)
    for rel in sorted(r for r in tracked(app) if r.startswith("backend/packs/")):
        o = origin_of(rel)
        n += 1
        if o not in at_tag or sha(blob(tag, o)) != sha(blob(app, rel)):
            bad.append(rel)
    y_app = text(app, "backend/config/simulator_v1.yaml")
    y_tag = text(tag, "config/simulator_v1.yaml")
    yaml_ok = y_app == y_tag.replace("satelite_data/data/gpm_imerg_csv/", "packs/gpm_imerg_csv/")
    if not yaml_ok:
        bad.append("backend/config/simulator_v1.yaml differs beyond the GPM path prefix")
    return {"pass": not bad, "n_files": n, "simulator_v1_only_gpm_prefix": yaml_ok, "problems": bad}


def main():
    app, tag = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    out = Path(sys.argv[3]) if len(sys.argv) > 3 else Path("results/sys_split2")
    out.mkdir(parents=True, exist_ok=True)
    head = lambda d: subprocess.run(["git", "rev-parse", "HEAD"], cwd=d, capture_output=True, text=True).stdout.strip()
    dirty = lambda d: bool(_git(d, "status", "--porcelain", "--untracked-files=no").strip())
    res = {"lews_app_head": head(app), "tag_head": head(tag),
           "read_from": "git HEAD (G1, G2, G6); working trees (G5)",
           "working_tree_dirty": {"lews_app": dirty(app), "tag": dirty(tag)},
           "G1": g1(app, tag), "G2": g2(app), "G5": g5(app, tag), "G6": g6(app, tag)}
    res["label"] = "SYS_SPLIT2_CODE_PASS" if all(res[g]["pass"] for g in ("G1", "G2", "G5", "G6")) else "SYS_SPLIT2_FAIL"
    (out / "sys_split2_gate_result.json").write_text(json.dumps(res, indent=2, ensure_ascii=False) + "\n",
                                                     encoding="utf-8", newline="\n")
    print(json.dumps({k: (v["pass"] if isinstance(v, dict) and "pass" in v else v) for k, v in res.items()}, indent=1))
    for g in ("G1", "G2", "G5", "G6"):
        for x in res[g].get("problems", []):
            print(f"{g}: {x}")


if __name__ == "__main__":
    main()
