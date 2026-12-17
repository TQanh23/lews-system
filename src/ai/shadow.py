"""ai_shadow (m16_14 plan section 1): scores the live node with R7 through the AI service, in shadow.

Each step, for every live run that has a complete hour not yet scored: decode the packets received so far (payload v2,
raw values as R7 was trained on, lost bin = NaN; no QC), add the 10-min rain, build the 21 features of every complete
hour (src.ai.features), POST the unscored hours to the service and insert one ai_score row per hour. Hour k = bins
6k..6k+5 from t0, scored once bin 6k+5 is emitted; while the service is down the hours wait and are scored when it is
back (scored_wall says when). Reads live_run, live_packet, live_rain; writes only ai_score and its live_service
heartbeat. The worker never reads ai_score: WSR, levels and notifications do not depend on this process (gate G4).
The live node is outside R7's training domain: every row is OUT_OF_DOMAIN, role SHADOW.
"""
import time

import numpy as np
import pandas as pd
from sqlalchemy import (BigInteger, Boolean, Column, DateTime, Float, Integer, MetaData, Table, Text, func, insert,
                        select)

from src.ai.client import AIUnavailable, Client
from src.ai.features import BPH, features_from_bins
from src.iot.ingestion.payload_v2 import decode_payload_v2
from src.live.store import now, utc

SERVICE = "ai_shadow"
LIVE_SOURCE = "m13_1_reservoir_live"  # the live node: m13_1 simulate_node, not the m14_7 HYDRUS node
CHANNELS = ("soil_moisture_20cm", "soil_moisture_40cm", "soil_moisture_60cm")
SCORED_STATUSES = ("RUNNING", "FINISHED", "STOPPED")
MAX_ROWS = 5000

AI_MD = MetaData()
TS = DateTime(timezone=True)
AI_SCORE = Table(  # = db/migrations/006_ai_score.sql (PostgreSQL); SQLite gets it from here
    "ai_score", AI_MD,
    Column("run_id", BigInteger, primary_key=True), Column("hour_k", Integer, primary_key=True),
    Column("bin", Integer, nullable=False), Column("ts_utc", TS, nullable=False), Column("p", Float, nullable=False),
    Column("alarm", Boolean, nullable=False), Column("tau", Float, nullable=False), Column("model", Text, nullable=False),
    Column("model_sha256", Text, nullable=False), Column("domain", Text, nullable=False),
    Column("role", Text, nullable=False), Column("output_type", Text, nullable=False),
    Column("scored_wall", TS, nullable=False))
COLUMNS = [c.name for c in AI_SCORE.columns]


def ensure_schema(store):
    """Live tables (Store.ensure_schema: SQLite create, PostgreSQL migrations incl. 006) and, on SQLite, ai_score."""
    store.ensure_schema()
    if store.sqlite:
        AI_MD.create_all(store.engine)
    return store


def scores(store, run_id: int) -> pd.DataFrame:
    with store.engine.connect() as c:
        df = pd.DataFrame(c.execute(select(AI_SCORE).where(AI_SCORE.c.run_id == int(run_id))
                                    .order_by(AI_SCORE.c.hour_k)).mappings().all(), columns=COLUMNS)
    for col in ("ts_utc", "scored_wall"):
        df[col] = pd.to_datetime(df[col], utc=True)
    return df


def n_scored(store, run_id: int) -> int:
    with store.engine.connect() as c:
        return int(c.execute(select(func.count()).select_from(AI_SCORE).where(AI_SCORE.c.run_id == int(run_id)))
                   .scalar())


def node_bins(store, run: dict, n_bins: int) -> tuple:
    """(X (n_bins, 3) raw decoded 20/40/60 cm, NaN where no packet; rain per bin, NaN where none)."""
    X = np.full((n_bins, 3), np.nan)
    pk = store.packets(run["run_id"])
    pk = pk[pk["bin"] < n_bins]
    for b, h in zip(pk["bin"].to_numpy(int), pk["payload_hex"]):
        d = decode_payload_v2(bytes.fromhex(h))
        X[b] = [d[c] for c in CHANNELS]
    rain = np.full(n_bins, np.nan)
    rn = store.rain(run["run_id"])
    rn = rn[rn["bin"] < n_bins]
    rain[rn["bin"].to_numpy(int)] = rn["rain_mm"].to_numpy(float)
    return X, rain


