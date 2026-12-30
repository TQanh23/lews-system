"""m17_7 A6: SVM on measured + simulated flume data, two classes (Warning) and three classes (Normal, Warning, Critical).

m17_7_plan_amendment_A6.md, committed before the first run. Simulated rows (SIMULATED_SENSOR, landside of Hoang Khac Anh
Nhat) enter only the training part; every score is on the measured run left out (PHYSICAL_SENSOR_LAB). A comparison only:
the two models of the product stay.
Run: python m17_7_a6_svm.py --app <lews-app> --landside <checkout of landside at d3e86b0> [--data <folders with the CSVs>]
    [--ai2-dir <dir>] [--out <folder> --excel]
With --measured-only only the models that never see a simulated row in training are run, and --landside is not needed.
"""
import argparse
import hashlib
import json
import shutil
import sys
import tempfile
import time
import warnings
from concurrent.futures import ProcessPoolExecutor, as_completed
from multiprocessing import get_context
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import m17_7_a5_sim as a5  # noqa: E402  (first: sets one thread per process)

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.metrics import average_precision_score, confusion_matrix, f1_score, precision_recall_fscore_support, roc_auc_score  # noqa: E402
from sklearn.preprocessing import StandardScaler  # noqa: E402
from sklearn.svm import SVC  # noqa: E402
from sklearn.utils.class_weight import compute_sample_weight  # noqa: E402

a4, a1, base = a5.a4, a5.a1, a5.base
SOURCES = ("S1", "S2", "S3")
TWO = ["measured"] + [f"{m}_{s}" for m in ("both", "sim") for s in SOURCES]
THREE = {"D1": TWO, "D2": [v for v in TWO if not v.endswith("S2")]}
CRITICAL_S = 60.0
LEVELS = ("Normal", "Warning", "Critical")
MAIN = ("three", "D1", "both_S3")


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
    held, seed, data, app, ai2_dir, landside = args
    sys.path.insert(0, str(app / "backend"))
    from lews.lab.ai2 import Model
    ai2, runs, out, packets, source = Model(ai2_dir), a1.raw_runs(data), [], [], []
    crit = json.loads((HERE / "m17_7_a5_sim_only_model.json").read_text(encoding="utf-8"))
    sim_on = landside is not None
    fixed = {} if not sim_on else {s: a1.add_ai2(pd.concat(a5.shipped(landside, s == "S2"), ignore_index=True), ai2) for s in ("S1", "S2")}
    ship3 = a1.add_ai2(shipped3(landside), ai2) if sim_on else None
    test = {r: full(d, ts, r, ai2) for r, (d, ts) in runs.items()}
    probe = {r: a1.rows(a1.still(d[d["t"] <= ts], np.random.default_rng(1000 + seed)), np.inf, r, ai2)
             for r, (d, ts) in runs.items() if np.isfinite(ts)}
    dry = {r: a1.rows(d, ts, r, ai2) for r, (d, ts) in a4.load_dry(data).items()}
    fe7 = a4.CONFIGS["a"][0]
    train = [r for r in runs if r != held]
    T = [runs[r][1] for r in train if np.isfinite(runs[r][1])]
    s3 = a1.add_ai2(pd.concat(a5.shortened(landside, min(T), max(T), seed), ignore_index=True), ai2) if sim_on else None
    s33 = a1.add_ai2(shortened3(landside, min(T), max(T), seed), ai2) if sim_on else None
    m3 = measured3(runs, train, seed, ai2)
    if held is not None and sim_on:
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
        for v in TWO if sim_on else TWO[:1]:
            kind, s = (v.split("_") + [None])[:2]
            f, _ = fit_svm(None if kind == "sim" else real, {**fixed, "S3": s3}.get(s), fe)
            models[("two", cfg, v)] = ((lambda E, f=f: (f(E) >= 0).astype(int)), f)
    for how, variants in THREE.items():
        for v in variants if sim_on else variants[:1]:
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
        packets.append(pd.DataFrame({**key, "run": held, "packet": np.arange(len(E)), "to": E["to"], "level": lv, "s": np.nan if f is None else f(E)}))
    return out, packets, source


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


