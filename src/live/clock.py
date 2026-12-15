"""Accelerated simulation clock of a live run (m16_12 plan section 1). Pure functions.

A run's clock is (anchor_wall, anchor_bin, speed_h_per_s): the current bin (float) is
    anchor_bin + (wall - anchor_wall) [s] * speed_h_per_s [sim h / s] * 6 [bins / sim h].
At the start anchor_bin = backfill_bins (the first backfill_days are emitted at once). A speed change re-anchors at
the current bin (rebase), so the simulated time never jumps back or forward; speed 0 pauses the run.
"""
import pandas as pd

BINS_PER_HOUR = 6


def _wall(x) -> pd.Timestamp:
    t = pd.Timestamp(x)
    return t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")


def bin_now(run: dict, wall) -> float:
    """Current (float) bin of the run at wall time; -1 before the clock is anchored."""
    if run.get("anchor_wall") is None:
        return -1.0
    dt = (_wall(wall) - _wall(run["anchor_wall"])).total_seconds()
    return float(run["anchor_bin"]) + max(dt, 0.0) * float(run["speed_h_per_s"]) * BINS_PER_HOUR


def target_bin(run: dict, wall) -> int:
    """Last bin to emit at wall time: floor of bin_now, capped at n_bins - 1."""
    b = int(bin_now(run, wall) // 1)
    return min(b, int(run["n_bins"]) - 1) if run.get("n_bins") else b


def rebase(run: dict, wall) -> dict:
    """Fields that re-anchor the clock at wall time (call before changing the speed)."""
    return {"anchor_wall": _wall(wall).floor("us").to_pydatetime(), "anchor_bin": bin_now(run, wall)}


def start(backfill_bins: int, wall) -> dict:
    """Fields of a clock that starts at wall time with backfill_bins already elapsed."""
    return {"anchor_wall": _wall(wall).floor("us").to_pydatetime(), "anchor_bin": float(backfill_bins)}
