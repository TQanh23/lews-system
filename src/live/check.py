"""Checks of the m16_12 live loop against the batch run (gates G1-G3, G5). Used by tests/live and the gate script.

drive(): runs the simulator and the worker on a test clock (no sleep): each step moves the wall clock by a random
number of simulated bins (seeded), so the worker sees prefixes cut at arbitrary bins; optionally the worker object is
thrown away at one bin and a new one starts (G3). compare(): every live_state row vs sim_runner.run_simulation.
"""
import numpy as np
import pandas as pd

from src.dashboard import sim_runner as sr
from src.live import core
from src.live.simulator import Simulator
from src.live.worker import Worker, scenario_label, site_label
from src.notify import events as evm
from src.notify import notifier as nt


def drive(store, params: dict, backfill_days: float = 17.0, seed: int = 17, step_bins=(20, 400),
          restart_at_bin: int = None, worker_kw: dict = None, wall0=None) -> dict:
    """One run from request to worker_done. Returns {run_id, steps, restarted, runs_seen}."""
    rng = np.random.default_rng(seed)
    wall = pd.Timestamp(wall0 or "2026-12-16T00:00:00Z")
    speed = 1.0  # sim hours per second: 6 bins per wall second
    rid = store.request_run(params, speed, backfill_days)
    sim = Simulator(store, log=lambda *_: None)
    kw = {"log": lambda *_: None, **(worker_kw or {})}
    worker = Worker(store, **kw)
    restarted, steps = False, 0
    while True:
        sim.step(wall)
        run = store.run(rid)
        if run["status"] == "FAILED":
            raise RuntimeError(run["detail"])
        if restart_at_bin is not None and not restarted and run["last_bin_written"] >= restart_at_bin:
            worker = Worker(store, **kw)  # the old worker object is dropped: a stopped and restarted service
            restarted = True
        worker.step()
        steps += 1
        run = store.run(rid)
        if run["worker_done"]:
            break
        wall += pd.Timedelta(seconds=float(rng.integers(*step_bins)) / 6 / speed)
        if steps > 10_000:
            raise RuntimeError("run did not finish")
    return {"run_id": rid, "steps": steps, "restarted": restarted}


def batch(params: dict) -> pd.DataFrame:
    return sr.run_simulation(params)["states"]


def compare(store, run_id: int, b: pd.DataFrame) -> dict:
    """{column: mismatching bins} over every bin (NaN == NaN), plus n_live, n_batch, missing and duplicated bins."""
    live = store.states(run_id)
    out = {"n_live": int(len(live)), "n_batch": int(len(b)),
           "duplicated_bins": int(live["bin"].duplicated().sum()),
           "bins_not_contiguous": int(not np.array_equal(live["bin"].to_numpy(), np.arange(len(live))))}
    n = min(len(live), len(b))
    for c in core.COMPARE:
        x, y = live[c].iloc[:n].reset_index(drop=True), b[c].iloc[:n].reset_index(drop=True)
        if x.dtype.kind == "f" or y.dtype.kind == "f":
            bad = ~np.isclose(x.to_numpy(float), y.to_numpy(float), rtol=0, atol=0, equal_nan=True)
        else:
            bad = x.astype(str).to_numpy() != y.astype(str).to_numpy()
        out[c] = int(bad.sum())
    bt = pd.DatetimeIndex(b["timestamp"][:n])
    bt = bt.tz_localize("UTC") if bt.tz is None else bt.tz_convert("UTC")
    out["timestamps"] = int((pd.DatetimeIndex(live["ts_utc"][:n]) != bt).sum())
    out["equal"] = (out["n_live"] == out["n_batch"] and out["duplicated_bins"] == 0 and out["bins_not_contiguous"] == 0
                    and out["timestamps"] == 0 and all(out[c] == 0 for c in core.COMPARE))
    return out


def batch_events(run: dict, b: pd.DataFrame) -> pd.DataFrame:
    cfg = nt.load_config()
    lv = pd.DataFrame({"scenario": scenario_label(run["run_id"]), "node_id": run["node_id"],
                       "site_id": site_label(run["spatial_class"]), "timestamp": b["timestamp"], "level": b["level"]})
    return evm.alert_events(lv, cfg["min_level"], cfg["cooldown_h"], cfg["notify_degraded"])


def compare_alerts(store, run_id: int, b: pd.DataFrame) -> dict:
    """G2: (event_id, kind, decision) of live_alert = alert_events on the batch levels; only NOTIFY after backfill
    sent (dry-run here); G3: no (event, recipient) delivered twice in the send log."""
    run = store.run(run_id)
    al = store.alerts(run_id)
    be = batch_events(run, b)
    got = set(zip(al["event_id"], al["kind"], al["decision"]))
    want = set(zip(be["event_id"], be["kind"], be["decision"]))
    t0 = pd.Timestamp(run["t0_utc"])
    bins = ((al["ts_utc"] - t0) // pd.Timedelta(minutes=10)).astype(int) if len(al) else pd.Series(dtype=int)
    after = bins >= int(run["backfill_bins"])
    sent_kinds = al["status"].isin(["DRY_RUN", "SENT", "FAILED", "PARTIAL", "SKIPPED_CAP", "SKIPPED_DUPLICATE"])
    wrong_status = int(((al["decision"] == "NOTIFY") & after & ~sent_kinds).sum()
                       + (sent_kinds & ~((al["decision"] == "NOTIFY") & after)).sum())
    deliveries = [(e, d["recipient"]) for e, ds in zip(al["event_id"], al["deliveries"]) for d in (ds or [])]
    return {"n_live": len(got), "n_batch": len(want), "only_live": len(got - want), "only_batch": len(want - got),
            "n_notify_after_backfill": int(((al["decision"] == "NOTIFY") & after).sum()),
            "n_backfill": int((al["status"] == "BACKFILL").sum()), "wrong_status": wrong_status,
            "duplicate_deliveries": len(deliveries) - len(set(deliveries)),
            "equal": got == want and wrong_status == 0 and len(deliveries) == len(set(deliveries))}


def latency(store, run_id: int, min_bin: int = 0) -> dict:
    """G5: seconds from packet received (wall) to its bin written, and from bin written to its event logged
    (bins >= min_bin: the backfill is emitted at once and is not the live part)."""
    st = store.states(run_id, columns=["bin", "written_wall"])
    pk = store.packets(run_id)[["bin", "received_wall"]]
    m = st.merge(pk, on="bin")
    m = m[m["bin"] >= min_bin]
    d1 = (m["written_wall"] - m["received_wall"]).dt.total_seconds()
    al = store.alerts(run_id)
    al = al[al["state_written_wall"].notna() & al["done_wall"].notna() & (al["decision"] == "NOTIFY")]
    d2 = (al["done_wall"] - al["state_written_wall"]).dt.total_seconds()
    q = lambda s, p: float(np.percentile(s, p)) if len(s) else None  # noqa: E731
    return {"packet_to_state_s": {"n": int(len(d1)), "median": q(d1, 50), "p95": q(d1, 95), "max": q(d1, 100)},
            "state_to_alert_s": {"n": int(len(d2)), "median": q(d2, 50), "p95": q(d2, 95), "max": q(d2, 100)}}
