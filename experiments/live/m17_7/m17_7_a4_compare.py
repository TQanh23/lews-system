"""m17_7 A4: other models next to the locked flume model, for the thesis table (m17_7_plan_amendment_A4.md). Descriptive.

Same runs, features, labels, augmentation and leave-one-run-out scoring as A1; models and parameters are fixed in the
amendment, committed before the first run. Nothing here changes the locked V4 file.
Run (venv of lews-app): python experiments/live/m17_7/m17_7_a4_compare.py --csv-dir <old CSVs> --new-dir <28/12 CSVs> --app <lews-app> --ai2-dir <dir>
"""
import argparse
import hashlib
import json
import os
import sys
import warnings
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

for _k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ.setdefault(_k, "1")  # one process per job

import numpy as np
import pandas as pd
from scipy.stats import chi2
from sklearn.ensemble import GradientBoostingClassifier, IsolationForest
from sklearn.metrics import f1_score, roc_auc_score
from sklearn.neighbors import KNeighborsClassifier
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC
from sklearn.utils.class_weight import compute_sample_weight

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import m17_7_a1_variants as a1  # noqa: E402
import m17_7_a3_retrain as a3  # noqa: E402
import m17_7_flume_model as base  # noqa: E402

RUN14 = "bc0384e72ed3a3957179b403586d60e3e53a6811daaaa82486a1ce8913555a5d"
DRY = {**a3.NEW, "run14": RUN14}
SUPERVISED = ("LR", "RF", "GB", "SVM", "KNN", "MLP")
CONFIGS = {"a": (base.FE + a1.AI2_FE, True), "b": (base.FE, False)}  # inputs, augmented copies


def fit(name: str, X, y, seed: int):
    """-> f(X) = score whose alarm threshold is 0."""
    w = compute_sample_weight("balanced", y)
    if name == "LR":
        m = base.logistic().fit(X, y)
    elif name == "RF":
        m = base.forest().set_params(random_state=seed).fit(X, y)
    elif name == "GB":
        m = GradientBoostingClassifier(n_estimators=100, max_depth=3, learning_rate=0.1, random_state=seed).fit(X, y, sample_weight=w)
    elif name == "SVM":
        m = make_pipeline(StandardScaler(), SVC(C=1.0, kernel="rbf", gamma="scale", class_weight="balanced")).fit(X, y)
        return m.decision_function
    elif name == "KNN":
        m = make_pipeline(StandardScaler(), KNeighborsClassifier(5)).fit(X, y)
    elif name == "MLP":
        m = make_pipeline(StandardScaler(), MLPClassifier((8,), alpha=0.01, max_iter=2000, random_state=seed))
        m.fit(X, y, mlpclassifier__sample_weight=w)
    return lambda x: m.predict_proba(x)[:, 1] - base.TAU


def fit_normal(name: str, X, seed: int):
    if name == "IF":
        m = IsolationForest(n_estimators=500, random_state=seed).fit(X)
        return lambda x: -m.decision_function(x)
    mu, inv = X.mean().to_numpy(), np.linalg.inv(np.cov(X.to_numpy().T))
    return lambda x: np.einsum("ij,jk,ik->i", x.to_numpy() - mu, inv, x.to_numpy() - mu) - chi2.ppf(0.999, len(mu))


def load_dry(new_dir: Path) -> dict:
    by_sha, out = {hashlib.sha256(p.read_bytes()).hexdigest(): p for p in new_dir.glob("*.csv")}, {}
    for run, sha in DRY.items():
        d = base.read(by_sha[sha])
        base.consecutive(d, run)
        t = (d["windowEndMillis"] - d["windowEndMillis"].iloc[0]) / 1000
        out[run] = (pd.DataFrame({k: d[c].astype(float) for k, c in a1.RAW.items()}).assign(t=t.astype(float)), np.inf)
    return out


def job(args) -> tuple:
    """One model, one configuration, one seed: (rows per run, rows per packet)."""
    warnings.filterwarnings("ignore", message="X does not have valid feature names")
    name, cfg, seed, csv_dir, new_dir, app, ai2_dir = args
    sys.path.insert(0, str(app / "backend"))
    from lews.lab.ai2 import Model
    ai2, runs, dry = Model(ai2_dir), a1.raw_runs(csv_dir), load_dry(new_dir)
    fe, aug = CONFIGS.get(cfg, (base.FE, False))
    out, packets = [], []

    def scorer(train):
        if name == "rule":
            return lambda E: E["dtilt20"].to_numpy() - 0.3
        if name == "clock":
            return lambda E: np.where(np.isfinite(E["ts"]), E["t"] - 90.0, -1e3)
        if cfg == "normal":
            f = fit_normal(name, pd.concat([a1.rows(d, ts, r) for r, (d, ts) in dry.items()])[fe], seed)
        else:
            T = a1.training(runs, train, aug, False, seed, ai2 if cfg == "a" else None)
            f = fit(name, T[fe], T["y"], seed)
        return lambda E: f(E[fe])

    for r, (d, ts) in runs.items():
        f = scorer([x for x in runs if x != r])
        E = a1.rows(d, ts, r, ai2)
        s, t = f(E), E["t"].to_numpy()
        (h, fa, lead), (h3, fa3, _) = base.judge(s >= 0, t, ts, base.HORIZON_S), base.judge(s >= 0, t, ts)
        probe = np.nan
        if np.isfinite(ts) and name != "clock":
            S = a1.rows(a1.still(d[d["t"] <= ts], np.random.default_rng(1000 + seed)), np.inf, r, ai2)
            probe = float((f(S) >= 0).any())
        out.append({"model": name, "config": cfg, "seed": seed, "run": r, "hit_120": h, "false_alarm_120": fa, "lead_s": lead,
                    "hit_180": h3, "false_alarm_180": fa3, "still_probe_alarm": probe})
        packets.append(pd.DataFrame({"model": name, "config": cfg, "seed": seed, "run": r, "y": E["y"], "s": s}))
    if cfg != "normal" and name != "clock":
        f = scorer(list(runs))
        for r, (d, ts) in dry.items():
            E = a1.rows(d, ts, r, ai2)
            out.append({"model": name, "config": cfg, "seed": seed, "run": r, "dry_alarm": float((f(E) >= 0).any())})
    return out, pd.concat(packets, ignore_index=True)


