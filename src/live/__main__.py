"""CLI of the m16_12 live loop (run from the repo root): python -m src.live <command>

  up         the whole system on this machine: simulator (autostart DEMO_I6) + worker + operator app on --port
             (8501); --dev adds the dev app on --dev-port (8502); Ctrl+C stops everything
  simulator  the simulated node + gateway service alone (Docker Compose runs it as its own container)
  worker     the processing + notification service alone
  start      request a run (the same as the Bắt đầu button of the Trực tiếp page)
  speed      change the clock of a run (simulated hours per second; 0 pauses)
  stop       stop a run
  status     recent runs and service heartbeats
Database: LEWS_LIVE_DB_URL, else LEWS_DB_URL (PostgreSQL of m16_4), else results/m16_12/live.sqlite.
Real sending needs LEWS_NOTIFY_SEND=1 (.env), --send on the worker and the run's "send" box; channel from --channel or
LEWS_LIVE_CHANNEL (dry_run, sms, zalo). Simulated data; test notifications to the operator only.
"""
import argparse
import os
import signal
import subprocess
import sys
import time

import pandas as pd

from src.live import core
from src.live.store import Store, now


def _store(args) -> Store:
    return Store(args.db).ensure_schema()


def cmd_up(args):
    st = _store(args)
    env = {**os.environ, "LEWS_LIVE_DB_URL": st.url, "PYTHONUNBUFFERED": "1"}
    py = sys.executable
    procs = {"simulator": [py, "-m", "src.live", "simulator"]
             + (["--autostart", args.autostart] + (["--autostart-loop"] if args.autostart_loop else [])
                if args.autostart else []),
             "worker": [py, "-m", "src.live", "worker"] + (["--send"] if args.send else [])
             + (["--channel", args.channel] if args.channel else [])}
    if not args.no_dashboard:  # m16_13: the operator app; the dev app only with --dev
        procs["ops"] = [py, "-m", "streamlit", "run", "src/dashboard/ops_app.py", "--server.port", str(args.port)]
        if args.dev:
            procs["dev"] = [py, "-m", "streamlit", "run", "src/dashboard/app.py", "--server.port", str(args.dev_port)]
    running = {k: subprocess.Popen(v, env=env) for k, v in procs.items()}

    def _term(*_):
        raise KeyboardInterrupt
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _term)  # a terminated `up` stops its three services too
    print(f"LEWS live: {', '.join(running)} started on {st.engine.url.render_as_string(hide_password=True)}")
    if not args.no_dashboard:
        print(f"Operator app: http://127.0.0.1:{args.port}"
              + (f"   dev app: http://127.0.0.1:{args.dev_port}/truc-tiep" if args.dev else "")
              + "   (Ctrl+C stops everything)")
    try:
        while all(p.poll() is None for p in running.values()):
            time.sleep(1)
        dead = [k for k, p in running.items() if p.poll() is not None]
        print(f"stopped: {dead}", file=sys.stderr)
    except KeyboardInterrupt:
        pass
    finally:
        for p in running.values():
            if p.poll() is None:
                p.terminate()
        for p in running.values():
            try:
                p.wait(timeout=10)
            except subprocess.TimeoutExpired:
                p.kill()
    return 0


def cmd_simulator(args):
    from src.live.simulator import Simulator
    presets = [p for p in (args.autostart or "").split(",") if p]
    send = os.environ.get("LEWS_LIVE_AUTOSTART_SEND", "") == "1"
    Simulator(_store(args), autostart=presets, autostart_loop=args.autostart_loop, autostart_send=send).serve(args.tick)


def cmd_worker(args):
    from src.live.worker import Worker
    Worker(_store(args), channel=args.channel, send_flag=args.send).serve(args.tick)


def cmd_start(args):
    pre = core.PRESETS[args.preset]
    rid = _store(args).request_run(pre["params"], args.speed if args.speed is not None else pre["speed_h_per_s"],
                                   args.backfill_days if args.backfill_days is not None else pre["backfill_days"],
                                   send_requested=args.send, preset=args.preset)
    print(f"run {rid} requested ({args.preset})")


def cmd_speed(args):
    _store(args).set_speed(args.run_id, args.value)
    print(f"run {args.run_id}: {args.value} simulated h per second")


def cmd_stop(args):
    _store(args).request_stop(args.run_id)
    print(f"run {args.run_id}: stop requested")


def cmd_status(args):
    st = _store(args)
    sv = st.services()
    t = now()
    for r in sv.to_dict("records"):
        age = (pd.Timestamp(t) - r["updated_wall"]).total_seconds()
        print(f"{r['service']:<10} heartbeat {age:6.1f} s ago  {r['detail']}")
    for r in st.runs(limit=args.n):
        print(f"run {r['run_id']:>3} {r['status']:<9} {r['preset'] or '':<11} node {r['node_id'] or '-':<12} "
              f"emitted {r['last_bin_emitted']:>5} written {r['last_bin_written']:>5}/{r['n_bins'] or '-'} "
              f"{r['detail'] or ''}")


def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m src.live", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--db", help="database URL (default: LEWS_LIVE_DB_URL, LEWS_DB_URL, SQLite)")
    sub = p.add_subparsers(dest="cmd", required=True)
    u = sub.add_parser("up")
    u.add_argument("--port", type=int, default=8501)
    u.add_argument("--no-dashboard", action="store_true")
    u.add_argument("--dev", action="store_true", help="also start the dev app (run control, Mô phỏng, research pages)")
    u.add_argument("--dev-port", type=int, default=8502)
    s = sub.add_parser("simulator")
    s.add_argument("--tick", type=float, default=0.5)
    for q, default in ((u, os.environ.get("LEWS_LIVE_AUTOSTART", core.DEMO)), (s, os.environ.get("LEWS_LIVE_AUTOSTART"))):
        q.add_argument("--autostart", default=default,
                       help="comma-separated presets kept running for the operator app ('' = none); "
                            "real send only with LEWS_LIVE_AUTOSTART_SEND=1 (and the other two keys)")
        q.add_argument("--autostart-loop", action="store_true", default=q is u,
                       help="start a new run of a preset whose last run FINISHED")
    w = sub.add_parser("worker")
    w.add_argument("--tick", type=float, default=1.0)
    for q in (u, w):
        q.add_argument("--channel", choices=["dry_run", "sms", "zalo"], help="default LEWS_LIVE_CHANNEL or dry_run")
        q.add_argument("--send", action="store_true", help="allow real sends (also needs LEWS_NOTIFY_SEND=1)")
    a = sub.add_parser("start")
    a.add_argument("--preset", default=core.DEMO, choices=list(core.PRESETS))
    a.add_argument("--speed", type=float)
    a.add_argument("--backfill-days", type=float)
    a.add_argument("--send", action="store_true", help="tick the run's 'send for real' box")
    for name in ("speed", "stop"):
        q = sub.add_parser(name)
        q.add_argument("run_id", type=int)
        if name == "speed":
            q.add_argument("value", type=float)
    t = sub.add_parser("status")
    t.add_argument("-n", type=int, default=5)
    args = p.parse_args(argv)
    return {"up": cmd_up, "simulator": cmd_simulator, "worker": cmd_worker, "start": cmd_start, "speed": cmd_speed,
            "stop": cmd_stop, "status": cmd_status}[args.cmd](args) or 0


if __name__ == "__main__":
    sys.exit(main())
