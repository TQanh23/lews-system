"""m16_14: model loading checks (invariant 7) and the HTTP API of the AI service, on the stand-in model.
G1 with the real R7 runs in the gate script on Quynh's machine."""
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from src.ai import model
from src.ai.features import FEATURES
from src.ai.service import create_app
from tests.ai.conftest import TAU, make_stub


def rows(n=5, seed=1):
    rng = np.random.default_rng(seed)
    F = pd.DataFrame(rng.normal(size=(n, len(FEATURES))), columns=FEATURES).astype(np.float32)
    F.iloc[0, 3] = np.nan
    return F


def body(F, source="m13_1_reservoir_live"):
    return {"source": source, "rows": [{c: (None if pd.isna(v) else float(v)) for c, v in r.items()}
                                       for r in F.to_dict(orient="records")]}


def test_load_checks_sha_names_tau(stub_bundle, stub_paths):
    b = stub_bundle
    assert b.features == FEATURES and b.tau == TAU and len(b.models) == 1
    assert b.files[0]["sha256"] == model.sha256(stub_paths["model_dir"] / "models" / "R7_s17.joblib")
    assert list(b.models[0].feature_names_in_) == FEATURES


def test_load_refuses_wrong_sha(tmp_path):
    paths = make_stub(tmp_path, sha_override="0" * 64)
    with pytest.raises(model.ModelError, match="SHA256 mismatch"):
        model.load(**paths)


def test_load_refuses_wrong_feature_names(tmp_path):
    paths = make_stub(tmp_path, names=FEATURES[1:] + FEATURES[:1])
    with pytest.raises(model.ModelError, match="feature_names_in_"):
        model.load(**paths)


def test_missing_model_keeps_service_up(tmp_path):
    paths = make_stub(tmp_path)
    (tmp_path / "models" / "R7_s17.joblib").unlink()
    c = TestClient(create_app(lambda: model.load(**paths)))
    h = c.get("/health")
    assert h.status_code == 503 and h.json()["status"] == "MODEL_MISSING"
    assert c.post("/predict", json=body(rows())).status_code == 503


def test_predict_equals_in_process(stub_bundle):
    c = TestClient(create_app(lambda: stub_bundle))
    assert c.get("/health").json()["status"] == "OK"
    card = c.get("/model").json()
    assert card["features"] == FEATURES and card["tau"] == TAU and card["role"] == "SHADOW"
    F = rows(50)
    r = c.post("/predict", json=body(F)).json()
    want = stub_bundle.predict(F)
    assert np.max(np.abs(np.asarray(r["p"]) - want)) <= 1e-12
    assert r["alarm"] == [bool(x >= TAU) for x in want]
    assert r["domain"] == "OUT_OF_DOMAIN" and r["role"] == "SHADOW" and r["output_type"] == "MODEL_OUTPUT"
    assert r["model_sha256"] == stub_bundle.model_sha256 and r["n"] == 50


def test_domain_only_for_m14_7_source(stub_bundle):
    c = TestClient(create_app(lambda: stub_bundle))
    assert c.post("/predict", json=body(rows(), "m14_7_hydrus_imerg")).json()["domain"] == "IN_DOMAIN_M14_7"
    assert c.post("/predict", json=body(rows(), "anything else")).json()["domain"] == "OUT_OF_DOMAIN"


def test_predict_rejects_bad_rows(stub_bundle):
    c = TestClient(create_app(lambda: stub_bundle))
    b = body(rows(2))
    del b["rows"][1]["rain_72h"]
    r = c.post("/predict", json=b)
    assert r.status_code == 422 and r.json()["detail"]["missing"] == ["rain_72h"]
    b = body(rows(2))
    b["rows"][0]["tilt"] = 1.0
    assert c.post("/predict", json=b).status_code == 422
    assert c.post("/predict", json={"source": "x", "rows": []}).status_code == 422
