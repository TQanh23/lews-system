"""m17_6 gates B1-B3 (artifacts/decisions/m17_6_lab_ai2_plan.md): AI2 of Hoàng Khắc Anh Nhật on the measured flume runs.

  python experiments/m17/run_m17_6_ai2.py --app D:/lews-app --landside D:/landside --lab D:/lews-app/backend/results/lab
Run it with the venv of lews-app (scikit-learn 1.8.0). Reads the nine CSVs in --lab (never in git; another SHA256 stops
the script) and the simulated dataset B of the clone --landside at d3e86b0. Writes results/m17_6/ and
artifacts/gates/m17_6_gate_result.json (B4 and B5, measured by hand, are kept by a rerun).
"""
import argparse
import contextlib
import hashlib
import json
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT, GATE = ROOT / "results" / "m17_6", ROOT / "artifacts" / "gates" / "m17_6_gate_result.json"
# file -> (SHA256, water on, first visible scarp or slide; Vietnam time, None = not known / none)
RUNS = {
    "run1_2112": ("6f8b1457009b15bea7a044cf639a7db69a7f8e61c153857ddb9209d1ecba4907", None, None),
    "run2_2212": ("ee4269879d175b2bfb8cc81cc9f8682214812687fcb4e31579b047c4af1fb530", None, "2026-12-22 15:51:00"),
    "run3_2212": ("ef0dff0576d99d38bf9ba73e249cebd758f8c1d8bb053674ed27e7b9637d11dd", "2026-12-22 16:28:29", "2026-12-22 16:30:59"),
    "run4_2312": ("8eb5c9bc5bc1acc27cc5dd90933de638f0f72e754a859d58819f76ff111ce6d7", "2026-12-23 17:01:23", "2026-12-23 17:05:43"),
    "run5_2312": ("1e9da75fad5d08189c263361415bc44469de1ccff4e1354197bc785baaaffe34", "2026-12-23 17:25:46", "2026-12-23 17:27:51"),
    "run6_2412": ("735c08d5e0e527625818eb7d934d6565a2d0aae5a8a6707ed997b7af84bf93ab", "2026-12-24 14:44:24", "2026-12-24 14:48:08"),
    "run7_2412": ("e958ca05e3cac11f6d2b34aae992f6c4b41f160011e1986b283648d44af87d7e", "2026-12-24 15:19:56", "2026-12-24 15:21:12"),
    "run8_2512": ("e3f5a3ca8efcceeca2d6c73e29a7f07a0e7cb98d3f07e668b9871f5afd2f9509", "2026-12-25 16:05:44", "2026-12-25 16:09:12"),
    "run9_2512": ("42348932d8b101edb70d406d4289fa9f032c2f39ac0f895c162be9bee35ec9fe", "2026-12-25 16:25:22", "2026-12-25 16:26:25")}
# plan section 3: numbers seen before the plan was written -> B1 checks the code, it is not new evidence
EXPECTED = {"n": 415, "classes": {"Normal": 214, "Warning": 193, "Critical": 8}, "sim_test_macro_f1": 0.9975,
            "vibration_threshold_g": 0.006368, "agree_real": 1.0, "agree_sim": 1.0, "in_domain": 0}
CLASSES = ["Normal", "Warning", "Critical"]


def macro_f1(y, p) -> float:
    f = [2 * ((y == c) & (p == c)).sum() / ((y == c).sum() + (p == c).sum()) for c in CLASSES]
    return float(np.mean(f))