def packet_sheets(P, name) -> tuple:
    """Usual numbers per packet, of the seed whose F1 is the middle one (AUC: median over the seeds), and the 3 x 3 matrices."""
    three, two, conf = [], [], []
    for (task, cfg, v), g in P.groupby(["task", "config", "variant"], sort=False):
        for how in (("D1", "D2") if v == "pair" else (cfg if task == "three" else "120 s",)):
            y = label3(g["to"].to_numpy(), how) if task == "three" else (g["to"].to_numpy() <= base.HORIZON_S).astype(int)
            g2, avg = g.assign(y=y)[y >= 0], "macro" if task == "three" else "binary"
            f = g2.groupby("seed")[["y", "level"]].apply(lambda x: f1_score(x["y"], x["level"], average=avg)).sort_values(kind="stable")
            x = g2[g2["seed"] == f.index[len(f) // 2]]
            head = {**name(task, cfg, v), "Nhãn": how, "Số gói": len(x), "Accuracy": float((x["y"] == x["level"]).mean())}
            pr, rc, f1, n = precision_recall_fscore_support(x["y"], x["level"], labels=range(3 if task == "three" else 2), zero_division=0)
            if task == "three":
                c = confusion_matrix(x["y"], x["level"], labels=[0, 1, 2])
                conf += [{**name(task, cfg, v), "Nhãn": how, "Thật là": a, "Số gói": int(c[i].sum()), **{f"Báo {b}": int(c[i, j]) for j, b in enumerate(LEVELS)}}
                         for i, a in enumerate(LEVELS)]
                three.append({**head, "Balanced accuracy": rc.mean(), "Macro-F1": f1.mean(),
                              **{f"{k} {a}": q[i] for i, a in enumerate(LEVELS) for k, q in (("Precision", pr), ("Recall", rc), ("F1", f1))}})
            else:
                auc, ap = (float(np.median([m(q["y"], q["s"]) for _, q in g2.groupby("seed")])) for m in (roc_auc_score, average_precision_score))
                c = confusion_matrix(x["y"], x["level"], labels=[0, 1])
                two.append({**head, "Balanced accuracy": rc.mean(), "Precision": pr[1], "Recall": rc[1], "Specificity": rc[0], "F1": f1[1], "ROC-AUC": auc,
                            "PR-AUC": ap, "TN": int(c[0, 0]), "FP": int(c[0, 1]), "FN": int(c[1, 0]), "TP": int(c[1, 1])})
    return pd.DataFrame(three), pd.DataFrame(two), pd.DataFrame(conf)


def gather(folders, into: Path):
    """Copy the 12 measured CSVs, found by SHA256, into one folder."""
    man = json.loads(base.MANIFEST.read_text(encoding="utf-8"))["training"]
    want = {man[r]["sha256"]: r for r in base.RUNS} | {sha: r for r, sha in a4.DRY.items()}
    for d in folders:
        for p in Path(d).rglob("*"):
            if p.is_file() and p.stat().st_size < 200_000 and p.suffix.lower() in ("", ".csv"):
                if run := want.pop(hashlib.sha256(p.read_bytes()).hexdigest(), None):
                    shutil.copyfile(p, into / f"{run}.csv")
    if want:
        raise SystemExit("Thiếu file đo (tìm theo SHA256), thêm thư mục chứa chúng vào --data:\n" + "\n".join(f"  {r}: {x}" for x, r in want.items()))


def report(M, lo, hi, lab, pm, P, src, same, out: Path):
    """Excel table and one figure in Vietnamese."""
    merged = MAIN in M.index
    main_ = MAIN if merged else ("three", "D1", "measured")
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from openpyxl.styles import Alignment, Font, PatternFill
    train = {"measured": "Chỉ đo thật", **{f"{m}_{s}": f"{n} {s}" for m, n in (("both", "Gộp"), ("sim", "Chỉ mô phỏng")) for s in SOURCES}}
    vi = {"BETTER": "tốt hơn", "WORSE": "kém hơn", "EQUAL": "không khác"}
    cols = {"hit_120": "Báo trúng (trên 7)", "false_alarm_120": "Báo sớm hoặc sai (trên 8)", "still_probe_alarm": "Báo khi góc đứng yên (trên 7)",
            "dry_alarm": "Báo khi không tưới (trên 4)", "crit_hit_120": "Critical trước sạt 120–20 s (trên 7)", "crit_false_120": "Critical sớm hoặc sai (trên 8)",
            "crit_after_60": "Critical trong 60 s sau mốc sạt (trên 7)"}
    three, two = [], []
    for k in M.index:
        task, cfg, v = k
        span = {f"{cols[c]}, nhỏ nhất–lớn nhất": f"{lo.loc[k, c]:.0f}–{hi.loc[k, c]:.0f}" for c in ("hit_120", "false_alarm_120")}
        if task == "three":
            n = "Cặp V4 + Critical (đang dùng)" if v == "pair" else "SVM ba lớp" + (" (phép chính)" if k == MAIN else "")
            three.append({"Mô hình": n, "Nhãn đo thật": "" if v == "pair" else cfg, "Học từ": "như hệ thống" if v == "pair" else train[v],
                          **{x: M.loc[k, c] for c, x in cols.items()}, **span, "So với cặp, mức báo chung": "mốc" if v == "pair" else vi[lab[k]["vs_pair_alarm"]],
                          "So với cặp, mức Critical": "mốc" if v == "pair" else vi[lab[k]["vs_pair_critical"]]})
        else:
            two.append({"Mô hình": "Hồi quy logistic" + (" (V4)" if cfg == "a" else " (V0)") if v == "logistic" else "SVM hai lớp",
                        "Đầu vào": "7, có tăng cường" if cfg == "a" else "5, không tăng cường", "Học từ": "Chỉ đo thật" if v == "logistic" else train[v],
                        **{x: M.loc[k, c] for c, x in cols.items() if not c.startswith("crit")}, **span, "F1 theo gói": pm.loc[(*k, "120 s"), "f1"],
                        "ROC-AUC theo gói": pm.loc[(*k, "120 s"), "auc"], "So với V4": vi[lab[k]["vs_v4"]], "So với SVM chỉ đo thật": vi[lab[k]["vs_svm_measured"]]})
    def name(task, cfg, v):
        if task == "three":
            return {"Mô hình": "Cặp V4 + Critical (đang dùng)" if v == "pair" else "SVM ba lớp" + (" (phép chính)" if (task, cfg, v) == MAIN else ""),
                    "Học từ": "như hệ thống" if v == "pair" else train[v]}
        return {"Mô hình": "Hồi quy logistic" + (" (V4)" if cfg == "a" else " (V0)") if v == "logistic" else "SVM hai lớp",
                "Đầu vào": "7, có tăng cường" if cfg == "a" else "5, không tăng cường", "Học từ": "Chỉ đo thật" if v == "logistic" else train[v]}

    p3, p2, conf = packet_sheets(P, name)
    check = [{"Phép kiểm": f"Đoán gói là đo thật hay mô phỏng ({s}), ROC-AUC", "Giá trị": v} for s, v in src.items()] + \
        [{"Phép kiểm": f"Cùng mức với SVM chỉ đo thật: SVM {'ba' if t == 'three' else 'hai'} lớp, {c}, {train[v]}", "Giá trị": x} for (t, c, v), x in ((k.split("/"), x) for k, x in same.items())]
    notes = ["Chỉ để so sánh. V4 (mức Warning) và mô hình Critical trong hệ thống giữ nguyên. Kế hoạch chốt trước khi xem số: m17_7_plan_amendment_A6.md.",
             "n = 8 lần đo trong một máng (7 lần sạt), chấm trên lần đo thật bị bỏ ra, trung vị 5 seed. Không chấm trên mô phỏng. Chênh một lần đo không có ý nghĩa.",
             "Nhãn Critical của dữ liệu đo thật là QUY ƯỚC đặt ra để thử, không phải nhãn đo được. D1: Critical = 60 s đầu sau mốc sạt (đang sạt, cùng nghĩa nhãn gốc của mô phỏng), Warning = còn không quá 120 s. D2: Critical = còn không quá 60 s, Warning = còn 60 đến 120 s.",
             "S1: 3 lần chạy mô phỏng có sẵn, nhãn tính như đo thật. S2: 3 lần chạy đó, nhãn gốc của Hoàng Khắc Anh Nhật. S3: 40 lần sinh lại, thời gian co theo máng.",
             "'Báo' là mức Warning trở lên. Báo trúng: có báo trong khoảng 120 đến 20 s trước lúc sạt. Báo sớm hoặc sai: báo sớm hơn 120 s, hoặc báo ở lần không sạt.",
             "Chi_so_ba_lop, Chi_so_hai_lop, Ma_tran_nham_lan (accuracy, precision, recall, F1...) là số theo gói, TÍNH THÊM, chỉ mô tả: các gói trong một lần đo phụ thuộc nhau, nên không dùng để xếp hạng. Lấy từ seed có F1 đứng giữa 5 seed; ROC-AUC và PR-AUC là trung vị 5 seed.",
             "Chỉ so hai dòng có CÙNG cột Nhãn. Cặp đang dùng không học theo nhãn D1 hay D2 (Critical của nó nghĩa là góc đã lệch nhiều), nên accuracy và F1 của cặp theo hai nhãn này thấp không có nghĩa là nó cảnh báo kém.",
             "Kiem_nguon: ROC-AUC gần 1 nghĩa là gói đo thật và gói mô phỏng nằm ở hai vùng tách rời. Tỷ lệ cùng mức cao nghĩa là thêm mô phỏng hầu như không đổi dự báo ở nút thật.",
             "Dữ liệu đo và dữ liệu mô phỏng máng (landside, d3e86b0) là của Hoàng Khắc Anh Nhật."]
    if not merged:  # nothing simulated was trained on
        notes = ["Bản chỉ học từ dữ liệu đo thật (--measured-only). Riêng nửa Critical của cặp đang dùng học từ mô phỏng, đã đóng băng.", *[x for x in notes if not x.startswith(("S1:", "Kiem_nguon"))]]
    with pd.ExcelWriter(out / "svm_ba_lop.xlsx", engine="openpyxl") as w:
        for n, d in (("Doc_truoc", pd.DataFrame({"Cách đọc": notes})), ("SVM_ba_lop", pd.DataFrame(three)), ("Chi_so_ba_lop", p3), ("Ma_tran_nham_lan", conf),
                     ("SVM_hai_lop", pd.DataFrame(two)), ("Chi_so_hai_lop", p2), ("Kiem_nguon", pd.DataFrame(check)))[:None if merged else -1]:
            d.to_excel(w, sheet_name=n, index=False)
            ws = w.sheets[n]
            ws.freeze_panes = "A2"
            for c in ws[1]:
                c.font, c.fill, c.alignment = Font(name="Calibri", size=11, bold=True), PatternFill("solid", fgColor="DCE9FA"), Alignment(wrap_text=True, vertical="center")
            for col in ws.columns:
                text = max((len(str(c.value)) for c in col[1:] if isinstance(c.value, str)), default=0)
                ws.column_dimensions[col[0].column_letter].width = 120 if n == "Doc_truoc" else max(13, text + 2)
                for c in col[1:]:
                    c.alignment = Alignment(wrap_text=n == "Doc_truoc", vertical="top")
                    if isinstance(c.value, float) and (not c.value.is_integer() or n.startswith("Chi_so")):
                        c.number_format = "0.000"
    print("\nSVM ba lớp, số theo gói (chỉ mô tả; chỉ so hai dòng cùng nhãn)\n" + p3.round(3).to_string(index=False))
    # levels of the pair and of the main variant along every run
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "text.color": "#191919", "pdf.fonttype": 42})
    L = P[P["task"] == "three"].groupby(["config", "variant", "run", "packet"]).agg(to=("to", "median"), level=("level", "median"))
    runs, look = [r for r in base.RUNS if r != "run1"], {1: ("#fbb315", 0.5), 2: ("#dc3c3d", 0.92)}
    fig, axes = plt.subplots(len(runs), 2, figsize=(7.6, 6.2), dpi=200, sharex=True, sharey=True, gridspec_kw={"wspace": 0.05, "hspace": 0.25})
    for j, (k, title) in enumerate(((("a", "pair"), "Cặp V4 + Critical (đang dùng)"), (main_[1:], "Một SVM ba lớp, " + ("học từ dữ liệu gộp" if merged else "chỉ học đo thật")))):
        axes[0, j].set_title(title, loc="left", fontsize=9.5)
        for i, r in enumerate(runs):
            ax, g = axes[i, j], L.loc[(*k, r)]
            ax.axvspan(-120, -20, color="#e3eefc", lw=0)
            ax.axvline(0, color="#191919", lw=1)
            ax.bar(-g["to"], 0.07, width=9.4, color="#c9c9c9", lw=0)
            for v, (colour, h) in look.items():
                q = g[np.ceil(g["level"]) == v]
                ax.bar(-q["to"], h, width=9.4, color=colour, lw=0)
            ax.set(ylim=(0, 1), xlim=(-290, 65), yticks=[], xticks=[-240, -180, -120, -60, 0, 60])
            ax.tick_params(length=0, colors="#666666")
            for s in ax.spines.values():
                s.set_visible(False)
            if j == 0:
                ax.set_ylabel(f"Lần {r[3:]}", rotation=0, ha="right", va="center")
    fig.supxlabel("Giây so với mốc sạt (vạch đen)", fontsize=9, color="#666666", y=0.075)
    fig.legend(handles=[plt.Rectangle((0, 0), 1, 1, color=c) for c in ("#c9c9c9", "#fbb315", "#dc3c3d", "#e3eefc")],
               labels=["Normal", "Warning", "Critical", "báo đúng lúc: 120 đến 20 s trước"], ncol=4, loc="lower center", bbox_to_anchor=(0.5, 0.025), frameon=False, fontsize=8.5)
    fig.text(0.01, 0.008, "Mỗi cột là một gói 10 s của lần đo bị bỏ ra khi học. " + ("SVM: nhãn D1, gộp S3. " if merged else "SVM: nhãn D1. ") + "Trung vị 5 seed. n = 8; lần 1 không sạt, không vẽ.", fontsize=7.3, color="#666666")
    fig.subplots_adjust(left=0.08, right=0.99, top=0.95, bottom=0.15)
    for e in ("png", "pdf"):
        fig.savefig(out / f"hinh_muc_theo_tung_lan.{e}")
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", type=Path, required=True)
    ap.add_argument("--landside", type=Path)
    ap.add_argument("--measured-only", action="store_true")
    ap.add_argument("--data", type=Path, nargs="+", help="default <app>/backend/results/lab")
    ap.add_argument("--ai2-dir", type=Path, help="default <app>/backend/results/lab/ai2")
    ap.add_argument("--out", type=Path, default=HERE)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--excel", action="store_true", help="also the Excel table and the figure")
    a = ap.parse_args()
    if not a.measured_only and a.landside is None:
        ap.error("--landside is needed, unless --measured-only is given")
    for f in (sys.stdout, sys.stderr):  # the console of Windows may not be UTF-8
        f.reconfigure(encoding="utf-8", errors="replace")
    lab_dir, t0 = a.app / "backend" / "results" / "lab", time.time()
    todo = [(r, s) for r in [None, *base.RUNS] for s in a1.SEEDS]
    with tempfile.TemporaryDirectory() as tmp:
        gather(a.data or [lab_dir], Path(tmp))
        dirs, done = (Path(tmp), a.app.resolve(), (a.ai2_dir or lab_dir / "ai2").resolve(), None if a.measured_only else a.landside.resolve()), {}
        with ProcessPoolExecutor(a.workers, mp_context=get_context("spawn")) as ex:
            jobs = {ex.submit(job, (*x, *dirs)): x for x in todo}
            for i, f in enumerate(as_completed(jobs), 1):
                done[jobs[f]] = f.result()
                if i % 9 == 0:
                    print(f"  {i}/{len(todo)}, {time.time() - t0:.0f} s", flush=True)
    res = [done[x] for x in todo]
    T = pd.DataFrame([x for r in res for x in r[0]])
    P = pd.concat([x for r in res for x in r[1]], ignore_index=True)
    Q = pd.concat([x for r in res for x in r[2]], ignore_index=True) if not a.measured_only else None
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
    pm = pt.groupby([*key, "labels"])[[c for c in pt if c not in (*key, "labels", "seed")]].median()
    pd.set_option("display.width", 250, "display.max_columns", 40)
    for task in ("three", "two"):
        cols = [c for c in M if task == "three" or not c.startswith("crit")]
        print(M.loc[[task], cols].assign(**{n: [lab[k][n] for k in M.index if k[0] == task] for n in lab[(task, "a", "pair" if task == "three" else "logistic")]}).to_string())
    print(pm[["f1", "accuracy", "auc"]].round(3).to_string())
    src = pd.Series(dtype=float) if Q is None else Q.groupby(["source", "seed"]).apply(lambda g: roc_auc_score(g["y"], g["s"])).groupby("source").median()
    L = P.set_index([*key, "seed", "run", "packet"])["level"].unstack("variant")
    same = {f"{t}/{c}/{v}": round(float((g[v] == g["measured"]).mean()), 4) for (t, c), g in L.groupby(level=[0, 1], sort=False)
            for v in TWO[1:] if v in g and g[v].notna().all() and "measured" in g and g["measured"].notna().all()}
    if Q is not None:
        print("source AUC (measured vs simulated):", src.round(3).to_dict(), "\nsame level as the SVM of measured data only:", same)
    clean = lambda r: {k: round(float(v), 4) for k, v in r.items() if pd.notna(v)}
    lines = ",\n".join(json.dumps("/".join(k)) + ": " + json.dumps({**lab[k], "median": clean(M.loc[k]), "min": clean(lo.loc[k]), "max": clean(hi.loc[k]),
                       "packets": {i: clean(r) for i, r in pm.loc[k].iterrows()}}) for k in M.index)
    lines += ',\n"source_auc": ' + json.dumps(src.round(4).to_dict()) + ',\n"same_level_as_measured_only": ' + json.dumps(same)
    ref_file, text = HERE / "m17_7_a6_result.json", "{\n" + lines + "\n}\n"
    if ref_file.exists():
        ref, new = json.loads(ref_file.read_text(encoding="utf-8")), json.loads(text)
        bad = [f"{k} {p} {c}: {v}, bản lưu {ref[k][p].get(c)}" for k in ref if k in new and "/" in k for p in ("median", "min", "max") for c, v in new[k][p].items()
               if v != ref[k][p].get(c)]
        print("ĐỐI CHIẾU VỚI BẢN LƯU:", "ĐẠT, mọi số đếm theo lần đo trùng" if not bad else "CÓ LỆCH\n  " + "\n  ".join(bad))
    (a.out / "m17_7_a6_result.json").write_text(text, encoding="utf-8", newline="\n")
    if a.excel:
        report(M, lo, hi, lab, pm, P, src, same, a.out)
    old = pd.read_parquet(HERE / "m17_7_a4_per_run.parquet")
    c = ["hit_120", "false_alarm_120", "hit_180", "false_alarm_180", "still_probe_alarm"]
    for cfg in "ab":
        for v, m in (("measured", "SVM"), ("logistic", "LR")):
            x = old[(old["config"] == cfg) & (old["model"] == m) & old["hit_120"].notna()].set_index(["seed", "run"])[c].astype(float)
            y = T[(T["task"] == "two") & (T["config"] == cfg) & (T["variant"] == v) & T["hit_120"].notna()].set_index(["seed", "run"])[c].astype(float)
            print(f"{v}/{cfg} equals {m} of A4 in every run:", x.equals(y.loc[x.index]))
    print(f"Xong sau {time.time() - t0:.0f} s. Kết quả ở {a.out.resolve()}")


if __name__ == "__main__":
    main()