class Shadow:
    def __init__(self, store, client: Client = None, log=print, source: str = LIVE_SOURCE):
        self.store, self.client, self.log, self.source = store, client or Client(), log, source
        self.ai = {"status": "UNKNOWN", "detail": ""}

    def run_step(self, run: dict, wall=None) -> int:
        """Score the complete, unscored hours of one run. Returns rows written (0 when the service is down)."""
        if run["t0_utc"] is None or int(run["last_bin_emitted"]) < BPH - 1:
            return 0
        n_hours = (int(run["last_bin_emitted"]) + 1) // BPH
        done = n_scored(self.store, run["run_id"])
        if done >= n_hours:
            return 0
        X, rain = node_bins(self.store, run, n_hours * BPH)
        F = features_from_bins(X, rain)
        have = set(scores(self.store, run["run_id"])["hour_k"].astype(int)) if done else set()
        todo = [k for k in range(n_hours) if k not in have]
        t0 = utc(run["t0_utc"])
        written = 0
        for i in range(0, len(todo), MAX_ROWS):
            ks = todo[i:i + MAX_ROWS]
            try:
                r = self.client.predict(F.iloc[ks], self.source)
            except AIUnavailable as e:
                self.ai = {"status": "AI_DOWN", "detail": str(e)}
                return written
            if len(r["p"]) != len(ks):
                self.ai = {"status": "AI_DOWN", "detail": f"service returned {len(r['p'])} scores for {len(ks)} rows"}
                return written
            self.ai = {"status": "AI_OK", "detail": f"{r['model']} sha256 {r['model_sha256'][:12]}…"}
            w = wall or now()
            rows = [{"run_id": int(run["run_id"]), "hour_k": int(k), "bin": BPH * int(k) + BPH - 1,
                     "ts_utc": (t0 + pd.Timedelta(minutes=10 * (BPH * int(k) + BPH - 1))).to_pydatetime(),
                     "p": float(p), "alarm": bool(a), "tau": float(r["tau"]), "model": r["model"],
                     "model_sha256": r["model_sha256"], "domain": r["domain"], "role": r["role"],
                     "output_type": r["output_type"], "scored_wall": w} for k, p, a in zip(ks, r["p"], r["alarm"])]
            with self.store.engine.begin() as c:
                c.execute(insert(AI_SCORE), rows)
            written += len(rows)
        return written

    def step(self, wall=None) -> dict:
        out = {}
        for run in self.store.runs(statuses=SCORED_STATUSES, limit=50):
            try:
                out[run["run_id"]] = self.run_step(run, wall)
            except Exception as e:  # noqa: BLE001 - one bad run must not stop the others (or anything else)
                self.ai = {"status": "ERROR", "detail": f"run {run['run_id']}: {type(e).__name__}: {e}"}
                self.log(f"[ai_shadow] {self.ai['detail']}")
        if not out or self.ai["status"] == "UNKNOWN":
            try:
                h = self.client.health()
                self.ai = {"status": "AI_OK", "detail": f"{h['model']} sha256 {h['model_sha256'][:12]}…"}
            except AIUnavailable as e:
                self.ai = {"status": "AI_DOWN", "detail": str(e)}
        self.store.heartbeat(SERVICE, f"{self.ai['status']} · {self.ai['detail']}"[:300])
        return out

    def serve(self, tick_s: float = 1.0):
        self.log(f"[ai_shadow] AI service {self.client.url}, source {self.source} (OUT_OF_DOMAIN), tick {tick_s} s")
        while True:
            t = time.monotonic()
            try:
                n = self.step()
                if any(n.values()):
                    self.log(f"[ai_shadow] scored {n}")
            except Exception as e:  # noqa: BLE001 - the database may be restarting; try again next tick
                self.log(f"[ai_shadow] step failed: {type(e).__name__}: {e}")
            time.sleep(max(0.0, tick_s - (time.monotonic() - t)))
