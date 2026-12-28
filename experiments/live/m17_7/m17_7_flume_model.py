"""m17_7: small flume model (logistic, 5 features) that says how likely the lab slope slides within the next 2 minutes.

Exploratory (n = 8 runs used, written after the runs were seen): features, label and scoring window are those of
flume_lr_plan.md (23/12) sections 3, 4 and 6; no hyperparameter or threshold was searched. Two parts:
  loro    leave-one-run-out on the 8 runs, against the tilt rule, a vibration threshold and a clock
  freeze  fit on the 8 runs, write m17_7_flume_model.json (coefficients only) and score the files named with --new
Run: python experiments/live/m17_7/m17_7_flume_model.py --csv-dir <folder with the CSVs> [--new file.csv ...]
The measured CSVs belong to Hoang Khac Anh Nhat (PHYSICAL_SENSOR_LAB): found by SHA256, never committed.
"""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

HERE = Path(__file__).resolve().parent
OUT = HERE / "m17_7_flume_model.json"
MANIFEST = HERE / "m17_7_flume_model_manifest.json"  # full SHA256 of the CSVs, columns, model file
FE = ["dtilt20", "dtilt60", "tilt_abs", "vib_log", "gyro_ex"]
TAU, HORIZON_S, N_BASE = 0.5, 120, 6
EARLY_S, LATE_S = 180, 20  # hit window of flume_lr_plan.md; wider than HORIZON_S, so 120 s is reported beside it
COLUMNS = ["packetSeq", "windowEndMillis", "measurementTime", "tilt_reference_mean_deg", "dynamic_rms_g", "gyro_rms_deg_s"]
# run: (first 10 hex of the SHA256, water on = video start, slide = first frame of the scarp); local time, labels +-5-10 s
RUNS = {
    "run1": ("6f8b145700", None, None),  # 21/12, no slide, flat base; longest part with continuous packetSeq
    "run3": ("ef0dff0576", "2026-12-22 16:28:29", "2026-12-22 16:30:59"),
    "run4": ("8eb5c9bc5b", "2026-12-23 17:01:23", "2026-12-23 17:05:43"),
    "run5": ("1e9da75fad", "2026-12-23 17:25:46", "2026-12-23 17:27:51"),
    "run6": ("735c08d5e0", "2026-12-24 14:44:24", "2026-12-24 14:48:08"),
    "run7": ("e958ca05e3", "2026-12-24 15:19:56", "2026-12-24 15:21:12"),
    "run8": ("e3f5a3ca8e", "2026-12-25 16:05:44", "2026-12-25 16:09:12"),
    "run9": ("42348932d8", "2026-12-25 16:25:22", "2026-12-25 16:26:25"),
}  # run2 (22/12 15:47, three slides known to the minute only) is not used for training


def features(d: pd.DataFrame) -> pd.DataFrame:
    """Causal features of one session with consecutive packets; NaN until 6 packets back exist."""
    g, v, y = d["tilt_reference_mean_deg"], d["dynamic_rms_g"], d["gyro_rms_deg_s"]
    b = slice(0, N_BASE)
    return pd.DataFrame({"dtilt20": (g - g.shift(2)).abs(), "dtilt60": (g - g.shift(6)).abs(),
                         "tilt_abs": (g - g[b].median()).abs(), "vib_log": np.log10(v / v[b].median()),
                         "gyro_ex": y - y[b].median()})


def read(p) -> pd.DataFrame:
    return pd.read_csv(p, encoding="utf-8-sig", index_col=False)


def find_runs(csv_dir: Path) -> dict:
    """{run: path} of the training CSVs, by full SHA256 (manifest), with their columns checked."""
    want = json.loads(MANIFEST.read_text(encoding="utf-8"))["training"]
    by_sha = {hashlib.sha256(p.read_bytes()).hexdigest(): p for p in csv_dir.iterdir()
              if p.is_file() and p.stat().st_size < 200_000}
    out = {}
    for run, (sha10, _, _) in RUNS.items():
        full = want[run]["sha256"]
        if not full.startswith(sha10) or full not in by_sha:
            raise ValueError(f"{run}: no CSV with SHA256 {full}")
        out[run] = by_sha[full]
        if missing := set(COLUMNS) - set(read(out[run]).columns):
            raise ValueError(f"{run}: columns missing {sorted(missing)}")
    return out


def consecutive(d: pd.DataFrame, run: str):
    """features() counts rows, the scorer of a live session counts packetSeq: the same only when no packet is missing."""
    if not (d["packetSeq"].diff().dropna() == 1).all():
        raise ValueError(f"{run}: packets missing, cannot be used for training")


def judge(on: np.ndarray, t: np.ndarray, ts: float, early: float = EARLY_S) -> tuple:
    """(hit, false alarm, lead) of one run: hit = an alarm from `early` to LATE_S seconds before the slide."""
    if not np.isfinite(ts):
        return False, bool(on.any()), np.nan
    win = on & (t >= ts - early) & (t <= ts - LATE_S)
    return bool(win.any()), bool((on & (t < ts - early)).any()), ts - t[win][0] if win.any() else np.nan


def load(csv_dir: Path) -> pd.DataFrame:
    paths = find_runs(csv_dir)
    parts = []
    for run, (_, on, slide) in RUNS.items():
        d = read(paths[run])
        if slide is None:
            seg = (d["packetSeq"].diff().fillna(1) != 1).cumsum()
            d = d[seg == d.groupby(seg).size().idxmax()].reset_index(drop=True)
            t, ts = (d["windowEndMillis"] - d["windowEndMillis"].iloc[0]) / 1000, np.inf
        else:
            t = (pd.to_datetime(d["measurementTime"]) - pd.Timestamp(on)).dt.total_seconds()
            ts = (pd.Timestamp(slide) - pd.Timestamp(on)).total_seconds()
        consecutive(d, run)
        F = features(d).assign(run=run, t=t, ts=ts)
        F = F[F["t"] <= ts]
        parts.append(F.assign(y=(F["ts"] - F["t"] <= HORIZON_S).astype(int)))
    return pd.concat(parts, ignore_index=True)


