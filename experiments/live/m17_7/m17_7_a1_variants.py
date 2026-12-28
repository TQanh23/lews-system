"""m17_7 A1: does AI2 or data augmentation help the small flume model? (m17_7_plan_amendment_A1.md)

Leave-one-run-out on the same 8 runs, same scoring as m17_7_flume_model.py. Augmented rows come only from the runs of the
training part. The variants, the ranges and the verdict rule are fixed in the amendment, committed before the first run.
Run (venv of lews-app): python experiments/live/m17_7/m17_7_a1_variants.py --csv-dir <CSVs> --app <lews-app> --ai2-dir <dir>
"""
import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import m17_7_flume_model as base  # noqa: E402

SEEDS = (17, 29, 41, 53, 67)
N_COPIES, N_STILL = 10, 5
STRETCH, TILT_SCALE, VIB_SCALE = (0.75, 1.33), (0.7, 1.4), (0.5, 2.0)
TILT_SD, GYRO_STILL_MAX = 0.03, 0.2
AI2_FE = ["ai2_warning", "ai2_critical"]
RAW = {"tilt": "tilt_reference_mean_deg", "rms": "dynamic_rms_g", "gyro": "gyro_rms_deg_s",
       "acc": "acc_magnitude_mean_g", "var": "dynamic_variance_m_s4", "moist": "soilMoistureRelativePct"}
VARIANTS = {  # name: (augmented copies, still copies, AI2 probabilities as features)
    "V0_locked": (False, False, False), "V1_ai2": (False, False, True), "V3_aug": (True, False, False),
    "V4_aug_ai2": (True, False, True), "V5_aug_still": (True, True, False), "V6_aug_still_ai2": (True, True, True)}


def raw_runs(csv_dir: Path) -> dict:
    paths, out = base.find_runs(csv_dir), {}
    for run, (_, on, slide) in base.RUNS.items():
        d = base.read(paths[run])
        if slide is None:
            seg = (d["packetSeq"].diff().fillna(1) != 1).cumsum()
            d = d[seg == d.groupby(seg).size().idxmax()].reset_index(drop=True)
            t, ts = (d["windowEndMillis"] - d["windowEndMillis"].iloc[0]) / 1000, np.inf
        else:
            t = (pd.to_datetime(d["measurementTime"]) - pd.Timestamp(on)).dt.total_seconds()
            ts = (pd.Timestamp(slide) - pd.Timestamp(on)).total_seconds()
        base.consecutive(d, run)
        out[run] = (pd.DataFrame({k: d[c].astype(float) for k, c in RAW.items()}).assign(t=t.astype(float)), ts)
    return out


def augment(d: pd.DataFrame, ts: float, rng) -> tuple:
    """One altered copy: time after water on stretched, tilt movement and excess vibration scaled, tilt noise added."""
    s, a, v = (rng.uniform(*r) for r in (STRETCH, TILT_SCALE, VIB_SCALE))
    t = np.arange(d["t"].iloc[0], d["t"].iloc[-1] * s if d["t"].iloc[-1] > 0 else d["t"].iloc[-1], 10.0)
    src = np.where(t > 0, t / s, t)
    e = pd.DataFrame({k: np.interp(src, d["t"], d[k]) for k in RAW})
    b = slice(0, base.N_BASE)
    tilt0, rms0, gyro0 = d["tilt"][b].median(), d["rms"][b].median(), d["gyro"][b].median()
    e["tilt"] = tilt0 + a * (e["tilt"] - tilt0) + rng.normal(0, TILT_SD, len(e))
    ratio = (e["rms"] / rms0) ** (1 + np.log10(v) / 2)  # moves the vibration in log scale, leaves the rest level alone
    e["var"] *= (rms0 * ratio / e["rms"]) ** 2
    e["rms"] = rms0 * ratio
    e["gyro"] = np.maximum(gyro0 + a * (e["gyro"] - gyro0), 0.0)
    return e.assign(t=t), ts * s