def simulated(model, ai2, landside: Path) -> tuple[dict, float]:
    """Dataset B: score of AI2, and of one vibration threshold (middle of the gap between Normal and the rest on TRAIN)."""
    d = pd.concat(pd.read_csv(landside / f"outputs/module_06/dataset_B_landslide/dataset_B_landslide_{s}.csv")
                  for s in ("train", "validation", "test"))
    train = d[d.split == "train"]
    calm = train.landslide_state == "Normal"
    thr = float((train.dynamic_rms_g[calm].max() + train.dynamic_rms_g[~calm].min()) / 2)
    test = d[d.split == "test"]
    pred = np.array(model.score(test[list(ai2.COLUMNS)].to_dict("records"))["label"])
    return {"n": len(d), "sim_test_macro_f1": macro_f1(test.landslide_state.to_numpy(), pred),
            "agree_sim": float(((d.dynamic_rms_g > thr) == (d.landslide_state != "Normal")).mean())}, thr


def read_run(name, lab: Path, model, ai2, core) -> pd.DataFrame:
    p = lab / f"{name}.csv"
    if hashlib.sha256(p.read_bytes()).hexdigest() != RUNS[name][0]:
        sys.exit(f"STOP: SHA256 of {p} differs from the plan")
    d = pd.read_csv(p, encoding="utf-8-sig")
    server = pd.to_datetime(d.receivedAt) + pd.Timedelta(hours=7)
    d["t"] = pd.to_datetime(d.measurementTime, format="%Y-%m-%d %H:%M:%S", errors="coerce").fillna(server)  # TIME_ERROR: the server's clock
    boot = (server - pd.to_timedelta(d.windowEndMillis, "ms")).diff().abs() > pd.Timedelta(seconds=core.BOOT_TOL_S)
    d["boot"] = boot.cumsum()
    out = model.score(d.rename(columns={"soilMoistureRelativePct": ai2.MOISTURE})[list(ai2.COLUMNS)].to_dict("records"))
    d["ai2"], d["p_critical"], d["in_domain"] = out["label"], out["proba"]["Critical"], out["in_domain"]
    d["tilt_change"] = [c for _, g in d.groupby("boot") for c in
                        core.tilt_change(list(zip(g.windowEndMillis, g.tilt_reference_mean_deg)))]
    water, slide = (pd.Timestamp(x) if x else None for x in RUNS[name][1:])
    d["phase"] = "không ghi giờ nước" if water is None else np.select(
        [d.t < water, d.t < slide], ["trước khi tưới", "tưới tới lúc sụt"], "sau khi sụt")
    d.insert(0, "run", name)
    return d


def per_run(d: pd.DataFrame) -> dict:
    name = d.run.iloc[0]
    water, slide = (pd.Timestamp(x) if x else None for x in RUNS[name][1:])
    after = d if water is None else d[d.t >= water]

    def first(mask, ref):
        hit = after.t[mask.loc[after.index]]
        return None if ref is None or hit.empty else (hit.iloc[0] - ref).total_seconds()
    return {"run": name, "n": len(d), **{c: int((d.ai2 == c).sum()) for c in CLASSES},
            "warning_after_water_s": first(d.ai2 != "Normal", water), "critical_vs_slide_s": first(d.ai2 == "Critical", slide),
            "rule_after_water_s": first(d.tilt_change >= 0.3, water), "rule_vs_slide_s": first(d.tilt_change >= 0.3, slide)}


@contextlib.contextmanager
def running(app):
    import uvicorn
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="error"))
    t = threading.Thread(target=srv.run, daemon=True)
    t.start()
    while not srv.started:
        time.sleep(0.02)
    try:
        yield f"http://127.0.0.1:{srv.servers[0].sockets[0].getsockname()[1]}"
    finally:
        srv.should_exit = True
        t.join()


def replay(lab: Path, ai2_url: str) -> dict:
    """The nine files through the real lab service over HTTP -> {run: (labels in packet order, alerts)}."""
    from lews.lab import clients
    from lews.lab.service import create_app
    os.environ["LEWS_LAB_AI2_URL"] = ai2_url
    out = {}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        with running(create_app(f"sqlite:///{(Path(tmp) / 'lab.sqlite').as_posix()}")) as url:
            get = lambda path: json.load(clients.OPENER.open(url + path, timeout=30))
            seen = set()
            for name in RUNS:
                clients.replay(lab / f"{name}.csv", url, 1e9)
                new = sorted(s["session_id"] for s in get("/lab-api/sessions") if s["session_id"] not in seen)
                seen |= set(new)
                ai = [get(f"/lab-api/sessions/{i}/ai2") for i in new]
                alerts = [(a["packet_seq"], round(a["change_deg"], 6)) for a in get("/lab-api/alerts") if a["session_id"] in new]
                out[name] = ([c for a in ai for c in a.get("label", ["OFF"])], sorted(alerts))
    return out


