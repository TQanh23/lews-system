"""m16_14 G3a: src.ai.features.node_features equals node_features of the m14_5 script bit for bit (NaN == NaN) on
synthetic node series with lost bins, a jump, values at the layer-0 floor and rain; hourly_rain equals m14_7
rain72_hourly on complete rain."""
import importlib.util
import sys

import numpy as np
import pandas as pd
import pytest

from src.ai import features as fx

REPO = fx.__file__.rsplit("src", 1)[0]


@pytest.fixture(scope="module")
def m5():
    if REPO not in sys.path:
        sys.path.insert(0, REPO)
    spec = importlib.util.spec_from_file_location("m16_14_m14_5", REPO + "experiments/temporal/m14/run_m14_5_ai_fs.py")
    m = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(m)
    except Exception as e:  # noqa: BLE001
        pytest.skip(f"m14_5 script not importable here: {type(e).__name__}: {e}")
    return m


def series(seed, n_hours=24 * 45):
    rng = np.random.default_rng(seed)
    n = n_hours * fx.BPH
    t = np.arange(n)
    X = np.c_[25 + 3 * np.sin(t / 900), 28 + 2 * np.sin(t / 1300 + 1), 30 + 4 * np.sin(t / 2000 + 2)]
    X += rng.normal(0, 0.15, X.shape)
    X = np.round(X, 1)  # payload v2 resolution
    X[rng.random(n) < 0.08] = np.nan  # lost packets
    X[3000:3200, 2] += 6.0  # a jump
    X[5000:5040, 1] = 0.0  # floor values
    X[n // 2:n // 2 + 400, 0] = np.nan  # a long gap
    rain_bins = np.where(rng.random(n) < 0.05, rng.gamma(1.0, 2.0, n), 0.0)
    return X, rain_bins


@pytest.mark.parametrize("seed", [17, 29, 41])
def test_node_features_equal_m14_5(m5, seed):
    X, rain_bins = series(seed)
    rain_h, r72 = fx.hourly_rain(rain_bins)
    assert list(m5.FEATURES) == fx.FEATURES
    assert (m5.X_WIN, m5.R3_LAG, m5.R24_LAG, m5.V_WIN, m5.BPH) == (fx.X_WIN, fx.R3_LAG, fx.R24_LAG, fx.V_WIN, fx.BPH)
    want = m5.node_features(X, rain_h, r72)[0]
    got = fx.node_features(X, rain_h, r72)
    assert list(got.columns) == list(want.columns)
    a, b = got.to_numpy(), want.to_numpy()
    assert a.dtype == b.dtype == np.float32
    assert np.array_equal(a, b, equal_nan=True)


def test_hourly_rain_is_m14_7_r72(m5):
    _, rain_bins = series(53)
    h, r72 = fx.hourly_rain(rain_bins)
    cs = np.r_[0.0, np.cumsum(h)]
    k = np.arange(len(h))
    assert np.array_equal(r72, cs[k + 1] - cs[np.maximum(0, k + 1 - m5.M4.R_H)])  # m14_7 rain72_hourly


def test_missing_rain_hour_only_spoils_its_windows():
    r = np.ones(6 * 200)
    r[6 * 50 + 2] = np.nan
    h, r72 = fx.hourly_rain(r)
    assert np.isnan(h[50]) and np.isnan(h).sum() == 1
    assert np.isnan(r72[50:122]).all() and not np.isnan(r72[:50]).any() and not np.isnan(r72[122:]).any()
    assert r72[150] == 72 * 6


def test_features_from_bins_uses_complete_hours_only():
    X, rain_bins = series(67, n_hours=100)
    F = fx.features_from_bins(X[:6 * 40 + 3], rain_bins[:6 * 40 + 3])
    assert len(F) == 40
    F_all = fx.features_from_bins(X, rain_bins)
    assert np.array_equal(F.to_numpy(), F_all.iloc[:40].to_numpy(), equal_nan=True)  # causal: a later bin changes nothing
