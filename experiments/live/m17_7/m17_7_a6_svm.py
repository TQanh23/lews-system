"""m17_7 A6: SVM on measured + simulated flume data, two classes (Warning) and three classes (Normal, Warning, Critical).

m17_7_plan_amendment_A6.md, committed before the first run. Simulated rows (SIMULATED_SENSOR, landside of Hoang Khac Anh
Nhat) enter only the training part; every score is on the measured run left out (PHYSICAL_SENSOR_LAB). A comparison only:
the two models of the product stay.
Run (venv of lews-app): python experiments/live/m17_7/m17_7_a6_svm.py --csv-dir <old CSVs> --new-dir <28/12 CSVs>
    --app <lews-app> --ai2-dir <dir> --landside <checkout of landside at d3e86b0> [--out <folder>]
"""
import argparse
import json
import sys
import warnings
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import m17_7_a5_sim as a5  # noqa: E402  (first: sets one thread per process)

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.metrics import confusion_matrix, f1_score, roc_auc_score  # noqa: E402
from sklearn.preprocessing import StandardScaler  # noqa: E402
from sklearn.svm import SVC  # noqa: E402
from sklearn.utils.class_weight import compute_sample_weight  # noqa: E402

a4, a1, base = a5.a4, a5.a1, a5.base
SOURCES = ("S1", "S2", "S3")
TWO = ["measured"] + [f"{m}_{s}" for m in ("both", "sim") for s in SOURCES]
THREE = {"D1": TWO, "D2": [v for v in TWO if not v.endswith("S2")]}
CRITICAL_S = 60.0
LEVELS = ("Normal", "Warning", "Critical")


def label3(to: np.ndarray, how: str) -> np.ndarray:
    """0, 1, 2 from the seconds left to the slide (negative after it); -1 = not used."""
    y = np.where(to > base.HORIZON_S, 0, 1)
    if how == "D1":
        return np.where(to < -CRITICAL_S, -1, np.where(to < 0, 2, y))
    return np.where(to < 0, -1, np.where(to <= CRITICAL_S, 2, y))


def full(d, ts, run, ai2=None) -> pd.DataFrame:
    """Every packet with features, also the ones after the slide; `to` = seconds left to the slide."""
    return a1.rows(d, np.inf, run, ai2).assign(to=lambda F: ts - F["t"])


def measured3(runs, names, seed, ai2) -> pd.DataFrame:
    """The runs and altered copies of a1.training (same random draws), kept after the slide too."""
    rng, out = np.random.default_rng(seed), []
    for r in names:
        d, ts = runs[r]
        out.append(full(d, ts, r))
        out += [full(*a1.augment(d, ts, rng), r) for _ in range(a1.N_COPIES)]
    return a1.add_ai2(pd.concat(out, ignore_index=True), ai2)


def shipped3(root: Path) -> pd.DataFrame:
    out = []
    for s, g in pd.read_csv(root / a5.SIM_CSV).groupby("scenario_id"):
        d = pd.DataFrame({k: g[c].to_numpy(float) for k, c in a5.SIM_COLS.items()}).assign(t=g["window_end_s"].to_numpy(float))
        state = g["landslide_state"].map(LEVELS.index).to_numpy()
        slide = float(g["window_start_s"].to_numpy()[state == 2][0])
        out.append(full(d, slide, s).assign(state=state[base.N_BASE:]))
    return pd.concat(out, ignore_index=True)


def shortened3(root, lo, hi, seed) -> pd.DataFrame:
    """S3 of A5, unchanged, with the packets after the start of sliding kept."""
    rows = a1.rows
    try:
        a1.rows = lambda d, T, name: (d, T, name)
        made = a5.shortened(root, lo, hi, seed)
    finally:
        a1.rows = rows
    return pd.concat([full(*x) for x in made], ignore_index=True)


def fit_svm(real, sim, fe):
    """SVM of A4 with the weights of A5: classes balanced inside each source, both sources weigh the same."""
    parts = [x for x in (real, sim) if x is not None]
    n = len(parts[0])
    src = np.concatenate([np.full(len(x), n / len(x)) for x in parts])
    w = src * np.concatenate([compute_sample_weight("balanced", x["y"]) for x in parts])
    T = pd.concat([x[[*fe, "y"]] for x in parts], ignore_index=True)
    sc = StandardScaler().fit(T[fe], sample_weight=src if len(parts) > 1 else None)
    m = SVC(C=1.0, kernel="rbf", gamma="scale").fit(sc.transform(T[fe]), T["y"], sample_weight=w)
    return (lambda E: m.decision_function(sc.transform(E[fe]))), (lambda E: m.predict(sc.transform(E[fe])).astype(int))


