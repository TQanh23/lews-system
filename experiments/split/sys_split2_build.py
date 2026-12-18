"""sys_split2 (artifacts/decisions/sys_split2_plan.md section 2): restructure a filter-repo'd clone of lews-system at
tag pre-split-2026-12-17 into the lews-app layout. Step 1 moves files (git mv); step 2 rewrites imports and pack paths
with the rules in RULES (mechanical, the same rules sys_split2_check.py G1 applies to the tag files). Hand edits that
are not mechanical (plan 2.3-2.6) are done afterwards and listed as deviations. Run: python sys_split2_build.py <clone>
"""
import re
import subprocess
import sys
from pathlib import Path

BACKEND_PKGS = ["ai", "db", "engine", "fusion", "iot", "live", "notify", "temporal"]
UI_MODULES = ["__init__.py", "ops_app.py", "ops.py", "live_charts.py", "charts.py", "maplayers.py", "ui.py"]
PACKS = {"m16_1": "m16_1", "m16_11": "m16_11", "lsa2_8": "lsa2_8", "m14_7": "m14_7"}

MOVES = (
    [("src/__init__.py", "backend/lews/__init__.py")]
    + [(f"src/{p}", f"backend/lews/{p}") for p in BACKEND_PKGS]
    + [("src/dashboard/data.py", "backend/lews/packs/data.py"),
       ("src/dashboard/repository.py", "backend/lews/packs/repository.py")]
    + [(f"src/dashboard/{m}", f"frontend/lews_ui/{m}") for m in UI_MODULES]
    + [("src/dashboard/ops_views", "frontend/lews_ui/ops_views"), ("src/dashboard/static", "frontend/lews_ui/static"),
       ("config", "backend/config"), ("db", "backend/db"), (".streamlit", "frontend/.streamlit"),
       ("Dockerfile", "backend/Dockerfile"), ("Dockerfile.ai", "backend/Dockerfile.ai")]
    + [(f"artifacts/results/{k}", f"backend/packs/{v}") for k, v in PACKS.items()]
    + [("satelite_data/data/gpm_imerg_csv", "backend/packs/gpm_imerg_csv")]
    + [("tests/conftest.py", "backend/tests/conftest.py"), ("tests/fixtures", "backend/tests/fixtures")]
    + [(f"tests/{d}", f"backend/tests/{d}") for d in
       ["ai", "architecture", "db", "fusion", "iot", "live", "notify", "temporal"]]
    + [("tests/dashboard/test_data.py", "backend/tests/packs/test_data.py"),
       ("tests/dashboard/test_repository.py", "backend/tests/packs/test_repository.py")]
    + [(f"tests/dashboard/{f}", f"frontend/tests/{f}") for f in
       ["ops_check.py", "test_ops_a1.py", "test_ops_app.py", "test_ops_now.py"]]
)
PACK_NAMES = {"data", "repository"}


def _split_dashboard_import(m):
    indent, names, tail = m.group(1), m.group(2), m.group(3) or ""
    items = [s.strip() for s in names.split(",")]
    packs = [s for s in items if s.split(" as ")[0].strip() in PACK_NAMES]
    ui = [s for s in items if s not in packs]
    out = []
    if packs:
        out.append(f"{indent}from lews.packs import {', '.join(packs)}")
    if ui:
        out.append(f"{indent}from lews_ui import {', '.join(ui)}")
    out[-1] += tail
    return "\n".join(out)


RULES = [  # (pattern, replacement), applied in order to every .py file
    (re.compile(r"^([ \t]*)from src\.dashboard import ([A-Za-z_][\w ,]*?)([ \t]+#.*)?$", re.M), _split_dashboard_import),
    (re.compile(r"\bsrc\.dashboard\.(data|repository)\b"), r"lews.packs.\1"),
    (re.compile(r"\bsrc\.dashboard\b"), "lews_ui"),
    (re.compile(r"\bsrc\.(" + "|".join(BACKEND_PKGS) + r")\b"), r"lews.\1"),
    (re.compile(r"^([ \t]*)from src import\b", re.M), r"\1from lews import"),
    (re.compile(r"^([ \t]*)import src\b", re.M), r"\1import lews"),
    (re.compile(r'/ "artifacts" / "results" / '), '/ "packs" / '),
]


def rewrite(text: str) -> str:
    for pat, rep in RULES:
        text = pat.sub(rep, text)
    return text


def main(clone):
    clone = Path(clone)
    git = lambda *a: subprocess.run(["git", *a], cwd=clone, check=True)
    for src, dst in MOVES:
        (clone / dst).parent.mkdir(parents=True, exist_ok=True)
        git("mv", src, dst)
    for p in sorted(clone.rglob("*.py")):
        if ".git" in p.parts:
            continue
        old = p.read_text(encoding="utf-8")
        new = rewrite(old)
        if new != old:
            p.write_text(new, encoding="utf-8", newline="\n")
    (clone / "backend/lews/packs/__init__.py").write_text(
        '"""Readers of the data packs in backend/packs/ (m16_1, m16_11, lsa2_8): moved from src/dashboard (sys_split2)."""\n',
        encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main(sys.argv[1])
