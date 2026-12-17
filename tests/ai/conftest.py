"""m16_14: a stand-in R7 for the cloud and the tests (the real 214 MB model is only on Quynh's machine).

stub_bundle_dir(): a small RandomForest fitted on random data with the 21 FEATURES as column names, saved with joblib
under models/R7_s17.joblib, a manifest of the m14_7 shape with its SHA256, and a selected.json with the real tau.
It exercises loading, the checks and the HTTP path; its p values mean nothing."""
import hashlib
import json

import numpy as np
import pandas as pd
import pytest

from src.ai.features import FEATURES

TAU = 0.02758531617629184


def _sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def make_stub(root, names=None, sha_override=None):
    import joblib
    from sklearn.ensemble import RandomForestClassifier
    rng = np.random.default_rng(17)
    X = pd.DataFrame(rng.normal(size=(400, len(FEATURES))), columns=names or FEATURES).astype(np.float32)
    X.iloc[::7, 3] = np.nan  # the model must take NaN (r3/r24 at the start of a series)
    y = (X.iloc[:, 18].fillna(0) + 0.5 * X.iloc[:, 2].fillna(0) > 0.8).astype(int)
    m = RandomForestClassifier(n_estimators=20, min_samples_leaf=5, random_state=17).fit(X, y)
    (root / "models").mkdir(parents=True, exist_ok=True)
    mp = root / "models" / "R7_s17.joblib"
    joblib.dump(m, mp)
    man = {"training_table": {"predictor_columns": FEATURES},
           "models": {"R7": {"files": [{"path": "models/R7_s17.joblib", "seed": 17,
                                        "sha256": sha_override or _sha(mp)}]}}}
    (root / "manifest.json").write_text(json.dumps(man), encoding="utf-8")
    (root / "selected.json").write_text(json.dumps({"Q14_7a": {"R7": {"tau": TAU}}}), encoding="utf-8")
    return {"manifest": root / "manifest.json", "model_dir": root, "selected": root / "selected.json"}


@pytest.fixture(scope="session")
def stub_paths(tmp_path_factory):
    return make_stub(tmp_path_factory.mktemp("ai_stub"))


@pytest.fixture(scope="session")
def stub_bundle(stub_paths):
    from src.ai import model
    return model.load(**stub_paths)
