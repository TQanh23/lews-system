"""Checks of the m16_13 operator app (artifacts/decisions/m16_13_plan.md section 3), shared by test_ops_app.py and
the gate script experiments/dashboard/m16/run_m16_13_ops.py. No Streamlit server: AppTest. Kept under tests/ (not
src/dashboard/) because it lists the forbidden display words, which test_app.py G2 bans from src/dashboard/."""
import ast
from pathlib import Path

import pandas as pd
from sqlalchemy import func, select

from src.live import store as live_store

REPO = Path(__file__).resolve().parents[2]
DASH = REPO / "src" / "dashboard"
OPS_APP = DASH / "ops_app.py"
DEV_APP = DASH / "app.py"
OPS_FILES = [DASH / "ops.py", OPS_APP, *sorted((DASH / "ops_views").glob("*.py"))]
OPS_PAGES = [("Tổng quan", "tong-quan"), ("Theo dõi nút", "theo-doi-nut"), ("Thông báo", "thong-bao"),
             ("Giới thiệu", "gioi-thieu")]
DEV_PAGES = [("Bản đồ", "ban-do"), ("Nút", "nut"), ("Phát lại TT 10/2017", "phat-lai"), ("Về hệ thống", "he-thong"),
             ("Mô phỏng", "mo-phong"), ("Điều khiển mô phỏng", "truc-tiep")]
OPS_VIEWS = ["ops_views/overview.py", "ops_views/node.py", "ops_views/alerts.py", "ops_views/about.py"]
FORBIDDEN_IMPORTS = ("src.iot", "src.temporal", "src.fusion", "src.live.core", "src.live.worker", "src.live.simulator",
                     "src.dashboard.sim_runner", "src.dashboard.views")
WRITE_METHODS = ("request_run", "update_run", "request_stop", "set_speed", "emit", "write_states", "insert_alerts",
                 "finish_alert", "mark_interrupted", "heartbeat")
FORBIDDEN_WORDS = ("real-time", "emergency", "evacuat", "báo động", "sơ tán", "khẩn cấp")


def pages_of(app_file: Path) -> list:
    """[(title, url_path)] of the st.Page calls in the PAGES list of an app file, in order (AST, no Streamlit)."""
    tree = ast.parse(Path(app_file).read_text(encoding="utf-8"))
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "PAGES" for t in node.targets):
            for call in node.value.elts:
                kw = {k.arg: k.value.value for k in call.keywords if isinstance(k.value, ast.Constant)}
                out.append((kw.get("title"), kw.get("url_path")))
    return out


def static_read_only() -> dict:
    """G3 static part: imports of computing modules and calls of Store write methods in the operator app files."""
    bad_imports, bad_calls = [], []
    for f in OPS_FILES:
        tree = ast.parse(f.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            mods = []
            if isinstance(node, ast.Import):
                mods = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                mods = [node.module] + [f"{node.module}.{a.name}" for a in node.names]
            bad_imports += [(f.name, m) for m in mods if any(m == x or m.startswith(x + ".") for x in FORBIDDEN_IMPORTS)]
            if isinstance(node, ast.Attribute) and node.attr in WRITE_METHODS:
                bad_calls.append((f.name, node.attr))
    return {"files": [str(f.relative_to(REPO)) for f in OPS_FILES], "forbidden_imports": bad_imports,
            "write_calls": bad_calls, "ok": not bad_imports and not bad_calls}


def row_counts(st) -> dict:
    out = {}
    with st.engine.connect() as c:
        for t in live_store.MD.sorted_tables:
            out[t.name] = int(c.execute(select(func.count()).select_from(t)).scalar_one())
    return out


def render(view: str, timeout=180, **state):
    """Run the operator app and open one page (AppTest); state goes into session_state first."""
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(OPS_APP), default_timeout=timeout)
    for k, v in state.items():
        at.session_state[k] = v
    at.run()
    if view != OPS_VIEWS[0]:
        at.switch_page(view).run()
    return at


def texts(at, drop_columns=()) -> list:
    """Every visible text element of a page run: [(kind, text)]; drop_columns are left out of the tables."""
    out = []
    for kind in ("markdown", "caption", "info", "warning", "error", "title", "subheader", "metric"):
        for e in getattr(at, kind):
            out.append((kind, (str(getattr(e, "value", "")) + " " + str(getattr(e, "label", ""))).strip()))
    for e in at.dataframe:
        df = e.value.drop(columns=[c for c in drop_columns if c in e.value.columns])
        out.append(("dataframe", " ".join(map(str, df.columns)) + " " + df.astype(str).to_csv(index=False)))
    return out


