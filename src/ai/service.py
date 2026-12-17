"""The AI service (m16_14 plan section 1): FastAPI, R7 loaded once at start, no database connection.

GET /health  200 {status OK, model, sha256, tau} or 503 {status MODEL_MISSING | MODEL_INVALID, error}
GET /model   the model card (manifest, SHA256, 21 features, tau, training domain, limit); 503 without a model
POST /predict {"source": str, "rows": [{21 features: number or null}]} -> p, alarm (p >= tau), model, sha256, domain
              (OUT_OF_DOMAIN unless source is the m14_7 HYDRUS/IMERG node), role SHADOW, output_type MODEL_OUTPUT.
Run: python -m src.ai serve (uvicorn, port 8600). The service never writes anything: callers store the scores.
"""
import math
import time

import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from src.ai import model as mdl
from src.ai.features import FEATURES

MAX_ROWS = 5000
VERSION = "m16_14"


class PredictIn(BaseModel):
    source: str = Field(min_length=1, max_length=100)
    rows: list[dict[str, float | None]] = Field(min_length=1, max_length=MAX_ROWS)


def create_app(loader=None) -> FastAPI:
    """loader: () -> model.Bundle (default model.load with the LEWS_AI_* paths). A failing loader leaves the service
    up with /health 503, so a missing model never stops the container (and never touches the warning chain)."""
    app = FastAPI(title="LEWS AI service · R7 chạy song song (m16_14)", version=VERSION,
                  description="Prototype thử nghiệm. R7 không dùng cho mức hay thông báo; WSR là luật quyết định.")
    state = {"bundle": None, "error": None, "status": "MODEL_MISSING", "loaded_s": None}
    t = time.perf_counter()
    try:
        state["bundle"] = (loader or mdl.load)()
        state["status"], state["loaded_s"] = "OK", round(time.perf_counter() - t, 3)
    except mdl.ModelError as e:
        state["error"] = str(e)
        state["status"] = "MODEL_MISSING" if str(e).startswith("MODEL_MISSING") else "MODEL_INVALID"
    except FileNotFoundError as e:
        state["error"], state["status"] = f"{type(e).__name__}: {e}", "MODEL_MISSING"
    app.state.ai = state

    def bundle():
        if state["bundle"] is None:
            raise HTTPException(503, detail={"status": state["status"], "error": state["error"]})
        return state["bundle"]

    @app.get("/health")
    def health():
        b = state["bundle"]
        if b is None:
            return JSONResponse({"status": state["status"], "error": state["error"], "version": VERSION},
                                status_code=503)
        return {"status": "OK", "model": b.card()["model"], "model_sha256": b.model_sha256, "tau": b.tau,
                "role": "SHADOW", "version": VERSION, "loaded_s": state["loaded_s"]}

    @app.get("/model")
    def model_card():
        return bundle().card()

    @app.post("/predict")
    def predict(body: PredictIn):
        b = bundle()
        want = set(FEATURES)
        for i, r in enumerate(body.rows):
            if set(r) != want:
                raise HTTPException(422, detail={"row": i, "missing": sorted(want - set(r)),
                                                 "extra": sorted(set(r) - want)})
        F = pd.DataFrame([[np.nan if r[c] is None else r[c] for c in FEATURES] for r in body.rows],
                         columns=FEATURES, dtype=np.float64).astype(np.float32)
        p = b.predict(F)
        if not all(0.0 <= x <= 1.0 for x in p) or any(math.isnan(x) for x in p):
            raise HTTPException(500, detail="model returned p outside [0, 1]")
        return {"p": [float(x) for x in p], "alarm": [bool(x >= b.tau) for x in p], "tau": b.tau,
                "model": b.card()["model"], "model_sha256": b.model_sha256, "manifest_sha256": b.manifest_sha256,
                "domain": mdl.domain_of(body.source), "role": "SHADOW", "output_type": "MODEL_OUTPUT",
                "n": len(p)}

    return app
