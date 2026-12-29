"""m17_8 gate L1-L7 (artifacts/decisions/m17_8_three_levels_plan.md section 5) on a checkout of lews-app.

Run (venv of lews-app; the 14 measured CSVs; the AI2 file in its results/lab/ai2):
  python experiments/live/m17_8/run_m17_8_gate.py --app <lews-app> --csv <measured csv> ...              # L1-L5, 3 to 5 min
  ... --only l6 --dump-from <db container in use> --pg-container <other container> --pg <its URL>        # reads the first, writes the second
  ... --only l7 --web http://127.0.0.1:<web> --lab http://127.0.0.1:<lab> --stop-ai2 "<command>" --shots <dir>
L1 and L3 compare the service with m17_8_levels.json; L4 compares the alerts with the rules of plan section 4 written again
here (expected_alerts). Results are merged into artifacts/gates/m17_8_gate_result.json: counts, hashes, verdicts; no measured value,
no p. The screenshots show measured curves: they stay out of git, only their SHA256 is kept.
"""
import argparse
import concurrent.futures as cf
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parents[2] / "artifacts" / "gates" / "m17_8_gate_result.json"
REF = HERE / "m17_8_levels.json"
BEFORE = "b9a9720"  # main of lews-app before m17_8
CRITICAL_SHA = "05358cdb04781bb36e0c32661acb852feda3d5438d68cbb1e1c4704165fe4d89"
PORT, ACK_AFTER = 8798, 3
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
h10 = lambda s: hashlib.sha256(s.encode()).hexdigest()[:10]
END = "Thi nghiem trong phong, khong phai canh bao chinh thuc."


# ------------------------------------------------------------------ inside lews-app (worker processes)

class Service:
    """The lab service on its own SQLite file, asked over its HTTP routes."""
    def __init__(self, db: Path, channel=None):
        from fastapi.testclient import TestClient
        from lews.lab import service
        self.c = TestClient(service.create_app(f"sqlite:///{db.as_posix()}", channel))

    def post(self, p, source, age=0):
        r = self.c.post("/api/sensor", json=p, headers={"X-LEWS-Source": source, "X-LEWS-Age": str(age)})
        assert r.status_code == 201, r.text

    def alerts(self):
        return self.c.get("/lab-api/alerts").json()[::-1]  # oldest first

    def ack(self, a):
        assert self.c.post(f"/lab-api/alerts/{a['alert_id']}/ack").status_code == 200

    def sessions(self):
        """[(session, level letters by packetSeq, detail)], oldest first."""
        out = []
        for i in sorted(s["session_id"] for s in self.c.get("/lab-api/sessions").json()):
            d = self.c.get(f"/lab-api/sessions/{i}").json()
            out.append((i, "".join(x[0] for _, x in sorted(zip(d["packet_seq"], d["level"]))), d))
        return out


def replay_source(f):
    return f"replay:{sha(f)[:8]}:2026-12-29T00:00:00Z"


def w_replay(files, tmp, tag):
    """Every file without any acknowledgement (L1 to L3)."""
    from lews.lab import clients
    out = []
    for f in files:
        s = Service(tmp / f"{tag}_{f.stem}.sqlite")
        for p in clients.read_csv(f):
            s.post(p, replay_source(f))
        al = s.alerts()
        for i, (sid, letters, d) in enumerate(s.sessions()):
            mine = [a for a in al if a["session_id"] == sid]
            out.append({"sha256_10": sha(f)[:10], "session": i, "levels_sha256_10": h10(letters),
                        **{n: letters.count(x) for n, x in (("normal", "N"), ("warning", "W"), ("critical", "C"))},
                        "scored": sum(p is not None for p in d["forecast"]["p"]), "n_alerts": len(mine),
                        "first_alert_seq": mine[0]["packet_seq"] if mine else None,
                        "first_critical_seq": mine[0]["critical_packet_seq"] if mine else None})
    return out


