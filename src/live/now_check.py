"""Checks of the m16_16 current-time runs (plan section 2: G1, G3, G4, G5). Used by tests/live/test_now.py and the gate
script experiments/live/m16_16/run_m16_16_now.py. Synthetic rain only (no network): a seeded hourly series with
missing slots, published with a fixed lag and fetched every fetch_min minutes of a test wall clock (no sleep).
"""
import os
from pathlib import Path

import numpy as np
import pandas as pd

from src.engine import reservoir as sr
from src.iot.simulator.export import to_envelopes
from src.iot.simulator.node import simulate_node
from src.iot.simulator.params import load_simulator_config
from src.iot.simulator import rain as rain_mod
from src.live import core, now, rainfeed
from src.live.simulator import Simulator
from src.live.worker import Worker

FIELDS = ("theta", "D", "X", "tilt", "raindrop", "temp", "rh", "lost")


def synthetic_hourly(t_start, t_end, seed: int = 17, p_wet: float = 0.12, mean_mm_h: float = 6.0,
                     p_nan: float = 0.01) -> pd.DataFrame:
    """Hourly slots [t_start, t_end): wet with p_wet (persistent storms), gamma rate, NaN with p_nan."""
    rng = np.random.default_rng(seed)
    t = pd.date_range(pd.Timestamp(t_start), pd.Timestamp(t_end), freq="60min", inclusive="left")
    wet = np.zeros(len(t), dtype=bool)
    w = False
    for k in range(len(t)):
        w = rng.random() < (0.75 if w else p_wet * 0.25)
        wet[k] = w
    v = np.where(wet, rng.gamma(0.8, mean_mm_h / 0.8, len(t)), 0.0)
    v[rng.random(len(t)) < p_nan] = np.nan
    return pd.DataFrame({"time_utc": t, "mm_h": v})


# ----------------------------------------------------------------------------- G1 prefix invariance
def node_arrays(params: dict, t0, driver: np.ndarray):
    p = now.check(params)
    import dataclasses
    cfg = dataclasses.replace(sr.node_config(p), start_utc=f"{pd.Timestamp(t0):%Y-%m-%d %H:%M}")
    nd = simulate_node(cfg, load_simulator_config(), None, rain_mm=driver, rain_source="TEST")
    nd, _ = sr.inject_faults(nd, float(p["loss_extra"]), p["stuck"])
    return nd


def prefix_equal(params: dict, t0, rain: np.ndarray, cut: int) -> dict:
    """Node with the rain up to cut (0 after) vs node with the full rain: every field and payload of bins <= cut."""
    full = np.where(np.isfinite(rain), rain, 0.0)
    part = full.copy()
    part[cut + 1:] = 0.0
    a, b = node_arrays(params, t0, full), node_arrays(params, t0, part)
    m = min(cut + 1, a.n, b.n)
    out = {"cut": int(cut), "n_full": int(a.n), "n_cut": int(b.n), "failed_full": bool(a.failed),
           "failed_cut": bool(b.failed)}
    ok = (a.n > cut) == (b.n > cut) and (a.n > cut or a.n == b.n)  # failure inside the prefix: same failure bin
    for f in FIELDS:
        x, y = np.asarray(getattr(a, f))[:m], np.asarray(getattr(b, f))[:m]
        eq = np.array_equal(x, y) if x.dtype.kind in "bO" else np.array_equal(x, y, equal_nan=True)
        out[f] = bool(eq)
        ok &= eq
    pa = {int(t): e["payload_hex"] for t, e in zip(np.flatnonzero(~a.lost), to_envelopes(a, 1)) if t <= cut}
    pb = {int(t): e["payload_hex"] for t, e in zip(np.flatnonzero(~b.lost), to_envelopes(b, 1)) if t <= cut}
    out["payload"] = pa == pb
    out["equal"] = bool(ok and pa == pb)
    return out