def source_check(measured, held, sims, seed, fe, fold) -> list:
    """Can the inputs tell measured from simulated packets? Scored on the run and the simulated rows left out."""
    out = []
    for s, (sim, new) in sims.items():
        if new is None:
            ids = sorted(sim["run"].unique())
            new, sim = sim[sim["run"] == ids[fold % len(ids)]], sim[sim["run"] != ids[fold % len(ids)]]
        T = pd.concat([measured.assign(y=0), sim.assign(y=1)], ignore_index=True)
        f, _ = fit_svm(T, None, fe)
        out += [pd.DataFrame({"source": s, "seed": seed, "y": y, "s": f(E)}) for y, E in ((0, held), (1, new))]
    return out


def used(F, how) -> pd.DataFrame:
    F = F.assign(y=F["state"] if how == "state" else label3(F["to"].to_numpy(), how))
    return F[F["y"] >= 0]


def first(on, t, ts) -> float:
    return float(ts - t[on][0]) if on.any() and np.isfinite(ts) else np.nan


def score(key, run, E, ts, level, probe) -> dict:
    """One run left out. `level` 0..2 per packet of E (E may hold packets after the slide)."""
    t = E["t"].to_numpy()
    pre, on, cr = t <= ts, level >= 1, level == 2
    (h, fa, lead), (h3, fa3, _) = (base.judge(on[pre], t[pre], ts, x) for x in (base.HORIZON_S, base.EARLY_S))
    ch, cf, _ = base.judge(cr[pre], t[pre], ts, base.HORIZON_S)
    after = bool((cr & (t > ts) & (t <= ts + CRITICAL_S)).any())
    return {**key, "run": run, "hit_120": h, "false_alarm_120": fa, "lead_s": lead, "hit_180": h3, "false_alarm_180": fa3,
            "still_probe_alarm": np.nan if probe is None else float((probe >= 1).any()),
            "crit_hit_120": ch, "crit_false_120": cf, "crit_before": bool(cr[pre].any()) if np.isfinite(ts) else False,
            "crit_after_60": after, "crit_still_probe": np.nan if probe is None else float((probe == 2).any()),
            "first_alarm_s": first(on, t, ts), "first_critical_s": first(cr, t, ts)}


