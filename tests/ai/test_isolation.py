"""m16_14 G4/G5 on the stand-in model: the warning chain (live_state, live_alert) of DEMO_I6 is the same without AI,
with the AI service up, down (connection refused), answering 500, or too slow; ai_shadow scores every complete hour
once, OUT_OF_DOMAIN, and catches up after the service comes back. SQLite in a temp folder."""
import pandas as pd
import pytest

from src.ai import shadow as sh
from src.ai.client import Client
from src.ai.service import create_app
from src.live import core
from src.live.store import Store
from tests.ai import ai_check

PARAMS = core.PRESETS[core.DEMO]["params"]


def new_store(tmp_path, name):
    return sh.ensure_schema(Store(f"sqlite:///{(tmp_path / f'{name}.sqlite').as_posix()}"))


def kw(tmp_path, name):
    return {"log_path": tmp_path / f"{name}_send_log.jsonl", "env": {}}


@pytest.fixture(scope="module")
def baseline(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("ai_base")
    st = new_store(tmp, "none")
    r = ai_check.drive(st, PARAMS, worker_kw=kw(tmp, "none"))
    return ai_check.frames(st, r["run_id"]), st.run(r["run_id"])


def n_hours(run):
    return (int(run["last_bin_emitted"]) + 1) // 6


def test_service_up_scores_every_hour_once(tmp_path, stub_bundle, baseline):
    srv = ai_check.serve(create_app(lambda: stub_bundle))
    try:
        st = new_store(tmp_path, "up")
        shadow = sh.Shadow(st, Client(srv.url), log=lambda *_: None)
        r = ai_check.drive(st, PARAMS, shadow=shadow, worker_kw=kw(tmp_path, "up"))
        shadow.step()
        eq = ai_check.frames_equal(ai_check.frames(st, r["run_id"]), baseline[0])
        assert eq["equal"], eq
        sc = sh.scores(st, r["run_id"])
        run = st.run(r["run_id"])
        assert len(sc) == n_hours(run) == 60 * 24
        assert sc["hour_k"].tolist() == list(range(len(sc)))
        assert (sc["bin"] == 6 * sc["hour_k"] + 5).all()
        assert set(sc["domain"]) == {"OUT_OF_DOMAIN"} and set(sc["role"]) == {"SHADOW"}
        assert sc["p"].between(0, 1).all() and set(sc["model_sha256"]) == {stub_bundle.model_sha256}
        t0 = pd.Timestamp(run["t0_utc"])
        assert (sc["ts_utc"] == t0 + pd.to_timedelta(10 * sc["bin"], unit="min")).all()
        hb = st.services().set_index("service").loc["ai_shadow", "detail"]
        assert hb.startswith("AI_OK")
    finally:
        srv.stop()


def test_service_down_then_back(tmp_path, stub_bundle, baseline):
    url = f"http://127.0.0.1:{ai_check.free_port()}"  # nothing listens: connection refused
    st = new_store(tmp_path, "down")
    shadow = sh.Shadow(st, Client(url, timeout=2), log=lambda *_: None)
    r = ai_check.drive(st, PARAMS, shadow=shadow, worker_kw=kw(tmp_path, "down"))
    eq = ai_check.frames_equal(ai_check.frames(st, r["run_id"]), baseline[0])
    assert eq["equal"], eq
    assert len(sh.scores(st, r["run_id"])) == 0
    assert st.services().set_index("service").loc["ai_shadow", "detail"].startswith("AI_DOWN")
    srv = ai_check.serve(create_app(lambda: stub_bundle), port=int(url.rsplit(":", 1)[1]))
    try:
        shadow.step()
        sc = sh.scores(st, r["run_id"])
        assert len(sc) == n_hours(st.run(r["run_id"])) and not sc["hour_k"].duplicated().any()
        shadow.step()
        assert len(sh.scores(st, r["run_id"])) == len(sc)  # nothing written twice
    finally:
        srv.stop()


@pytest.mark.parametrize("mode", ["500", "slow"])
def test_broken_service(tmp_path, baseline, mode):
    srv, url = ai_check.broken_server(mode)
    try:
        st = new_store(tmp_path, mode)
        shadow = sh.Shadow(st, Client(url, timeout=0.5), log=lambda *_: None)
        r = ai_check.drive(st, PARAMS, shadow=shadow, worker_kw=kw(tmp_path, mode), step_bins=(200, 800))
        eq = ai_check.frames_equal(ai_check.frames(st, r["run_id"]), baseline[0])
        assert eq["equal"], eq
        assert len(sh.scores(st, r["run_id"])) == 0
        assert st.services().set_index("service").loc["ai_shadow", "detail"].startswith("AI_DOWN")
    finally:
        srv.shutdown()
