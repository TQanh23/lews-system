"""The node and the processing chain of a live run (m16_12 plan section 1), with the m16_6 functions only.

source(): the run's node as the Mô phỏng page builds it (simulate_node -> inject_faults -> to_envelopes), split by
bin, plus the 10-min rain series (GPM: HISTORICAL_REMOTE_SENSING, Markov: SIMULATED) that WSR reads.
process(): what the worker runs on the packets received so far: run_pipeline (ingest, QC, health) ->
node_temporal_states (W1, W3, WSR) -> node_frame -> fuse, on bins 0..last_bin. Every step is causal, so the row of a
bin equals the row of the batch run (sim_runner.run_simulation) of the same parameters: gate G1.
Simulated data; the levels are display states of a prototype, not warnings.
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd

from src.dashboard import sim_runner as sr
from src.fusion.warning.node_state import node_temporal_states
from src.iot.ingestion.contract_v2 import load_contract
from src.iot.pipeline import run_pipeline
from src.iot.simulator import rain as rain_mod
from src.iot.simulator.export import GATEWAY_ID, TRANSMISSION, to_envelopes
from src.iot.simulator.node import simulate_node
from src.iot.simulator.params import PROV_SIM, load_simulator_config

NODE_CODE = 1
DEMO = "DEMO_I6"
# m16_12 plan section 1: DEMO_I6 chosen after looking at the 48 nodes (15/12); for illustration, not an evaluation.
PRESETS = {
    DEMO: {"params": {"rain": "gpm", "start_date": "2017-06-15", "i": 6, "seed_base": 9950, "n_days": 60,
                      "qc": "CALIBRATED_THIRD_PARTY_M12_30", "rule": "wsr", "spatial": "High"},
           "backfill_days": 17.0, "speed_h_per_s": 1.0,
           "label": "Demo: nút i = 6, lớp High, mưa GPM 2017 (WARNING 03/07, DANGER 03/08, mô hình hỏng 04/08)"},
    "FAULTS_I20": {"params": {"rain": "gpm", "start_date": "2017-06-15", "i": 20, "seed_base": 9950, "n_days": 60,
                              "qc": "CALIBRATED_THIRD_PARTY_M12_30", "rule": "wsr", "spatial": "Medium",
                              "loss_extra": 0.10, "stuck": {"sensor": "soil_moisture_60cm", "start_bin": 3000,
                                                            "n_bins": 36}},
                   "backfill_days": 17.0, "speed_h_per_s": 1.0,
                   "label": "Lỗi cảm biến: nút i = 20, lớp Medium, mất thêm 10 % gói, kẹt 60 cm 6 giờ"},
    "MARKOV_I3": {"params": {"rain": "markov", "i": 3, "seed_base": 9950, "n_days": 60,
                             "qc": "CALIBRATED_THIRD_PARTY_M12_30", "rule": "wsr", "spatial": "High"},
                  "backfill_days": 17.0, "speed_h_per_s": 1.0,
                  "label": "Mưa Markov (SIMULATED): nút i = 3, lớp High"},
}


@dataclass
class Source:
    params: dict          # checked (sim_runner.check_params)
    node_id: str
    t0: pd.Timestamp      # first bin (UTC)
    n_bins: int
    bins: np.ndarray      # bin of each envelope (received bins only)
    envelopes: list       # payload v2 envelopes (to_envelopes), same order as bins
    rain_mm: np.ndarray   # mm per bin, n_bins values
    rain_provenance: str
    spatial: dict         # sim_runner.spatial_class
    summary: dict


def source(params: dict) -> Source:
    """The run's node and rain, exactly as sim_runner.run_simulation builds them (ValueError on a bad parameter)."""
    p = sr.check_params(params)
    gpm = p["rain"] == "gpm"
    node0 = simulate_node(sr.node_config(p), load_simulator_config(), rain_mod.load_gpm(sr.SITE) if gpm else None)
    node, finfo = sr.inject_faults(node0, float(p["loss_extra"]), p["stuck"])
    n_bins = int(p["n_days"]) * rain_mod.BINS_PER_DAY
    envs = to_envelopes(node, NODE_CODE)
    bins = np.flatnonzero(~node.lost)
    assert len(bins) == len(envs)
    sp = sr.spatial_class(p)
    summary = {"failed": bool(node.failed), "t_f_utc": str(node.params["t_f_utc"]) if node.failed else None,
               "n_bins_node": int(node.n), "seed": int(node.seed), **finfo}
    return Source(params=p, node_id=node.node_id, t0=pd.Timestamp(node.index[0]), n_bins=n_bins, bins=bins,
                  envelopes=envs, rain_mm=np.asarray(node.rain_input[:n_bins], dtype=float),
                  rain_provenance=sr.PROV_RS if gpm else sr.PROV_MODEL, spatial=sp, summary=summary)


