"""Near-real-time rain for the current-time mode (m16_16 plan section 1, deviation D1).

Fetches the rain of the node point from the Open-Meteo weather API (hourly, up to the last full hour: weather-model
output, WEATHER_MODEL, the default since D1) or from Google Earth Engine (GPM IMERG V07 Early/Late, or JAXA GSMaP
operational; satellite, HISTORICAL_REMOTE_SENSING) into results/m16_16/rain_feed_<source>.parquet, first value wins: a time slot already stored is
never changed (provisional products are replaced later, but a run has already used the old value); only new slots are
added. The rain front ("mốc mưa") is the end of the last stored slot; a slot missing before it is NaN.
The feed lags real time by the product latency (Open-Meteo: under 1 hour; IMERG in Earth Engine: about 1.5-2.5 days).
Earth Engine is imported only by fetch_ee (on the host, which holds the Earth Engine login); Open-Meteo needs no key
(urllib, non-commercial use). Everything else is pure.
"""
import json
import os
import time
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "results" / "m16_16"
ENV_DIR = "LEWS_RAIN_FEED_DIR"
PROV_RS, PROV_WM = "HISTORICAL_REMOTE_SENSING", "WEATHER_MODEL"  # D1: weather-model rain is not remote sensing
OPENMETEO_URL = "https://api.open-meteo.com/v1/forecast"
POINT = (104.25, 21.75)  # lon, lat of the YenBai_001 GPM file 2017-2023 that the simulator reads
BUFFER_M, SCALE_M = 15000, 11132  # as m14_7 imerg_month
EE_PROJECT_DEFAULT = "annular-text-470908-b6"  # the Earth Engine project of m14_7
SOURCES = {
    "openmeteo": {"collection": f"{OPENMETEO_URL} (best_match)", "band": "precipitation", "step_min": 60,
                  "provenance": PROV_WM,
                  "label": "Open-Meteo, mưa theo giờ của mô hình thời tiết (best_match), không phải số đo"},
    "imerg_ee": {"collection": "NASA/GPM_L3/IMERG_V07", "band": "precipitation", "step_min": 30, "provenance": PROV_RS,
                 "label": "GPM IMERG V07 Early/Late (NASA, qua Google Earth Engine)"},
    "gsmap_ee": {"collection": "JAXA/GPM_L3/GSMaP/v8/operational", "band": "hourlyPrecipRate", "step_min": 60, "provenance": PROV_RS,
                 "label": "GSMaP v8 NRT (JAXA, qua Google Earth Engine)"},
}
COLUMNS = ["time_utc", "mm_h", "fetched_wall"]


def feed_dir() -> Path:
    return Path(os.environ.get(ENV_DIR) or OUT)


def paths(source: str, folder=None):
    d = Path(folder) if folder else feed_dir()
    return d / f"rain_feed_{source}.parquet", d / f"rain_feed_{source}.json"


def _utc(x) -> pd.Timestamp:
    t = pd.Timestamp(x)
    return t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")


def empty() -> pd.DataFrame:
    return pd.DataFrame({"time_utc": pd.Series([], dtype="datetime64[ms, UTC]"), "mm_h": pd.Series([], dtype=float),
                         "fetched_wall": pd.Series([], dtype="datetime64[ms, UTC]")})


def normalize(df: pd.DataFrame, fetched_wall=None) -> pd.DataFrame:
    """time_utc (UTC, ms), mm_h (float, NaN kept), fetched_wall; sorted, one row per slot (first row kept)."""
    if df is None or not len(df):
        return empty()
    out = pd.DataFrame({"time_utc": pd.to_datetime(df["time_utc"], utc=True).astype("datetime64[ms, UTC]"),
                        "mm_h": pd.to_numeric(df["mm_h"], errors="coerce").astype(float)})
    fw = df["fetched_wall"] if "fetched_wall" in df else _utc(fetched_wall or pd.Timestamp.now(tz="UTC"))
    out["fetched_wall"] = pd.to_datetime(fw, utc=True)
    out["fetched_wall"] = out["fetched_wall"].astype("datetime64[ms, UTC]")
    out.loc[out["mm_h"] < 0, "mm_h"] = np.nan  # a negative rate is a fill value, not rain
    return out.drop_duplicates("time_utc", keep="first").sort_values("time_utc").reset_index(drop=True)


