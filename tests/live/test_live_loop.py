"""m16_12: the live loop (simulator -> worker) equals the batch run of the Mô phỏng page, bin for bin (G1), its
events equal alert_events on the batch levels (G2), a restarted or crashed worker writes no bin twice and sends no
event twice (G3). SQLite in a temp folder; PostgreSQL too when LEWS_DB_URL is set (marker pg, dev database)."""
import os

import pandas as pd
import pytest

from src.live import check, clock, core
from src.live.store import Store
from src.live.worker import Worker


@pytest.fixture
def store(tmp_path):
    return Store(f"sqlite:///{(tmp_path / 'live.sqlite').as_posix()}").ensure_schema()


def kw(tmp_path):
    return {"log_path": tmp_path / "send_log.jsonl", "env": {}}


@pytest.fixture(scope="module")
def demo_batch():
    return check.batch(core.PRESETS[core.DEMO]["params"])


def test_demo_equals_batch(store, tmp_path, demo_batch):
    r = check.drive(store, core.PRESETS[core.DEMO]["params"], worker_kw=kw(tmp_path))
    c = check.compare(store, r["run_id"], demo_batch)
    assert c["equal"], c
    a = check.compare_alerts(store, r["run_id"], demo_batch)
    assert a["equal"], a
    assert a["n_notify_after_backfill"] == 5  # plan section 1: 5 messages in the whole DEMO_I6 run
    al = store.alerts(r["run_id"])
    first = al[al["decision"] == "NOTIFY"].iloc[0]
    assert (first["level"], str(first["ts_utc"])) == ("WARNING", "2017-07-03 08:10:00+00:00")
    assert set(al.loc[al["decision"] == "NOTIFY", "status"]) == {"DRY_RUN"}  # no key -> nothing leaves the machine


def test_restart_and_backfill(store, tmp_path, demo_batch):
    """Worker replaced at bin 4000; a 40-day backfill puts the first WARNING inside it (stored, not sent)."""
    r = check.drive(store, core.PRESETS[core.DEMO]["params"], backfill_days=40, restart_at_bin=4000, seed=29,
                    worker_kw=kw(tmp_path))
    assert r["restarted"]
    assert check.compare(store, r["run_id"], demo_batch)["equal"]
    a = check.compare_alerts(store, r["run_id"], demo_batch)
    assert a["equal"] and a["n_backfill"] >= 1, a


def test_crash_between_state_and_alert(store, tmp_path, demo_batch, monkeypatch):
    """The worker dies after writing bins but before their events: the next worker finds the events of the bins
    written before it started and handles each once."""
    calls = {"n": 0}
    orig = Worker.alerts

    def flaky(self, run, nf, written):
        calls["n"] += 1
        if calls["n"] == 3:
            raise RuntimeError("worker killed")
        return orig(self, run, nf, written)

    monkeypatch.setattr(Worker, "alerts", flaky)
    r = check.drive(store, core.PRESETS[core.DEMO]["params"], worker_kw=kw(tmp_path))
    assert calls["n"] > 3
    a = check.compare_alerts(store, r["run_id"], demo_batch)
    assert a["equal"], a


def test_pending_alert_is_not_sent_again(store, tmp_path):
    rid = store.request_run(core.PRESETS[core.DEMO]["params"], 1.0, 17)
    store.update_run(rid, status="RUNNING")
    store.insert_alerts([{"run_id": rid, "event_id": "e1", "ts_utc": pd.Timestamp("2017-07-03", tz="UTC"),
                          "kind": "RAISE", "decision": "NOTIFY", "status": "PENDING",
                          "detected_wall": pd.Timestamp.now(tz="UTC")}])
    Worker(store, log=lambda *_: None, **kw(tmp_path)).step()
    assert store.alerts(rid)["status"].tolist() == ["INTERRUPTED"]


def test_real_send_needs_three_keys(store, tmp_path):
    run = {"run_id": 1, "send_requested": True}
    on = {"LEWS_NOTIFY_SEND": "1"}
    assert Worker(store, channel="sms", send_flag=True, env=on, log=print).send_allowed(run)
    assert not Worker(store, channel="sms", send_flag=False, env=on).send_allowed(run)
    assert not Worker(store, channel="sms", send_flag=True, env={}).send_allowed(run)
    assert not Worker(store, channel="sms", send_flag=True, env=on).send_allowed({**run, "send_requested": False})
    assert not Worker(store, channel="dry_run", send_flag=True, env=on).send_allowed(run)


def test_stop_and_speed(store, tmp_path):
    from src.live.simulator import Simulator
    t = pd.Timestamp("2026-12-16T00:00:00Z")
    rid = store.request_run(core.PRESETS[core.DEMO]["params"], 1.0, 1)
    sim = Simulator(store, log=lambda *_: None)
    sim.step(t)
    run = store.run(rid)
    assert run["status"] == "RUNNING" and run["last_bin_emitted"] == 143  # one backfill day
    sim.step(t + pd.Timedelta(seconds=10))  # 1 h/s: 60 more bins
    assert store.run(rid)["last_bin_emitted"] == 203
    store.set_speed(rid, 0.0, wall=t + pd.Timedelta(seconds=10))  # pause
    sim.step(t + pd.Timedelta(seconds=100))
    assert store.run(rid)["last_bin_emitted"] == 203
    store.set_speed(rid, 6.0, wall=t + pd.Timedelta(seconds=100))
    sim.step(t + pd.Timedelta(seconds=101))  # 6 h/s: 36 bins
    assert store.run(rid)["last_bin_emitted"] == 239
    store.request_stop(rid)
    sim.step(t + pd.Timedelta(seconds=200))
    run = store.run(rid)
    assert run["status"] == "STOPPED" and run["last_bin_emitted"] == 239
    w = Worker(store, log=lambda *_: None, **kw(tmp_path))
    w.step()
    run = store.run(rid)
    assert run["worker_done"] and run["last_bin_written"] == 239
    assert len(store.states(rid)) == 240


def test_bad_params_fail_the_run(store):
    from src.live.simulator import Simulator
    rid = store.request_run({**core.PRESETS[core.DEMO]["params"], "i": 99}, 1.0, 1)
    Simulator(store, log=lambda *_: None).step()
    run = store.run(rid)
    assert run["status"] == "FAILED" and "outside 0-47" in run["detail"]


def test_clock_rebase_never_jumps():
    t = pd.Timestamp("2026-12-16T00:00:00Z")
    run = {"n_bins": 8640, "speed_h_per_s": 1.0, **clock.start(99, t)}
    assert clock.target_bin(run, t + pd.Timedelta(seconds=10)) == 159
    run = {**run, **clock.rebase(run, t + pd.Timedelta(seconds=10)), "speed_h_per_s": 24.0}
    assert clock.bin_now(run, t + pd.Timedelta(seconds=10)) == 159
    assert clock.target_bin(run, t + pd.Timedelta(seconds=11)) == 159 + 144
    assert clock.target_bin(run, t + pd.Timedelta(days=1)) == 8639


@pytest.mark.pg
def test_postgres_store_equals_batch(tmp_path, demo_batch):
    st = Store(os.environ["LEWS_DB_URL"]).ensure_schema()
    r = check.drive(st, core.PRESETS[core.DEMO]["params"], restart_at_bin=5000, worker_kw=kw(tmp_path))
    assert check.compare(st, r["run_id"], demo_batch)["equal"]
    assert check.compare_alerts(st, r["run_id"], demo_batch)["equal"]