def still(d: pd.DataFrame, rng) -> pd.DataFrame:
    """Made-up run "watered, soil does not move": measured vibration, tilt held at its start value plus noise."""
    e = d.copy()
    e["tilt"] = d["tilt"][: base.N_BASE].median() + rng.normal(0, TILT_SD, len(e))
    e["gyro"] = np.minimum(e["gyro"], GYRO_STILL_MAX)
    return e


def add_ai2(F: pd.DataFrame, model) -> pd.DataFrame:
    """AI2 probabilities, one call for all rows (AI2 scores each packet on its own, so batching changes nothing)."""
    cols = {"moist": "feature_soil_moisture_percent", "acc": "acc_magnitude_mean_g", "rms": "dynamic_rms_g",
            "var": "dynamic_variance_m_s4", "gyro": "gyro_rms_deg_s", "tilt": "tilt_reference_mean_deg"}
    s = model.score(F[list(cols)].rename(columns=cols).to_dict("records"))
    return F.assign(ai2_warning=np.asarray(s["proba"]["Warning"]), ai2_critical=np.asarray(s["proba"]["Critical"]),
                    ai2_label=s["label"])


def rows(d: pd.DataFrame, ts: float, run: str, model=None) -> pd.DataFrame:
    F = base.features(d.rename(columns={"tilt": RAW["tilt"], "rms": RAW["rms"], "gyro": RAW["gyro"]}))
    F = F.assign(**{k: d[k].to_numpy() for k in RAW}, run=run, t=d["t"].to_numpy(), ts=ts)
    F = F[F["t"] <= ts]
    F = F[F[base.FE].notna().all(axis=1)]
    F = F.assign(y=(F["ts"] - F["t"] <= base.HORIZON_S).astype(int)).reset_index(drop=True)
    return F if model is None else add_ai2(F, model)


def training(runs: dict, names, aug: bool, with_still: bool, seed: int, model) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    out = []
    for r in names:
        d, ts = runs[r]
        out.append(rows(d, ts, r))
        if aug:
            out += [rows(*augment(d, ts, rng), r) for _ in range(N_COPIES)]
        if with_still and np.isfinite(ts):
            out += [rows(still(d[d["t"] <= ts], rng), np.inf, r) for _ in range(N_STILL)]
    out = pd.concat(out, ignore_index=True)
    return out if model is None else add_ai2(out, model)


def run_variant(name: str, csv_dir: Path, app: Path, ai2_dir: Path) -> tuple:
    """Leave-one-run-out of one variant, then its fit on all runs; returns (rows, frozen model)."""
    sys.path.insert(0, str(app / "backend"))
    from lews.lab.ai2 import Model
    ai2, runs, out = Model(ai2_dir), raw_runs(csv_dir), []
    aug, st, use_ai2 = VARIANTS[name]
    fe, mod = base.FE + (AI2_FE if use_ai2 else []), ai2 if use_ai2 else None
    for seed in SEEDS if aug else SEEDS[:1]:
        for r, (d, ts) in runs.items():
            T = training(runs, [x for x in runs if x != r], aug, st, seed, mod)
            m = base.logistic().fit(T[fe], T["y"])
            E = rows(d, ts, r, ai2)
            S = rows(still(d[d["t"] <= ts], np.random.default_rng(1000 + seed)), np.inf, r, ai2)
            on, ps = (m.predict_proba(x[fe])[:, 1] >= base.TAU for x in (E, S))
            sets = {name: (on, ps)}
            if name == "V0_locked":
                sets["V2_v0_and_ai2"] = tuple(x & (f["ai2_label"] != "Normal").to_numpy()
                                              for x, f in ((on, E), (ps, S)))
            for v, (x, s) in sets.items():
                t = E["t"].to_numpy()
                (hit, fa, lead), (hit_h, fa_h, _) = base.judge(x, t, ts), base.judge(x, t, ts, base.HORIZON_S)
                out.append({"variant": v, "seed": seed, "run": r, "hit": hit, "false_alarm": fa, "lead_s": lead,
                            "hit_120": hit_h, "false_alarm_120": fa_h,
                            "still_probe_alarm": float(s.any()) if np.isfinite(ts) else np.nan})
    T = training(runs, list(runs), aug, st, SEEDS[0], mod)
    m = base.logistic().fit(T[fe], T["y"])
    return out, {"features": fe, "mean": m[0].mean_.tolist(), "scale": m[0].scale_.tolist(),
                 "coef": m[1].coef_[0].tolist(), "intercept": float(m[1].intercept_[0]), "tau": base.TAU,
                 "n_rows": len(T), "seed": SEEDS[0]}


