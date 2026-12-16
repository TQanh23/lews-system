"""m16_13 (artifacts/decisions/m16_13_plan.md section 3): the operator app has its 4 pages and the dev app its 6 (G1),
every operator page renders on an empty and on a filled live database (G2), reads only (G3), shows the stored values
(G4) and the honest data-source label (G5); the simulator autostart keeps one demo node running (G6)."""
import ops_check as C  # tests/dashboard/ops_check.py (pytest puts this folder on sys.path)
import pytest

from src.live import check, core
from src.live.store import Store


@pytest.fixture(scope="module")
def filled(tmp_path_factory):
    d = tmp_path_factory.mktemp("ops")
    url = f"sqlite:///{(d / 'live.sqlite').as_posix()}"
    st = Store(url).ensure_schema()
    for p in (core.DEMO, "FAULTS_I20"):
        check.drive(st, core.PRESETS[p]["params"], worker_kw={"log_path": d / "log.jsonl", "env": {}})
    return url, st


@pytest.fixture
def empty(tmp_path):
    url = f"sqlite:///{(tmp_path / 'live.sqlite').as_posix()}"
    return url, Store(url).ensure_schema()


def test_g1_pages():
    assert C.pages_of(C.OPS_APP) == C.OPS_PAGES
    assert C.pages_of(C.DEV_APP) == C.DEV_PAGES


def test_g3_static_read_only():
    r = C.static_read_only()
    assert r["ok"], r


@pytest.mark.parametrize("view", C.OPS_VIEWS)
def test_g2_g5_empty_database(view, empty, monkeypatch):
    url, st = empty
    monkeypatch.setenv("LEWS_LIVE_DB_URL", url)
    at = C.render(view)
    assert not at.exception, at.exception
    assert C.honest_label(at)["ok"], C.honest_label(at)
    assert sum(C.row_counts(st).values()) == 0  # G3: opening the page wrote nothing


@pytest.mark.parametrize("view", C.OPS_VIEWS)
def test_g2_g3_g5_filled_database(view, filled, monkeypatch):
    url, st = filled
    monkeypatch.setenv("LEWS_LIVE_DB_URL", url)
    before = C.row_counts(st)
    at = C.render(view)
    assert not at.exception, at.exception
    assert C.row_counts(st) == before
    h = C.honest_label(at)
    assert h["ok"], h


def test_g4_overview_values(filled, monkeypatch):
    url, st = filled
    monkeypatch.setenv("LEWS_LIVE_DB_URL", url)
    r = C.overview_values(C.render(C.OPS_VIEWS[0]), st)
    assert r["ok"], r
    assert len(r["rows"]) == 2


def test_g4_alerts_values(filled, monkeypatch):
    url, st = filled
    monkeypatch.setenv("LEWS_LIVE_DB_URL", url)
    r = C.alerts_values(C.render("ops_views/alerts.py", ops_backfill=True), st)
    assert r["ok"], r
    assert r["n_db"] > 0


def test_g4_node_page_shows_last_level(filled, monkeypatch):
    url, st = filled
    monkeypatch.setenv("LEWS_LIVE_DB_URL", url)
    for nid, run in C.latest_runs(st).items():
        at = C.render("ops_views/node.py", ops_node=nid)
        body = "\n".join(t for _, t in C.texts(at))
        assert f">{st.last_state(run['run_id'])['level']}<" in body
        assert len(at.get("plotly_chart")) == 1


def test_g6_autostart(tmp_path):
    k = {"n": 0}

    def make():
        k["n"] += 1
        return Store(f"sqlite:///{(tmp_path / f'a{k["n"]}.sqlite').as_posix()}").ensure_schema()
    r = C.autostart_scenario(make)
    assert r["ok"], r
