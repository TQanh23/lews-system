"""m16_16 G6 (artifacts/decisions/m16_16_plan.md section 2): the operator app with current-time runs says where the
rain comes from, how far the data lag real time, that a replay is a replay, and never "realtime"."""
import re

import ops_check as C  # tests/dashboard/ops_check.py
import pytest

from src.live import check, core, now_check
from src.live.store import Store


def _words_ok(at) -> dict:
    full = " ".join(t for _, t in C.texts(at)).lower()
    bare = [m.start() for m in re.finditer("thời gian thực", full) if not full[max(0, m.start() - 4):m.start()].endswith("gần ")]
    return {"realtime": "realtime" in full or "real time" in full, "bare_thoi_gian_thuc": len(bare)}


@pytest.fixture(scope="module")
def mixed(tmp_path_factory):
    d = tmp_path_factory.mktemp("now")
    url = f"sqlite:///{(d / 'live.sqlite').as_posix()}"
    st = Store(url).ensure_schema()
    check.drive(st, core.PRESETS["FAULTS_I20"]["params"], worker_kw={"log_path": d / "log.jsonl", "env": {}})
    now_check.start_running(st, d, ("NOW_OPENMETEO", "NOW_REPLAY2017"))
    return url, st, d


@pytest.mark.parametrize("view", C.OPS_VIEWS)
def test_g6_now_labels(view, mixed, monkeypatch):
    url, st, d = mixed
    monkeypatch.setenv("LEWS_LIVE_DB_URL", url)
    monkeypatch.setenv("LEWS_RAIN_FEED_DIR", str(d))
    before = C.row_counts(st)
    at = C.render(view)
    assert not at.exception, at.exception
    assert C.row_counts(st) == before
    h = C.honest_label(at)
    assert h["ok"], h
    tx = " ".join(t for _, t in C.texts(at))
    assert "Chạy theo giờ hiện tại" in tx and "SIMULATED_SENSOR" in tx
    assert "Open-Meteo" in tx and "phát lại" in tx
    w = _words_ok(at)
    assert not w["realtime"] and w["bare_thoi_gian_thuc"] == 0, w


def test_g6_status_bar_lag(mixed, monkeypatch):
    url, st, d = mixed
    monkeypatch.setenv("LEWS_LIVE_DB_URL", url)
    at = C.render(C.OPS_VIEWS[0])
    md = " ".join(e.value for e in at.markdown)
    assert "YB_NOW_I6: dữ liệu đến" in md and "so với hiện tại, theo giờ thật" in md
    assert "Đang cập nhật liên tục" in md  # services fresh, lag about 3 h <= 72 h