def logistic():
    return make_pipeline(StandardScaler(), LogisticRegression(C=1.0, class_weight="balanced", max_iter=1000))


def forest():
    return RandomForestClassifier(500, min_samples_leaf=3, class_weight="balanced", random_state=17)


def loro(A: pd.DataFrame) -> pd.DataFrame:
    ok = A[FE].notna().all(axis=1)
    on = {}
    for name, mk, fe in (("logistic", logistic, FE), ("forest", forest, FE), ("logistic_vibration_only", logistic, FE[3:])):
        p = pd.Series(np.nan, index=A.index)
        for r in RUNS:
            tr, te = ok & (A["run"] != r), ok & (A["run"] == r)
            p[te] = mk().fit(A.loc[tr, fe], A.loc[tr, "y"]).predict_proba(A.loc[te, fe])[:, 1]
        on[name] = p >= TAU
    on["rule_0.3deg_20s"] = A["dtilt20"] >= 0.3
    on["clock_90s_after_water"] = (A["t"] >= 90) & np.isfinite(A["ts"])
    rows = []
    for name, a in on.items():
        for r in RUNS:
            i = A["run"] == r
            t, ts, x = A.loc[i, "t"].to_numpy(), A.loc[i, "ts"].iloc[0], a[i].to_numpy()
            slide = np.isfinite(ts)
            (hit, false, lead), (hit_h, false_h, _) = judge(x, t, ts), judge(x, t, ts, HORIZON_S)
            rows.append({"detector": name, "run": r, "slide": slide, "hit": hit, "false_alarm": false, "lead_s": lead,
                         "hit_120": hit_h, "false_alarm_120": false_h,
                         "first_alarm_before_slide_s": ts - t[x][0] if slide and x.any() else np.nan})
    return pd.DataFrame(rows)


def freeze(A: pd.DataFrame) -> dict:
    B = A[A[FE].notna().all(axis=1)]
    m = logistic().fit(B[FE], B["y"])
    sc, lr = m[0], m[1]
    return {"model_id": "m17_7_flume_logistic_v1", "features": FE, "mean": sc.mean_.tolist(), "scale": sc.scale_.tolist(),
            "coef": lr.coef_[0].tolist(), "intercept": float(lr.intercept_[0]), "tau": TAU, "horizon_s": HORIZON_S,
            "n_base_packets": N_BASE, "n_rows": len(B), "n_positive": int(B["y"].sum()),
            "threshold_selection": "fixed at 0.5 in flume_lr_plan.md section 4, not searched",
            "training": {r: {"sha256_10": s, "water_on": on, "slide": sl} for r, (s, on, sl) in RUNS.items()},
            "provenance": "PHYSICAL_SENSOR_LAB", "status": "EXPLORATORY_N8"}


def gap(a: dict, b: dict) -> float:
    """Largest difference of the numbers that decide the score; the ordered feature names must be the same."""
    if a["features"] != b["features"]:
        raise ValueError(f"features differ: {a['features']} / {b['features']}")
    v = [np.r_[m["mean"], m["scale"], m["coef"], m["intercept"], m["tau"]] for m in (a, b)]
    return float(np.abs(v[0] - v[1]).max())


def score(model: dict, F: pd.DataFrame) -> np.ndarray:
    z = (F[model["features"]] - model["mean"]) / model["scale"]
    return 1 / (1 + np.exp(-(z.to_numpy() @ np.array(model["coef"]) + model["intercept"])))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv-dir", type=Path, required=True)
    ap.add_argument("--new", type=Path, nargs="*", default=[])
    a = ap.parse_args()
    A = load(a.csv_dir)
    T = loro(A)
    print(T.groupby("detector", sort=False).agg(hit=("hit", "sum"), false_alarm=("false_alarm", "sum"),
                                                median_lead_s=("lead_s", "median"), hit_120=("hit_120", "sum"),
                                                false_alarm_120=("false_alarm_120", "sum")).to_string())
    print(T.pivot(index="detector", columns="run", values="first_alarm_before_slide_s"))
    model = freeze(A)
    W = A[(A["t"] > 0) & np.isfinite(A["ts"])].copy()  # watering only: tilt held still, vibration as measured
    W[["dtilt20", "dtilt60", "tilt_abs"]] = 0.03
    print("watering, tilt held still, runs with p >= tau:", sorted(W.loc[score(model, W) >= TAU, "run"].unique()))
    text = json.dumps(model, indent=1, ensure_ascii=False) + "\n"
    if OUT.exists():
        old = json.loads(OUT.read_text(encoding="utf-8"))
        print(f"frozen file kept; largest parameter difference of this refit: {gap(old, model):.2e}")
        model = old
    else:
        OUT.write_text(text, encoding="utf-8", newline="\n")
    print("model sha256", hashlib.sha256(OUT.read_bytes()).hexdigest())
    for f in a.new:
        d = read(f)
        if not (d["packetSeq"].diff().dropna() == 1).all():
            print(f"{f.name}: packets missing, not scored")
            continue
        F = features(d)
        p = score(model, F)
        print(f"{f.name} {hashlib.sha256(f.read_bytes()).hexdigest()[:10]}: {len(d)} packets, scored {np.isfinite(p).sum()}, "
              f"max p {np.nanmax(p):.3f}, p >= tau {int((p >= TAU).sum())}, rule {int((F['dtilt20'] >= 0.3).sum())}")
