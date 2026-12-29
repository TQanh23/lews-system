"""m17_7 A2: score flume CSVs with the LOCKED main model of the real node (small model + AI2 + augmentation), no fitting.

Reference for lews.lab: features go by packetSeq inside one power-on session (k-2 and k-6 must have arrived before), the rest level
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
    """d in order of arrival: a packet sees only what arrived before it, as in the service (21/12: seq 19 came after 23, so
    seq 21 has no k-2)."""
    d = d.assign(arrival=np.arange(len(d))).sort_values("packetSeq").reset_index(drop=True)
    cols = ["tilt_reference_mean_deg", "dynamic_rms_g", "gyro_rms_deg_s"]
    rows = []
    for k, a, g, v, y in d[["packetSeq", "arrival", *cols]].itertuples(index=False):
        seen = d[d["arrival"] <= a].set_index("packetSeq")[cols]
        if (seen.index < k).sum() < base.N_BASE or k - 2 not in seen.index or k - 6 not in seen.index:
            rows.append([np.nan] * 5)
            continue
        g0, v0, y0 = seen.iloc[: base.N_BASE].median()
        rows.append([abs(g - seen.at[k - 2, cols[0]]), abs(g - seen.at[k - 6, cols[0]]), abs(g - g0), np.log10(v / v0), y - y0])
    F = pd.DataFrame(rows, columns=["dtilt20", "dtilt60", "tilt_abs", "vib_log", "gyro_ex"], dtype=float)
    F["ai2_warning"] = F["ai2_critical"] = np.nan
    if ai2:
        s = ai2.score(d.rename(columns={"soilMoistureRelativePct": "feature_soil_moisture_percent"}).to_dict("records"))
        F["ai2_warning"], F["ai2_critical"] = s["proba"]["Warning"], s["proba"]["Critical"]
    change = core.tilt_change(list(zip(d["windowEndMillis"], d[cols[0]])))
    rule = np.array([c is not None and c >= core.RULE_DEG for c in change])
    p = base.score(model, F)
    return pd.DataFrame({"packetSeq": d["packetSeq"], "p": p, "source": np.where(np.isfinite(p), "AI", "RULE"),
                         "on": np.where(np.isfinite(p), p >= model["tau"], rule).astype(bool), "rule_on": rule,
                         "p_small": base.score(small, F), "p_v4b": base.score(v4b, F)})


def boots(d: pd.DataFrame, core) -> list:
    """Power-on session of each packet, in file order, chosen as lews.lab.store does (boot time = received - windowEnd). A
    packet that arrives late (21/12: seq 19 after 23) stays in its session; a new one starts when the node was switched on again."""
    known, out = [], []
    for t, end in zip(pd.to_datetime(d["receivedAt"], utc=True), d["windowEndMillis"]):
        i = core.pick_session(known, t.timestamp(), end)
        boot = t.timestamp() - end / 1000
        if i is None:
            i = len(known)
            known.append({"boot_epoch": boot, "max_end_ms": end})
        known[i] = {"boot_epoch": min(boot, known[i]["boot_epoch"]), "max_end_ms": max(end, known[i]["max_end_ms"])}
        out.append(i)
    return out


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
        for i, s in d.groupby(boots(d, core)):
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