def expected_alerts(letters: str) -> list:
    """Plan section 4 on packets in order, acknowledging an alert ACK_AFTER packets after it was raised:
    [(index raised, level, index of Critical)]."""
    out, waiting, armed, handled = [], None, True, 0
    for i, x in enumerate("NWC".index(c) for c in letters):
        if waiting is None:
            if x == 0:
                armed = True
            elif armed or x > handled:
                waiting = i
                out.append([i, x, i if x == 2 else None])
        elif x == 2 and out[-1][1] == 1:
            out[-1][1:] = [2, i]
        if waiting is not None and i - waiting == ACK_AFTER:
            waiting, armed, handled = None, False, out[-1][1]
    return out


def broken_pack(pack: Path, tmp: Path) -> Path:
    p = shutil.copytree(pack, tmp / f"broken_{pack.name}")
    f = p / json.loads((p / "manifest.json").read_text(encoding="utf-8"))["file"]
    f.write_bytes(f.read_bytes() + b"\n")
    return p


def w_rules(files, tmp, tag):
    """L4: sections 3 and 4 on the measured files."""
    from lews.lab import ai2, clients, forecast
    ref = {(r["sha256_10"], r["session"], r["mode"]): r for r in json.loads(REF.read_text(encoding="utf-8"))}
    ask, res, n_alerts, reopened = ai2.ask, {}, 0, 0
    same = []
    for f in files:  # acknowledged on the way
        s = Service(tmp / f"{tag}_ack_{f.stem}.sqlite")
        since = {}
        for p in clients.read_csv(f):
            s.post(p, replay_source(f))
            for a in s.alerts():
                if a["acked_at"] is None:
                    since[a["alert_id"]] = since.get(a["alert_id"], -1) + 1
                    if since[a["alert_id"]] == ACK_AFTER:
                        s.ack(a)
        for sid, letters, d in s.sessions():
            seq = sorted(d["packet_seq"])
            at = lambda i: None if i is None else seq[i]
            want = [(at(i), ("", "WARNING", "CRITICAL")[x], at(k)) for i, x, k in expected_alerts(letters)]
            got = [(a["packet_seq"], a["level"], a["critical_packet_seq"]) for a in s.alerts() if a["session_id"] == sid]
            same.append(got == want)
            n_alerts += len(got)
            reopened += sum(b[1] == "CRITICAL" and letters[seq.index(b[0]) - 1] != "N" for a, b in zip(got, got[1:]))
    res["acknowledged"] = {"sessions": len(same), "equal_to_the_plan": sum(same), "alerts": n_alerts, "critical_right_after_an_acknowledged_warning": reopened}

    by_run = {ref[k]["run"]: f for f in files for k in [(sha(f)[:10], 0, "ai")]}
    f = by_run["run5"]  # the file with a Critical packet while the main model is quiet
    r, rows = ref[(sha(f)[:10], 0, "ai")], clients.read_csv(f)
    seq = [p["packetSeq"] for p in rows]
    kc, kw = seq.index(r["first_critical_seq"]), seq.index(r["first_alert_seq"])

    keep = forecast.load_critical.__defaults__, forecast.load.__defaults__
    for name, load, pack in (("critical_file_broken", forecast.load_critical, forecast.CRITICAL_PACK), ("main_file_broken", forecast.load, forecast.PACK)):
        load.__defaults__ = (broken_pack(pack, tmp),)
        s = Service(tmp / f"{tag}_{name}.sqlite")
        forecast.load_critical.__defaults__, forecast.load.__defaults__ = keep
        for p in rows:
            s.post(p, replay_source(f))
        (_, letters, d), = s.sessions()
        if name == "critical_file_broken":
            ok = "C" not in letters and letters.count("N") == r["normal"] + r["critical_without_warning"] and \
                sum(p is not None for p in d["forecast"]["p"]) == r["scored"] and d["forecast"]["critical_available"] is False
        else:
            ok = h10(letters) == ref[(sha(f)[:10], 0, "ai2_off")]["levels_sha256_10"]
        res[name] = ok

    s = Service(tmp / f"{tag}_off_later.sqlite")  # AI2 stops after the alert reached Critical
    for i, p in enumerate(rows):
        ai2.ask = ask if i <= kc else lambda *_, **__: None
        s.post(p, replay_source(f))
    ai2.ask = ask
    (_, letters, _), = s.sessions()
    a, = s.alerts()
    res["ai2_off_after_critical"] = (a["level"], a["critical_packet_seq"], letters.count("C")) == ("CRITICAL", seq[kc], 1)

    s = Service(tmp / f"{tag}_old.sqlite")  # packets older than 120 s neither raise nor escalate
    for i, p in enumerate(rows[:kc + 3]):
        s.post(p, "radio", 0 if i in (kw, kc + 2) else 121)
        if i == kc + 1:
            before = [(a["level"], a["packet_seq"]) for a in s.alerts()]
    a, = s.alerts()
    res["older_than_120_s"] = before == [("WARNING", seq[kw])] and a["critical_packet_seq"] == seq[kc + 2]

    db = tmp / f"{tag}_restart.sqlite"  # the service restarts between Warning and Critical
    s = Service(db)
    for i, p in enumerate(rows):
        if i == kw + 1:
            s = Service(db)
        s.post(p, replay_source(f))
    a, = s.alerts()
    res["restart"] = (a["packet_seq"], a["critical_packet_seq"]) == (seq[kw], seq[kc])
    return res


