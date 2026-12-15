"""worker service of the m16_12 live loop: packets -> QC/health -> WSR -> level -> notification (plan section 1).

Every tick, for each run not finished by the worker: read every packet and rain bin received so far, run the whole
prefix through core.process (run_pipeline, node_temporal_states, fuse; about 0.2-0.8 s for 7-60 days) and insert
the bins after last_bin_written (each bin once). While the run is RUNNING the worker writes up to the bin of the
last packet; the bins after it wait for the next packet or for the end of the run (then up to the last emitted bin).
Then events.alert_events (m16_10 rules, config/notify_config.yaml) on every level of the run; a new event is stored
in live_alert first (PENDING) and then sent, so a worker stopped while sending never sends it again (at most once).
Events inside the backfill are stored as BACKFILL and not sent. Real sending needs LEWS_NOTIFY_SEND=1, the --send
flag and the run's send_requested; otherwise a dry-run with the same text. Test notifications to the operator only.
"""
import time

import numpy as np
import pandas as pd

from src.live import core
from src.live.store import STATE_BOOLS, STATE_FLOATS, now, utc
from src.notify import events as evm
from src.notify import notifier as nt

SERVICE = "worker"
CHANNEL_ENV = "LEWS_LIVE_CHANNEL"
SEND_LOG = "results/m16_12/m16_12_send_log.jsonl"


def site_label(spatial_class) -> str:
    return f"SITE_{str(spatial_class).upper()}"


def scenario_label(run_id) -> str:
    return f"LIVE_{int(run_id)}"


def _status(records: list) -> str:
    st = {r["status"] for r in records}
    if not st:
        return "DRY_RUN"
    if len(st) == 1:
        return st.pop()
    if "SENT" in st:
        return "PARTIAL"
    return "FAILED" if "FAILED" in st else sorted(st)[0]