def job(args) -> tuple:
    warnings.filterwarnings("ignore")
    seed, csv_dir, new_dir, app, ai2_dir, landside = args
    sys.path.insert(0, str(app / "backend"))
    from lews.lab.ai2 import Model
    ai2, runs, out, packets, source = Model(ai2_dir), a1.raw_runs(csv_dir), [], [], []
    crit = json.loads((HERE / "m17_7_a5_sim_only_model.json").read_text(encoding="utf-8"))
    fixed = {s: a1.add_ai2(pd.concat(a5.shipped(landside, s == "S2"), ignore_index=True), ai2) for s in ("S1", "S2")}
    ship3 = a1.add_ai2(shipped3(landside), ai2)
    test = {r: full(d, ts, r, ai2) for r, (d, ts) in runs.items()}
    probe = {r: a1.rows(a1.still(d[d["t"] <= ts], np.random.default_rng(1000 + seed)), np.inf, r, ai2)
             for r, (d, ts) in runs.items() if np.isfinite(ts)}
    dry = {r: a1.rows(d, ts, r, ai2) for r, (d, ts) in a4.load_dry(new_dir).items()}
    fe7 = a4.CONFIGS["a"][0]
    for held in [*runs, None]:
        train = [r for r in runs if r != held]
        T = [runs[r][1] for r in train if np.isfinite(runs[r][1])]
        s3 = a1.add_ai2(pd.concat(a5.shortened(landside, min(T), max(T), seed), ignore_index=True), ai2)
        s33 = a1.add_ai2(shortened3(landside, min(T), max(T), seed), ai2)
        m3 = measured3(runs, train, seed, ai2)
        if held is not None:
            new = a1.add_ai2(shortened3(landside, min(T), max(T), seed + 1000), ai2)
            sims = {"S1": (used(ship3, "D1"), None), "S2": (used(ship3, "state"), None), "S3": (used(s33, "D1"), used(new, "D1"))}
            source += source_check(used(m3, "D1"), used(test[held], "D1"), sims, seed, fe7, list(runs).index(held))
        models = {}  # (task, config, variant): (level(E), score(E) or None)
        for cfg, (fe, aug) in a4.CONFIGS.items():
            real = a1.training(runs, train, aug, False, seed, ai2 if cfg == "a" else None)
            v4 = a4.fit("LR", real[fe], real["y"], seed)
            models[("two", cfg, "logistic")] = ((lambda E, f=v4, fe=fe: (f(E[fe]) >= 0).astype(int)), (lambda E, f=v4, fe=fe: f(E[fe])))
            if cfg == "a":
                models[("three", cfg, "pair")] = ((lambda E, f=v4, fe=fe: np.where(
                    base.score(crit, E) >= crit["tau"], 2, (f(E[fe]) >= 0).astype(int))), None)
            for v in TWO:
                kind, s = (v.split("_") + [None])[:2]
                f, _ = fit_svm(None if kind == "sim" else real, {**fixed, "S3": s3}.get(s), fe)
                models[("two", cfg, v)] = ((lambda E, f=f: (f(E) >= 0).astype(int)), f)
        for how, variants in THREE.items():
            for v in variants:
                kind, s = (v.split("_") + [None])[:2]
                sim = None if s is None else used(ship3, "state") if s == "S2" else used(ship3 if s == "S1" else s33, how)
                models[("three", how, v)] = (fit_svm(None if kind == "sim" else used(m3, how), sim, fe7)[1], None)
        for (task, cfg, v), (level, f) in models.items():
            key = {"task": task, "config": cfg, "variant": v, "seed": seed}
            if held is None:
                for r, E in dry.items():
                    lv = level(E)
                    out.append({**key, "run": r, "dry_alarm": float((lv >= 1).any()), "crit_dry": float((lv == 2).any())})
                continue
            E, ts = test[held], runs[held][1]
            if task == "two":
                E = E[E["to"] >= 0].reset_index(drop=True)
            lv = level(E)
            out.append(score(key, held, E, ts, lv, level(probe[held]) if held in probe else None))
            packets.append(pd.DataFrame({**key, "run": held, "to": E["to"], "level": lv, "s": np.nan if f is None else f(E)}))
    return out, pd.concat(packets, ignore_index=True), pd.concat(source, ignore_index=True)


def verdict(m, ref, hit, false) -> str:
    dh, df = m[hit] - ref[hit], ref[false] - m[false]
    return "BETTER" if min(dh, df) >= 0 and max(dh, df) >= 2 else "WORSE" if max(dh, df) <= 0 and min(dh, df) <= -2 else "EQUAL"


def packet_table(P) -> pd.DataFrame:
    """Descriptive numbers per packet and seed."""
    out = []
    for (task, cfg, v, seed), g in P.groupby(["task", "config", "variant", "seed"]):
        key = {"task": task, "config": cfg, "variant": v, "seed": seed}
        if task == "two":
            y = (g["to"] <= base.HORIZON_S).astype(int)
            out.append({**key, "labels": "120 s", "f1": f1_score(y, g["level"]), "accuracy": (y == g["level"]).mean(), "auc": roc_auc_score(y, g["s"])})
            continue
        for how in (("D1", "D2") if v == "pair" else (cfg,)):
            y = label3(g["to"].to_numpy(), how)
            k = y >= 0
            c = confusion_matrix(y[k], g["level"][k], labels=[0, 1, 2])
            out.append({**key, "labels": how, "f1": f1_score(y[k], g["level"][k], average="macro"), "accuracy": np.trace(c) / c.sum(),
                        **{f"{a[0]}_as_{b[0]}": int(c[i, j]) for i, a in enumerate(LEVELS) for j, b in enumerate(LEVELS)}})
    return pd.DataFrame(out)