def honest_label(at) -> dict:
    """G5: banner with SIMULATED_SENSOR; no forbidden word; 'mô phỏng' only inside the banner and source lines.
    m16_13 D1: the column "nội dung" (the stored text of each message) is left out of the 'mô phỏng' check, as m16_10
    makes every message say that its data are simulated; the forbidden words are checked there too."""
    from src.dashboard import ops
    allowed = [*ops.BANNERS.values(), *ops.SOURCE_LINES.values()]  # m16_16: banners of the current-time runs
    tx = texts(at, drop_columns=("nội dung",))
    full = texts(at)
    banner = any(k == "warning" and "SIMULATED_SENSOR" in t and "thử nghiệm" in t for k, t in tx)
    forbidden = [(k, w) for k, t in full for w in FORBIDDEN_WORDS if w in t.lower()]
    stray = []
    for k, t in tx:
        rest = t
        for a in allowed:
            rest = rest.replace(a, "")
        if "mô phỏng" in rest.lower():
            stray.append((k, t[:160]))
    return {"banner": banner, "forbidden": forbidden, "stray_mo_phong": stray,
            "ok": banner and not forbidden and not stray}


def latest_runs(st) -> dict:
    """{node_id: latest run} (by run_id), as ops.nodes picks them."""
    out = {}
    for r in st.runs(limit=500):
        if r["node_id"]:
            out.setdefault(r["node_id"], r)
    return out


def overview_values(at, st) -> dict:
    """G4: the node table of Tổng quan against the last live_state row of each node's latest run."""
    from src.dashboard import data, ops
    lv = data.levels()
    frames = [e.value for e in at.dataframe if "nút" in e.value.columns and "mức" in e.value.columns
              and "lớp nhạy cảm" in e.value.columns]
    if not frames:
        return {"ok": False, "reason": "no node table"}
    tab = frames[0].set_index("nút")
    rows, bad = [], []
    for nid, r in latest_runs(st).items():
        s = st.last_state(r["run_id"])
        want_level = f"{s['level']} ({lv[s['level']]['name']})" if s else "–"
        want_time = ops.vn(s["ts_utc"]) if s else "–"
        got = tab.loc[nid] if nid in tab.index else None
        ok = got is not None and got["mức"] == want_level and got["thời điểm dữ liệu (giờ VN)"] == want_time
        rows.append({"node_id": nid, "run_id": r["run_id"], "level": want_level, "time": want_time, "ok": ok})
        if not ok:
            bad.append(nid)
    return {"rows": rows, "n_table": len(tab), "ok": not bad and len(tab) == len(rows)}


def alerts_values(at, st) -> dict:
    """G4: the Thông báo table (BACKFILL shown) against live_alert."""
    al = st.all_alerts()
    frames = [e.value for e in at.dataframe]
    got = frames[0] if frames else pd.DataFrame()
    n_db = len(al)
    by_status_db = al["status"].value_counts().to_dict()
    from src.dashboard import ops
    inv = {v: k for k, v in ops.ALERT_VI.items()}
    by_status_page = got["trạng thái"].map(lambda x: inv.get(x, x)).value_counts().to_dict() if len(got) else {}
    return {"n_db": n_db, "n_page": len(got), "by_status_db": by_status_db, "by_status_page": by_status_page,
            "ok": n_db == len(got) and by_status_db == by_status_page}


def autostart_scenario(make_store) -> dict:
    """G6 on a fresh store: boot, step, FINISHED + loop, STOPPED, service restart. make_store() -> Store."""
    from src.live.simulator import Simulator
    st = make_store()
    quiet = dict(log=lambda *_: None)
    sim = Simulator(st, autostart=["DEMO_I6"], autostart_loop=True, **quiet)
    steps = {}
    steps["boot"] = sim.autostart_runs()
    r1 = st.runs()
    steps["boot_ok"] = (len(steps["boot"]) == 1 and r1[0]["preset"] == "DEMO_I6" and r1[0]["status"] == "REQUESTED"
                        and r1[0]["send_requested"] is False)
    steps["again"] = sim.autostart_runs()
    st.update_run(steps["boot"][0], status="FINISHED")
    steps["after_finished"] = sim.autostart_runs()
    st.update_run(steps["after_finished"][0], status="STOPPED") if steps["after_finished"] else None
    steps["after_stopped"] = sim.autostart_runs()
    sim2 = Simulator(st, autostart=["DEMO_I6"], autostart_loop=True, **quiet)  # the service starts again
    steps["restart"] = sim2.autostart_runs()
    nol = Simulator(make_store(), autostart=["DEMO_I6"], autostart_loop=False, **quiet)
    b = nol.autostart_runs()
    nol.store.update_run(b[0], status="FINISHED")
    steps["no_loop_after_finished"] = nol.autostart_runs()
    steps["ok"] = (steps["boot_ok"] and steps["again"] == [] and len(steps["after_finished"]) == 1
                   and steps["after_stopped"] == [] and len(steps["restart"]) == 1
                   and steps["no_loop_after_finished"] == [])
    return steps