def merge_first_seen(old: pd.DataFrame, new: pd.DataFrame) -> pd.DataFrame:
    """Rows of old unchanged, plus the rows of new whose slot is not in old (plan: first value wins, G5)."""
    old, new = normalize(old), normalize(new)
    add = new[~new["time_utc"].isin(set(old["time_utc"]))]
    return normalize(pd.concat([old, add], ignore_index=True)) if len(add) else old


def front(df: pd.DataFrame, step_min: int):
    """End of the last stored slot (UTC), None when empty."""
    if df is None or not len(df):
        return None
    return _utc(df["time_utc"].max()) + pd.Timedelta(minutes=step_min)


def to_bins(df: pd.DataFrame, t0, n_bins: int, step_min: int):
    """Feed -> (mm per 10-min bin over n bins, NaN where unknown; last bin covered by the feed or -1).
    A slot of step_min minutes at r mm/h gives step_min / 10 bins of r / 6 mm each; bins after the front are NaN."""
    t0 = _utc(t0)
    rain = np.full(n_bins, np.nan)
    if df is None or not len(df):
        return rain, -1
    per = step_min // 10
    if per < 1 or step_min % 10:
        raise ValueError(f"step {step_min} min is not a multiple of 10")
    d = normalize(df)
    k = ((d["time_utc"] - t0) / pd.Timedelta(minutes=10)).to_numpy()
    if np.any(k != np.floor(k)):
        raise ValueError("feed slots are not on the 10-min grid of t0")
    k = k.astype(int)
    v = d["mm_h"].to_numpy(dtype=float) / 6.0
    for j in range(per):
        b = k + j
        ok = (b >= 0) & (b < n_bins)
        rain[b[ok]] = v[ok]
    fb = int(((front(d, step_min) - t0) / pd.Timedelta(minutes=10))) - 1
    return rain, min(fb, n_bins - 1)


def load(source: str, folder=None) -> pd.DataFrame:
    p, _ = paths(source, folder)
    return normalize(pd.read_parquet(p)) if p.exists() else empty()


def meta(source: str, folder=None) -> dict:
    _, j = paths(source, folder)
    return json.loads(j.read_text(encoding="utf-8")) if j.exists() else {}


