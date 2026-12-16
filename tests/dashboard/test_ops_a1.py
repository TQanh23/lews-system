"""m16_13 A1 (artifacts/decisions/m16_13_a1_plan.md section 2): status bar (A1-G1), map redraw on a level change
(A1-G2), pop-up and highlight for a new message (A1-G3) on the operator app."""
from datetime import timedelta

import ops_check as C  # tests/dashboard/ops_check.py
import pandas as pd
import pytest

from src.dashboard import ops
from src.live import check, core
from src.live.store import Store, now

T = pd.Timestamp("2026-12-16 05:00:00", tz="UTC")


def svc(sim_age, worker_age):
    rows = [{"service": n, "updated_wall": T - pd.Timedelta(seconds=a), "detail": ""}
            for n, a in (("simulator", sim_age), ("worker", worker_age)) if a is not None]
    return pd.DataFrame(rows, columns=["service", "updated_wall", "detail"])


RUN = [{"status": "RUNNING"}]


@pytest.mark.parametrize("services,runs,packet_age,want", [
    (svc(1, 1), RUN, 2, "LIVE"),
    (svc(1, 1), RUN, 30, "PAUSED"),
    (svc(1, 1), [], 2, "PAUSED"),
    (svc(1, 30), RUN, 2, "DOWN"),
    (svc(None, None), RUN, 2, "DOWN"),
])
def test_a1_g1_live_status(services, runs, packet_age, want):
    assert ops.live_status(services, runs, T - pd.Timedelta(seconds=packet_age), T) == want


def live_db(tmp_path):
    """A RUNNING run with one packet received now and fresh heartbeats of both services."""
    url = f"sqlite:///{(tmp_path / 'live.sqlite').as_posix()}"
    st = Store(url).ensure_schema()
    rid = st.request_run(core.PRESETS[core.DEMO]["params"], 1.0, 0.0)
    t0 = pd.Timestamp("2017-06-15", tz="UTC")
    st.update_run(rid, status="RUNNING", node_id="N1", spatial_class="High", t0_utc=t0.to_pydatetime(), n_bins=10,
                  backfill_bins=0, rain_provenance="HISTORICAL_REMOTE_SENSING")
    st.emit(rid, [{"run_id": rid, "bin": 0, "ts_utc": t0.to_pydatetime(), "received_wall": now(),
                   "gateway_id": "GW", "payload_hex": "00"}], [], 0)
    st.heartbeat("simulator", "test")
    st.heartbeat("worker", "test")
    return url, st


@pytest.mark.parametrize("view", C.OPS_VIEWS)
def test_a1_g1_status_bar_on_every_page(view, tmp_path, monkeypatch):
    url, st = live_db(tmp_path)
    monkeypatch.setenv("LEWS_LIVE_DB_URL", url)
    at = C.render(view)
    assert not at.exception, at.exception
    body = "\n".join(e.value for e in at.markdown)
    assert "Đang cập nhật liên tục" in body and "làm mới lúc" in body and "gói cuối" in body
    assert C.honest_label(at)["ok"]
    st.close()


def test_a1_g1_status_bar_down(tmp_path, monkeypatch):
    url = f"sqlite:///{(tmp_path / 'live.sqlite').as_posix()}"
    Store(url).ensure_schema().close()
    monkeypatch.setenv("LEWS_LIVE_DB_URL", url)
    at = C.render(C.OPS_VIEWS[0])
    assert "Dịch vụ ngừng" in "\n".join(e.value for e in at.markdown)


def node(nid, level, ts="2017-07-01"):
    return {"node_id": nid, "state": {"level": level, "ts_utc": pd.Timestamp(ts, tz="UTC")}}


def test_a1_g2_map_signature():
    a = ops.map_signature([node("A", "WATCH"), node("B", "NORMAL")])
    assert a == ops.map_signature([node("B", "NORMAL"), node("A", "WATCH", "2017-07-02")])  # time only: same
    assert a != ops.map_signature([node("A", "WARNING"), node("B", "NORMAL")])  # level change
    assert a != ops.map_signature([node("A", "WATCH"), node("B", "NORMAL"), node("C", "NORMAL")])  # new node
    assert ops.map_signature([{"node_id": "A", "state": None}]) == (("A", None),)


@pytest.fixture(scope="module")
def filled(tmp_path_factory):
    d = tmp_path_factory.mktemp("a1")
    url = f"sqlite:///{(d / 'live.sqlite').as_posix()}"
    st = Store(url).ensure_schema()
    check.drive(st, core.PRESETS[core.DEMO]["params"], worker_kw={"log_path": d / "log.jsonl", "env": {}})
    yield url, st
    st.close()


def test_a1_g2_overview_stores_signature(filled, monkeypatch):
    url, st = filled
    monkeypatch.setenv("LEWS_LIVE_DB_URL", url)
    at = C.render(C.OPS_VIEWS[0])
    assert not at.exception
    assert at.session_state["ops_map_sig"] == ops.map_signature(ops.nodes(st))
    assert len(at.session_state["ops_map_sig"]) == 1


def alert_row(rid, eid, status, level="WARNING"):
    return {"run_id": rid, "event_id": eid, "ts_utc": pd.Timestamp("2017-08-10", tz="UTC").to_pydatetime(),
            "level": level, "prev_level": "WATCH", "kind": "RAISE", "decision": "NOTIFY", "status": status,
            "channel": "dry_run", "mode": "dry_run", "text": "test", "deliveries": None, "state_written_wall": now(),
            "detected_wall": now(), "done_wall": now()}


def test_a1_g3_new_message_popup(tmp_path, monkeypatch):
    url = f"sqlite:///{(tmp_path / 'live.sqlite').as_posix()}"
    st = Store(url).ensure_schema()
    check.drive(st, core.PRESETS[core.DEMO]["params"], worker_kw={"log_path": tmp_path / "log.jsonl", "env": {}})
    rid = st.runs()[0]["run_id"]
    from sqlalchemy import update

    from src.live.store import LIVE_ALERT
    with st.engine.begin() as c:  # the drive just ran: age its messages so only the new one is "mới"
        c.execute(update(LIVE_ALERT).values(detected_wall=now() - timedelta(hours=1)))
    monkeypatch.setenv("LEWS_LIVE_DB_URL", url)
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(C.OPS_APP), default_timeout=180)
    at.run()
    assert len(at.toast) == 0  # old messages are not announced
    st.insert_alerts([alert_row(rid, "A1_TEST_BACKFILL", "BACKFILL")])
    at.run()
    assert len(at.toast) == 0  # BACKFILL is never announced
    st.insert_alerts([alert_row(rid, "A1_TEST_NEW", "DRY_RUN")])
    at.run()
    assert len(at.toast) == 1
    assert "WARNING" in at.toast[0].value and st.run(rid)["node_id"] in at.toast[0].value
    at.run()
    assert len(at.toast) == 0  # announced once
    at.switch_page("ops_views/alerts.py").run()
    tab = at.dataframe[0].value
    new = tab[tab["mới"] == "🔔"]
    assert len(new) == 1 and new.iloc[0]["mức"] == "WARNING"
    st.close()


def test_a1_new_marks_window():
    t = now()
    assert ops.new_marks([t, t - timedelta(seconds=ops.NEW_S + 5), None]) == ["🔔", "", ""]
