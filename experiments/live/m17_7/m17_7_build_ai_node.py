"""m17_7: input pack of the simulated node whose main forecast is R7 (60 days, 15/8-13/10/2025, 10-min bins).

A cut of m16_7_series.parquet (node k = 0 of the m14_7 CONFIRM run TT_ROSETTA3_Ks1_B2p_150_ET0_2025; HYDRUS virtual
sensors SIMULATED_SENSOR, IMERG x GPM rain HISTORICAL_REMOTE_SENSING): inside R7's training domain, a year not used to
train it or to choose tau. The run has no tilt channel: tilt is stationary noise around 0 (rng 66007), so W3 never fires.
Run from the repo root: python experiments/live/m17_7/m17_7_build_ai_node.py --out <file.parquet>
"""
import argparse
import hashlib

import numpy as np
import pandas as pd

SRC = "artifacts/results/m16_7/m16_7_series.parquet"
START, END, SEED = "2025-08-15", "2025-10-13", 66007

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    out = ap.parse_args().out
    d = pd.read_parquet(SRC).set_index("timestamp").loc[START:END]
    n = len(d)
    assert n == 60 * 144 and not d["rain_10min"].isna().any()
    lost = d[["value_20", "value_40", "value_60"]].isna().all(axis=1).to_numpy()
    tilt = np.round(np.random.default_rng(SEED).normal(0.0, 0.02, n), 2)
    tilt[lost] = np.nan
    pd.DataFrame({"timestamp": d.index, "value_20": d["value_20"].to_numpy(), "value_40": d["value_40"].to_numpy(),
                  "value_60": d["value_60"].to_numpy(), "tilt": tilt, "rain_10min": d["rain_10min"].to_numpy(),
                  "lost": lost, "provenance": "SIMULATED_SENSOR", "rain_provenance": "HISTORICAL_REMOTE_SENSING"}
                 ).to_parquet(out, index=False)
    print(n, "bins, lost", int(lost.sum()), "sha256", hashlib.sha256(open(out, "rb").read()).hexdigest())
