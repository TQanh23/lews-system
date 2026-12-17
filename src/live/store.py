"""Storage of the m16_12 live loop (artifacts/decisions/m16_12_plan.md section 1).

PostgreSQL (tables of db/migrations/005_live.sql, applied by src.db.migrate) or SQLite (the same tables from TABLES
below, for a machine without Docker and for the tests). The URL: LEWS_LIVE_DB_URL, else LEWS_DB_URL, else the SQLite
file results/m16_12/live.sqlite. Every timestamp is UTC; wall times are the machine clock, sim times the node bins.
"""
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from sqlalchemy import (JSON, BigInteger, Boolean, Column, DateTime, Float, Integer, MetaData, Table, Text,
                        create_engine, event, func, insert, select, text, update)

REPO = Path(__file__).resolve().parents[2]
ENV_URL = "LEWS_LIVE_DB_URL"
SQLITE_DEFAULT = REPO / "results" / "m16_12" / "live.sqlite"
STATUSES = ("REQUESTED", "RUNNING", "FINISHED", "STOPPED", "FAILED")
ACTIVE = ("REQUESTED", "RUNNING")

MD = MetaData()
TS = DateTime(timezone=True)
LIVE_RUN = Table(
    "live_run", MD,
    Column("run_id", BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True),
    Column("created_wall", TS, nullable=False), Column("status", Text, nullable=False), Column("preset", Text),
    Column("params", JSON, nullable=False), Column("speed_h_per_s", Float, nullable=False),
    Column("backfill_days", Float, nullable=False), Column("send_requested", Boolean, nullable=False),
    Column("stop_requested", Boolean, nullable=False), Column("node_id", Text), Column("spatial_class", Text),
    Column("rain_provenance", Text), Column("provenance", Text, nullable=False), Column("t0_utc", TS),
    Column("n_bins", Integer), Column("backfill_bins", Integer), Column("anchor_wall", TS),
    Column("anchor_bin", Float), Column("last_bin_emitted", Integer, nullable=False),
    Column("last_bin_written", Integer, nullable=False), Column("worker_done", Boolean, nullable=False),
    Column("started_wall", TS), Column("finished_wall", TS), Column("detail", Text))
LIVE_PACKET = Table(
    "live_packet", MD, Column("run_id", BigInteger, primary_key=True), Column("bin", Integer, primary_key=True),
    Column("ts_utc", TS, nullable=False), Column("received_wall", TS, nullable=False),
    Column("gateway_id", Text, nullable=False), Column("payload_hex", Text, nullable=False))
LIVE_RAIN = Table(
    "live_rain", MD, Column("run_id", BigInteger, primary_key=True), Column("bin", Integer, primary_key=True),
    Column("ts_utc", TS, nullable=False), Column("rain_mm", Float))
STATE_FLOATS = ("value_20", "value_40", "value_60", "value_tilt", "rain_10min", "rain_72h", "ws_score", "wsr_score")
STATE_BOOLS = ("w1_alarm", "w3_alarm", "wsr_alarm", "health_ok")
STATE_TEXTS = ("quality_flag_60", "quality_flag_tilt", "health_60", "health_tilt", "temporal_class", "level")
LIVE_STATE = Table(
    "live_state", MD, Column("run_id", BigInteger, primary_key=True), Column("bin", Integer, primary_key=True),
    Column("ts_utc", TS, nullable=False), *[Column(c, Float) for c in STATE_FLOATS],
    *[Column(c, Boolean, nullable=False) for c in STATE_BOOLS if c != "health_ok"],
    *[Column(c, Text, nullable=False) for c in STATE_TEXTS[:4]], Column("health_ok", Boolean, nullable=False),
    *[Column(c, Text, nullable=False) for c in STATE_TEXTS[4:]], Column("written_wall", TS, nullable=False))
LIVE_ALERT = Table(
    "live_alert", MD, Column("run_id", BigInteger, primary_key=True), Column("event_id", Text, primary_key=True),
    Column("ts_utc", TS, nullable=False), Column("level", Text), Column("prev_level", Text),
    Column("kind", Text, nullable=False), Column("decision", Text, nullable=False), Column("status", Text, nullable=False),
    Column("channel", Text), Column("mode", Text), Column("text", Text), Column("deliveries", JSON),
    Column("state_written_wall", TS), Column("detected_wall", TS, nullable=False), Column("done_wall", TS))
