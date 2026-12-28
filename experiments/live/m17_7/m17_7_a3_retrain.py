"""m17_7 A3: does V4 get better when the three measured no-water runs of 28/12 join its training set?

Same features, algorithm, tau and augmentation as V4 (A2); only the set of runs changes. Plan, labels and selection rule:
m17_7_plan_amendment_A3.md, committed before the first run. Nothing here changes the locked V4 file.
Run (venv of lews-app): python experiments/live/m17_7/m17_7_a3_retrain.py --csv-dir <old CSVs> --new-dir <28/12 CSVs> --app <lews-app> --ai2-dir <dir>
"""
import argparse
import hashlib
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import m17_7_a1_variants as a1  # noqa: E402
import m17_7_flume_model as base  # noqa: E402

FE = base.FE + a1.AI2_FE
NEW = {"run10": "95ca8eb14d49d23215951e008a596544d217467e8e3e3f868aad65d57257ff67",
       "run11": "7f198d67ad9e1125788e2ddaf95dbe8b05ee7d1668c2d991a0cd7934c5dd344a",
       "run13": "db28ec4ca5307d6030abe78476159dee29aac1048d57212149847e6f75b258fb"}
KB1 = {"run12": "cca6408d490cdbaa3003f151b1fbac5c5100ba85fac270094760961096804159"}
OLD_GROUPS = [["run1"], ["run3"], ["run4"], ["run5"], ["run6"], ["run7"], ["run8"], ["run9"]]
SETS = {"V4": (), "V4b": tuple(NEW), "S2_kb1_first14": (*NEW, "run12")}


def load(csv_dir: Path, new_dir: Path) -> dict:
    runs = a1.raw_runs(csv_dir)
    by_sha = {hashlib.sha256(p.read_bytes()).hexdigest(): p for p in new_dir.glob("*.csv")}
    for run, sha in {**NEW, **KB1}.items():
        d = base.read(by_sha[sha])
        base.consecutive(d, run)
        t = (d["windowEndMillis"] - d["windowEndMillis"].iloc[0]) / 1000
        runs[run] = (pd.DataFrame({k: d[c].astype(float) for k, c in a1.RAW.items()}).assign(t=t.astype(float)), np.inf)
    return runs


def job(args) -> tuple:
    name, seed, groups_name, csv_dir, new_dir, app, ai2_dir = args
    sys.path.insert(0, str(app / "backend"))
    from lews.lab.ai2 import Model
    ai2, runs = Model(ai2_dir), load(csv_dir, new_dir)
    train = {r: runs[r] for r in [g[0] for g in OLD_GROUPS] + list(SETS[name])}
    if "run12" in train:  # exploratory: only the packets before the tilt rule fires, label 0
        train["run12"] = (runs["run12"][0].iloc[:14].reset_index(drop=True), np.inf)
    groups = [*OLD_GROUPS, list(NEW)]
    if groups_name == "8+9":
        groups = [*OLD_GROUPS[:6], ["run8", "run9"], list(NEW)]
    out = []
    for g in groups:
        T = a1.training(train, [r for r in train if r not in g], True, False, seed, ai2)
        m = base.logistic().fit(T[FE], T["y"])
        for r in g:
            d, ts = runs[r]
            E = a1.rows(d, ts, r, ai2)
            p = m.predict_proba(E[FE])[:, 1]
            t = E["t"].to_numpy()
            (h, f, _), (h2, f2, lead) = base.judge(p >= base.TAU, t, ts), base.judge(p >= base.TAU, t, ts, base.HORIZON_S)
            S = a1.rows(a1.still(d[d["t"] <= ts], np.random.default_rng(1000 + seed)), np.inf, r, ai2)
            probe = float((m.predict_proba(S[FE])[:, 1] >= base.TAU).any()) if np.isfinite(ts) else np.nan
            out.append({"model": name, "groups": groups_name, "seed": seed, "run": r, "hit_120": h2, "false_alarm_120": f2,
                        "lead_s": lead, "hit_180": h, "false_alarm_180": f, "max_p": p.max(), "still_probe_alarm": probe})
    T = a1.training(train, list(train), True, False, seed, ai2)
    m = base.logistic().fit(T[FE], T["y"])
    frozen = {"features": FE, "mean": m[0].mean_.tolist(), "scale": m[0].scale_.tolist(), "coef": m[1].coef_[0].tolist(),
              "intercept": float(m[1].intercept_[0]), "tau": base.TAU, "n_rows": len(T), "seed": seed, "runs": list(train)}
    E = a1.rows(*runs["run12"], "run12", ai2)
    return out, name, frozen, base.score(frozen, E).round(3).tolist()