def main():
    ap = argparse.ArgumentParser()
    for k in ("csv-dir", "new-dir", "app", "ai2-dir"):
        ap.add_argument(f"--{k}", type=Path, required=True)
    a = ap.parse_args()
    dirs = (a.csv_dir, a.new_dir, a.app, a.ai2_dir)
    todo = [(n, c, s) for c in CONFIGS for n in SUPERVISED for s in a1.SEEDS] + [("IF", "normal", s) for s in a1.SEEDS] \
        + [("MAHA", "normal", 17), ("rule", "none", 17), ("clock", "none", 17)]
    with ProcessPoolExecutor() as ex:
        res = list(ex.map(job, [(*x, *dirs) for x in todo]))
    T = pd.DataFrame([x for r in res for x in r[0]])
    T.to_parquet(HERE / "m17_7_a4_per_run.parquet", index=False)
    key, cols = ["config", "model"], ["hit_120", "false_alarm_120", "hit_180", "false_alarm_180", "still_probe_alarm", "dry_alarm"]
    G = T.groupby([*key, "seed"])[cols].sum(min_count=1).astype(float)
    G["lead_s"] = T.groupby([*key, "seed"])["lead_s"].median()
    P = pd.concat([r[1] for r in res], ignore_index=True).groupby([*key, "seed"])
    G["auc"] = P.apply(lambda g: roc_auc_score(g["y"], g["s"]))
    G["f1"] = P.apply(lambda g: f1_score(g["y"], g["s"] >= 0))
    M, lo, hi = (getattr(G.groupby(key), f)() for f in ("median", "min", "max"))
    v4, labels = M.loc[("a", "LR")], {}
    for k, m in M.iterrows():
        dh, df = m["hit_120"] - v4["hit_120"], v4["false_alarm_120"] - m["false_alarm_120"]
        labels[k] = "REFERENCE" if k == ("a", "LR") else "BETTER" if min(dh, df) >= 0 and max(dh, df) >= 2 else \
            "WORSE" if max(dh, df) <= 0 and min(dh, df) <= -2 else "EQUAL"
    print(M.assign(label=pd.Series(labels)).round(3).to_string())
    print("smallest / largest over the seeds\n", lo[["hit_120", "false_alarm_120", "auc"]].join(
        hi[["hit_120", "false_alarm_120", "auc"]], rsuffix="_max").round(3).to_string())
    clean = lambda r: {k: None if pd.isna(v) else round(float(v), 4) for k, v in r.items()}
    out = {f"{c}/{n}": {"label": labels[(c, n)], "median": clean(M.loc[(c, n)]), "min": clean(lo.loc[(c, n)]), "max": clean(hi.loc[(c, n)])}
           for c, n in M.index}
    out["n"] = {"runs": len(base.RUNS), "slides": 7, "packets": int(len(res[0][1])), "positive_packets": int(res[0][1]["y"].sum())}
    lines = ",\n".join(f"{json.dumps(k)}: {json.dumps(v)}" for k, v in out.items())
    (HERE / "m17_7_a4_result.json").write_text("{\n" + lines + "\n}\n", encoding="utf-8", newline="\n")
    a1_T = pd.read_parquet(HERE / "m17_7_a1_per_run.parquet")
    for cfg, v in (("a", "V4_aug_ai2"), ("b", "V0_locked")):
        x = a1_T[a1_T["variant"] == v].set_index(["seed", "run"])[["hit_120", "false_alarm_120", "hit", "false_alarm"]]
        y = T[(T["model"] == "LR") & (T["config"] == cfg) & T["hit_120"].notna()].set_index(["seed", "run"])
        y = y.loc[x.index, ["hit_120", "false_alarm_120", "hit_180", "false_alarm_180"]]
        print(f"LR/{cfg} equals {v} of A1 in every run:", bool((x.to_numpy().astype(bool) == y.to_numpy().astype(bool)).all()))


if __name__ == "__main__":
    main()