def main():
    ap = argparse.ArgumentParser()
    for k in ("csv-dir", "app", "ai2-dir"):
        ap.add_argument(f"--{k}", type=Path, required=True)
    ap.add_argument("--new", type=Path, nargs="*", default=[])
    a = ap.parse_args()
    sys.path.insert(0, str(a.app / "backend"))
    from lews.lab.ai2 import Model
    ai2 = Model(a.ai2_dir)
    with ProcessPoolExecutor() as ex:
        jobs = {n: ex.submit(run_variant, n, a.csv_dir, a.app, a.ai2_dir) for n in VARIANTS}
        res = {n: j.result() for n, j in jobs.items()}
    out, frozen = [x for n in res for x in res[n][0]], {n: res[n][1] for n in res}
    T = pd.DataFrame(out)
    T.to_parquet(HERE / "m17_7_a1_per_run.parquet", index=False)
    g = T.groupby(["variant", "seed"]).agg(hit=("hit", "sum"), false_alarm=("false_alarm", "sum"),
                                           median_lead_s=("lead_s", "median"), still_probe=("still_probe_alarm", "sum"),
                                           hit_120=("hit_120", "sum"), false_alarm_120=("false_alarm_120", "sum"))
    print(g.to_string())
    v0 = g.loc[("V0_locked", SEEDS[0])]
    verdict = {}
    for name in g.index.get_level_values(0).unique():
        m = g.loc[name].median()
        dh, df = m["hit"] - v0["hit"], v0["false_alarm"] - m["false_alarm"]
        verdict[name] = {"hit": m["hit"], "false_alarm": m["false_alarm"], "median_lead_s": m["median_lead_s"],
                         "still_probe": m["still_probe"], "hit_120": m["hit_120"], "false_alarm_120": m["false_alarm_120"],
                         "label": "REFERENCE" if name == "V0_locked" else
                         "BETTER" if min(dh, df) >= 0 and max(dh, df) >= 2 else
                         "WORSE" if max(dh, df) <= 0 and min(dh, df) <= -2 else "EQUAL"}
    print(pd.DataFrame(verdict).T.to_string())
    for name, x in {"m17_7_a1_verdict.json": verdict, "m17_7_a1_models.json": frozen}.items():
        lines = ",\n".join(f"{json.dumps(k)}: {json.dumps(v)}" for k, v in x.items())
        (HERE / name).write_text("{\n" + lines + "\n}\n", encoding="utf-8", newline="\n")
    locked = json.loads(base.OUT.read_text(encoding="utf-8"))
    print(f"V0 against the locked file, largest difference over all scoring parameters: {base.gap(locked, frozen['V0_locked']):.2e}")
    for f in a.new:
        d = base.read(f)
        d = pd.DataFrame({k: d[c].astype(float) for k, c in RAW.items()}).assign(t=np.arange(len(d)) * 10.0)
        F = rows(d, np.inf, f.name, ai2)
        print(f.name, {n: [round(float(p.max()), 3), int((p >= base.TAU).sum())]
                       for n, m in frozen.items() for p in [base.score(m, F)]})


if __name__ == "__main__":
    main()
