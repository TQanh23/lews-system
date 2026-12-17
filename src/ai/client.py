"""HTTP client of the AI service (m16_14), urllib only. Every failure (refused, timeout, non-200, bad JSON) raises
AIUnavailable, which callers catch: the AI service never stops or delays anything but its own shadow scores."""
import json
import math
import os
import urllib.error
import urllib.request

import pandas as pd

ENV_URL = "LEWS_AI_URL"
DEFAULT_URL = "http://127.0.0.1:8600"


class AIUnavailable(Exception):
    pass


class Client:
    def __init__(self, url: str = None, timeout: float = 10.0):
        self.url = (url or os.environ.get(ENV_URL) or DEFAULT_URL).rstrip("/")
        self.timeout = timeout
        # the service is local (127.0.0.1 or the compose network): never through an HTTP(S)_PROXY of the machine
        self._open = urllib.request.build_opener(urllib.request.ProxyHandler({})).open

    def _call(self, path: str, body: dict = None) -> dict:
        data = None if body is None else json.dumps(body, allow_nan=False).encode("utf-8")
        req = urllib.request.Request(self.url + path, data=data, method="GET" if body is None else "POST",
                                     headers={"Content-Type": "application/json", "Accept": "application/json"})
        try:
            with self._open(req, timeout=self.timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            try:
                detail = json.loads(e.read().decode("utf-8"))
            except Exception:  # noqa: BLE001
                detail = {}
            inner = detail.get("detail") if isinstance(detail, dict) else None
            status = (detail.get("status") if isinstance(detail, dict) else None) or \
                (inner.get("status") if isinstance(inner, dict) else None)
            raise AIUnavailable(f"HTTP {e.code}" + (f" {status}" if status else "")) from None
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
            raise AIUnavailable(f"{type(e).__name__}: {getattr(e, 'reason', e)}") from None

    def health(self) -> dict:
        return self._call("/health")

    def model(self) -> dict:
        return self._call("/model")

    def predict(self, F: pd.DataFrame, source: str) -> dict:
        rows = [{c: (None if v is None or (isinstance(v, float) and math.isnan(v)) else float(v))
                 for c, v in r.items()} for r in F.to_dict(orient="records")]
        return self._call("/predict", {"source": source, "rows": rows})