class Worker:
    def __init__(self, store, channel: str = None, send_flag: bool = False, env: dict = None, log_path=None,
                 log=print, echo: bool = False):
        self.store = store
        self.env = env if env is not None else nt.load_env()
        self.cfg = nt.load_config()
        self.channel_name = channel or self.env.get(CHANNEL_ENV) or "dry_run"
        self.send_flag = bool(send_flag)
        self.log_path = nt.REPO / SEND_LOG if log_path is None else log_path
        self.notifiers = {}
        self.log = log
        self.echo = echo
        self.started = False

    # ------------------------------------------------------------------ notifications
    def send_allowed(self, run: dict) -> bool:
        return nt.send_enabled(self.send_flag, self.env) and bool(run["send_requested"]) and self.channel_name != "dry_run"

    def notifier(self, run: dict) -> nt.Notifier:
        rid = run["run_id"]
        if rid not in self.notifiers:
            send = self.send_allowed(run)
            channel = nt.build_channel(self.channel_name if send else "dry_run", self.env, self.cfg)
            n = nt.Notifier(channel, log_path=self.log_path, send=send, max_messages=self.cfg["max_messages_per_run"],
                            prefix=self.cfg["prefix"], offset_h=self.cfg["timezone_offset_h"], echo=self.echo)
            al = self.store.alerts(rid)
            n.attempts = int(sum(sum(1 for d in (x or []) if d.get("status") in ("SENT", "FAILED"))
                                 for x in al["deliveries"])) if send and len(al) else 0
            self.notifiers[rid] = n
        return self.notifiers[rid]

    def alerts(self, run: dict, nf: pd.DataFrame, written: dict) -> list:
        """New events of the run's levels so far: stored, then (NOTIFY after the backfill) sent. Returns new rows."""
        rid = run["run_id"]
        lv = pd.DataFrame({"scenario": scenario_label(rid), "node_id": run["node_id"],
                           "site_id": site_label(run["spatial_class"]), "timestamp": nf["timestamp"],
                           "level": nf["level"]})
        ev = evm.alert_events(lv, self.cfg["min_level"], self.cfg["cooldown_h"], self.cfg["notify_degraded"])
        if ev.empty:
            return []
        known = set(self.store.alerts(rid)["event_id"])
        ev = ev[~ev["event_id"].isin(known)]
        if ev.empty:
            return []
        t0 = utc(run["t0_utc"])
        missing = [b for b in ((ev["timestamp"] - t0) // pd.Timedelta(minutes=10)).astype(int) if b not in written]
        if missing:  # events of bins written before a restart
            old = self.store.states(rid, columns=["bin", "written_wall"])
            written = {**dict(zip(old["bin"], old["written_wall"])), **written}
        detected = now()
        rows = []
        for e in ev.to_dict("records"):
            b = int((pd.Timestamp(e["timestamp"]) - t0) // pd.Timedelta(minutes=10))
            if b < int(run["backfill_bins"] or 0):
                status = "BACKFILL"
            elif e["decision"] == "COOLDOWN":
                status = "COOLDOWN"
            else:
                status = "PENDING"
            w = written.get(b)
            rows.append({"run_id": rid, "event_id": e["event_id"], "ts_utc": pd.Timestamp(e["timestamp"]).to_pydatetime(),
                         "level": e["level"], "prev_level": e["prev_level"], "kind": e["kind"],
                         "decision": e["decision"], "status": status, "detected_wall": detected,
                         "state_written_wall": utc(w).to_pydatetime() if w is not None else None})
        self.store.insert_alerts(rows)
        n = self.notifier(run)
        for r, e in zip(rows, ev.to_dict("records")):
            if r["status"] != "PENDING":
                continue
            recs = n.dispatch(pd.DataFrame([e]))
            st = _status(recs)
            deliveries = [{"recipient": x["recipient"], "status": x["status"], "detail": x.get("detail", "")}
                          for x in recs]
            self.store.finish_alert(rid, r["event_id"], status=st, channel=n.channel_name, mode=n.mode,
                                    text=recs[0]["text"] if recs else n.text(e), deliveries=deliveries)
            r["status"] = st
            self.log(f"[worker] run {rid} {e['kind']} {e['level']} at {e['timestamp']}: {st} ({n.channel_name}, {n.mode})")
        return rows

    # ------------------------------------------------------------------ processing
    def process_run(self, run: dict) -> int:
        """Write the new bins of one run (and its events); returns the number of bins written."""
        rid = run["run_id"]
        final = run["status"] in ("FINISHED", "STOPPED")
        pk = self.store.packets(rid)
        last_written = int(run["last_bin_written"])
        if final:
            last = int(run["last_bin_emitted"])
        else:
            last = int(pk["bin"].max()) if len(pk) else -1
        if last <= last_written:
            if final:
                self.store.write_states(rid, [], last_written, done=True)
            return 0
        rain = self.store.rain(rid)
        if len(rain) < last + 1 or not np.array_equal(rain["bin"].to_numpy()[:last + 1], np.arange(last + 1)):
            if not final:
                return 0  # rain not there yet (cannot happen: one transaction per tick)
            raise ValueError(f"run {rid}: rain bins missing up to {last}")
        envs = [core.envelope(t, h, g) for t, h, g in zip(pk["ts_utc"], pk["payload_hex"], pk["gateway_id"])]
        nf = core.process(run["params"], run["node_id"], utc(run["t0_utc"]), run["spatial_class"],
                          run["rain_provenance"], envs, rain["rain_mm"].to_numpy(dtype=float), last)
        if nf is None:
            if final:
                self.store.write_states(rid, [], last_written, done=True)
            return 0
        new = nf[nf["bin"] > last_written]
        wall = now()
        rows = []
        for r in new.to_dict("records"):
            row = {"run_id": rid, "bin": int(r["bin"]), "ts_utc": pd.Timestamp(r["timestamp"]).to_pydatetime(),
                   "written_wall": wall}
            for k in core.STATE_MAP:
                v = r[k]
                if k in STATE_FLOATS:
                    v = None if v is None or (isinstance(v, float) and np.isnan(v)) else float(v)
                elif k in STATE_BOOLS:
                    v = bool(v)
                else:
                    v = str(v)
                row[k] = v
            rows.append(row)
        self.store.write_states(rid, rows, last, done=final)
        self.alerts(run, nf, {int(b): wall for b in new["bin"]})
        return len(rows)

    def step(self) -> dict:
        if not self.started:
            for run in self.store.runs(["RUNNING", "FINISHED", "STOPPED"]):
                if not run["worker_done"] and self.store.mark_interrupted(run["run_id"]):
                    self.log(f"[worker] run {run['run_id']}: alerts left PENDING by a stopped worker -> INTERRUPTED")
            self.started = True
        out = {}
        for run in self.store.runs(["RUNNING", "FINISHED", "STOPPED"]):
            if run["worker_done"]:
                continue
            try:
                out[run["run_id"]] = self.process_run(run)
            except Exception as e:  # noqa: BLE001  one bad run must not stop the others
                self.log(f"[worker] run {run['run_id']} error: {type(e).__name__}: {e}")
                self.store.update_run(run["run_id"], detail=f"worker: {type(e).__name__}: {e}"[:500])
        mode = "gửi thật được bật" if nt.send_enabled(self.send_flag, self.env) and self.channel_name != "dry_run" \
            else "dry-run"
        self.store.heartbeat(SERVICE, f"kênh {self.channel_name}, {mode}")
        return out

    def serve(self, tick_s: float = 1.0):
        self.log(f"[worker] serving on {self.store.engine.url.render_as_string(hide_password=True)}; channel "
                 f"{self.channel_name}; real send {'possible' if nt.send_enabled(self.send_flag, self.env) else 'off'}")
        while True:
            t = time.monotonic()
            try:
                self.step()
            except Exception as e:  # noqa: BLE001
                self.log(f"[worker] error: {type(e).__name__}: {e}")
                try:
                    self.store.heartbeat(SERVICE, f"lỗi: {type(e).__name__}: {e}"[:500])
                except Exception:  # noqa: BLE001
                    pass
            time.sleep(max(0.0, tick_s - (time.monotonic() - t)))