def main():
    ap = argparse.ArgumentParser()
    for k in ("app", "landside", "lab"):
        ap.add_argument(f"--{k}", type=Path, required=True)
    ap.add_argument("--model-dir", type=Path)
    a = ap.parse_args()
    sys.path.insert(0, str(a.app / "backend"))
    for k in ("LEWS_LAB_CHANNEL", "LEWS_NOTIFY_SEND"):
        os.environ.pop(k, None)
    from lews.lab import ai2, core
    model = ai2.Model(a.model_dir)
    sim, thr = simulated(model, ai2, a.landside)
    D = pd.concat([read_run(n, a.lab, model, ai2, core) for n in RUNS], ignore_index=True)
    table = pd.DataFrame([per_run(g) for _, g in D.groupby("run", sort=False)])
    phases = pd.crosstab(D.phase, D.ai2).reindex(columns=CLASSES, fill_value=0)
    got = {"n": len(D), "classes": D.ai2.value_counts().to_dict(), "sim_test_macro_f1": round(sim["sim_test_macro_f1"], 4),
           "vibration_threshold_g": round(thr, 6), "agree_real": float(((D.dynamic_rms_g > thr) == (D.ai2 != "Normal")).mean()),
           "agree_sim": sim["agree_sim"], "in_domain": int(D.in_domain.sum())}
    b1 = got == EXPECTED
    with running(ai2.create_app(a.model_dir)) as url:
        on = replay(a.lab, url)
    off = replay(a.lab, "http://127.0.0.1:9")
    direct = {n: g.sort_values(["boot", "windowEndMillis"]).ai2.tolist() for n, g in D.groupby("run")}
    b2 = all(on[n][0] == direct[n] for n in RUNS)
    b3 = all(on[n][1] == off[n][1] for n in RUNS) and all(set(off[n][0]) == {"OFF"} for n in RUNS)
    OUT.mkdir(parents=True, exist_ok=True)
    keep = ["run", "packetSeq", "windowEndMillis", "t", "phase", "ai2", "p_critical", "in_domain", "dynamic_rms_g", "tilt_change"]
    D[keep].to_csv(OUT / "m17_6_packets.csv", index=False, lineterminator="\n")
    table.to_csv(OUT / "m17_6_per_run.csv", index=False, lineterminator="\n")
    old = json.loads(GATE.read_text(encoding="utf-8")) if GATE.exists() else {}
    gates = {**{k: v for k, v in old.get("gates", {}).items() if k in ("B4", "B5")},
             "B1": {"pass": b1, "got": got, "expected": EXPECTED}, "B2": {"pass": b2},
             "B3": {"pass": b3, "alerts": {n: v[1] for n, v in on.items()}}}
    ok = lambda k: gates.get(k, {}).get("pass") is True
    label = ("M17_6_FAIL" if any(v.get("pass") is False for v in gates.values())
             else "M17_6_PASS" if ok("B4") and ok("B5") else "M17_6_REPLAY_ONLY" if ok("B4") else "M17_6_INCOMPLETE")
    GATE.write_text(json.dumps({"label": label, "gates": gates, "phases": phases.to_dict("index"),
                                "per_run": table.astype(object).where(table.notna(), None).to_dict("records")},
                               ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(table.to_string(index=False), phases.to_string(), json.dumps(got), f"B1 {b1}  B2 {b2}  B3 {b3}  {label}", sep="\n\n")


if __name__ == "__main__":
    main()