def g1(nodes=(0, 6, 13, 20, 33, 47), n_cuts: int = 12, seed: int = 17) -> dict:
    """G1 over GPM 2017 rain (DEMO_I6 window) and synthetic rain with NaN, cuts drawn with seed."""
    rng = np.random.default_rng(seed)
    t0 = pd.Timestamp("2026-11-17", tz="UTC")
    rows = []
    for i in nodes:
        params = {**core.PRESETS["NOW_REPLAY2017"]["params"], "i": i, "node_id": None}
        n = int(params["n_days"]) * 144
        gpm, _ = rain_mod.gpm_rain(sr.SITE, now.REPLAY_START, int(params["n_days"]), 9950 + i, "triangle",
                                   rain_mod.load_gpm(sr.SITE))
        syn, _ = rainfeed.to_bins(synthetic_hourly(t0, t0 + pd.Timedelta(days=60), seed=seed + i), t0, n, 60)
        for name, rain in (("gpm2017", gpm), ("synthetic", syn)):
            for cut in sorted(rng.integers(144, n - 1, n_cuts)):
                rows.append({"node_i": i, "rain": name, **prefix_equal(params, t0, rain, int(cut))})
    df = pd.DataFrame(rows)
    return {"n_cases": int(len(df)), "n_equal": int(df["equal"].sum()),
            "n_failed_inside_window": int(df["failed_full"].sum()), "status": "PASS" if df["equal"].all() else "FAIL",
            "rows": df}


# ----------------------------------------------------------------------------- G3/G4/G5 live loop on a test clock
def drive_now(store, folder, preset: str = "NOW_OPENMETEO", days: float = 2.0, lag_h: float = 36.0,
              fetch_min: float = 30.0, seed: int = 17, wall0="2026-12-17T08:05:00Z", revise: bool = True,
              restart_at: int = 8) -> dict:
    """One current-time run on a test wall clock: the synthetic hourly rain of slot [T, T+1h) is published at
    T + 1h + lag_h and fetched every fetch_min minutes (values revised by x1.5 on refetch when revise: first-seen must
    keep the old ones). Steps of 5-120 min; stopped after `days`. At tick restart_at the simulator object is replaced
    (a restarted service rebuilds the node from the rain it already emitted). Returns the run id, the clock rows (G4) and the
    feed checks (G5)."""
    rng = np.random.default_rng(seed)
    wall = pd.Timestamp(wall0)
    old = os.environ.get(rainfeed.ENV_DIR)
    os.environ[rainfeed.ENV_DIR] = str(folder)
    pre = core.PRESETS[preset]
    feed = pre["params"]["rain_feed"]
    truth = synthetic_hourly((wall - pd.Timedelta(days=40)).floor("h"), wall + pd.Timedelta(days=days + 2), seed=seed)
    calls = {"n": 0}
    first = {}  # slot -> value of the first fetch that returned it (what first-seen must keep)

    def fake(source, start, end):
        calls["n"] += 1
        pub = truth[(truth["time_utc"] + pd.Timedelta(hours=1 + lag_h) <= end) & (truth["time_utc"] >= start)
                    & (truth["time_utc"] < end)].copy()
        if revise and calls["n"] > 1:
            pub["mm_h"] = pub["mm_h"] * (1.0 + 0.5 * calls["n"])  # every refetch revises every value
        for t, v in zip(pub["time_utc"], pub["mm_h"]):
            first.setdefault(t, v)
        return pub

    try:
        if feed in rainfeed.SOURCES:
            rainfeed.update(feed, 35, wall, folder, fake)
        rid = store.request_run(pre["params"], pre["speed_h_per_s"], pre["backfill_days"], preset=preset)
        sim, worker = Simulator(store, log=lambda *_: None), Worker(store, log=lambda *_: None, env={},
                                                                           log_path=Path(folder) / "send_log.jsonl")
        clock_rows, last_fetch, stop_at = [], wall, wall + pd.Timedelta(days=days)
        while True:
            if feed in rainfeed.SOURCES and (wall - last_fetch) >= pd.Timedelta(minutes=fetch_min):
                rainfeed.update(feed, 35, wall, folder, fake)
                last_fetch = wall
            if restart_at is not None and len(clock_rows) == restart_at:
                sim = Simulator(store, log=lambda *_: None)
            sim.step(wall)
            run = store.run(rid)
            if run["status"] == "FAILED":
                raise RuntimeError(run["detail"])
            if run["status"] == "RUNNING":
                t0 = pd.Timestamp(run["t0_utc"])
                t0 = t0.tz_localize("UTC") if t0.tzinfo is None else t0
                em = int(run["last_bin_emitted"])
                done_bins = int(np.floor(now.elapsed_bins(t0, wall))) - 1
                fb = now.front_of(run["params"], t0)
                clock_rows.append({"wall": wall, "t0": t0, "last_bin": em, "clock_bin": done_bins, "front_bin": fb,
                                   "end_of_last_bin": t0 + pd.Timedelta(minutes=10 * (em + 1)),
                                   "lag_h": (wall - (t0 + pd.Timedelta(minutes=10 * (em + 1)))).total_seconds() / 3600})
            worker.step()
            run = store.run(rid)
            if run["worker_done"]:
                break
            if wall >= stop_at and not run["stop_requested"]:
                store.request_stop(rid)
            wall += pd.Timedelta(minutes=float(rng.integers(5, 121)))
            if len(clock_rows) > 5000:
                raise RuntimeError("run did not finish")
        fd = rainfeed.load(feed, folder) if feed in rainfeed.SOURCES else None
    finally:
        if old is None:
            os.environ.pop(rainfeed.ENV_DIR, None)
        else:
            os.environ[rainfeed.ENV_DIR] = old
    g5 = None
    if fd is not None:
        got = fd.set_index("time_utc")["mm_h"]
        want = np.array([first.get(t, np.inf) for t in got.index], dtype=float)
        same = np.array_equal(got.to_numpy(), want, equal_nan=True)
        g5 = {"n_slots": int(len(fd)), "n_nan": int(fd["mm_h"].isna().sum()), "unique_slots": bool(fd["time_utc"].is_unique),
              "values_first_seen": bool(same), "n_fetch_calls": calls["n"]}
    return {"run_id": rid, "clock": pd.DataFrame(clock_rows), "feed": g5}


