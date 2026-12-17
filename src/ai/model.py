"""Loading and scoring of R7 (m14_7 RF) for the AI service (m16_14 plan section 1; invariant 7).

load() reads m14_7_model_manifest.json, refuses a model file whose SHA256 differs from the manifest or whose
feature_names_in_ differs from the manifest's predictor_columns (21 columns, in order, = src.ai.features.FEATURES),
and takes tau = Q14_7a.R7.tau of m14_7_selected.json (chosen on SELECT in m14_7; never re-chosen). The score is the
mean predict_proba[:, 1] of the files, as Models7.predict of m14_7. Only the service imports this module.
"""
import hashlib
import json
import os
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from src.ai.features import FEATURES

REPO = Path(__file__).resolve().parents[2]
ENV_MANIFEST, ENV_MODEL_DIR, ENV_SELECTED = "LEWS_AI_MANIFEST", "LEWS_AI_MODEL_DIR", "LEWS_AI_SELECTED"
MANIFEST = REPO / "artifacts" / "results" / "m14_7" / "m14_7_model_manifest.json"
MODEL_DIR = REPO / "results" / "m14_7"  # manifest paths are relative to it: models/R7_s17.joblib
SELECTED = REPO / "artifacts" / "results" / "m14_7" / "m14_7_selected.json"
MODEL_ID = "m14_7_R7"
IN_DOMAIN_SOURCE = "m14_7_hydrus_imerg"  # the only input source inside R7's training domain
DOMAIN_IN, DOMAIN_OUT = "IN_DOMAIN_M14_7", "OUT_OF_DOMAIN"
TRAINING_DOMAIN = ("Chuỗi nút đo (cảm biến ảo) của m14_7: HYDRUS-1D, đất ROSETTA, mưa IMERG 30 phút trong ngày "
                   "(HISTORICAL_REMOTE_SENSING), các năm TRAIN của m14_7")
LIMIT = ("R7 chạy song song, không dùng cho mức hay thông báo; WSR là luật quyết định. Sự thật khi học là FS < 1 "
         "của mô hình HYDRUS, không phải sạt lở thật. Chưa kiểm chứng ngoài thực địa.")


class ModelError(Exception):
    pass


def sha256(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def domain_of(source: str) -> str:
    return DOMAIN_IN if source == IN_DOMAIN_SOURCE else DOMAIN_OUT


@dataclass
class Bundle:
    name: str
    models: list
    features: list
    tau: float
    files: list                 # [{path, seed, sha256}] as in the manifest, each checked
    manifest_path: str
    manifest_sha256: str
    extra: dict = field(default_factory=dict)

    @property
    def model_sha256(self) -> str:
        return ",".join(f["sha256"] for f in self.files)

    def predict(self, F: pd.DataFrame) -> np.ndarray:
        X = F[self.features]
        return np.mean([m.predict_proba(X)[:, 1] for m in self.models], axis=0)

    def card(self) -> dict:
        return {"model": MODEL_ID if self.name == "R7" else f"m14_7_{self.name}", "name": self.name,
                "files": self.files, "model_sha256": self.model_sha256, "manifest": self.manifest_path,
                "manifest_sha256": self.manifest_sha256, "features": self.features, "n_features": len(self.features),
                "tau": self.tau, "tau_rule": "Q14_7a.R7.tau của m14_7_selected.json (chọn trên SELECT, m14_7)",
                "role": "SHADOW", "output_type": "MODEL_OUTPUT", "training_domain": TRAINING_DOMAIN,
                "in_domain_source": IN_DOMAIN_SOURCE, "limit": LIMIT, **self.extra}


def load(manifest=None, model_dir=None, selected=None, name: str = "R7") -> Bundle:
    import joblib
    manifest = Path(manifest or os.environ.get(ENV_MANIFEST) or MANIFEST)
    model_dir = Path(model_dir or os.environ.get(ENV_MODEL_DIR) or MODEL_DIR)
    selected = Path(selected or os.environ.get(ENV_SELECTED) or SELECTED)
    man = json.loads(manifest.read_text(encoding="utf-8"))
    feats = list(man["training_table"]["predictor_columns"])
    if feats != FEATURES:
        raise ModelError(f"manifest predictor_columns differ from src.ai.features.FEATURES: {feats}")
    if name not in man["models"]:
        raise ModelError(f"model {name} not in {manifest}")
    files, models = [], []
    for f in man["models"][name]["files"]:
        p = model_dir / f["path"]
        if not p.exists():
            raise ModelError(f"MODEL_MISSING: {p}")
        got = sha256(p)
        if got != f["sha256"]:
            raise ModelError(f"model file SHA256 mismatch: {f['path']} {got} != {f['sha256']}")
        m = joblib.load(p)
        names = list(getattr(m, "feature_names_in_", []))
        if names != feats:
            raise ModelError(f"feature_names_in_ of {f['path']} differ from the manifest ({len(names)} vs {len(feats)})")
        files.append({"path": f["path"], "seed": f.get("seed"), "sha256": got})
        models.append(m)
    sel = json.loads(selected.read_text(encoding="utf-8"))
    tau = float(sel["Q14_7a"][name]["tau"])
    return Bundle(name=name, models=models, features=feats, tau=tau, files=files,
                  manifest_path=str(manifest.relative_to(REPO) if manifest.is_relative_to(REPO) else manifest),
                  manifest_sha256=sha256(manifest))
