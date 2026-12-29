"""m17_8: three levels of the real node from the two LOCKED models, no fitting. Reference for lews.lab.

Packet: CRITICAL when the simulation-only model (m17_7_a5_sim_only_model.json) gives p >= 0.5, else WARNING when the main model
(m17_7_flume_model_ai2.json) does, else NORMAL; a packet the models cannot score is WARNING or NORMAL by the tilt rule, never
CRITICAL. Alert of a session without any acknowledgement: raised at the first packet that is not NORMAL, raised to CRITICAL once.
Run (venv of lews-app): python experiments/live/m17_8/m17_8_levels.py --app <lews-app> --ai2-dir <dir> file.csv ...
Writes m17_8_levels.json: counts, first packets and a hash of the level string, no measured value.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
M17_7 = HERE.parent / "m17_7"
sys.path.insert(0, str(M17_7))
import m17_7_flume_model as base  # noqa: E402
import m17_7_score_run as ref  # noqa: E402

CRITICAL = M17_7 / "m17_7_a5_sim_only_model.json"
LETTERS = np.array(["N", "W", "C"])


def levels(d: pd.DataFrame, main: dict, crit: dict, ai2, core) -> pd.DataFrame:
    r = ref.score_session(d, main, main, crit, ai2, core)  # p = main model, p_v4b = the model given fourth
    scored = np.isfinite(r["p"])
    lv = np.where(scored & (r["p_v4b"] >= crit["tau"]), 2, r["on"].astype(int))
    at = d.sort_values("packetSeq")["measurementTime"].reset_index(drop=True)
    return pd.DataFrame({"packetSeq": r["packetSeq"], "level": lv, "scored": scored, "rule_on": r["rule_on"], "at": at,
                         "critical_alone": (lv == 2) & (r["p"] < main["tau"])})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", type=Path, nargs="+")
    ap.add_argument("--app", type=Path, required=True)
    ap.add_argument("--ai2-dir", type=Path, required=True)
    a = ap.parse_args()
    sys.path.insert(0, str(a.app / "backend"))
    from lews.lab import ai2, core
    m, c = (json.loads(p.read_text(encoding="utf-8")) for p in (ref.LOCKED, CRITICAL))
    scorer, out = ai2.Model(a.ai2_dir), []
    slides = {sha: (run, ts) for run, (sha, _, ts) in base.RUNS.items()}
    for f in a.files:
        sha, d = hashlib.sha256(f.read_bytes()).hexdigest(), base.read(f)
        run, ts = slides.get(sha[:10], (None, None))
        for i, s in d.groupby(ref.boots(d, core)):
            for mode, sc in (("ai", scorer), ("ai2_off", None)):
                L = levels(s, m, c, sc, core)
                row = {"sha256_10": sha[:10], "run": run, "session": int(i), "mode": mode, "packets": len(L), "scored": int(L["scored"].sum()),
                       **{n: int((L["level"] == k).sum()) for k, n in enumerate(("normal", "warning", "critical"))},
                       "critical_without_warning": int(L["critical_alone"].sum()), "levels_sha256_10": hashlib.sha256("".join(LETTERS[L["level"]]).encode()).hexdigest()[:10]}
                for n, x in (("alert", L["level"] >= 1), ("critical", L["level"] == 2), ("rule", L["rule_on"])):
                    if x.any():
                        k = L[x].iloc[0]
                        row[f"first_{n}_seq"] = int(k["packetSeq"])
                        if ts:
                            row[f"first_{n}_s_before_slide"] = (pd.Timestamp(ts) - pd.Timestamp(k["at"])).total_seconds()
                out.append(row)
                if mode == "ai":
                    print(sha[:10], run, i, "".join(LETTERS[L["level"]]), {k: v for k, v in row.items() if k.startswith("first")})
    (HERE / "m17_8_levels.json").write_text("[\n" + ",\n".join(json.dumps(r) for r in out) + "\n]\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
