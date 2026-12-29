"""m17_7 A5: does the simulated flume data of Hoang Khac Anh Nhat (repo landside) help the small flume model?

m17_7_plan_amendment_A5.md, committed before the first run. SIMULATED_SENSOR rows enter only the training part; every
score is on the measured run left out (PHYSICAL_SENSOR_LAB). Nothing here changes the locked V4 file.
Run (venv of lews-app): python experiments/live/m17_7/m17_7_a5_sim.py --csv-dir <old CSVs> --new-dir <28/12 CSVs>
    --app <lews-app> --ai2-dir <dir> --landside <checkout of landside at d3e86b0>
"""
import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import m17_7_a4_compare as a4  # noqa: E402  (first: sets one thread per process)

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402
from sklearn.preprocessing import StandardScaler  # noqa: E402
from sklearn.utils.class_weight import compute_sample_weight  # noqa: E402

a1, base = a4.a1, a4.base
SIM_CSV = "outputs/module_06/dataset_B_landslide/dataset_B_landslide.csv"
SIM_COLS = {**a1.RAW, "moist": "feature_soil_moisture_percent"}
SOURCES, N_S3, REST_S = ("S1", "S2", "S3"), 40, 70.0
VARIANTS = ["measured"] + [f"{m}_{s}" for m in ("both", "sim") for s in SOURCES]


def shipped(root: Path, critical: bool) -> list:
    """The three published scenarios: S1 (120 s label, cut at the start of `sliding`) or S2 (label = class Critical)."""
    out = []
    for s, g in pd.read_csv(root / SIM_CSV).groupby("scenario_id"):
        d = pd.DataFrame({k: g[c].to_numpy(float) for k, c in SIM_COLS.items()}).assign(t=g["window_end_s"].to_numpy(float))
        slide = (g["landslide_state"] == "Critical").to_numpy()
        if critical:
            F = a1.rows(d, np.inf, s)  # keeps every packet that has features
            out.append(F.assign(y=slide[base.N_BASE:].astype(int)))
        else:
            out.append(a1.rows(d, float(g["window_start_s"].to_numpy()[slide][0]), s))
    return out


def shortened(root: Path, lo: float, hi: float, seed: int) -> list:
    """S3: module 4 of landside run again with the time scale of the flume; its amplitudes are kept."""
    sys.path.insert(0, str(root))
    from config import settings
    from modules.module_04_mpu6050_simulation import signal_model as sm
    rng, cfg, out = np.random.default_rng(seed), settings.MPU6050_SIMULATION, []
    settings.SIMULATION["post_rain_duration_min"] = 0
    cfg["random_seed"] = seed * 1000
    for i in range(N_S3):
        T = rng.uniform(lo, hi)  # water on -> start of sliding
        D = (REST_S + T) / 0.85
        cfg["state_fractions"] = {"normal_end": REST_S / D, "disturbance_end": (REST_S + T * 0.30 / 0.65) / D, "pre_sliding_end": 0.85}
        x = sm.extract_mpu6050_features(sm.simulate_mpu6050_signal({"scenario_id": chr(65 + i), "rainfall_duration_min": D / 60}))
        t = (x["window_end_sample"] + 1) / cfg["sample_rate_hz"] - REST_S
        moist = 20 + 0.25 * 40 / 3600 * np.maximum(t, 0)
        d = pd.DataFrame({k: x[c].to_numpy(float) for k, c in a1.RAW.items() if k != "moist"}).assign(moist=moist, t=t)
        out.append(a1.rows(d, T, f"S3_{i}"))
    return out


def fit(real, sim, fe):
    """Logistic of V4; classes balanced inside each source, the simulated rows weigh as much as the measured ones."""
    parts = [x for x in (real, sim) if x is not None]
    n = len(parts[0])
    src = np.concatenate([np.full(len(x), n / len(x)) for x in parts])
    w = src * np.concatenate([compute_sample_weight("balanced", x["y"]) for x in parts])
    T = pd.concat(parts, ignore_index=True)
    sc = StandardScaler().fit(T[fe], sample_weight=src if len(parts) > 1 else None)
    m = LogisticRegression(C=1.0, max_iter=1000).fit(sc.transform(T[fe]), T["y"], sample_weight=w)
    return (lambda E: m.predict_proba(sc.transform(E[fe]))[:, 1] - base.TAU), m.coef_[0].tolist()