def clock_ok(clock: pd.DataFrame) -> dict:
    """G4: end of the last emitted bin <= wall, last bin = min(completed bin, rain front), t0 at 00:00 UTC."""
    c = clock
    want = np.minimum(c["clock_bin"], c["front_bin"])
    r = {"n_ticks": int(len(c)), "end_le_wall": bool((c["end_of_last_bin"] <= c["wall"]).all()),
         "last_eq_min_clock_front": bool((c["last_bin"] == want).all()),
         "t0_midnight": bool((c["t0"] == c["t0"].dt.floor("D")).all()),
         "lag_h": {"min": float(c["lag_h"].min()), "median": float(c["lag_h"].median()), "max": float(c["lag_h"].max())}}
    r["ok"] = r["end_le_wall"] and r["last_eq_min_clock_front"] and r["t0_midnight"]
    return r


def batch_now(store, run_id: int) -> pd.DataFrame:
    """The batch frame of a finished current-time run: the node rebuilt with the rain the run emitted, processed in one
    go over bins 0..last emitted (core.process, the function of the batch Mô phỏng run)."""
    run = store.run(run_id)
    last = int(run["last_bin_emitted"])
    r = store.rain(run_id)
    frozen = np.array([np.nan if v is None else float(v) for v in r["rain_mm"]], dtype=float)[:last + 1]
    src, _ = now.build(run["params"], run["t0_utc"], frozen)
    envs = [e for b, e in zip(src.bins, src.envelopes) if b <= last]
    nf = core.process(src.params, src.node_id, src.t0, src.spatial["class"], src.rain_provenance, envs,
                      src.rain_mm, last)
    return nf


def start_running(store, folder, presets=("NOW_OPENMETEO",), wall=None, lag_h: float = 2.0, seed: int = 17) -> list:
    """Current-time runs left RUNNING at wall (default: the machine clock), with a synthetic Open-Meteo feed lagging
    lag_h hours (G6 page checks). Returns the run ids. LEWS_RAIN_FEED_DIR must point to folder for the pages too."""
    wall = pd.Timestamp(wall or pd.Timestamp.now(tz="UTC"))
    truth = synthetic_hourly((wall - pd.Timedelta(days=40)).floor("h"), wall, seed=seed)
    fake = lambda source, start, end: truth[(truth["time_utc"] + pd.Timedelta(hours=1 + lag_h) <= end)  # noqa: E731
                                           & (truth["time_utc"] >= start) & (truth["time_utc"] < end)]
    old = os.environ.get(rainfeed.ENV_DIR)
    os.environ[rainfeed.ENV_DIR] = str(folder)
    try:
        rainfeed.update("openmeteo", 35, wall, folder, fake)
        ids = [store.request_run(core.PRESETS[p]["params"], core.PRESETS[p]["speed_h_per_s"],
                                 core.PRESETS[p]["backfill_days"], preset=p) for p in presets]
        Simulator(store, log=lambda *_: None).step(wall)
        Worker(store, log=lambda *_: None, env={}, log_path=Path(folder) / "send_log.jsonl").step()
    finally:
        if old is None:
            os.environ.pop(rainfeed.ENV_DIR, None)
        else:
            os.environ[rainfeed.ENV_DIR] = old
    return ids