def main():
    ap = argparse.ArgumentParser()
    for k in ("csv-dir", "new-dir", "app", "ai2-dir", "landside"):
        ap.add_argument(f"--{k}", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=HERE)
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    dirs = tuple(p.resolve() for p in (a.csv_dir, a.new_dir, a.app, a.ai2_dir, a.landside))
    with ProcessPoolExecutor(a.workers, mp_context=get_context("spawn")) as ex:
        res = list(ex.map(job, [(s, *dirs) for s in a1.SEEDS]))
    T = pd.DataFrame([x for r in res for x in r[0]])
    P, Q = (pd.concat([r[i] for r in res], ignore_index=True) for i in (1, 2))
    a.out.mkdir(parents=True, exist_ok=True)
    T.to_parquet(a.out / "m17_7_a6_per_run.parquet", index=False)
    key = ["task", "config", "variant"]
    cnt = ["hit_120", "false_alarm_120", "hit_180", "false_alarm_180", "still_probe_alarm", "dry_alarm",
           "crit_hit_120", "crit_false_120", "crit_before", "crit_after_60", "crit_still_probe", "crit_dry"]
    G = T.groupby([*key, "seed"], sort=False)[cnt].sum(min_count=1).astype(float)
    G["lead_s"] = T.groupby([*key, "seed"], sort=False)["lead_s"].median()
    M, lo, hi = (getattr(G.groupby(key, sort=False), f)() for f in ("median", "min", "max"))
    lab = {}
    for k, m in M.iterrows():
        if k[0] == "two":
            lab[k] = {"vs_v4": verdict(m, M.loc[("two", "a", "logistic")], "hit_120", "false_alarm_120"),
                      "vs_svm_measured": verdict(m, M.loc[("two", k[1], "measured")], "hit_120", "false_alarm_120")}
        else:
            ref = M.loc[("three", "a", "pair")]
            lab[k] = {"vs_pair_alarm": verdict(m, ref, "hit_120", "false_alarm_120"), "vs_pair_critical": verdict(m, ref, "crit_hit_120", "crit_false_120")}
    pt = packet_table(P)
    pt.to_parquet(a.out / "m17_7_a6_packet_metrics.parquet", index=False)
    pm = pt.groupby([*key, "labels"], sort=False)[["f1", "accuracy", "auc"]].median()
    pd.set_option("display.width", 250, "display.max_columns", 40)
    for task in ("three", "two"):
        cols = [c for c in M if task == "three" or not c.startswith("crit")]
        print(M.loc[[task], cols].assign(**{n: [lab[k][n] for k in M.index if k[0] == task] for n in lab[(task, "a", "pair" if task == "three" else "logistic")]}).to_string())
    print(pm.round(3).to_string())
    src = Q.groupby(["source", "seed"]).apply(lambda g: roc_auc_score(g["y"], g["s"])).groupby("source").median()
    L = P.set_index([*key, "seed", "run", "to"])["level"].unstack("variant")
    same = {f"{t}/{c}/{v}": round(float((g[v] == g["measured"]).mean()), 4) for (t, c), g in L.groupby(level=[0, 1], sort=False)
            for v in TWO[1:] if v in g and g[v].notna().all() and "measured" in g and g["measured"].notna().all()}
    print("source AUC (measured vs simulated):", src.round(3).to_dict(), "\nsame level as the SVM of measured data only:", same)
    clean = lambda r: {k: round(float(v), 4) for k, v in r.items() if pd.notna(v)}
    lines = ",\n".join(json.dumps("/".join(k)) + ": " + json.dumps({**lab[k], "median": clean(M.loc[k]), "min": clean(lo.loc[k]), "max": clean(hi.loc[k]),
                       "packets": {i: clean(r) for i, r in pm.loc[k].iterrows()}}) for k in M.index)
    lines += ',\n"source_auc": ' + json.dumps(src.round(4).to_dict()) + ',\n"same_level_as_measured_only": ' + json.dumps(same)
    (a.out / "m17_7_a6_result.json").write_text("{\n" + lines + "\n}\n", encoding="utf-8", newline="\n")
    old = pd.read_parquet(HERE / "m17_7_a4_per_run.parquet")
    c = ["hit_120", "false_alarm_120", "hit_180", "false_alarm_180", "still_probe_alarm"]
    for cfg in "ab":
        for v, m in (("measured", "SVM"), ("logistic", "LR")):
            x = old[(old["config"] == cfg) & (old["model"] == m) & old["hit_120"].notna()].set_index(["seed", "run"])[c].astype(float)
            y = T[(T["task"] == "two") & (T["config"] == cfg) & (T["variant"] == v) & T["hit_120"].notna()].set_index(["seed", "run"])[c].astype(float)
            print(f"{v}/{cfg} equals {m} of A4 in every run:", x.equals(y.loc[x.index]))


if __name__ == "__main__":
    main()
