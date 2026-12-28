"""m17_7 A2: score flume CSVs with the LOCKED main model of the real node (small model + AI2 + augmentation), no fitting.

Reference for lews.lab: features go by packetSeq inside one power-on session (k-2 and k-6 must have arrived), the rest level
is the median of the first 6 packets of the session, and a packet without p uses the tilt rule of lews.lab.core.
Run (venv of lews-app): python experiments/live/m17_7/m17_7_score_run.py --app <lews-app> --ai2-dir <dir> file.csv ...
--no-ai2 shows the fallback; --out writes one row per packet (do not commit it: derived from the measured CSVs).
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import m17_7_flume_model as base  # noqa: E402

LOCKED = HERE / "m17_7_flume_model_ai2.json"
V4B = HERE / "m17_7_flume_model_v4b.json"  # A3, for comparison only


def score_session(d: pd.DataFrame, model: dict, small: dict, v4b: dict, ai2, core) -> pd.DataFrame:
    d = d.sort_values("packetSeq").reset_index(drop=True)
    b, by_seq = d.iloc[: base.N_BASE], d.set_index("packetSeq")
    at = lambda c, k: by_seq[c].reindex(d["packetSeq"] - k).to_numpy()
    g, v, y = d["tilt_reference_mean_deg"], d["dynamic_rms_g"], d["gyro_rms_deg_s"]
    F = pd.DataFrame({"dtilt20": np.abs(g - at(g.name, 2)), "dtilt60": np.abs(g - at(g.name, 6)),
                      "tilt_abs": (g - b[g.name].median()).abs(), "vib_log": np.log10(v / b[v.name].median()),
                      "gyro_ex": y - b[y.name].median()})
    F["ai2_warning"] = F["ai2_critical"] = np.nan
    if ai2:
        s = ai2.score(d.rename(columns={"soilMoistureRelativePct": "feature_soil_moisture_percent"}).to_dict("records"))
        F["ai2_warning"], F["ai2_critical"] = s["proba"]["Warning"], s["proba"]["Critical"]
    change = core.tilt_change(list(zip(d["windowEndMillis"], g)))
    rule = np.array([c is not None and c >= core.RULE_DEG for c in change])
    p = base.score(model, F)
    return pd.DataFrame({"packetSeq": d["packetSeq"], "p": p, "source": np.where(np.isfinite(p), "AI", "RULE"),
                         "on": np.where(np.isfinite(p), p >= model["tau"], rule).astype(bool), "rule_on": rule,
                         "p_small": base.score(small, F), "p_v4b": base.score(v4b, F)})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", type=Path, nargs="+")
    ap.add_argument("--app", type=Path, required=True)
    ap.add_argument("--ai2-dir", type=Path)
    ap.add_argument("--no-ai2", action="store_true")
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    sys.path.insert(0, str(a.app / "backend"))
    from lews.lab import ai2, core
    model, small, v4b = (json.loads(p.read_text(encoding="utf-8")) for p in (LOCKED, base.OUT, V4B))
    scorer = None if a.no_ai2 else ai2.Model(a.ai2_dir)
    if scorer and {model["ai2_sha256"], v4b["ai2_sha256"]} != {scorer.man["sha256"]}:
        raise SystemExit("AI2 file differs from the one the model learned with")
    out = []
    for f in a.files:
        d = base.read(f)
        for i, s in d.groupby((d["packetSeq"].diff() <= 0).cumsum()):  # a new power-on starts packetSeq again
            r = score_session(s, model, small, v4b, scorer, core)
            out.append(r.assign(file=f.name, session=i))
            first = r.loc[r["on"]].head(1)
            print(f"{f.name[:12]} session {i}: {len(r)} packets, AI {(r['source'] == 'AI').sum()}, max p {r['p'].max():.3f}, "
                  f"on {r['on'].sum()}, first on seq {first['packetSeq'].tolist()} {first['source'].tolist()}, "
                  f"rule on {r['rule_on'].sum()}, small model max p {r['p_small'].max():.3f} on {(r['p_small'] >= small['tau']).sum()}, "
                  f"V4b max p {r['p_v4b'].max():.3f} on {(r['p_v4b'] >= v4b['tau']).sum()}")
    if a.out:
        pd.concat(out).to_csv(a.out, index=False, lineterminator="\n")


if __name__ == "__main__":
    main()