def main():
    ap = argparse.ArgumentParser()
    for k in ("csv-dir", "new-dir", "app", "ai2-dir"):
        ap.add_argument(f"--{k}", type=Path, required=True)
    a = ap.parse_args()
    dirs = (a.csv_dir, a.new_dir, a.app, a.ai2_dir)
    jobs = [(n, s, g, *dirs) for n in SETS for s in a1.SEEDS for g in ("each", "8+9") if not (n.startswith("S2") and g == "8+9")]
    with ProcessPoolExecutor() as ex:
        res = list(ex.map(job, jobs))
    T = pd.DataFrame([x for r in res for x in r[0]])
    T.to_parquet(HERE / "m17_7_a3_per_run.parquet", index=False)
    cols = ["hit_120", "false_alarm_120", "hit_180", "false_alarm_180", "still_probe_alarm"]
    G = T.groupby(["groups", "model", "seed"])[cols].sum().assign(
        median_lead_s=T.groupby(["groups", "model", "seed"])["lead_s"].median())
    M = G.groupby(["groups", "model"]).median()
    print(M.to_string())
    print(T[T["groups"] == "each"].pivot_table(index="model", columns="run", values="max_p", aggfunc="median").round(3).to_string())
    old, new = M.loc[("each", "V4")], M.loc[("each", "V4b")]
    dh, df = new["hit_120"] - old["hit_120"], old["false_alarm_120"] - new["false_alarm_120"]
    label = "BETTER" if min(dh, df) >= 0 and max(dh, df) >= 2 else "WORSE" if max(dh, df) <= 0 and min(dh, df) <= -2 else "EQUAL"
    models = {n: f for (_, n, f, _), j in zip(res, jobs) if j[1] == a1.SEEDS[0] and j[2] == "each"}
    kb1 = {n: p for (_, n, _, p), j in zip(res, jobs) if j[1] == a1.SEEDS[0] and j[2] == "each"}
    print("run12, packets 6..30:", *(f"\n  {n}: {p}" for n, p in kb1.items()))
    locked = json.loads((HERE / "m17_7_flume_model_ai2.json").read_text(encoding="utf-8"))
    print(f"V4 here against the locked file: {base.gap(locked, models['V4']):.1e}; V4b against V4: {label}")
    out = {"verdict": {"label": label, "keep": "V4b" if label == "BETTER" else "V4"},
           "median_of_seeds": {f"{g}/{n}": r.to_dict() for (g, n), r in M.iterrows()},
           "S2_kb1_first14": models["S2_kb1_first14"], "new_runs_sha256": {**NEW, **KB1}}
    v4b = {**locked, **models["V4b"], "model_id": "m17_7_flume_logistic_ai2_aug_v1b", "variant": "V4b",
           "n_rows_note": "11 measured runs plus 10 altered copies of each; the copies are not runs",
           "training": {"old_runs": locked["training"], "new_runs_sha256": NEW}, "fitted_by": "m17_7_a3_retrain.py",
           "status": "COMPARISON_ONLY"}
    for name, x in {"m17_7_a3_result.json": out, "m17_7_flume_model_v4b.json": v4b}.items():  # read by m17_7_score_run.py
        text = ",\n".join(f"{json.dumps(k)}: {json.dumps(v)}" for k, v in x.items())
        (HERE / name).write_text("{\n" + text + "\n}\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
