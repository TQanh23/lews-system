"""m17_1 gate G3 (artifacts/decisions/m17_1_fe_be_plan.md): `docker compose up -d --build` on a new volume.

  python experiments/m17/run_m17_1_g3.py --app D:/lews-app --override port.yml --out artifacts/results/m17_2/g3_after_merge.json
Runs under its own project name, so the volume of the normal stack is not touched. The normal stack must be stopped
(same ports). Its own containers and volume are removed at the end. The images are the shared tags of lews-app.
"""
import argparse
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

PROJECT, LIMIT_S, NODES_S, BEAT_S = "lews-g3", 180, 120, 10


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--app", type=Path, required=True)
    p.add_argument("--override", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    dc = ["docker", "compose", "-p", PROJECT, "-f", str(a.app / "docker-compose.yml"), "-f", str(a.override.resolve()),
          "--project-directory", str(a.app)]

    def out(*c):
        return subprocess.run(c, cwd=a.app, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if PROJECT in out("docker", "volume", "ls", "-q").stdout:
        sys.exit(f"a volume of {PROJECT} exists already: not a new volume")
    seen, t0 = {}, time.monotonic()

    def get(url):
        try:
            return httpx.get(url, timeout=5)
        except httpx.HTTPError:
            return None

    def check():
        ps = {x["Service"]: x for x in map(json.loads, filter(
            lambda s: s.startswith("{"), out(*dc, "ps", "-a", "--format", "json").stdout.splitlines()))}
        up = {k for k, v in ps.items() if v["State"] == "running"}
        health, index, nodes, ai = (get(u) for u in (
            "http://127.0.0.1:8000/api/health", "http://127.0.0.1:8088/", "http://127.0.0.1:8088/api/nodes",
            "http://127.0.0.1:8600/health"))
        status = get("http://127.0.0.1:8088/api/status")
        beats = {s["service"]: s["age_s"] for s in status.json()["services"]} if status and status.status_code == 200 else {}
        now = {"db_healthy": ps.get("db", {}).get("Health") == "healthy",
               "loader_exit_0": ps.get("loader", {}).get("State") == "exited" and ps["loader"]["ExitCode"] == 0,
               "api_health_200": bool(health and health.status_code == 200),
               "web_index_200": bool(index and index.status_code == 200),
               "nodes_through_nginx": bool(nodes and nodes.status_code == 200 and nodes.json()),
               "heartbeats": all(beats.get(s, 99) < BEAT_S for s in ("simulator", "worker")),
               "ai_200_or_503": ai is not None and ai.status_code in (200, 503),
               "rainfeed_ai_shadow_running": {"rainfeed", "ai_shadow"} <= up}
        for k, ok in now.items():
            if ok:
                seen.setdefault(k, round(time.monotonic() - t0, 1))
        return now, beats, ai.status_code if ai is not None else None
    try:
        with open(a.out.with_suffix(".log"), "w", encoding="utf-8") as log:
            up = subprocess.Popen([*dc, "up", "-d", "--build"], cwd=a.app, stdout=log, stderr=log)
            while True:
                now, beats, ai = check()
                if (all(now.values()) and up.poll() is not None) or time.monotonic() - t0 > LIMIT_S:
                    break
                time.sleep(2)
            code = up.poll()
        ok = code == 0 and all(now.values()) and max(seen.values()) <= LIMIT_S and seen["nodes_through_nginx"] <= NODES_S
        res = {"gate": "G3", "status": "PASS" if ok else "FAIL", "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
               "lews_app_sha": out("git", "rev-parse", "HEAD").stdout.strip(),
               "dirty": bool(out("git", "status", "--porcelain").stdout.strip()), "up_exit": code, "first_ok_s": seen,
               "last_check": now, "heartbeat_age_s": beats, "ai_http": ai, "limits_s": {"all": LIMIT_S, "nodes": NODES_S}}
        a.out.write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
        print(json.dumps(res, ensure_ascii=False, indent=1))
        if not ok:
            print(out(*dc, "ps", "-a").stdout, out(*dc, "logs", "--tail", "15").stdout[-4000:])
    finally:
        subprocess.run([*dc, "down", "-v"], cwd=a.app, capture_output=True)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
