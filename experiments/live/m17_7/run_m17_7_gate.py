"""m17_7 gate P1-P6 (artifacts/decisions/m17_7_ai_primary_plan.md section 5) on a checkout of lews-app.

Run (venv of lews-app, real R7 and AI2 files in its results/):
  python experiments/live/m17_7/run_m17_7_gate.py --app <lews-app> --csv <measured csv> ...   # P1-P5, about 6 min
  python experiments/live/m17_7/run_m17_7_gate.py --app <lews-app> --only p6                  # reads the Docker database
P6 first needs the demo by hand: docker compose --profile lab up -d --build; wait until HYD_AI_2025 is at WARNING on 29/9;
docker compose stop ai; wait some simulated hours; docker compose start ai. Results are merged into
artifacts/gates/m17_7_gate_result.json, one key per gate.
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parents[2] / "artifacts" / "gates" / "m17_7_gate_result.json"
BEFORE = "2bd229a"  # main of lews-app before m17_7
R7_SHA = "b6997766"  # first digits, the full value is in the manifest of lews-app
NOW_WALL = "2026-12-29T02:00:00Z"
OFF_HOURS = range(1050, 1100)
KEEP = ["ts_utc", "level", "prev_level", "kind", "decision", "status", "channel", "mode", "text"]
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()


class R7:
    """The real model without HTTP; `down` hours fail as a stopped service, `asked` proves no hour is scored twice."""
    def __init__(self, down=()):
        from lews.ai import model
        self.model, self.b, self.down, self.asked, self.failed = model, model.load(), set(down), [], set()

    def predict(self, F, source):
        from lews.ai.client import AIUnavailable
        self.asked += list(F.index)
        if self.down & set(F.index):
            self.failed |= set(F.index)
            raise AIUnavailable("down on purpose")
        p = self.b.predict(F)
        return {"p": p.tolist(), "alarm": (p >= self.b.tau).tolist(), "domain": self.model.domain_of(source)}


def ai_run(folder, ai, **kw):
    from lews.live import check, core
    from lews.live.store import Store
    pre = core.PRESETS["HYD_AI_2025"]
    st = Store(f"sqlite:///{(folder / 'live.sqlite').as_posix()}").ensure_schema()
    r = check.drive(st, pre["params"], backfill_days=pre["backfill_days"],
                    worker_kw={"log_path": folder / "log.jsonl", "env": {}, "ai": ai}, **kw)
    return st, r["run_id"], pre["params"]


def p1_p2(folder: Path) -> dict:
    import numpy as np
    from lews.ai import model
    from lews.lab import forecast
    from lews.live import check, core
    from tests.ai import ai_check
    ai = R7()
    st, rid, params = ai_run(folder, ai, restart_at_bin=7000, step_bins=(20, 400))
    one = ai_check.batch_ai(params, ai)
    s, c, a = st.states(rid), check.compare(st, rid, one), check.compare_alerts(st, rid, one)
    err = float(np.nanmax(np.abs(s["ai_p"].to_numpy(float) - one["ai_p"].to_numpy(float))))
    counts = s["level"].value_counts().to_dict()
    al = st.alerts(rid)
    first = str(al.loc[(al["decision"] == "NOTIFY") & (al["ts_utc"] >= "2025-09-25"), "ts_utc"].iloc[0])
    # the committed file: a checkout on Windows changes its line ends, so its SHA256
    locked = subprocess.run(["git", "-C", str(HERE), "show", "HEAD:./m17_7_flume_model_ai2.json"], capture_output=True, check=True).stdout
    man = json.loads((core.AI_NODE / "manifest.json").read_text(encoding="utf-8"))
    lab = json.loads((forecast.PACK / "manifest.json").read_text(encoding="utf-8"))
    files = {"r7": ai.b.model_sha256, "ai_node": sha(core.AI_NODE / man["file"]), "flume_ai2": sha(forecast.PACK / lab["file"])}
    p1 = files["ai_node"] == man["sha256"] and files["r7"].startswith(R7_SHA) \
        and files["flume_ai2"] == lab["sha256"] == hashlib.sha256(locked).hexdigest() and err <= 1e-12
    return {"P1": {"pass": bool(p1), "sha256": files, "p_error_max_live_vs_one_go": err, "tau": ai.b.tau},
            "P2": {"pass": bool(counts == {"NORMAL": 7659, "NODE_DEGRADED": 837, "WARNING": 144} and c["equal"] and a["equal"]
                                and first == "2025-09-29 05:50:00+00:00"),
                   "levels": counts, "first_alert_after_25_09_utc": first, "live_equals_one_go": c["equal"],
                   "alerts_equal": a["equal"]}}


def p3(folder: Path) -> dict:
    from lews.live import check, core
    (folder / "off").mkdir()
    (folder / "part").mkdir()
    st, rid, params = ai_run(folder / "off", R7(down=range(1440)), step_bins=(200, 700))
    s = st.states(rid)
    src = core.source(params)
    rule = core.process({**src.params, "rule": "wsr"}, src.node_id, src.t0, src.rain_provenance, src.envelopes, src.rain_mm,
                        src.n_bins - 1)
    counts = s["level"].value_counts().to_dict()
    off = {"levels": counts, "bins": len(s), "bins_different_from_wsr": int((s["level"].to_numpy() != rule["level"].to_numpy()).sum()),
           "sources": s["forecast_source"].value_counts().to_dict()}
    ai = R7(down=OFF_HOURS)
    st, rid, _ = ai_run(folder / "part", ai, restart_at_bin=6400, step_bins=(3, 60))
    s = st.states(rid)
    hours = {(b - 5) // 6 for b in s.loc[s["forecast_source"] == "WSR_FALLBACK", "bin"] if b >= 5}
    a = check.compare_alerts(st, rid, s.assign(timestamp=s["ts_utc"]))
    part = {"hours_off": [min(OFF_HOURS), max(OFF_HOURS)], "hours_by_the_rule": [min(hours), max(hours), len(hours)],
            "only_the_failed_hours": hours == ai.failed, "hours_asked_twice": len(ai.asked) - len(set(ai.asked)),
            "messages_twice": a["duplicate_deliveries"], "alerts_equal": a["equal"]}
    ok = counts == {"NORMAL": 7424, "NODE_DEGRADED": 837, "WARNING": 379} and off["bins_different_from_wsr"] == 0 \
        and len(s) == 8640 and part["only_the_failed_hours"] and set(OFF_HOURS) <= hours \
        and not part["hours_asked_twice"] and not part["messages_twice"] and a["equal"]
    return {"P3": {"pass": bool(ok), "off_whole_run": off, "off_then_on": part}}


def p4_dump(folder: Path) -> dict:
    """The two WSR nodes under the lews on the path: states and alerts without wall times, as text."""
    from lews.live import check, core, now_check
    from lews.live.store import Store
    out = {}
    for name in ("DEMO_I6", "NOW_REPLAY2017"):
        d = folder / name
        d.mkdir()
        st = Store(f"sqlite:///{(d / 'live.sqlite').as_posix()}").ensure_schema()
        if name == "DEMO_I6":
            pre = core.PRESETS[name]
            rid = check.drive(st, pre["params"], backfill_days=pre["backfill_days"],
                              worker_kw={"log_path": d / "log.jsonl", "env": {}})["run_id"]
        else:
            rid = now_check.start_running(st, d, (name,), wall=NOW_WALL)[0]
        s, a = st.states(rid), st.alerts(rid)
        out[name] = {"states": s.drop(columns=["run_id", "written_wall"]).astype(str).to_dict("list"),
                     "alerts": a[KEEP].astype(str).to_dict("list")}
    return out


def p4_compare(old: dict, new: dict) -> dict:
    res = {}
    for name, o in old.items():
        n = new[name]
        res[name] = {"bins": len(o["states"]["level"]), "alerts": len(o["alerts"]["kind"]),
                     "messages": sum(x == "DRY_RUN" for x in o["alerts"]["status"]),
                     "columns_different": [c for c in o["states"] if o["states"][c] != n["states"][c]]
                     + [f"alert.{c}" for c in o["alerts"] if o["alerts"][c] != n["alerts"][c]],
                     "sources_now": sorted(set(n["states"]["forecast_source"]))}
    ok = all(not r["columns_different"] and r["bins"] and r["alerts"] and r["sources_now"] == ["WSR"] for r in res.values())
    return {"P4": {"pass": ok, "before": BEFORE, **res}}


def p6(app: Path) -> dict:
    def q(sql):
        r = subprocess.run(["docker", "compose", "exec", "-T", "db", "psql", "-U", "lews", "-d", "lews", "-At", "-c",
                            f"SELECT coalesce(json_agg(t), '[]') FROM ({sql}) t"], cwd=app, capture_output=True, check=True)
        return json.loads(r.stdout.decode("utf-8"))
    runs = q("SELECT r.run_id, r.backfill_bins b0, count(*) FILTER (WHERE s.forecast_source = 'WSR_FALLBACK' AND s.bin >= r.backfill_bins) n "
             "FROM live_run r JOIN live_state s USING (run_id) WHERE r.preset = 'HYD_AI_2025' GROUP BY 1, 2 ORDER BY 1")
    demo = [r for r in runs if r["n"]]
    if not demo:
        raise SystemExit("no run of HYD_AI_2025 with the AI stopped after the backfill: do the demo first")
    rid, b0 = demo[-1]["run_id"], demo[-1]["b0"]
    states = q(f"SELECT bin, ts_utc, level, forecast_source src, written_wall w FROM live_state WHERE run_id = {rid} AND bin >= {b0} ORDER BY bin")
    fb = [s for s in states if s["src"] == "WSR_FALLBACK"]
    alerts = q(f"SELECT ts_utc, status, text FROM live_alert WHERE run_id = {rid} AND status <> 'BACKFILL' ORDER BY ts_utc")
    sent = [a for a in alerts if a["status"] == "DRY_RUN"]
    others = q(f"SELECT r.preset, count(*) n FROM live_state s JOIN live_run r USING (run_id) WHERE r.preset = 'DEMO_I6' "
               f"AND s.written_wall BETWEEN '{fb[0]['w']}' AND '{fb[-1]['w']}' GROUP BY 1")
    lat = q("SELECT s.forecast_source src, count(*) hours, round(percentile_cont(0.5) WITHIN GROUP (ORDER BY d)::numeric, 2) median_s, "
            "round(percentile_cont(0.95) WITHIN GROUP (ORDER BY d)::numeric, 2) p95_s FROM (SELECT s.*, "
            "extract(epoch FROM s.written_wall - p.received_wall) d FROM live_state s JOIN live_packet p USING (run_id, bin) "
            f"WHERE s.run_id = {rid} AND s.bin >= {b0} AND s.bin % 6 = 5) s GROUP BY 1 ORDER BY 1")
    first = next(s["ts_utc"] for s in states if s["level"] == "WARNING")
    contiguous = [s["bin"] for s in fb] == list(range(fb[0]["bin"], fb[-1]["bin"] + 1))
    ok = first.startswith("2025-09-29T05:50") and contiguous and states[-1]["src"] == "AI" and others and others[0]["n"] > 0 \
        and [s["bin"] for s in states] == list(range(b0, b0 + len(states))) and sent and all("mô phỏng" in a["text"] for a in sent)
    return {"P6": {"pass": bool(ok), "run_id": rid, "first_warning_utc": first, "live_bins_without_a_gap": len(states),
                   "fallback": {"from_utc": fb[0]["ts_utc"], "to_utc": fb[-1]["ts_utc"], "bins": len(fb), "contiguous": contiguous},
                   "back_on_the_ai": states[-1]["src"] == "AI", "bins_of_DEMO_I6_written_meanwhile": others[0]["n"] if others else 0,
                   "dry_run_messages": len(sent), "messages_say_simulated": all("mô phỏng" in a["text"] for a in sent),
                   "latency_last_packet_of_the_hour_to_level": lat, "clock": "1 simulated hour per second"}}


STEPS = {"p1_p2": p1_p2, "p3": p3, "p4_dump": p4_dump}


def start(step: str, app: Path, tmp: Path, tag: str = ""):
    out = tmp / f"{step}{tag}.json"
    env = {**os.environ, "PYTHONPATH": str(app / "backend"), "PYTHONIOENCODING": "utf-8", "LEWS_NOTIFY_SEND": "0"}
    return out, subprocess.Popen([sys.executable, __file__, "--step", step, "--out", str(out)], env=env,
                                 stderr=subprocess.PIPE)


def finish(job) -> dict:
    out, p = job
    err = p.communicate()[1].decode("utf-8", "replace")
    if p.returncode:
        raise SystemExit(f"{out.stem}: {err[-3000:]}")
    return json.loads(out.read_text(encoding="utf-8"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", type=Path)
    ap.add_argument("--csv", type=Path, nargs="*", default=[])
    ap.add_argument("--only", nargs="*", default=["p1_p2", "p3", "p4", "p5"])
    ap.add_argument("--step")
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    if a.step:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
            a.out.write_text(json.dumps(STEPS[a.step](Path(t)), ensure_ascii=False), encoding="utf-8")
        return
    git = lambda *x: subprocess.run(["git", "-C", str(a.app), *x], capture_output=True, text=True, check=True).stdout.strip()
    res = {}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        tmp = Path(t)
        jobs = [start(s, a.app, tmp) for s in ("p1_p2", "p3") if s in a.only]
        for j in jobs:
            res.update(finish(j))
        if "p4" in a.only:
            subprocess.run(["git", "-C", str(a.app), "archive", "-o", str(tmp / "old.tar"), BEFORE, "backend"], check=True)
            with tarfile.open(tmp / "old.tar") as tar:
                tar.extractall(tmp / "old", filter="data")
            new, old = start("p4_dump", a.app, tmp, "_new"), start("p4_dump", tmp / "old", tmp, "_old")
            new, old = finish(new), finish(old)
            res.update(p4_compare(old, new))
        if "p5" in a.only:
            import m17_7_lab_check as lab
            if len(a.csv) < 10:
                raise SystemExit("P5 needs the 9 flume files and the file of 28/12")
            files = lab.check(a.app, a.csv, a.app / "backend" / "results" / "lab" / "ai2")
            for r in files.values():  # which packets alerted in a measured run stays out of the repository
                r["n_alerts"], r["n_alerts_m17_3"] = len(r.pop("alerts")), len(r.pop("alerts_m17_3"))
            res["P5"] = {"pass": all(r["pass"] for r in files.values()), "tolerance": lab.TOL, "files": files}
        if "p6" in a.only:
            res.update(p6(a.app))
    old = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {"milestone": "m17_7", "gates": {}}
    for v in res.values():
        v["lews_app"] = git("rev-parse", "HEAD") + (" + local changes" if git("status", "--porcelain", "-uno") else "")
    old["gates"] = dict(sorted({**old["gates"], **res}.items()))
    g = old["gates"]
    done = [g.get(f"P{i}", {}).get("pass") for i in range(1, 7)]
    old["label"] = "M17_7_FAIL" if False in done else "M17_7_REPLAY_ONLY" if all(done) else "M17_7_INCOMPLETE"
    old["P7"] = "not run: needs the real node with watering"
    OUT.write_text(json.dumps(old, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    for k, v in res.items():
        print("PASS" if v["pass"] else "FAIL", k, json.dumps({x: y for x, y in v.items() if x != "files"}, ensure_ascii=False)[:900])
    print(old["label"])


if __name__ == "__main__":
    main()