def w_messages(files, tmp, tag):
    """L5: a stand-in phone; the texts of plan section 4 written again here."""
    import re

    from lews.lab import clients
    from lews.lab.store import Store
    from lews.notify.channels import SendResult

    class Phone:
        real, recipients = True, ["+840000001"]

        def __init__(self):
            self.out = []

        def send(self, text, recipient):
            self.out.append(text)
            return SendResult(True, "SENT")
    at = r"luc \d\d:\d\d:\d\d \d\d/\d\d\. "
    W_AI = re.compile(re.escape("[THU NGHIEM] LEWS hop dat: WARNING, AI doan co the sat trong 2 phut toi, ") + at + re.escape(END))
    W_RULE = re.compile(re.escape("[THU NGHIEM] LEWS hop dat: WARNING, goc nghieng doi ") + r"\d+\.\d do trong 20 s, " + at + re.escape(END))
    CRIT = re.compile(re.escape("[THU NGHIEM] LEWS hop dat: CRITICAL, AI thay dat da dich nhieu, ") + at + re.escape(END))
    ok, counts, longest = [], {"warning_ai": 0, "warning_rule": 0, "critical": 0}, 0
    for f in files:
        rows, phone, quiet = clients.read_csv(f), Phone(), Phone()
        s = Service(tmp / f"{tag}_{f.stem}.sqlite", phone)
        r = Service(tmp / f"{tag}_{f.stem}_replay.sqlite", quiet)
        for p in rows:
            s.post(p, "radio")
            r.post(p, replay_source(f))
        want = []
        for a in s.alerts():
            direct = a["level"] == "CRITICAL" and a["packet_seq"] == a["critical_packet_seq"]
            want += ([] if direct else [W_AI if a["trigger"] == "AI" else W_RULE]) + ([CRIT] if a["level"] == "CRITICAL" else [])
            ok.append((a["message_status"], a["critical_message_status"]) == ("OFF" if direct else "SENT", "SENT" if a["level"] == "CRITICAL" else None))
        ok.append(len(want) == len(phone.out) and all(w.fullmatch(t) and t.isascii() and len(t) <= 160 for w, t in zip(want, phone.out)))
        ok.append(quiet.out == [] and all(a["message_status"] == "OFF" and a["critical_message_status"] in (None, "OFF") for a in r.alerts()))
        for k, w in (("warning_ai", W_AI), ("warning_rule", W_RULE), ("critical", CRIT)):
            counts[k] += sum(w is x for x in want)
        longest = max([longest, *map(len, phone.out)])
        for a in s.alerts():  # stopped between storing the alert and sending
            st = Store(f"sqlite:///{(tmp / f'{tag}_{f.stem}.sqlite').as_posix()}")
            st.message_status("PENDING", a["alert_id"])
            if a["level"] == "CRITICAL":
                st.message_status("PENDING", a["alert_id"], "critical_message_status")
        again = Phone()
        s = Service(tmp / f"{tag}_{f.stem}.sqlite", again)
        ok.append(again.out == [] and all(a["message_status"] == "INTERRUPTED" and a["critical_message_status"] in (None, "INTERRUPTED") for a in s.alerts()))
    return {"pass": all(ok), "checks": len(ok), "messages": counts, "longest": longest}


