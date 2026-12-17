"""simulator service of the m16_12 live loop: simulated node + gateway on an accelerated clock (plan section 1).

Loop: take the runs the dashboard requested (live_run REQUESTED -> RUNNING), build each node once
(core.source = the Mô phỏng page node), then on every tick write the packets and the rain of the bins the clock has
reached (live_packet, live_rain) in one transaction. A lost packet is no row, as no envelope reaches a gateway.
The run ends FINISHED at its last bin, or STOPPED when the page asks. SIMULATED_SENSOR data; no hardware.
m16_16: a run with params mode "now" (src.live.now) starts on the current dates, its clock follows real time and it
emits up to min(clock, rain front); its node is rebuilt each time the rain front moves.
"""
import time

import pandas as pd

import numpy as np

from src.live import clock, core
from src.live import now as now_mode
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
        self.fronts = {}  # m16_16: run_id -> rain front bin of the cached node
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
        if now_mode.is_now(run["params"]):
            return self.now_source(run)
        if rid not in self.sources:
            self.sources[rid] = core.source(run["params"])  # deterministic: a restart rebuilds the same node
        return self.sources[rid]

    def now_source(self, run: dict) -> core.Source:
        """m16_16: the node of a current-time run with the rain known now; rebuilt when the rain front moves. The rain
        already emitted stays as emitted; the packets already emitted must come out the same (else ValueError)."""
        rid = run["run_id"]
        t0 = utc(run["t0_utc"])
        fb = now_mode.front_of(run["params"], t0)
        if rid in self.sources and self.fronts.get(rid) == fb:
            return self.sources[rid]
        last = int(run["last_bin_emitted"])
        frozen = None
        if last >= 0:
            r = self.store.rain(rid)
            frozen = np.array([np.nan if v is None else float(v) for v in r["rain_mm"]], dtype=float)[:last + 1]
        src, fb2 = now_mode.build(run["params"], t0, frozen)
        if last >= 0:
            pk = self.store.packets(rid)
            old = dict(zip(pk["bin"].astype(int), pk["payload_hex"]))
            new = {int(b): e["payload_hex"] for b, e in zip(src.bins, src.envelopes) if b <= last}
            if old != new:
                raise ValueError(f"run {rid}: rebuilt node differs on emitted bins (prefix check, plan G1)")
        self.sources[rid], self.fronts[rid] = src, fb
        src.summary["rain_front_bin"] = int(fb2)
        return src

    def claim(self, wall) -> list:
        """REQUESTED runs -> RUNNING with the clock anchored at wall; FAILED with the reason on a bad parameter."""
        started = []
        for run in reversed(self.store.runs(["REQUESTED"])):
            rid = run["run_id"]
            if now_mode.is_now(run["params"]):
                self.claim_now(run, wall, started)
                continue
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

    def claim_now(self, run: dict, wall, started: list):
        """m16_16: t0 = 00:00 UTC of (wall - backfill days), clock = real time, backfill = bins up to the rain front
        (BACKFILL events, not sent). No rain yet: the run waits in REQUESTED with the reason in detail."""
        rid = run["run_id"]
        try:
            t0 = now_mode.t0_for(wall, float(run["backfill_days"]))
            src, fb = now_mode.build(run["params"], t0)
        except Exception as e:  # noqa: BLE001  shown on the page
            self.store.update_run(rid, where_status=["REQUESTED"], status="FAILED", finished_wall=now(),
                                  worker_done=True, detail=f"{type(e).__name__}: {e}")
            self.log(f"[simulator] run {rid} FAILED: {e}")
            return
        if fb < 0:
            msg = f"chờ dữ liệu mưa ({src.params['rain_feed']})"
            if run.get("detail") != msg:
                self.store.update_run(rid, where_status=["REQUESTED"], detail=msg)
            return
        anchor = now_mode.elapsed_bins(t0, wall) - 1.0
        n = self.store.update_run(
            rid, where_status=["REQUESTED"], status="RUNNING", node_id=src.node_id, spatial_class=src.spatial["class"],
            rain_provenance=src.rain_provenance, t0_utc=t0.to_pydatetime(), n_bins=src.n_bins, backfill_bins=fb + 1,
            params=src.params, speed_h_per_s=now_mode.SPEED_REAL, detail=None,
            started_wall=pd.Timestamp(wall).floor("us").to_pydatetime(),
            anchor_wall=pd.Timestamp(wall).floor("us").to_pydatetime(), anchor_bin=anchor)
        if n:
            self.sources[rid], self.fronts[rid] = src, fb
            started.append(rid)
            self.log(f"[simulator] run {rid} RUNNING (giờ hiện tại): node {src.node_id}, t0 {t0}, rain front bin {fb}")

    def tick(self, wall) -> dict:
        """Emit, for every RUNNING run, the bins in (last_bin_emitted, clock target]; returns {run_id: bins}."""
        out = {}
        for run in self.store.runs(["RUNNING"]):
            rid = run["run_id"]
            if run["stop_requested"]:
                self.store.emit(rid, [], [], run["last_bin_emitted"], stopped=True)
                self.log(f"[simulator] run {rid} STOPPED at bin {run['last_bin_emitted']}")
                continue
            try:
                src = self.source(run)
            except ValueError as e:  # m16_16 prefix check: never emit a node that contradicts what was sent
                self.store.update_run(rid, where_status=["RUNNING"], status="FAILED", finished_wall=now(),
                                      detail=f"{type(e).__name__}: {e}")
                self.log(f"[simulator] run {rid} FAILED: {e}")
                continue
            last, target = int(run["last_bin_emitted"]), clock.target_bin(run, wall)
            if now_mode.is_now(run["params"]):
                target = min(target, self.fronts[rid])  # m16_16: no data past the rain front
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