LIVE_SERVICE = Table(
    "live_service", MD, Column("service", Text, primary_key=True), Column("updated_wall", TS, nullable=False),
    Column("detail", Text))
TABLES = [LIVE_RUN, LIVE_PACKET, LIVE_RAIN, LIVE_STATE, LIVE_ALERT, LIVE_SERVICE]


def now() -> datetime:
    return datetime.now(timezone.utc)


def utc(x):
    """datetime / Timestamp / str -> aware UTC Timestamp (SQLite returns naive values, stored as UTC)."""
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return None
    t = pd.Timestamp(x)
    return t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")


def live_url(url: str = None) -> str:
    url = url or os.environ.get(ENV_URL) or os.environ.get("LEWS_DB_URL")
    if url:
        return url
    SQLITE_DEFAULT.parent.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{SQLITE_DEFAULT.as_posix()}"


def _py(v):
    """numpy scalar / NaN -> plain Python value for a DB parameter."""
    if v is None:
        return None
    if isinstance(v, (np.bool_, bool)):
        return bool(v)
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (float, np.floating)):
        return None if np.isnan(v) else float(v)
    if isinstance(v, pd.Timestamp):
        return v.to_pydatetime()
    return v


class Store:
    def __init__(self, url: str = None, eng=None):
        self.url = url if eng is not None else live_url(url)
        if eng is not None:
            self.engine = eng
        elif self.url.startswith("sqlite"):
            self.engine = create_engine(self.url, connect_args={"timeout": 30})
            event.listen(self.engine, "connect", _sqlite_pragmas)
        else:
            self.engine = create_engine(self.url, connect_args={"options": "-c TimeZone=UTC"}, pool_pre_ping=True)
        self.sqlite = self.engine.dialect.name == "sqlite"

    # ------------------------------------------------------------------ schema
    def ensure_schema(self):
        """SQLite: create the tables. PostgreSQL: apply pending migrations (005_live.sql among them)."""
        if self.sqlite:
            MD.create_all(self.engine)
        else:
            from src.db.migrate import migrate
            migrate(self.engine)
        return self

    # ------------------------------------------------------------------ runs
    def request_run(self, params: dict, speed_h_per_s: float, backfill_days: float, send_requested=False,
                    preset=None) -> int:
        row = {"created_wall": now(), "status": "REQUESTED", "preset": preset, "params": json.loads(json.dumps(params)),
               "speed_h_per_s": float(speed_h_per_s), "backfill_days": float(backfill_days),
               "send_requested": bool(send_requested), "stop_requested": False, "provenance": "SIMULATED_SENSOR",
               "last_bin_emitted": -1, "last_bin_written": -1, "worker_done": False}
        with self.engine.begin() as c:
            return int(c.execute(insert(LIVE_RUN).values(**row).returning(LIVE_RUN.c.run_id)).scalar_one())

    def runs(self, statuses=None, limit=None) -> list:
        q = select(LIVE_RUN).order_by(LIVE_RUN.c.run_id.desc())
        if statuses:
            q = q.where(LIVE_RUN.c.status.in_(list(statuses)))
        if limit:
            q = q.limit(limit)
        with self.engine.connect() as c:
            return [self._run(dict(r._mapping)) for r in c.execute(q)]

    def run(self, run_id: int) -> dict:
        with self.engine.connect() as c:
            r = c.execute(select(LIVE_RUN).where(LIVE_RUN.c.run_id == int(run_id))).first()
        return self._run(dict(r._mapping)) if r is not None else None

    @staticmethod
    def _run(d: dict) -> dict:
        for k in ("created_wall", "t0_utc", "anchor_wall", "started_wall", "finished_wall"):
            d[k] = utc(d[k])
        if isinstance(d.get("params"), str):
            d["params"] = json.loads(d["params"])
        return d

    def update_run(self, run_id: int, conn=None, where_status=None, **fields) -> int:
        q = update(LIVE_RUN).where(LIVE_RUN.c.run_id == int(run_id))
        if where_status:
            q = q.where(LIVE_RUN.c.status.in_(list(where_status)))
        q = q.values(**{k: _py(v) for k, v in fields.items()})
        if conn is not None:
            return conn.execute(q).rowcount
        with self.engine.begin() as c:
            return c.execute(q).rowcount

    def request_stop(self, run_id: int):
        """Asks the simulator to stop; a run still REQUESTED is stopped at once."""
        with self.engine.begin() as c:
            c.execute(update(LIVE_RUN).where(LIVE_RUN.c.run_id == int(run_id), LIVE_RUN.c.status == "REQUESTED")
                      .values(status="STOPPED", finished_wall=now(), worker_done=True, detail="dừng trước khi chạy"))
            c.execute(update(LIVE_RUN).where(LIVE_RUN.c.run_id == int(run_id)).values(stop_requested=True))

    def set_speed(self, run_id: int, speed_h_per_s: float, wall=None):
        """New speed from now on: the clock is re-anchored at the current bin so that the sim time never jumps."""
        from src.live.clock import rebase
        r = self.run(run_id)
        if r is None:
            return
        fields = {"speed_h_per_s": float(speed_h_per_s)}
        if r["anchor_wall"] is not None:
            fields.update(rebase(r, wall or now()))
        self.update_run(run_id, **fields)

    # ------------------------------------------------------------------ simulator side
    def emit(self, run_id: int, packets: list, rain: list, last_bin: int, finished: bool = False,
             stopped: bool = False):
        """One tick of the simulator in one transaction: packets, rain, last emitted bin, end state."""
        with self.engine.begin() as c:
            if packets:
                c.execute(insert(LIVE_PACKET), packets)
            if rain:
                c.execute(insert(LIVE_RAIN), rain)
            fields = {"last_bin_emitted": int(last_bin)}
            if finished or stopped:
                fields.update(status="FINISHED" if finished else "STOPPED", finished_wall=now())
            c.execute(update(LIVE_RUN).where(LIVE_RUN.c.run_id == int(run_id)).values(**fields))

    # ------------------------------------------------------------------ worker side
    def packets(self, run_id: int) -> pd.DataFrame:
        q = select(LIVE_PACKET).where(LIVE_PACKET.c.run_id == int(run_id)).order_by(LIVE_PACKET.c.bin)
        with self.engine.connect() as c:
            df = pd.DataFrame(c.execute(q).mappings().all(), columns=[x.name for x in LIVE_PACKET.c])
        for k in ("ts_utc", "received_wall"):
            df[k] = pd.to_datetime(df[k], utc=True)
        return df

    def rain(self, run_id: int) -> pd.DataFrame:
        q = select(LIVE_RAIN).where(LIVE_RAIN.c.run_id == int(run_id)).order_by(LIVE_RAIN.c.bin)
        with self.engine.connect() as c:
            df = pd.DataFrame(c.execute(q).mappings().all(), columns=[x.name for x in LIVE_RAIN.c])
        df["ts_utc"] = pd.to_datetime(df["ts_utc"], utc=True)
        df["rain_mm"] = df["rain_mm"].astype(float)
        return df

    def write_states(self, run_id: int, rows: list, last_bin: int, done: bool = False):
        """Insert new bins (each bin once: the primary key refuses a second write) and move last_bin_written."""
        with self.engine.begin() as c:
            if rows:
                c.execute(insert(LIVE_STATE), rows)
            c.execute(update(LIVE_RUN).where(LIVE_RUN.c.run_id == int(run_id))
                      .values(last_bin_written=int(last_bin), worker_done=bool(done)))

    def states(self, run_id: int, since_bin: int = None, columns=None) -> pd.DataFrame:
        cols = [LIVE_STATE.c[k] for k in columns] if columns else [LIVE_STATE]
        q = select(*cols).where(LIVE_STATE.c.run_id == int(run_id))
        if since_bin is not None:
            q = q.where(LIVE_STATE.c.bin >= int(since_bin))
        q = q.order_by(LIVE_STATE.c.bin)
        names = columns or [x.name for x in LIVE_STATE.c]
        with self.engine.connect() as c:
            df = pd.DataFrame(c.execute(q).fetchall(), columns=names)
        for k in ("ts_utc", "written_wall"):
            if k in df:
                df[k] = pd.to_datetime(df[k], utc=True)
        for k in STATE_FLOATS:
            if k in df:
                df[k] = df[k].astype(float)
        for k in STATE_BOOLS:
            if k in df:
                df[k] = df[k].astype(bool)
        return df

    def alerts(self, run_id: int) -> pd.DataFrame:
        q = select(LIVE_ALERT).where(LIVE_ALERT.c.run_id == int(run_id)).order_by(LIVE_ALERT.c.ts_utc,
                                                                                    LIVE_ALERT.c.event_id)
        with self.engine.connect() as c:
            df = pd.DataFrame(c.execute(q).mappings().all(), columns=[x.name for x in LIVE_ALERT.c])
        for k in ("ts_utc", "state_written_wall", "detected_wall", "done_wall"):
            df[k] = pd.to_datetime(df[k], utc=True)
        return df

    # ------------------------------------------------------------------ operator app (m16_13), read only
    def last_state(self, run_id: int) -> dict:
        """The last written bin of a run (one row), or None."""
        q = (select(LIVE_STATE).where(LIVE_STATE.c.run_id == int(run_id)).order_by(LIVE_STATE.c.bin.desc()).limit(1))
        with self.engine.connect() as c:
            r = c.execute(q).mappings().first()
        if r is None:
            return None
        d = dict(r)
        for k in ("ts_utc", "written_wall"):
            d[k] = utc(d[k])
        return d

    def packet_stats(self, run_id: int) -> tuple:
        """(packets received, last bin received or -1)."""
        q = select(func.count(), func.max(LIVE_PACKET.c.bin)).where(LIVE_PACKET.c.run_id == int(run_id))
        with self.engine.connect() as c:
            n, mx = c.execute(q).one()
        return int(n), (-1 if mx is None else int(mx))

    def last_packet_wall(self):
        """Machine time of the newest packet of any run (m16_13 A1 status bar), or None."""
        with self.engine.connect() as c:
            t = c.execute(select(func.max(LIVE_PACKET.c.received_wall))).scalar_one()
        return utc(t)

    def all_alerts(self, limit: int = None) -> pd.DataFrame:
        """Alerts of every run, newest simulated time first."""
        q = select(LIVE_ALERT).order_by(LIVE_ALERT.c.ts_utc.desc(), LIVE_ALERT.c.run_id.desc(), LIVE_ALERT.c.event_id)
        if limit:
            q = q.limit(limit)
        with self.engine.connect() as c:
            df = pd.DataFrame(c.execute(q).mappings().all(), columns=[x.name for x in LIVE_ALERT.c])
        for k in ("ts_utc", "state_written_wall", "detected_wall", "done_wall"):
            df[k] = pd.to_datetime(df[k], utc=True)
        return df

    def insert_alerts(self, rows: list):
        if rows:
            with self.engine.begin() as c:
                c.execute(insert(LIVE_ALERT), rows)

    def finish_alert(self, run_id: int, event_id: str, **fields):
        with self.engine.begin() as c:
            c.execute(update(LIVE_ALERT).where(LIVE_ALERT.c.run_id == int(run_id), LIVE_ALERT.c.event_id == event_id)
                      .values(done_wall=now(), **fields))

    def mark_interrupted(self, run_id: int) -> int:
        """PENDING alerts left by a worker that stopped while sending: never sent again (at most once)."""
        with self.engine.begin() as c:
            return c.execute(update(LIVE_ALERT).where(LIVE_ALERT.c.run_id == int(run_id), LIVE_ALERT.c.status == "PENDING")
                             .values(status="INTERRUPTED", done_wall=now())).rowcount

    # ------------------------------------------------------------------ services
    def heartbeat(self, service: str, detail: str = ""):
        with self.engine.begin() as c:
            n = c.execute(update(LIVE_SERVICE).where(LIVE_SERVICE.c.service == service)
                          .values(updated_wall=now(), detail=detail)).rowcount
            if not n:
                c.execute(insert(LIVE_SERVICE).values(service=service, updated_wall=now(), detail=detail))

    def services(self) -> pd.DataFrame:
        with self.engine.connect() as c:
            df = pd.DataFrame(c.execute(select(LIVE_SERVICE)).mappings().all(), columns=["service", "updated_wall", "detail"])
        df["updated_wall"] = pd.to_datetime(df["updated_wall"], utc=True)
        return df

    def close(self):
        """Close the pooled connections (m16_13 A1: on Windows an open SQLite file cannot be deleted)."""
        self.engine.dispose()

    def ping(self) -> bool:
        with self.engine.connect() as c:
            c.execute(text("SELECT 1"))
        return True


def _sqlite_pragmas(dbapi_conn, _):
    cur = dbapi_conn.cursor()
    cur.execute("PRAGMA journal_mode=WAL")
    cur.execute("PRAGMA busy_timeout=30000")
    cur.execute("PRAGMA foreign_keys=ON")
    cur.close()
