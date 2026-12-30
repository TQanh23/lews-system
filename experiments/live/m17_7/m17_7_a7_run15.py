"""m17_7 A7: V4 with run15 (30/12, watered) added to its training runs, comparison only (m17_7_plan_amendment_A7.md, committed
before the first fit). Same features, algorithm, tau and augmentation as V4. Nothing here changes a locked file.
Run (venv of lews-app): python experiments/live/m17_7/m17_7_a7_run15.py --csv-dir <old CSVs> --new-dir <28/12 and 30/12 CSVs> --app <lews-app>
"""
import argparse
import hashlib
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, precision_recall_fscore_support, roc_auc_score

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import m17_7_a1_variants as a1  # noqa: E402
import m17_7_a3_retrain as a3  # noqa: E402
import m17_7_flume_model as base  # noqa: E402

FE = a3.FE
RUN15 = "46fc845ac1320c8ad702a202fa6a4f9a3148da7ebfae9e1ffb1da1ff8cdc0c84"
RUN14 = "bc0384e7"
BOOT, WATER = pd.Timestamp("2026-12-30T09:07:38.67Z"), pd.Timestamp("2026-12-30T09:19:22Z")  # start of millis(), water on
CRACK_S, IF_SLIDE_S = 122.0, 288.0
SETS = ("V4", "V4c", "V4c_all", "V4c_still", "V4c_slide")
OLD = [g[0] for g in a3.OLD_GROUPS]


def table(d: pd.DataFrame, t) -> pd.DataFrame:
    return pd.DataFrame({k: d[c].astype(float) for k, c in a1.RAW.items()}).assign(t=np.asarray(t, float)).reset_index(drop=True)


def load(csv_dir: Path, new_dir: Path) -> dict:
    runs = a3.load(csv_dir, new_dir)
    by_sha = {hashlib.sha256(p.read_bytes()).hexdigest(): p for p in new_dir.glob("*.csv")}
    d = base.read(by_sha[next(s for s in by_sha if s.startswith(RUN14))])
    runs["run14"] = (table(d, (d["windowEndMillis"] - d["windowEndMillis"].iloc[0]) / 1000), np.inf)
    d = base.read(by_sha[RUN15]).sort_values("packetSeq").reset_index(drop=True)
    seg = (d["packetSeq"].diff().fillna(1) != 1).cumsum()
    d = d[seg == d.groupby(seg).size().idxmax()].reset_index(drop=True)
    assert d["packetSeq"].tolist() == list(range(38, 100))
    runs["run15"] = (table(d, d["windowEndMillis"] / 1000 + (BOOT - WATER).total_seconds()), np.inf)
    return runs


def run15_part(d: pd.DataFrame, name: str) -> tuple:
    if name == "V4c":
        return d[d["t"] <= CRACK_S].reset_index(drop=True), np.inf
    if name == "V4c_still":
        moved = (d["tilt"] - d["tilt"][: base.N_BASE].median()).abs() >= 0.3
        return d.iloc[: int(moved.to_numpy().argmax())].reset_index(drop=True), np.inf
    return d, IF_SLIDE_S if name == "V4c_slide" else np.inf


def job(args) -> tuple:
    name, seed, csv_dir, new_dir, app, ai2_dir = args
    sys.path.insert(0, str(app / "backend"))
    from lews.lab.ai2 import Model
    ai2, runs = Model(ai2_dir), load(csv_dir, new_dir)
    train = {r: runs[r] for r in OLD}
    if name != "V4":
        train["run15"] = run15_part(runs["run15"][0], name)
    out, packets = [], []
    for r in OLD:
        T = a1.training(train, [x for x in train if x != r], True, False, seed, ai2)
        m = base.logistic().fit(T[FE], T["y"])
        d, ts = runs[r]
        E = a1.rows(d, ts, r, ai2)
        p, t = m.predict_proba(E[FE])[:, 1], E["t"].to_numpy()
        (h, f, _), (h2, f2, lead) = base.judge(p >= base.TAU, t, ts), base.judge(p >= base.TAU, t, ts, base.HORIZON_S)
        S = a1.rows(a1.still(d[d["t"] <= ts], np.random.default_rng(1000 + seed)), np.inf, r, ai2)
        probe = float((m.predict_proba(S[FE])[:, 1] >= base.TAU).any()) if np.isfinite(ts) else np.nan
        out.append({"model": name, "seed": seed, "run": r, "hit_120": h2, "false_alarm_120": f2, "lead_s": lead, "hit_180": h,
                    "false_alarm_180": f, "still_probe_alarm": probe})
        packets.append(pd.DataFrame({"model": name, "seed": seed, "run": r, "y": E["y"], "p": p}))
    T = a1.training(train, list(train), True, False, seed, ai2)
    m = base.logistic().fit(T[FE], T["y"])
    frozen = {"mean": m[0].mean_.tolist(), "scale": m[0].scale_.tolist(), "coef": m[1].coef_[0].tolist(),
              "intercept": float(m[1].intercept_[0]), "tau": base.TAU, "features": FE}
    other = []
    for r in ("run10", "run11", "run13", "run14", "run12", "run15"):
        E = a1.rows(*runs[r], r, ai2)
        p = m.predict_proba(E[FE])[:, 1]
        on = p >= base.TAU
        other.append({"model": name, "seed": seed, "run": r, "packets": len(E), "max_p": p.max(), "alarms": int(on.sum()),
                      "first_alarm_t": float(E["t"][on].iloc[0]) if on.any() else np.nan,
                      "alarms_before_crack": int((on & (E["t"] <= CRACK_S)).sum()) if r == "run15" else np.nan})
    n15 = int(((T["run"] == "run15")).sum())
    return out, packets, other, (name, seed, frozen, n15, len(T))


