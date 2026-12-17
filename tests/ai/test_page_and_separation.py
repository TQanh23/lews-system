"""m16_14 G5: the dev page "Điều khiển mô phỏng" shows the R7 shadow figure with the out-of-domain sentence when
ai_score has rows, and "AI không khả dụng" when not; the warning chain and the operator app never import src.ai; the
worker runs without fastapi and scikit-learn; no column of live_state / live_alert carries an AI value."""
import re
import subprocess
import sys
from pathlib import Path

from streamlit.testing.v1 import AppTest

from src.ai import shadow as sh
from src.ai.client import Client
from src.ai.service import create_app
from src.dashboard import data
from src.dashboard.views import live as _  # noqa: F401  (import check only)
from src.live import core
from src.live.store import LIVE_ALERT, LIVE_STATE, Store
from tests.ai import ai_check

REPO = data.REPO
APP = str(REPO / "src" / "dashboard" / "app.py")
AI_TEXT_START = "R7 chạy song song trong một service riêng"


def page_body(at):
    return "\n".join(str(getattr(e, "value", "")) for kind in ("markdown", "caption", "title", "subheader", "info")
                     for e in getattr(at, kind))


def open_page(url, monkeypatch):
    monkeypatch.setenv("LEWS_LIVE_DB_URL", url)
    import streamlit
    streamlit.cache_resource.clear()  # store() is cached per process: AppTest runs in this one
    at = AppTest.from_file(APP, default_timeout=180)
    at.run()
    at.switch_page("views/live.py").run()
    assert not at.exception, at.exception
    return at


def test_page_shows_r7_out_of_domain(tmp_path, monkeypatch, stub_bundle):
    url = f"sqlite:///{(tmp_path / 'live.sqlite').as_posix()}"
    st = sh.ensure_schema(Store(url))
    srv = ai_check.serve(create_app(lambda: stub_bundle))
    try:
        shadow = sh.Shadow(st, Client(srv.url), log=lambda *_: None)
        ai_check.drive(st, core.PRESETS[core.DEMO]["params"], shadow=shadow,
                       worker_kw={"log_path": tmp_path / "log.jsonl", "env": {}}, step_bins=(200, 800))
        shadow.step()
    finally:
        srv.stop()
    at = open_page(url, monkeypatch)
    body = page_body(at)
    assert AI_TEXT_START in body and "ngoài miền huấn luyện" in body and "OUT_OF_DOMAIN" in body
    assert "WSR là luật quyết định" in body
    assert len(at.get("plotly_chart")) == 2  # the m16_12 figure + the R7 figure


def test_page_without_scores_says_unavailable(tmp_path, monkeypatch):
    url = f"sqlite:///{(tmp_path / 'live.sqlite').as_posix()}"
    st = sh.ensure_schema(Store(url))
    ai_check.drive(st, core.PRESETS[core.DEMO]["params"], worker_kw={"log_path": tmp_path / "log.jsonl", "env": {}},
                   step_bins=(200, 800))
    at = open_page(url, monkeypatch)
    assert "AI không khả dụng" in page_body(at)
    assert len(at.get("plotly_chart")) == 1


def test_chain_and_operator_app_do_not_import_ai():
    pat = re.compile(r"^\s*(from|import)\s+src\.ai\b", re.M)
    paths = [p for d in ("src/fusion", "src/temporal", "src/iot", "src/live", "src/notify", "src/db")
             for p in (REPO / d).rglob("*.py")]
    paths += [REPO / "src/dashboard/ops.py", REPO / "src/dashboard/ops_app.py", REPO / "src/dashboard/sim_runner.py",
              *(REPO / "src/dashboard/ops_views").glob("*.py")]
    bad = [str(p.relative_to(REPO)) for p in paths if pat.search(p.read_text(encoding="utf-8"))]
    assert not bad, bad
    ops_text = "\n".join(p.read_text(encoding="utf-8") for p in paths if "ops" in p.name or "ops_views" in str(p))
    assert "R7" not in ops_text and "ai_score" not in ops_text


def test_worker_runs_without_fastapi_and_sklearn(tmp_path):
    code = ("import sys\n"
            "class Block:\n"
            "    def find_spec(self, name, path=None, target=None):\n"
            "        if name.split('.')[0] in ('fastapi', 'sklearn', 'uvicorn', 'joblib'):\n"
            "            raise ImportError('blocked: ' + name)\n"
            "sys.meta_path.insert(0, Block())\n"
            "from src.live.store import Store\nfrom src.live.worker import Worker\nfrom src.live.simulator import Simulator\n"
            f"st = Store('sqlite:///{(tmp_path / 'w.sqlite').as_posix()}').ensure_schema()\n"
            "Worker(st, log=lambda *_: None, env={}).step(); Simulator(st, log=lambda *_: None).step()\n"
            "print('ok')\n")
    r = subprocess.run([sys.executable, "-c", code], cwd=REPO, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0 and r.stdout.strip().endswith("ok"), r.stderr[-2000:]


def test_no_ai_column_in_the_warning_tables():
    cols = {c.name for t in (LIVE_STATE, LIVE_ALERT) for c in t.columns}
    assert not {c for c in cols if "ai" == c[:2] or "r7" in c or c in ("p", "tau", "model")}


def test_migration_006_matches_sqlite_table():
    sql = (REPO / "db" / "migrations" / "006_ai_score.sql").read_text(encoding="utf-8")
    body = sql[sql.index("CREATE TABLE ai_score"):sql.index(");")]
    names = [m.group(1) for m in re.finditer(r"^\s{4}([a-z_0-9]+)\s+(?:bigint|integer|timestamptz|double|boolean|text)",
                                             body, re.M)]
    assert names == sh.COLUMNS
    assert Path(REPO / "db" / "migrations" / "006_ai_score.sql").read_bytes().count(b"\r\n") == 0  # LF (A1-D1)
