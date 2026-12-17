"""The 21 R7 input features (m14_5 node_features, ported; m16_14 plan section 1, gate G3).

node_features(X, rain_h, r72) is the m14_5 function (experiments/temporal/m14/run_m14_5_ai_fs.py) with the same
helpers from src/temporal/warning/detectors.py (layer0, compensate, baseline, ws_score = the m14_3 copy, kept equal by
m15_2 G1): row k is decided at bin b = 6k + 5 from bins <= b only. hourly_rain() gives the hourly rain and R72 of
m14_4/m14_7 (sum of hours k-71..k, a shorter window at the start). tests/ai/test_features.py compares bit for bit.
"""
import numpy as np
import pandas as pd

from src.temporal.warning.detectors import baseline, compensate, layer0, ws_score

BPH = 6  # 10-min bins per hour
DEPTHS = (20, 40, 60)
X_WIN, R3_LAG, R24_LAG, V_WIN = 36, 18, 144, 144  # bins (m14_5 plan section 2)
R_H = 72  # hours of R72 (m14_4)
FEATURES = ([f"x_{d}" for d in DEPTHS] + [f"d7_{d}" for d in DEPTHS] + [f"d30_{d}" for d in DEPTHS]
            + [f"r3_{d}" for d in DEPTHS] + [f"r24_{d}" for d in DEPTHS] + [f"valid24_{d}" for d in DEPTHS]
            + ["rain_1h", "rain_24h", "rain_72h"])


def node_features(X, rain_h, r72) -> pd.DataFrame:
    """X: (6 n, 3) node bins 20/40/60 cm; rain_h: hourly rain (mm); r72: R72 per hour. One row per hour, FEATURES."""
    X = np.asarray(X)
    n = X.shape[0] // BPH
    b = BPH * np.arange(n) + BPH - 1
    F = {}
    for j, d in enumerate(DEPTHS):
        x = np.asarray(X[:, j], dtype=float)
        ok = ~layer0(x)
        xt, _ = compensate(x, ok)
        last = pd.Series(xt).ffill(limit=X_WIN - 1).to_numpy()  # last valid x~ in (b - 36, b]
        F[f"x_{d}"] = last[b]
        F[f"d7_{d}"] = (xt - baseline(xt))[b]  # the W1 score at b
        F[f"d30_{d}"] = ws_score(x)[2][b]  # the WS score at b

        def lag(L):
            return np.where(b - L >= 0, xt[np.maximum(b - L, 0)], np.nan)

        F[f"r3_{d}"] = xt[b] - lag(R3_LAG)
        F[f"r24_{d}"] = xt[b] - lag(R24_LAG)
        c = np.r_[0, np.cumsum(ok)]
        F[f"valid24_{d}"] = (c[b + 1] - c[np.maximum(b + 1 - V_WIN, 0)]) / V_WIN
    k = np.arange(n)
    rain_h = np.asarray(rain_h, dtype=float)
    cs = np.r_[0.0, np.cumsum(rain_h[:n])]
    F["rain_1h"] = rain_h[:n]
    F["rain_24h"] = cs[k + 1] - cs[np.maximum(0, k + 1 - 24)]
    F["rain_72h"] = np.asarray(r72, dtype=float)[:n]
    return pd.DataFrame(F)[FEATURES].astype(np.float32)


def hourly_rain(rain_bins) -> tuple:
    """10-min rain (mm) -> (hourly rain, R72 per hour as m14_7 rain72_hourly). A NaN bin makes its hour NaN and
    the R72 of every window holding that hour NaN (m14_7 has no missing rain, so the two agree where it has data)."""
    r = np.asarray(rain_bins, dtype=float)
    n = len(r) // BPH
    h = r[:n * BPH].reshape(n, BPH).sum(axis=1)
    miss = np.isnan(h)
    cs = np.r_[0.0, np.cumsum(np.where(miss, 0.0, h))]
    cm = np.r_[0, np.cumsum(miss)]
    k = np.arange(n)
    lo = np.maximum(0, k + 1 - R_H)
    r72 = cs[k + 1] - cs[lo]
    r72[(cm[k + 1] - cm[lo]) > 0] = np.nan  # a missing hour in the window -> R72 unknown
    return h, r72


def features_from_bins(X_bins, rain_bins) -> pd.DataFrame:
    """Live node: X (bins, 3) raw decoded values (NaN = lost), rain per bin -> FEATURES of each complete hour."""
    rain_h, r72 = hourly_rain(rain_bins)
    n = min(len(rain_h), np.asarray(X_bins).shape[0] // BPH)
    return node_features(np.asarray(X_bins, dtype=float)[:n * BPH], rain_h[:n], r72[:n])