def job(args) -> list:
    cfg, seed, csv_dir, new_dir, app, ai2_dir, landside = args
    sys.path.insert(0, str(app / "backend"))
    from lews.lab.ai2 import Model
    ai2, runs, dry, out = Model(ai2_dir), a1.raw_runs(csv_dir), a4.load_dry(new_dir), []
    fe, aug = a4.CONFIGS[cfg]
    mod = ai2 if cfg == "a" else None
    fixed = {s: a1.add_ai2(pd.concat(shipped(landside, s == "S2"), ignore_index=True), ai2) for s in ("S1", "S2")}
    test = {r: a1.rows(d, ts, r, ai2) for r, (d, ts) in runs.items()}
    probe = {r: a1.rows(a1.still(d[d["t"] <= ts], np.random.default_rng(1000 + seed)), np.inf, r, ai2)
             for r, (d, ts) in runs.items() if np.isfinite(ts)}
    dry = {r: a1.rows(d, ts, r, ai2) for r, (d, ts) in dry.items()}
    for held in [*runs, None]:
        train = [r for r in runs if r != held]
        real = a1.training(runs, train, aug, False, seed, mod)
        T = [runs[r][1] for r in train if np.isfinite(runs[r][1])]
        sims = {**fixed, "S3": a1.add_ai2(pd.concat(shortened(landside, min(T), max(T), seed), ignore_index=True), ai2)}
        for v in VARIANTS:
            kind, s = (v.split("_") + [None])[:2]
            f, coef = fit(None if kind == "sim" else real, sims.get(s), fe)
            key = {"config": cfg, "variant": v, "seed": seed}
            if held is None:  # fit on the 8 runs: the four dry runs of 28/12 and the coefficients
                out += [{**key, "run": r, "dry_alarm": float((f(E) >= 0).any())} for r, E in dry.items()]
                out.append({**key, "run": "coef", **{f"coef_{k}": c for k, c in zip(fe, coef)}})
                continue
            E, ts = test[held], runs[held][1]
            on, t = f(E) >= 0, E["t"].to_numpy()
            (h, fa, lead), (h3, fa3, _) = base.judge(on, t, ts, base.HORIZON_S), base.judge(on, t, ts)
            out.append({**key, "run": held, "hit_120": h, "false_alarm_120": fa, "lead_s": lead, "hit_180": h3, "false_alarm_180": fa3,
                        "still_probe_alarm": float((f(probe[held]) >= 0).any()) if held in probe else np.nan})
    return out


def main():
    ap = argparse.ArgumentParser()
    for k in ("csv-dir", "new-dir", "app", "ai2-dir", "landside"):
        ap.add_argument(f"--{k}", type=Path, required=True)
    a = ap.parse_args()
    dirs = (a.csv_dir, a.new_dir, a.app, a.ai2_dir, a.landside)
    with ProcessPoolExecutor() as ex:
        T = pd.DataFrame([x for r in ex.map(job, [(c, s, *dirs) for c in a4.CONFIGS for s in a1.SEEDS]) for x in r])
    T.to_parquet(HERE / "m17_7_a5_per_run.parquet", index=False)
    key, cols = ["config", "variant"], ["hit_120", "false_alarm_120", "hit_180", "false_alarm_180", "still_probe_alarm", "dry_alarm"]
    G = T.groupby([*key, "seed"])[cols].sum(min_count=1).astype(float)
    G["lead_s"] = T.groupby([*key, "seed"])["lead_s"].median()
    G = G.join(T.groupby([*key, "seed"])[[c for c in T if c.startswith("coef_")]].first())
    M, lo, hi = (getattr(G.groupby(key, sort=False), f)() for f in ("median", "min", "max"))
    labels = {}
    for k, m in M.iterrows():
        ref = M.loc[(k[0], "measured")]
        dh, df = m["hit_120"] - ref["hit_120"], ref["false_alarm_120"] - m["false_alarm_120"]
        labels[k] = "REFERENCE" if k[1] == "measured" else "BETTER" if min(dh, df) >= 0 and max(dh, df) >= 2 else \
            "WORSE" if max(dh, df) <= 0 and min(dh, df) <= -2 else "EQUAL"
    print(M.assign(label=pd.Series(labels)).round(2).to_string())
    print("smallest / largest over the seeds\n", lo[cols[:2]].join(hi[cols[:2]], rsuffix="_max").to_string())
    clean = lambda r: {k: round(float(v), 4) for k, v in r.items() if pd.notna(v)}
    lines = ",\n".join(json.dumps(f"{c}/{v}") + ": " + json.dumps(
        {"label": labels[(c, v)], "median": clean(M.loc[(c, v)]), "min": clean(lo.loc[(c, v), cols]), "max": clean(hi.loc[(c, v), cols])}) for c, v in M.index)
    (HERE / "m17_7_a5_result.json").write_text("{\n" + lines + "\n}\n", encoding="utf-8", newline="\n")
    old = pd.read_parquet(HERE / "m17_7_a1_per_run.parquet")
    for cfg, v in (("a", "V4_aug_ai2"), ("b", "V0_locked")):
        x = old[old["variant"] == v].set_index(["seed", "run"])[["hit_120", "false_alarm_120", "hit", "false_alarm"]]
        y = T[(T["variant"] == "measured") & (T["config"] == cfg) & T["hit_120"].notna()].set_index(["seed", "run"])
        y = y.loc[x.index, ["hit_120", "false_alarm_120", "hit_180", "false_alarm_180"]]
        print(f"measured/{cfg} equals {v} of A1 in every run:", bool((x.to_numpy().astype(bool) == y.to_numpy().astype(bool)).all()))


if __name__ == "__main__":
    main()