def w_old_sqlite(files, tmp, tag):
    """L6, SQLite: a file written by the code before m17_8, opened by the code of now."""
    db = tmp / "before.sqlite"
    with sqlite3.connect(db) as q:
        old = q.execute("SELECT alert_id, packet_seq, change_deg, trigger, p FROM lab_alert ORDER BY 1").fetchall()
        had = {r[1] for r in q.execute("PRAGMA table_info(lab_alert)")} | {r[1] for r in q.execute("PRAGMA table_info(lab_forecast)")}
    s = Service(db)
    now = s.alerts()
    return {"old_file_had_no_level": not {"level", "p_critical"} & had, "alerts": len(old), "all_warning": {a["level"] for a in now} == {"WARNING"},
            "rows_unchanged": [(a["alert_id"], a["packet_seq"], a["change_deg"], a["trigger"], a["p"]) for a in now] == old}


def w_write_old(files, tmp, tag):
    from fastapi.testclient import TestClient
    from lews.lab import clients, service
    c = TestClient(service.create_app(f"sqlite:///{(tmp / 'before.sqlite').as_posix()}"))
    for f in files:
        for p in clients.read_csv(f):
            assert c.post("/api/sensor", json=p, headers={"X-LEWS-Source": replay_source(f)}).status_code == 201


def w_migrate(files, tmp, tag):
    """L6, PostgreSQL: the copy in LEWS_LAB_DB_URL (001-011 and its alerts) opened by the service, which applies 012."""
    from sqlalchemy import create_engine, text
    url = os.environ["LEWS_LAB_DB_URL"]
    e = create_engine(url)
    q = lambda s: [tuple(map(str, r)) for r in c.execute(text(s))]
    cols = "alert_id, session_id, packet_seq, change_deg, raised_at, acked_at, message_status, trigger, p"
    with e.connect() as c:
        v0, old, n0 = q("SELECT max(version) FROM schema_migrations"), q(f"SELECT {cols} FROM lab_alert ORDER BY 1"), q("SELECT count(*) FROM lab_packet")
    from fastapi.testclient import TestClient
    from lews.lab import service
    api = TestClient(service.create_app(url)).get("/lab-api/alerts").json()
    with e.connect() as c:
        v1, new, n1 = q("SELECT max(version) FROM schema_migrations"), q(f"SELECT {cols} FROM lab_alert ORDER BY 1"), q("SELECT count(*) FROM lab_packet")
    return {"from": v0[0][0], "to": v1[0][0], "alerts": len(old), "rows_unchanged": old == new and n0 == n1,
            "all_warning": len(api) == len(old) and {a["level"] for a in api} == {"WARNING"}}


WORKERS = {f.__name__[2:]: f for f in (w_replay, w_rules, w_messages, w_old_sqlite, w_write_old, w_migrate)}


# ------------------------------------------------------------------ the gate

def step(name, backend: Path, files, tmp: Path, tag="x", **env):
    out = tmp / f"{name}_{tag}.json"
    e = {**os.environ, "PYTHONPATH": str(backend), "PYTHONIOENCODING": "utf-8", "LEWS_LAB_CHANNEL": "", "LEWS_NOTIFY_SEND": "0",
         "LEWS_LAB_AI2_URL": "no-scheme", "LEWS_DB_URL": "", **env}
    p = subprocess.run([sys.executable, __file__, "--worker", name, "--tag", tag, "--tmp", str(tmp), "--out", str(out), "--csv", *map(str, files)],
                       env=e, capture_output=True, text=True, encoding="utf-8")
    if p.returncode:
        raise SystemExit(f"{name}: {p.stderr[-3000:]}")
    return json.loads(out.read_text(encoding="utf-8"))


