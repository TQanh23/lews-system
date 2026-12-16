"""simulator service of the m16_12 live loop: simulated node + gateway on an accelerated clock (plan section 1).

Loop: take the runs the dashboard requested (live_run REQUESTED -> RUNNING), build each node once
(core.source = the Mô phỏng page node), then on every tick write the packets and the rain of the bins the clock has
reached (live_packet, live_rain) in one transaction. A lost packet is no row, as no envelope reaches a gateway.
The run ends FINISHED at its last bin, or STOPPED when the page asks. SIMULATED_SENSOR data; no hardware.
"""
import time

import pandas as pd

from src.live import clock, core
from src.live.store import now, utc

SERVICE = "simulator"
BINS_PER_DAY = 144


class Simulator:
    def __init__(self, store, log=print, autostart=(), autostart_loop=False, autostart_send=False):
        """autostart (m16_13): presets to keep running for the operator app. At the first step, each preset without a
        REQUESTED/RUNNING run gets one; later, with autostart_loop, a preset whose latest run FINISHED gets a new
        one (STOPPED or FAILED: a developer ended it, so not until the service starts again)."""
        self.store = store
        self.sources = {}
        self.log = log
        unknown = [p for p in autostart if p not in core.PRESETS]
        if unknown:
            raise ValueError(f"unknown preset(s) {unknown}; known: {list(core.PRESETS)}")
        self.autostart, self.autostart_loop, self.autostart_send = tuple(autostart), autostart_loop, autostart_send
        self._booted = False

    def autostart_runs(self) -> list:
        """Request the autostart runs due now (m16_13 plan section 2); returns the new run ids."""
        new = []
        if not self.autostart:
            return new
        runs = self.store.runs()
        for p in self.autostart:
            mine = [r for r in runs if r["preset"] == p]  # newest first
            if any(r["status"] in ("REQUESTED", "RUNNING") for r in mine):
                continue
            if self._booted and not (self.autostart_loop and mine and mine[0]["status"] == "FINISHED"):
                continue
            pre = core.PRESETS[p]
            rid = self.store.request_run(pre["params"], pre["speed_h_per_s"], pre["backfill_days"],
                                         send_requested=self.autostart_send, preset=p)
            new.append(rid)
            self.log(f"[simulator] autostart {p}: run {rid} requested (send_requested={self.autostart_send})")
        self._booted = True
        return new

    def source(self, run: dict) -> core.Source:
        rid = run["run_id"]
        if rid not in self.sources:
            self.sources[rid] = core.source(run["params"])  # deterministic: a restart rebuilds the same node
        return self.sources[rid]

    def claim(self, wall) -> list:
        """REQUESTED runs -> RUNNING with the clock anchored at wall; FAILED with the reason on a bad parameter."""
        started = []
        for run in reversed(self.store.runs(["REQUESTED"])):
            rid = run["run_id"]
            try:
                src = self.source(run)
            except Exception as e:  # noqa: BLE001  any build error ends the run, with its reason shown on the page
                self.store.update_run(rid, where_status=["REQUESTED"], status="FAILED", finished_wall=now(),
                                      worker_done=True, detail=f"{type(e).__name__}: {e}")
                self.log(f"[simulator] run {rid} FAILED: {e}")
                continue
            backfill = min(int(round(float(run["backfill_days"]) * BINS_PER_DAY)), src.n_bins)
            n = self.store.update_run(
                rid, where_status=["REQUESTED"], status="RUNNING", node_id=src.node_id,
                spatial_class=src.spatial["class"], rain_provenance=src.rain_provenance,
                t0_utc=utc(src.t0).to_pydatetime(), n_bins=src.n_bins,
                backfill_bins=backfill, params=src.params, started_wall=pd.Timestamp(wall).floor("us").to_pydatetime(),
                **clock.start(backfill - 1, wall))
            if n:
                started.append(rid)
                self.log(f"[simulator] run {rid} RUNNING: node {src.node_id}, {src.n_bins} bins, backfill {backfill}")
        return started

    def tick(self, wall) -> dict:
        """Emit, for every RUNNING run, the bins in (last_bin_emitted, clock target]; returns {run_id: bins}."""
        out = {}
        for run in self.store.runs(["RUNNING"]):
            rid = run["run_id"]
            if run["stop_requested"]:
                self.store.emit(rid, [], [], run["last_bin_emitted"], stopped=True)
                self.log(f"[simulator] run {rid} STOPPED at bin {run['last_bin_emitted']}")
                continue
            src = self.source(run)
            last, target = int(run["last_bin_emitted"]), clock.target_bin(run, wall)
            if target <= last:
                continue
            t0 = utc(run["t0_utc"])
            received = pd.Timestamp(wall).floor("us").to_pydatetime()
            sel = [k for k, b in enumerate(src.bins) if last < b <= target]
            packets = [{"run_id": rid, "bin": int(src.bins[k]),
                        "ts_utc": (t0 + pd.Timedelta(minutes=10 * int(src.bins[k]))).to_pydatetime(),
                        "received_wall": received, "gateway_id": src.envelopes[k]["gateway_id"],
                        "payload_hex": src.envelopes[k]["payload_hex"]} for k in sel]
            rain = [{"run_id": rid, "bin": b, "ts_utc": (t0 + pd.Timedelta(minutes=10 * b)).to_pydatetime(),
                     "rain_mm": None if src.rain_mm[b] != src.rain_mm[b] else float(src.rain_mm[b])}
                    for b in range(last + 1, target + 1)]
            finished = target >= src.n_bins - 1
            self.store.emit(rid, packets, rain, target, finished=finished)
            out[rid] = (last + 1, target, len(packets))
            if finished:
                self.log(f"[simulator] run {rid} FINISHED ({src.n_bins} bins)")
        return out

    def step(self, wall=None) -> dict:
        wall = wall or now()
        self.autostart_runs()
        self.claim(wall)
        out = self.tick(wall)
        running = self.store.runs(["RUNNING"])
        self.store.heartbeat(SERVICE, f"{len(running)} lần chạy đang phát")
        return out

    def serve(self, tick_s: float = 0.5):
        self.log(f"[simulator] serving on {self.store.engine.url.render_as_string(hide_password=True)}")
        while True:
            try:
                self.step()
            except Exception as e:  # noqa: BLE001  keep the service alive; the error shows on the next heartbeat
                self.log(f"[simulator] error: {type(e).__name__}: {e}")
                try:
                    self.store.heartbeat(SERVICE, f"lỗi: {type(e).__name__}: {e}"[:500])
                except Exception:  # noqa: BLE001
                    pass
            time.sleep(tick_s)
