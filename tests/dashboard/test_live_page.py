"""m16_12: the Trực tiếp page renders a finished live run from its database (SQLite here) without exception, shows
the level, the provenance and the test notifications, and computes nothing itself (it reads live_state)."""
import pandas as pd
from streamlit.testing.v1 import AppTest

from src.dashboard import data
from src.live import check, core
from src.live.store import Store

APP = str(data.REPO / "src" / "dashboard" / "app.py")


def test_live_page_shows_a_run(tmp_path, monkeypatch):
    url = f"sqlite:///{(tmp_path / 'live.sqlite').as_posix()}"
    monkeypatch.setenv("LEWS_LIVE_DB_URL", url)
    st = Store(url).ensure_schema()
    r = check.drive(st, core.PRESETS[core.DEMO]["params"], worker_kw={"log_path": tmp_path / "log.jsonl", "env": {}})
    at = AppTest.from_file(APP, default_timeout=180)
    at.run()
    at.switch_page("views/live.py").run()
    assert not at.exception, at.exception
    body = "\n".join(str(getattr(e, "value", "")) for kind in ("markdown", "caption", "title", "subheader")
                     for e in getattr(at, kind))
    assert "Điều khiển mô phỏng" in body and "SIMULATED_SENSOR" in body and "không phải cảnh báo" in body
    last = st.states(r["run_id"]).iloc[-1]
    assert f">{last['level']}<" in body  # the badge shows the stored level of the last bin
    frames = [e.value for e in at.dataframe]
    assert frames and len(frames[0]) == len(st.alerts(r["run_id"]))
    assert (frames[0]["mức"] == "WARNING").any()
    assert len(at.get("plotly_chart")) == 1
    assert pd.notna(last["ts_utc"])