def envelope(ts_utc, payload_hex: str, gateway_id: str = GATEWAY_ID) -> dict:
    """The envelope of a stored packet (to_envelopes: received at the bin time, rssi and snr unknown)."""
    t = pd.Timestamp(ts_utc)
    t = t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")
    return {"gateway_id": gateway_id, "received_at": f"{t:%Y-%m-%dT%H:%M:%S}.000+00:00", "rssi": None, "snr": None,
            "payload_hex": payload_hex}


def registry(node_id: str) -> dict:
    """= sim_registry([node]) of the run's node."""
    return {NODE_CODE: {"node_id": node_id, "provenance": PROV_SIM, "source": "src.iot.simulator (m13_1)"}}


def process(params: dict, node_id: str, t0, spatial_class: str, rain_provenance: str, envelopes: list,
            rain_mm, last_bin: int) -> pd.DataFrame:
    """Node frame (sim_runner.node_frame columns + level) of bins 0..last_bin from the envelopes received so far.
    rain_mm: at least last_bin + 1 values. None when no packet has arrived yet (run_pipeline needs one)."""
    if not envelopes or last_bin < 0:
        return None
    p = params
    index = pd.date_range(pd.Timestamp(t0), periods=int(last_bin) + 1, freq="10min")
    rain = np.asarray(rain_mm, dtype=float)[:last_bin + 1]
    if len(rain) != len(index):
        raise ValueError(f"rain has {len(rain)} bins, need {len(index)}")
    pr = run_pipeline(envelopes, load_contract(), registry(node_id), PROV_SIM, TRANSMISSION, thresholds=sr.QC[p["qc"]])
    q = pr["quarantine"]
    reasons = set(q["reason"]) if len(q) and "reason" in q else set()
    if reasons - sr.ALLOWED_QUARANTINE:
        raise ValueError(f"unexpected quarantine reasons {sorted(reasons)}")
    th = sr.detector_thresholds()
    wsr = {**sr.wsr_params(), "rain_provenance": rain_provenance}
    st = node_temporal_states(pr["qc_health"], node_id, index, th["W1_rho"], th["W3_tau"], rain_mm=rain, wsr=wsr,
                              moisture_rule=p["rule"])
    nf = sr.node_frame(st, pr["qc_health"], node_id, rain, rain_provenance)
    nf["level"] = sr.levels(st, spatial_class if spatial_class in sr.SPATIAL else "UNKNOWN")
    nf["bin"] = np.arange(len(nf))
    return nf


STATE_MAP = {"value_20": "value_20", "value_40": "value_40", "value_60": "value_60", "value_tilt": "value_tilt",
             "rain_10min": "rain_10min", "rain_72h": "rain_72h", "ws_score": "ws_score", "wsr_score": "wsr_score",
             "w1_alarm": "w1_alarm", "w3_alarm": "w3_alarm", "wsr_alarm": "wsr_alarm",
             "quality_flag_60": "quality_flag_60", "quality_flag_tilt": "quality_flag_tilt", "health_60": "health_60",
             "health_tilt": "health_tilt", "health_ok": "health_ok", "temporal_class": "temporal_class",
             "level": "level"}
COMPARE = ("level", "temporal_class", "health_ok", "w3_alarm", "wsr_alarm", "value_60", "value_tilt", "rain_72h")