def main():
    ap = argparse.ArgumentParser()
    for k in ("csv-dir", "new-dir", "app"):
        ap.add_argument(f"--{k}", type=Path, required=True)
    ap.add_argument("--ai2-dir", type=Path)
    a = ap.parse_args()
    with ProcessPoolExecutor() as ex:
        res = list(ex.map(job, [(n, s, a.csv_dir, a.new_dir, a.app, a.ai2_dir) for n in SETS for s in a1.SEEDS]))
    T, O = (pd.DataFrame([x for r in res for x in r[i]]) for i in (0, 2))
    T.to_parquet(HERE / "m17_7_a7_per_run.parquet", index=False)
    cols = ["hit_120", "false_alarm_120", "hit_180", "false_alarm_180", "still_probe_alarm"]
    g = T.groupby(["model", "seed"], sort=False)
    G = g[cols].sum().assign(median_lead_s=g["lead_s"].median())
    M = G.groupby("model", sort=False).median()
    label = {}
    for n in SETS[1:]:
        dh, df = M.at[n, "hit_120"] - M.at["V4", "hit_120"], M.at["V4", "false_alarm_120"] - M.at[n, "false_alarm_120"]
        label[n] = "BETTER" if min(dh, df) >= 0 and max(dh, df) >= 2 else "WORSE" if max(dh, df) <= 0 and min(dh, df) <= -2 else "EQUAL"
    M["vs_V4"] = pd.Series(label)
    print(M.to_string(), "\n", G.groupby("model", sort=False).agg(["min", "max"])[["hit_120", "false_alarm_120"]].to_string())
    K = []
    for (n, s), x in pd.concat([y for r in res for y in r[1]]).groupby(["model", "seed"], sort=False):
        on = x["p"] >= base.TAU
        pr, rc, f1, _ = precision_recall_fscore_support(x["y"], on, average="binary")
        K.append({"model": n, "seed": s, "packets": len(x), "accuracy": accuracy_score(x["y"], on), "precision": pr, "recall": rc, "f1": f1,
                  "roc_auc": roc_auc_score(x["y"], x["p"])})
    K = pd.DataFrame(K).groupby("model", sort=False).median().drop(columns="seed")
    print(K.round(3).to_string())
    print(T.pivot_table(index="model", columns="run", values=["hit_120", "false_alarm_120"], aggfunc="median", sort=False).to_string())
    N = O.groupby(["model", "run"], sort=False).median().drop(columns="seed")
    print(N.round(3).to_string())
    C = pd.DataFrame({n: dict(zip(FE, f["coef"])) | {"intercept": f["intercept"], "rows_run15": k, "rows": z} for n, s, f, k, z in
                      (r[3] for r in res) if s == a1.SEEDS[0]}).T
    print(C.round(3).to_string())
    locked = json.loads((HERE / "m17_7_flume_model_ai2.json").read_text(encoding="utf-8"))
    gap = base.gap(locked, next(r[3][2] for r in res if r[3][:2] == ("V4", a1.SEEDS[0])))
    print(f"V4 here against the locked file: {gap:.1e}")
    out = {"status": "COMPARISON_ONLY", "main": "V4c", "label": label, "keep": "V4", "v4_gap_to_locked": gap,
           **{f"per_run/{n}": r.to_dict() for n, r in M.drop(columns="vs_V4").iterrows()}, **{f"packets/{n}": r.to_dict() for n, r in K.iterrows()},
           **{f"coef/{n}": r.to_dict() for n, r in C.iterrows()},
           **{f"full_fit/{n}/{r}": {k: None if pd.isna(v) else float(v) for k, v in x.items()} for (n, r), x in N.iterrows()}, "run15_sha256": RUN15}
    (HERE / "m17_7_a7_result.json").write_text("{\n" + ",\n".join(f"{json.dumps(k)}: {json.dumps(v)}" for k, v in out.items()) + "\n}\n",
                                               encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
