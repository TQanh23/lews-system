"""Current-time runs of the live loop (m16_16 plan section 1, deviation D1): the clock follows real time and the node is
driven by near-real-time rain (Open-Meteo weather-model rain by default, satellite IMERG as the alternative), so the node's data reach the rain front ("mốc mưa"), hours to days behind real time.

A run (params mode "now") starts at t0 = 00:00 UTC of (claim time - backfill days) (the simulator's sun forcing assumes
bin 0 at 00:00 UTC), lasts n_days, and is played at 1 hour of data per hour (SPEED_REAL). Rain per 10-min bin: the
rain already emitted for the run (frozen: what was sent stays what it was), then the feed of src.live.rainfeed up to
its front, NaN where a slot is missing. The node (simulate_node with the rain given, 0 after the front and for NaN
bins) is rebuilt whenever the front moves; hydrology and the sensor layer are causal, so the bins up to the front do not
depend on the rain after it (gate G1). "replay_gpm2017": the GPM 2017 rain of DEMO_I6 shifted to the current dates,
labelled as a replay. SIMULATED_SENSOR node; rain WEATHER_MODEL (Open-Meteo) or HISTORICAL_REMOTE_SENSING (IMERG,
GSMaP, replay); the levels are illustrative only.
"""
import dataclasses

import numpy as np
import pandas as pd

from src.engine import reservoir as sr
from src.iot.simulator import rain as rain_mod
from src.iot.simulator.export import to_envelopes
from src.iot.simulator.node import simulate_node
from src.iot.simulator.params import load_simulator_config
from src.live import rainfeed
from src.live.core import NODE_CODE, Source

SPEED_REAL = 1.0 / 3600.0  # simulated hours per second = real time
BACKFILL_DAYS = 30.0
LAG_WAIT_H = 72.0  # the operator page shows "waiting for satellite rain" above this lag
REPLAY = "replay_gpm2017"
REPLAY_START = "2017-06-15"  # the DEMO_I6 window
FEEDS = (*rainfeed.SOURCES, REPLAY)
LABELS = {**{k: v["label"] for k, v in rainfeed.SOURCES.items()},
          REPLAY: "GPM IMERG ngày 2017 (15/06-13/08/2017) phát lại, dời sang ngày hiện tại"}


def provenance(feed: str) -> str:
    return rainfeed.SOURCES[feed]["provenance"] if feed in rainfeed.SOURCES else rainfeed.PROV_RS


def is_now(params: dict) -> bool:
    return bool(params) and params.get("mode") == "now"


def t0_for(wall, backfill_days: float = BACKFILL_DAYS) -> pd.Timestamp:
    t = pd.Timestamp(wall)
    t = t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")
    return (t - pd.Timedelta(days=float(backfill_days))).floor("D")


def elapsed_bins(t0, wall) -> float:
    """Bins of 10 min completed between t0 and wall (float)."""
    w = pd.Timestamp(wall)
    w = w.tz_localize("UTC") if w.tzinfo is None else w.tz_convert("UTC")
    return (w - pd.Timestamp(t0)).total_seconds() / 600.0


def check(params: dict) -> dict:
    """Bounds of sr.check_params (node, days, QC, rule, faults, class) plus the feed; returns the checked params."""
    if params.get("rain_feed") not in FEEDS:
        raise ValueError(f"rain_feed {params.get('rain_feed')!r} not in {FEEDS}")
    p = sr.check_params({**params, "rain": "markov"})  # the GPM window bound does not apply: rain comes from the feed
    p["rain"] = "feed"
    return p


def feed_rain(p: dict, t0, n_bins: int, folder=None):
    """(mm per bin over n bins, NaN where unknown; last bin the feed covers, -1 when none)."""
    if p["rain_feed"] == REPLAY:
        seed = int(p["seed_base"]) + int(p["i"])
        r, _ = rain_mod.gpm_rain(sr.SITE, REPLAY_START, int(p["n_days"]), seed, "triangle", rain_mod.load_gpm(sr.SITE))
        return np.asarray(r, dtype=float)[:n_bins], n_bins - 1
    step = rainfeed.SOURCES[p["rain_feed"]]["step_min"]
    return rainfeed.to_bins(rainfeed.load(p["rain_feed"], folder), t0, n_bins, step)


def build(params: dict, t0, frozen=None, folder=None):
    """(Source of the run with the rain known now, rain front bin). frozen: rain already emitted (NaN = unknown), which
    wins over the feed for its bins."""
    p = check(params)
    t0 = pd.Timestamp(t0)
    t0 = t0.tz_localize("UTC") if t0.tzinfo is None else t0.tz_convert("UTC")
    if t0 != t0.floor("D"):
        raise ValueError(f"t0 {t0} is not 00:00 UTC")
    n_bins = int(p["n_days"]) * rain_mod.BINS_PER_DAY
    rain, fb = feed_rain(p, t0, n_bins, folder)
    if frozen is not None and len(frozen):
        k = min(len(frozen), n_bins)
        rain[:k] = np.asarray(frozen, dtype=float)[:k]
        fb = max(fb, k - 1)
    driver = np.where(np.isfinite(rain), rain, 0.0)
    driver[fb + 1:] = 0.0
    cfg = dataclasses.replace(sr.node_config(p), start_utc=f"{t0:%Y-%m-%d %H:%M}")
    node0 = simulate_node(cfg, load_simulator_config(), None, rain_mm=driver,
                          rain_source=f"{provenance(p['rain_feed'])}:{p['rain_feed']}")
    node, finfo = sr.inject_faults(node0, float(p["loss_extra"]), p["stuck"])
    envs = to_envelopes(node, NODE_CODE)
    bins = np.flatnonzero(~node.lost)
    sp = sr.spatial_class(p)
    summary = {"failed": bool(node.failed), "t_f_utc": str(node.params["t_f_utc"]) if node.failed else None,
               "n_bins_node": int(node.n), "seed": int(node.seed), "rain_front_bin": int(fb),
               "n_nan_rain_to_front": int(np.isnan(rain[:fb + 1]).sum()) if fb >= 0 else 0, **finfo}
    src = Source(params=p, node_id=node.node_id, t0=t0, n_bins=n_bins, bins=bins, envelopes=envs, rain_mm=rain,
                 rain_provenance=provenance(p["rain_feed"]), spatial=sp, summary=summary)
    return src, int(fb)


def front_of(params: dict, t0, folder=None) -> int:
    """Rain front bin of the feed alone (cheap: no node), for the simulator's tick."""
    p = {**params}
    if p.get("rain_feed") == REPLAY:
        return int(p["n_days"]) * rain_mod.BINS_PER_DAY - 1
    step = rainfeed.SOURCES[p["rain_feed"]]["step_min"]
    df = rainfeed.load(p["rain_feed"], folder)
    f = rainfeed.front(df, step)
    if f is None:
        return -1
    return min(int((f - pd.Timestamp(t0)) / pd.Timedelta(minutes=10)) - 1, int(p["n_days"]) * 144 - 1)


def lag_hours(ts_last_bin, wall) -> float:
    """Real time minus the end of the last bin with data (hours)."""
    return (pd.Timestamp(wall) - (pd.Timestamp(ts_last_bin) + pd.Timedelta(minutes=10))).total_seconds() / 3600.0
