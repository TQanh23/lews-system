"""m16_16 current-time runs (artifacts/decisions/m16_16_plan.md section 2): G1 (prefix invariance, a reduced set),
G2 (default node unchanged), G3/G4/G5 on a test clock with synthetic rain, the feed parsers. No network."""
import io
import json

import numpy as np
import pandas as pd
import pytest

from src.engine import reservoir as sr
from src.iot.simulator.node import simulate_node
from src.iot.simulator.params import load_simulator_config
from src.live import check, core, now, now_check, rainfeed
from src.live.store import Store


def test_given_rain_equals_gpm_node():
    """G2: rain_mm = the rain the GPM branch computes gives the same node, value for value."""
    p = sr.check_params(core.PRESETS[core.DEMO]["params"])
    cfg = sr.node_config(p)
    a = simulate_node(cfg, load_simulator_config(), None)
    b = simulate_node(cfg, load_simulator_config(), None, rain_mm=a.rain_input, rain_source="X")
    for f in now_check.FIELDS:
        x, y = np.asarray(getattr(a, f)), np.asarray(getattr(b, f))
        assert np.array_equal(x, y) if x.dtype.kind in "bO" else np.array_equal(x, y, equal_nan=True), f
    assert a.t_f == b.t_f


def test_replay_now_node_is_demo_node():
    """NOW_REPLAY2017 = the DEMO_I6 node on other dates: same payloads and rain."""
    src, fb = now.build(core.PRESETS["NOW_REPLAY2017"]["params"], "2026-11-17")
    d = core.source(core.PRESETS[core.DEMO]["params"])
    assert fb == src.n_bins - 1 and src.t0 == pd.Timestamp("2026-11-17", tz="UTC")
    assert [e["payload_hex"] for e in src.envelopes] == [e["payload_hex"] for e in d.envelopes]
    assert np.array_equal(src.rain_mm, d.rain_mm)


def test_rain_mm_checked():
    cfg = sr.node_config(sr.check_params(core.PRESETS[core.DEMO]["params"]))
    with pytest.raises(ValueError):
        simulate_node(cfg, load_simulator_config(), None, rain_mm=np.full(10, 0.0))
    r = np.zeros(cfg.n_days * 144)
    r[5] = np.nan
    with pytest.raises(ValueError):
        simulate_node(cfg, load_simulator_config(), None, rain_mm=r)


def test_prefix_invariance_reduced():
    g = now_check.g1(nodes=(6, 33), n_cuts=3)
    assert g["status"] == "PASS", g["rows"][~g["rows"]["equal"]]


def test_to_bins_and_front():
    t0 = pd.Timestamp("2026-12-01", tz="UTC")
    df = pd.DataFrame({"time_utc": [t0, t0 + pd.Timedelta(minutes=30), t0 + pd.Timedelta(minutes=60)],
                       "mm_h": [6.0, np.nan, 12.0]})
    r, fb = rainfeed.to_bins(df, t0, 20, 30)
    assert fb == 8
    assert np.allclose(r[:3], 1.0) and np.isnan(r[3:6]).all() and np.allclose(r[6:9], 2.0) and np.isnan(r[9:]).all()
    with pytest.raises(ValueError):
        rainfeed.to_bins(df.assign(time_utc=df["time_utc"] + pd.Timedelta(minutes=5)), t0, 20, 30)


def test_merge_first_seen():
    t = pd.date_range("2026-12-01", periods=4, freq="60min", tz="UTC")
    old = pd.DataFrame({"time_utc": t[:3], "mm_h": [1.0, np.nan, 3.0]})
    new = pd.DataFrame({"time_utc": t, "mm_h": [9.0, 9.0, 9.0, 4.0]})
    m = rainfeed.merge_first_seen(old, new)
    assert list(m["mm_h"].fillna(-1)) == [1.0, -1, 3.0, 4.0]
    assert len(rainfeed.merge_first_seen(m, new)) == 4  # refetch: no new row


def test_openmeteo_parse(monkeypatch):
    """Open-Meteo gives at T the sum of the preceding hour: slot T - 1 h; hours not over yet are dropped."""
    wall = pd.Timestamp("2026-12-17T08:30:00Z")
    hours = pd.date_range("2026-12-17T05:00:00Z", periods=6, freq="60min")
    body = {"hourly": {"time": [int(h.timestamp()) for h in hours], "precipitation": [0.0, 1.5, None, 2.0, 7.0, 9.0]}}

    class R(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False
    seen = {}

    def fake_open(req, timeout=None):
        seen["url"] = req.full_url
        return R(json.dumps(body).encode())
    monkeypatch.setattr(rainfeed.urllib.request, "urlopen", fake_open)
    d = rainfeed.fetch_openmeteo("openmeteo", "2026-12-17T00:00:00Z", wall, wall=wall)
    assert "timezone=GMT" in seen["url"] and "hourly=precipitation" in seen["url"]
    assert list(d["time_utc"]) == list(hours[:4] - pd.Timedelta(hours=1))  # 09:00, 10:00 not over at 08:30
    assert d["mm_h"].isna().sum() == 1


def test_live_now_equals_batch(tmp_path):
    """G3 + G4 + G5 on a short run (1 day after start, lag 36 h, refetch every 30 min, simulator restarted)."""
    st = Store(f"sqlite:///{(tmp_path / 'live.sqlite').as_posix()}").ensure_schema()
    try:
        r = now_check.drive_now(st, tmp_path, days=1.0)
        c = now_check.clock_ok(r["clock"])
        assert c["ok"], c
        assert 35.9 <= c["lag_h"]["min"] and c["lag_h"]["max"] <= 39.0
        assert r["feed"]["values_first_seen"] and r["feed"]["unique_slots"]
        b = now_check.batch_now(st, r["run_id"])
        eq = check.compare(st, r["run_id"], b)
        assert eq["equal"], eq
        al = check.compare_alerts(st, r["run_id"], b)
        assert al["equal"], al
        run = st.run(r["run_id"])
        assert run["rain_provenance"] == "WEATHER_MODEL" and run["node_id"] == "YB_NOW_I6"
    finally:
        st.close()


def test_waits_without_rain(tmp_path, monkeypatch):
    monkeypatch.setenv(rainfeed.ENV_DIR, str(tmp_path))
    from src.live.simulator import Simulator
    st = Store(f"sqlite:///{(tmp_path / 'live.sqlite').as_posix()}").ensure_schema()
    try:
        pre = core.PRESETS["NOW_OPENMETEO"]
        rid = st.request_run(pre["params"], pre["speed_h_per_s"], pre["backfill_days"], preset="NOW_OPENMETEO")
        Simulator(st, log=lambda *_: None).step(pd.Timestamp("2026-12-17T08:00:00Z"))
        run = st.run(rid)
        assert run["status"] == "REQUESTED" and "chờ dữ liệu mưa" in run["detail"]
    finally:
        st.close()
