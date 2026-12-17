"""m16_14 checks shared by tests/ai and experiments/dashboard/m16/run_m16_14_ai_service.py (as m16_13 D7: check code
lives under tests/, not in src/).

serve(app): the AI service on a free 127.0.0.1 port in a thread (real HTTP through uvicorn), stop() to take it down.
broken_server(mode): a local server that answers 500 or never answers in time (the timeout path).
drive(store, params, shadow, on_step): check.drive of m16_12 with ai_shadow stepped after the worker each step.
frames(store, run_id): live_state and live_alert of a run without wall times and run ids, to compare runs (G4).
"""
import http.server
import socket
import threading
import time

import numpy as np
import pandas as pd

from src.live.simulator import Simulator
from src.live.worker import Worker

STATE_SKIP = ("run_id", "written_wall")
ALERT_KEEP = ("ts_utc", "level", "prev_level", "kind", "decision", "status", "channel", "mode")


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Served:
    def __init__(self, app, port=None):
        import uvicorn
        self.port = port or free_port()
        self.url = f"http://127.0.0.1:{self.port}"
        self.server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=self.port, log_level="error"))
        self.thread = threading.Thread(target=self.server.run, daemon=True)
        self.thread.start()
        t = time.monotonic()
        while not self.server.started:
            if time.monotonic() - t > 30:
                raise RuntimeError("uvicorn did not start")
            time.sleep(0.02)

    def stop(self):
        self.server.should_exit = True
        self.thread.join(timeout=10)


def serve(app, port=None) -> Served:
    return Served(app, port)


class _Broken(http.server.BaseHTTPRequestHandler):
    mode = "500"

    def _answer(self):
        if self.mode == "slow":
            time.sleep(3.0)
        try:
            self.send_response(500)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"detail": "broken on purpose"}')
        except OSError:  # the client gave up (timeout path): nothing to answer
            pass

    do_GET = do_POST = _answer

    def log_message(self, *a):
        pass


def broken_server(mode: str):
    handler = type("Broken", (_Broken,), {"mode": mode})
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


def drive(store, params: dict, shadow=None, backfill_days: float = 17.0, seed: int = 17, step_bins=(20, 400),
          worker_kw: dict = None, on_step=None, wall0=None) -> dict:
    """= src.live.check.drive (same rng, same wall steps) plus shadow.step(wall) after each worker step."""
    rng = np.random.default_rng(seed)
    wall = pd.Timestamp(wall0 or "2026-12-16T00:00:00Z")
    speed = 1.0
    rid = store.request_run(params, speed, backfill_days)
    sim = Simulator(store, log=lambda *_: None)
    worker = Worker(store, **{"log": lambda *_: None, **(worker_kw or {})})
    steps = 0
    while True:
        sim.step(wall)
        if store.run(rid)["status"] == "FAILED":
            raise RuntimeError(store.run(rid)["detail"])
        worker.step()
        if on_step:
            on_step(steps)
        if shadow is not None:
            shadow.step(wall.floor("us").to_pydatetime())
        steps += 1
        if store.run(rid)["worker_done"]:
            break
        wall += pd.Timedelta(seconds=float(rng.integers(*step_bins)) / 6 / speed)
        if steps > 10_000:
            raise RuntimeError("run did not finish")
    return {"run_id": rid, "steps": steps}


def frames(store, run_id: int) -> tuple:
    s = store.states(run_id).drop(columns=[c for c in STATE_SKIP if c in store.states(run_id).columns])
    a = store.alerts(run_id)
    a = a[[c for c in ALERT_KEEP if c in a.columns]].sort_values(["ts_utc", "kind"]).reset_index(drop=True)
    return s.reset_index(drop=True), a


def frames_equal(x: tuple, y: tuple) -> dict:
    out = {}
    for name, a, b in (("live_state", x[0], y[0]), ("live_alert", x[1], y[1])):
        same = list(a.columns) == list(b.columns) and len(a) == len(b)
        bad = {}
        if same:
            for c in a.columns:
                if a[c].dtype.kind == "f" or b[c].dtype.kind == "f":
                    n = int((~np.isclose(a[c].to_numpy(float), b[c].to_numpy(float), rtol=0, atol=0,
                                         equal_nan=True)).sum())
                else:
                    sa = a[c].astype(object).where(a[c].notna(), "<NA>").astype(str).to_numpy()
                    sb = b[c].astype(object).where(b[c].notna(), "<NA>").astype(str).to_numpy()
                    n = int((sa != sb).sum())
                if n:
                    bad[c] = n
        out[name] = {"rows": [len(a), len(b)], "columns_equal": list(a.columns) == list(b.columns),
                     "mismatch": bad, "equal": same and not bad}
    out["equal"] = all(v["equal"] for v in out.values() if isinstance(v, dict))
    return out