def reference(app: Path, files, tmp: Path) -> bool:
    """m17_8_levels.py run again on this machine gives the file of the repository."""
    d = tmp / "ref"
    for m in ("m17_7", "m17_8"):
        shutil.copytree(HERE.parent / m, d / m, ignore=shutil.ignore_patterns("*.parquet", "__pycache__"))
    (d / "m17_8" / REF.name).unlink()
    subprocess.run([sys.executable, str(d / "m17_8" / "m17_8_levels.py"), "--app", str(app), "--ai2-dir",
                    str(app / "backend" / "results" / "lab" / "ai2"), *map(str, files)], check=True, capture_output=True)
    key = lambda r: (r["sha256_10"], r["session"], r["mode"])
    a, b = (sorted(json.loads(p.read_text(encoding="utf-8")), key=key) for p in (REF, d / "m17_8" / REF.name))
    return a == b


def l1_l5(app: Path, files, tmp: Path) -> dict:
    ref = json.loads(REF.read_text(encoding="utf-8"))
    if {r["sha256_10"] for r in ref} != {sha(f)[:10] for f in files}:
        raise SystemExit("--csv must be the 14 measured files of m17_8_levels.json")
    B, url = app / "backend", f"http://127.0.0.1:{PORT}"
    env = {**os.environ, "PYTHONPATH": str(B), "LEWS_LAB_AI2_DIR": str(B / "results" / "lab" / "ai2")}
    srv = subprocess.Popen([sys.executable, "-m", "lews.lab", "ai2", "--port", str(PORT)], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(60):
            try:
                urllib.request.urlopen(url + "/health", timeout=2)
                break
            except OSError:
                time.sleep(0.5)
        else:
            raise SystemExit("AI2 service did not start")
        with cf.ThreadPoolExecutor(3) as ex:  # three processes at a time
            jobs = {n: ex.submit(step, *a, LEWS_LAB_AI2_URL=u) for n, a, u in (
                ("ai0", ("replay", B, files[::2], tmp, "ai0"), url), ("ai1", ("replay", B, files[1::2], tmp, "ai1"), url),
                ("rules", ("rules", B, files, tmp, "rules"), url), ("off", ("replay", B, files, tmp, "off"), "no-scheme"),
                ("msg", ("messages", B, files, tmp, "msg"), url), ("msg_off", ("messages", B, files, tmp, "msg_off"), "no-scheme"))}
            again = ex.submit(reference, app, files, tmp)
            r = {n: j.result() for n, j in jobs.items()}
            again = again.result()
    finally:
        srv.terminate()
    want = {m: {(x["sha256_10"], x["session"]): x for x in ref if x["mode"] == m} for m in ("ai", "ai2_off")}

    def equal(rows, m, keys):
        got = {(x["sha256_10"], x["session"]): x for x in rows}
        return got.keys() == want[m].keys() and all(got[k][c] == want[m][k].get(c) for k in got for c in keys)
    levels, live = ["normal", "warning", "critical", "levels_sha256_10", "scored"], r["ai0"] + r["ai1"]
    seqs = ["first_alert_seq", "first_critical_seq"]
    most = lambda rows: max(x["n_alerts"] for x in rows)
    rules = r["rules"]
    a = rules["acknowledged"]
    return {
        "L1": {"pass": again and equal(live, "ai", levels) and sha(B / "packs" / "lab_critical" / "m17_7_a5_sim_only_model.json") == CRITICAL_SHA,
               "files": len(files), "sessions": len(live), "packets": sum(x["normal"] + x["warning"] + x["critical"] for x in live),
               "critical_packets": sum(x["critical"] for x in live), "reference_reproduced": again, "levels": {x["sha256_10"] + f"/{x['session']}": x["levels_sha256_10"] for x in live}},
        "L2": {"pass": most(live) <= 1 and equal(live, "ai", seqs), "most_alerts_per_session": most(live), "sessions_with_alert": sum(x["n_alerts"] for x in live),
               "reached_critical": sum(x["first_critical_seq"] is not None for x in live)},
        "L3": {"pass": equal(r["off"], "ai2_off", levels + seqs) and most(r["off"]) <= 1 and sum(x["critical"] for x in r["off"]) == 0,
               "sessions": len(r["off"]), "critical_packets": sum(x["critical"] for x in r["off"])},
        "L4": {"pass": a["sessions"] == a["equal_to_the_plan"] and a["critical_right_after_an_acknowledged_warning"] > 0 and all(v for k, v in rules.items() if k != "acknowledged"), **rules},
        "L5": {"pass": r["msg"]["pass"] and r["msg_off"]["pass"], "with_ai2": r["msg"], "ai2_off": r["msg_off"]}}


def l6(app: Path, files, tmp: Path, a) -> dict:
    subprocess.run(["git", "-C", str(app), "archive", "-o", str(tmp / "old.tar"), BEFORE, "backend/lews", "backend/config", "backend/db", "backend/packs"], check=True)
    with tarfile.open(tmp / "old.tar") as tar:
        tar.extractall(tmp / "old", filter="data")
    with_alerts = [f for f in files if any(r.get("first_alert_seq") for r in json.loads(REF.read_text(encoding="utf-8")) if r["sha256_10"] == sha(f)[:10])][:3]
    step("write_old", tmp / "old" / "backend", with_alerts, tmp)
    lite = step("old_sqlite", app / "backend", [], tmp)
    dump = lambda *x: subprocess.run(["docker", "exec", a.dump_from, "pg_dump", "-U", "lews", "-d", "lews", *x], check=True, capture_output=True).stdout
    sql = dump("--schema-only", "--no-owner") + dump("--data-only", "-t", "schema_migrations", "-t", "lab_*")  # reads only
    psql = lambda *x, **k: subprocess.run(["docker", "exec", "-i", a.pg_container, "psql", "-q", "-v", "ON_ERROR_STOP=1", "-U", "lews", *x], check=True, capture_output=True, **k)
    name = f"lews_l6_{os.getpid()}"
    psql("-d", "postgres", "-c", f"CREATE DATABASE {name}")
    try:
        psql("-d", name, input=sql)
        pg = step("migrate", app / "backend", [], tmp, LEWS_LAB_DB_URL=a.pg.rsplit("/", 1)[0] + "/" + name)
    finally:
        psql("-d", "postgres", "-c", f"DROP DATABASE {name} WITH (FORCE)")
    ok = pg["from"].startswith("011") and pg["to"].startswith("012") and pg["alerts"] > 0 and pg["rows_unchanged"] and pg["all_warning"]
    return {"L6": {"pass": ok and lite["alerts"] > 0 and all(v for k, v in lite.items() if k != "alerts"), "postgresql": pg, "sqlite": lite}}


def l7(a, files) -> dict:
    """The page from Docker (profile lab), one measured file played to its end in steps, then its start again; the AI2 container is stopped for the last picture."""
    import shlex

    from playwright.sync_api import sync_playwright
    sys.path.insert(0, str(a.app / "backend"))
    from lews.lab import clients
    ref = {r["sha256_10"]: r for r in json.loads(REF.read_text(encoding="utf-8")) if r["mode"] == "ai" and r["run"] == "run6"}
    f = next(f for f in files if sha(f)[:10] in ref)
    r, rows = ref[sha(f)[:10]], clients.read_csv(f)
    seq, stamp = [p["packetSeq"] for p in rows], time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    kw, kc = seq.index(r["first_alert_seq"]), seq.index(r["first_critical_seq"])
    a.shots.mkdir(parents=True, exist_ok=True)
    seen = {}

    def feed(lo, hi, n):
        for p in rows[lo:hi]:
            assert clients.send(a.lab, p, f"replay:{sha(f)[:8]}:{stamp}.{n}") == "ok"

    def ack_all():  # so that a picture shows only its own alert
        for x in json.load(clients.OPENER.open(a.lab + "/lab-api/alerts")):
            if not x["acked_at"]:
                clients.OPENER.open(urllib.request.Request(f"{a.lab}/lab-api/alerts/{x['alert_id']}/ack", method="POST"))
    ack_all()
    with sync_playwright() as pw:
        b = pw.chromium.launch(channel="msedge")
        pg, errors = b.new_page(viewport={"width": 1280, "height": 1500}), []
        pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)

        def shot(name):
            pg.goto(a.web + "/nut-that")
            pg.get_by_text("Mức theo từng lần đo").wait_for(timeout=15000)
            pg.wait_for_timeout(1500)
            p = a.shots / f"{name}.png"
            pg.screenshot(path=p)
            bar = pg.get_by_role("alert")
            seen[name] = {"level": pg.get_by_role("status").first.inner_text(), "alert": bar.locator("b").first.inner_text() if bar.count() else None,
                          "says_moving": pg.get_by_text("Góc đang đổi nhanh, nhưng AI chưa báo có thể sạt").count() == 1,
                          "says_was_critical": pg.get_by_text("Phiên này đã lên Critical lúc").count() == 1,
                          "says_no_sign": pg.get_by_text("Chưa thấy dấu hiệu", exact=True).count() > 0,
                          "says_no_critical": pg.get_by_text("Chỉ có luật nghiêng, chưa đánh giá được mức Critical: AI2 không trả lời.").count() == 1, "sha256": sha(p)}
        feed(0, kw, 1)
        shot("normal")
        feed(kw, kc, 1)
        shot("warning")
        feed(kc, kc + 1, 1)
        shot("critical")
        feed(kc + 1, len(rows), 1)  # the whole run while AI2 still answers
        shot("back_to_normal")
        ack_all()
        subprocess.run(shlex.split(a.stop_ai2), check=True, capture_output=True)
        feed(0, kc + 1, 2)
        shot("ai2_off")
        b.close()
    # level, alert, tilt rule on while Normal, was Critical before, no Critical without AI2
    want = {"normal": ("Normal", None, True, False, False), "warning": ("Warning", "Warning", False, False, False),
            "critical": ("Critical", "Critical", False, False, False), "back_to_normal": ("Normal", "Critical", False, True, False),
            "ai2_off": ("Warning", "Warning", False, False, True)}
    keys = ("level", "alert", "says_moving", "says_was_critical", "says_no_critical")
    ok = all(tuple(seen[k][x] for x in keys) == v and not seen[k]["says_no_sign"] for k, v in want.items())
    return {"L7": {"pass": ok and not errors, "console_errors": len(errors), "pages": seen, "shots": "not in git: they show measured curves"}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", type=Path)
    ap.add_argument("--csv", type=Path, nargs="*", default=[])
    ap.add_argument("--only", nargs="*", default=["l1_l5"], choices=["l1_l5", "l6", "l7"])
    for x in ("--dump-from", "--pg-container", "--pg", "--web", "--lab", "--stop-ai2", "--worker", "--tag"):
        ap.add_argument(x)
    for x in ("--shots", "--tmp", "--out"):
        ap.add_argument(x, type=Path)
    a = ap.parse_args()
    if a.worker:
        a.out.write_text(json.dumps(WORKERS[a.worker](a.csv, a.tmp, a.tag)), encoding="utf-8")
        return
    git = lambda *x: subprocess.run(["git", "-C", str(a.app), *x], capture_output=True, text=True, check=True).stdout.strip()
    res = {}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        if "l1_l5" in a.only:
            res.update(l1_l5(a.app, a.csv, Path(t)))
        if "l6" in a.only:
            res.update(l6(a.app, a.csv, Path(t), a))
        if "l7" in a.only:
            res.update(l7(a, a.csv))
    old = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {"milestone": "m17_8", "gates": {}}
    for v in res.values():
        v["lews_app"] = git("rev-parse", "HEAD") + (" + local changes" if git("status", "--porcelain", "-uno") else "")
    old["gates"] = dict(sorted({**old["gates"], **res}.items()))
    done = [old["gates"].get(f"L{i}", {}).get("pass") for i in range(1, 8)]
    old["label"] = "M17_8_FAIL" if False in done else "M17_8_REPLAY_ONLY" if all(done) else "M17_8_INCOMPLETE"
    old["real_node_with_watering"] = "not run: with P7 of m17_7"
    OUT.write_text(json.dumps(old, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    for k, v in res.items():
        print("PASS" if v["pass"] else "FAIL", k, json.dumps({x: y for x, y in v.items() if x != "levels"}, ensure_ascii=False)[:900])
    print(old["label"])


if __name__ == "__main__":
    main()