def save(source: str, df: pd.DataFrame, info: dict, folder=None) -> dict:
    """Write the feed and its JSON (atomic replace); returns the JSON."""
    p, j = paths(source, folder)
    p.parent.mkdir(parents=True, exist_ok=True)
    df = normalize(df)
    tmp = p.with_suffix(".tmp.parquet")
    df.to_parquet(tmp, index=False)
    os.replace(tmp, p)
    sp = SOURCES[source]
    f = front(df, sp["step_min"])
    now_ = pd.Timestamp.now(tz="UTC")
    m = {"source": source, "label": sp["label"], "collection": sp["collection"], "band": sp["band"],
         "step_min": sp["step_min"], "point_lon_lat": list(POINT), "buffer_m": BUFFER_M if source != "openmeteo" else None,
         "provenance": sp["provenance"],
         "n_slots": int(len(df)), "n_nan": int(df["mm_h"].isna().sum()),
         "first_utc": str(df["time_utc"].min()) if len(df) else None, "front_utc": str(f) if f is not None else None,
         "lag_h_at_write": round((now_ - f).total_seconds() / 3600, 2) if f is not None else None,
         "written_wall": str(now_), **(info or {})}
    tj = j.with_suffix(".tmp.json")
    tj.write_text(json.dumps(m, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    os.replace(tj, j)
    return m


# ----------------------------------------------------------------------------- Earth Engine (host only)
def fetch_ee(source: str, start, end, project: str = None, tries: int = 4) -> pd.DataFrame:
    """Slots [start, end) of the source at POINT (mean over the 15 km buffer) from Earth Engine: time_utc, mm_h."""
    import ee  # noqa: PLC0415  earthengine-api: only on the host that fetches
    sp = SOURCES[source]
    ee.Initialize(project=project or os.environ.get("LEWS_EE_PROJECT") or EE_PROJECT_DEFAULT)
    roi = ee.Geometry.Point(list(POINT)).buffer(BUFFER_M)
    a, b = _utc(start), _utc(end)
    col = (ee.ImageCollection(sp["collection"]).filterBounds(roi)
           .filterDate(a.strftime("%Y-%m-%dT%H:%M:%S"), b.strftime("%Y-%m-%dT%H:%M:%S")).select(sp["band"]))

    def feat(im):
        r = im.reduceRegion(ee.Reducer.mean(), roi, SCALE_M)
        return ee.Feature(None, {"t_ms": im.date().millis(), "mm_h": r.get(sp["band"])})

    fc = ee.FeatureCollection(col.map(feat))
    err = None
    for i in range(tries):
        try:
            url = fc.getDownloadURL(filetype="csv", selectors=["t_ms", "mm_h"])
            with urllib.request.urlopen(url, timeout=300) as r:
                d = pd.read_csv(r)
            break
        except Exception as e:  # noqa: BLE001  transient Earth Engine or network error
            err = e
            time.sleep(10 * (i + 1))
    else:
        raise RuntimeError(f"{source}: Earth Engine fetch failed after {tries} attempts: {err}")
    if not len(d):
        return empty()[["time_utc", "mm_h"]]
    t = pd.to_datetime(d["t_ms"].astype("int64"), unit="ms", utc=True)
    out = pd.DataFrame({"time_utc": t, "mm_h": pd.to_numeric(d["mm_h"], errors="coerce")})
    bad = (out["time_utc"].dt.minute % sp["step_min"] != 0) | (out["time_utc"].dt.second != 0)
    if bad.any():
        raise ValueError(f"{source}: {int(bad.sum())} slots off the {sp['step_min']}-min grid")
    return out.sort_values("time_utc").reset_index(drop=True)


def fetch_openmeteo(source: str, start, end, timeout: int = 60, wall=None) -> pd.DataFrame:
    """Hourly precipitation at POINT from Open-Meteo (best_match), slots [start, end) that have ended by wall.
    Open-Meteo gives at time T the sum of the preceding hour (mm), so the slot starts at T - 1 h and mm/h = mm.
    Past hours are archived forecasts stitched from the latest model runs (WEATHER_MODEL), not observations."""
    import json as _json
    import urllib.parse
    a, b = _utc(start), _utc(end)
    wall = _utc(wall or pd.Timestamp.now(tz="UTC"))
    past = int(min(92, max(1, np.ceil((wall - a).total_seconds() / 86400) + 1)))
    q = urllib.parse.urlencode({"latitude": POINT[1], "longitude": POINT[0], "hourly": "precipitation",
                                "past_days": past, "forecast_days": 1, "timezone": "GMT", "timeformat": "unixtime"})
    req = urllib.request.Request(f"{OPENMETEO_URL}?{q}", headers={"User-Agent": "lews-prototype (research)"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        js = _json.load(r)
    h = js.get("hourly") or {}
    t_end = pd.to_datetime(pd.Series(h.get("time", []), dtype="int64"), unit="s", utc=True)
    out = pd.DataFrame({"time_utc": t_end - pd.Timedelta(hours=1),
                        "mm_h": pd.to_numeric(pd.Series(h.get("precipitation", []), dtype=object), errors="coerce")})
    keep = (t_end <= wall) & (out["time_utc"] >= a) & (out["time_utc"] < b)  # only hours already over: no forecast
    return out[keep].sort_values("time_utc").reset_index(drop=True)


FETCHERS = {"openmeteo": fetch_openmeteo, "imerg_ee": fetch_ee, "gsmap_ee": fetch_ee}


def update(source: str, days: float = 35.0, wall=None, folder=None, fetch=None) -> dict:
    """One fetch: the window [max(front, wall - days), wall) merged first-seen into the stored feed. fetch(source,
    start, end) defaults to FETCHERS[source] (tests pass a stand-in). Returns the JSON written."""
    wall = _utc(wall or pd.Timestamp.now(tz="UTC"))
    old = load(source, folder)
    lo = (wall - pd.Timedelta(days=days)).floor("D")
    f = front(old, SOURCES[source]["step_min"])
    # refetch the last 3 days before the front too: slots that were missing may have arrived (first-seen keeps the rest)
    start = max(lo, f - pd.Timedelta(days=3)) if f is not None else lo
    new = (fetch or FETCHERS[source])(source, start, wall)
    merged = merge_first_seen(old, normalize(new, wall))
    return save(source, merged, {"last_fetch_wall": str(wall), "last_fetch_rows": int(len(new)),
                                 "added_rows": int(len(merged) - len(old))}, folder)


def serve(source: str, every_s: float, days: float, log=print):
    while True:
        try:
            m = update(source, days)
            log(f"[rainfeed] {source}: {m['n_slots']} slots, front {m['front_utc']} (lag {m['lag_h_at_write']} h), "
                f"+{m['added_rows']}")
        except Exception as e:  # noqa: BLE001  keep the loop alive; the next fetch retries
            log(f"[rainfeed] {source} error: {type(e).__name__}: {e}")
        time.sleep(every_s)
