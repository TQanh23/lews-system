"""m16_15 R1: import rules between the packages of src/ (artifacts/decisions/m16_15_plan.md section 1).

Every import of src/**/*.py is read with ast, including imports inside functions. A package may not import the
packages listed in FORBIDDEN for it. The few imports that break a rule today are listed in KNOWN with their reason;
a new one makes test_layer_rules fail, and an exception that no longer exists makes test_known_exceptions_still_exist
fail, so the list stays true. Map of the system: docs/kien_truc.md.
"""
import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"

# package of src/ -> packages it must not import (plan section 1)
FORBIDDEN = {
    "iot": {"temporal", "fusion", "live", "notify", "db", "dashboard", "ai", "engine"},
    "temporal": {"iot", "fusion", "live", "notify", "db", "dashboard", "ai", "engine"},
    "fusion": {"live", "notify", "db", "dashboard", "ai", "engine"},
    "engine": {"live", "notify", "db", "dashboard", "ai"},
    "notify": {"iot", "temporal", "fusion", "live", "db", "dashboard", "ai", "engine"},
    "db": {"iot", "temporal", "fusion", "live", "notify", "dashboard", "ai", "engine"},
    "live": {"dashboard", "db", "ai"},
    "ai": {"fusion", "notify", "db", "dashboard", "engine"},  # m16_14 (service AI); rule applies once it exists
    "dashboard": set(),  # top layer: the two apps may read every layer (ops app limits: tests/dashboard/ops_check.py)
}

# (file, imported module) -> reason. Gỡ dần; xem docs/kien_truc.md "Chỗ rối".
KNOWN = {
    ("src/live/core.py", "src.dashboard.sim_runner"): "chỗ rối 1: chuỗi lõi còn nằm trong dashboard (gỡ ở m16_15 R2)",
    ("src/live/check.py", "src.dashboard.sim_runner"): "check so live với bản batch run_simulation (gate m16_12)",
    ("src/db/load.py", "src.dashboard.data"): "chỗ rối 2: trình đọc pack m16_1 nằm trong dashboard (giữ)",
    ("src/notify/__main__.py", "src.dashboard.data"): "chỗ rối 2: lệnh replay đọc pack m16_1 (giữ)",
    ("src/live/store.py", "src.db.migrate"): "store áp migration 005 khi dùng PostgreSQL",
}


def src_imports():
    """(file relative to the repo, imported module) for every `import src...` / `from src... import` in src/."""
    out = set()
    for p in sorted(SRC.rglob("*.py")):
        rel = p.relative_to(ROOT).as_posix()
        for node in ast.walk(ast.parse(p.read_text(encoding="utf-8"), filename=rel)):
            if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module and node.module.startswith("src."):
                mods = [node.module]
                if node.module.count(".") == 1:  # from src.dashboard import data -> src.dashboard.data
                    mods = [f"{node.module}.{a.name}" for a in node.names]
                out.update((rel, m) for m in mods)
            elif isinstance(node, ast.Import):
                out.update((rel, a.name) for a in node.names if a.name.startswith("src."))
    return out


def package_of_file(rel: str) -> str:
    parts = rel.split("/")
    return parts[1] if len(parts) > 2 else ""


def package_of_module(mod: str) -> str:
    return mod.split(".")[1]


IMPORTS = src_imports()


def test_every_package_has_a_layer():
    pkgs = {p.name for p in SRC.iterdir() if p.is_dir() and p.name != "__pycache__" and any(p.rglob("*.py"))}
    missing = sorted(pkgs - set(FORBIDDEN))
    assert not missing, f"gói mới chưa xếp tầng trong FORBIDDEN: {missing} (cập nhật cả docs/kien_truc.md)"


def test_layer_rules():
    bad = []
    for rel, mod in sorted(IMPORTS):
        src_pkg, dst_pkg = package_of_file(rel), package_of_module(mod)
        if dst_pkg in FORBIDDEN.get(src_pkg, set()) and (rel, mod) not in KNOWN:
            bad.append(f"{rel} imports {mod} ({src_pkg} -> {dst_pkg} bị cấm)")
    assert not bad, "\n".join(bad)


@pytest.mark.parametrize("key", sorted(KNOWN))
def test_known_exceptions_still_exist(key):
    assert key in IMPORTS, f"ngoại lệ {key} không còn trong code: xoá khỏi KNOWN ({KNOWN[key]})"


def test_core_packages_are_leaves_of_io():
    """iot, temporal, fusion read only config and data files they are given; they open no database or network."""
    banned = ("sqlalchemy", "psycopg", "streamlit", "urllib.request", "requests", "socket")
    bad = []
    for pkg in ("iot", "temporal", "fusion"):
        for p in sorted((SRC / pkg).rglob("*.py")):
            tree = ast.parse(p.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                names = ([a.name for a in node.names] if isinstance(node, ast.Import)
                         else [node.module or ""] if isinstance(node, ast.ImportFrom) else [])
                bad += [f"{p.relative_to(ROOT).as_posix()}: {n}" for n in names if n.startswith(banned)]
    assert not bad, "\n".join(bad)
