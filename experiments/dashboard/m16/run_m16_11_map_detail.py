"""m16_11: more detail on the dashboard LSA map (former districts, 30 m image when zoomed in).

Plan: artifacts/decisions/m16_11_plan.md; deviations: artifacts/decisions/m16_11_deviations.md. The lsa2_8 layer is a
fixed, read-only input: nothing here rebuilds or rescores it. The m16_1 pack is not touched.
Inputs (all in git): artifacts/results/lsa2_8/ (class and outside-domain rasters, manifest, district summary),
artifacts/results/m16_1/m16_1_map_bounds.json (class colours and alpha, m16_1 D7) and
artifacts/decisions/lsa2_8_yenbai_districts_gaul2015.geojson (copied byte for byte from landslide_ai, SHA256 in
lsa2_8_result.json).
Provenance: map and districts HISTORICAL_EVENT (lsa2_8). Experimental prototype; relative susceptibility, not a hazard
map, not a warning level.

Stages (run from the repo root):
    python experiments/dashboard/m16/run_m16_11_map_detail.py build   # pack + gates
    python experiments/dashboard/m16/run_m16_11_map_detail.py check   # SHA256 of the pack against the manifest
"""
import argparse
import hashlib
import io
import json
import os
import platform
import subprocess
import sys
from datetime import datetime, timezone
from importlib import metadata

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.abspath("."))
from src.fusion.spatial_temporal.spatial_lookup import CLASS_LABELS, SpatialLayer  # noqa: E402

P = "m16_11_"
OUT = "artifacts/results/m16_11"
STATIC_PNG = "src/dashboard/static/m16_11_map_30m.png"
LSA = "artifacts/results/lsa2_8"
CLASSES_TIF, OUTSIDE_TIF = f"{LSA}/lsa2_8_classes_yenbai.tif", f"{LSA}/lsa2_8_outside_domain_yenbai.tif"
LSA_MANIFEST = f"{LSA}/lsa2_8_artifact_manifest.csv"
LSA_RESULT = f"{LSA}/lsa2_8_result.json"
DISTRICT_SUMMARY = f"{LSA}/lsa2_8_district_summary.csv"
DISTRICTS_IN = "artifacts/decisions/lsa2_8_yenbai_districts_gaul2015.geojson"
M16_1_BOUNDS = "artifacts/results/m16_1/m16_1_map_bounds.json"
M16_1_PNG = "artifacts/results/m16_1/m16_1_map.png"
PLAN = "artifacts/decisions/m16_11_plan.md"
SIMPLIFY_DEG = 0.0005  # plan section 1
AREA_TOL = 0.01  # plan G2: simplified district area within 1 % of the original
LABEL_TOL_DEG = 0.0005  # D2: polylabel tolerance (same as the simplification)
ZOOM_30M = 11  # plan section 2: the 30 m image from this zoom on
VN_NAME = {"Luc Yen": "Lục Yên", "Mu Cang Chai": "Mù Cang Chải", "Nghia Lo Township": "TX Nghĩa Lộ",
           "Tram Tau": "Trạm Tấu", "Tran Yen": "Trấn Yên", "Van Chan": "Văn Chấn", "Van Yen": "Văn Yên",
           "Yen Bai City": "TP Yên Bái", "Yen Binh": "Yên Bình"}
PROV = "HISTORICAL_EVENT"
PROVINCE_ROW = "Yen Bai (province)"  # total row of lsa2_8_district_summary.csv
NOTE_DISTRICTS = ("Huyện cũ, ranh giới GAUL 2015 (gần đúng); cấp huyện đã bỏ từ 1/7/2025 (Yên Bái nay thuộc tỉnh "
                  "Lào Cai). Số liệu mô tả bản đồ lsa2_8, không phải xếp hạng rủi ro.")


def sha256(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_text(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def jdump(x, **kw):
    return json.dumps(x, ensure_ascii=False, **kw)


def git(*args):
    try:
        return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout.strip()
    except Exception:  # noqa: BLE001
        return ""


def load_layer() -> SpatialLayer:
    return SpatialLayer.from_tif(CLASSES_TIF, OUTSIDE_TIF, LSA_MANIFEST)  # ValueError on a SHA256 mismatch


def warp(layer: SpatialLayer, factor: int) -> dict:
    """lsa2_8 classes and outside flag warped to EPSG:4326 (nearest), output pixel = factor x 30 m.

    Same grid as m16_1 build_map. Source nodata is declared (classes 0, outside 255): with src_nodata=None, GDAL >= 3.11
    shifts valid pixels equal to the destination nodata, which changed 843 637 pixels of the 4x image (plan section 0).
    """
    import rasterio
    from rasterio.warp import Resampling, calculate_default_transform, reproject
    h, w = layer.classes.shape
    left, top = layer.transform.c, layer.transform.f
    right, bottom = left + w * layer.transform.a, top + h * layer.transform.e
    dt, dw, dh = calculate_default_transform(layer.crs, "EPSG:4326", w, h, left, bottom, right, top)
    dt = dt * rasterio.Affine.scale(factor)
    dw, dh = -(-dw // factor), -(-dh // factor)
    out = {}
    for name, src, nd in (("classes", layer.classes, 0), ("outside", layer.outside, 255)):
        dst = np.full((dh, dw), nd, dtype=np.uint8)
        reproject(src.astype(np.uint8), dst, src_transform=layer.transform, src_crs=layer.crs, dst_transform=dt,
                  dst_crs="EPSG:4326", resampling=Resampling.nearest, src_nodata=nd, dst_nodata=nd)
        out[name] = dst
    west, north = dt.c, dt.f
    out["bounds"] = {"west": west, "north": north, "east": west + dw * dt.a, "south": north + dh * dt.e,
                     "width_px": int(dw), "height_px": int(dh), "pixel_deg": [dt.a, -dt.e]}
    return out


def rgba(warped: dict, colors: dict, alpha: dict) -> np.ndarray:
    from matplotlib.colors import to_rgb
    c, o = warped["classes"], warped["outside"]
    img = np.zeros((*c.shape, 4), dtype=np.uint8)
    for code, lab in CLASS_LABELS.items():
        m = c == code
        img[m, :3] = (np.array(to_rgb(colors[lab]["color"])) * 255).round().astype(np.uint8)
        img[m, 3] = np.where(o[m] == 1, alpha["outside_domain"], alpha["in_domain"])
    return img


def png_bytes(img: np.ndarray) -> bytes:
    from PIL import Image
    bio = io.BytesIO()
    Image.fromarray(img, "RGBA").save(bio, "PNG", optimize=True)
    return bio.getvalue()


def build_districts() -> tuple:
    from shapely.geometry import mapping, shape
    from shapely.ops import polylabel
    gj = json.load(open(DISTRICTS_IN, encoding="utf-8"))
    summ = pd.read_csv(DISTRICT_SUMMARY, dtype=str).set_index("district")  # D3: float() below parses the text
    feats, checks = [], []
    for f in gj["features"]:
        name = f["properties"]["ADM2_NAME"]
        g0 = shape(f["geometry"])
        g = g0.simplify(SIMPLIFY_DEG, preserve_topology=True)
        # D2: pole of inaccessibility of the largest part (the representative point put Văn Chấn on TX Nghĩa Lộ)
        lp = polylabel(max(getattr(g, "geoms", [g]), key=lambda q: q.area), LABEL_TOL_DEG)
        s = summ.loc[name]
        props = {"name": name, "name_vn": VN_NAME[name], "adm2_code": f["properties"]["ADM2_CODE"],
                 "label_lon": round(lp.x, 6), "label_lat": round(lp.y, 6),
                 "bbox": [round(v, 6) for v in g0.bounds],  # [west, south, east, north]
                 "valid_area_km2": float(s["valid_area_km2"]), "share_top10": float(s["share_top10"]),
                 "share_top20": float(s["share_top20"]), "share_outside_domain": float(s["share_outside_domain"]),
                 "provenance": PROV, "source": "FAO GAUL 2015 level 2 (lsa2_8)", "note": NOTE_DISTRICTS}
        geom = _round(json.loads(json.dumps(mapping(g), default=list)))
        feats.append({"type": "Feature", "properties": props, "geometry": geom})
        checks.append({"district": name, "valid": bool(g.is_valid), "area_rel_diff": abs(g.area - g0.area) / g0.area,
                       "label_inside": bool(g0.contains(lp)), "n_vertices_before": _nv(g0), "n_vertices_after": _nv(g)})
    return {"type": "FeatureCollection", "features": feats}, pd.DataFrame(checks)


def _round(o, nd=6):
    if isinstance(o, float):
        return round(o, nd)
    if isinstance(o, (list, tuple)):
        return [_round(v, nd) for v in o]
    if isinstance(o, dict):
        return {k: _round(v, nd) for k, v in o.items()}
    return o


def _nv(g):
    polys = getattr(g, "geoms", [g])
    return int(sum(len(p.exterior.coords) + sum(len(r.coords) for r in p.interiors) for p in polys))


def gates(layer, w1, w4, img1, districts, checks) -> dict:
    from PIL import Image
    g = {}
    old = np.array(Image.open(M16_1_PNG).convert("RGBA"))
    colors = json.load(open(M16_1_BOUNDS, encoding="utf-8"))
    img4 = rgba(w4, colors["class_colors"], colors["alpha"])
    same_grid = all(abs(w4["bounds"][k] - colors[k]) < 1e-12 for k in ("west", "north", "east", "south"))
    eq = img4.shape == old.shape and bool(np.array_equal(img4, old))
    counts = {lab: {"warped": int((w1["classes"] == code).sum()),
                    "png": int((img1[..., :3] == _hex(colors["class_colors"][lab]["color"])).all(axis=2).sum())}
              for code, lab in CLASS_LABELS.items()}
    no_loss = all(v["warped"] > 0 and v["warped"] == v["png"] for v in counts.values())
    outside_ok = int(((w1["outside"] == 1) & (w1["classes"] > 0)).sum()) == int(
        ((img1[..., 3] == colors["alpha"]["outside_domain"])).sum())
    g["G1_same_pipeline_as_m16_1"] = {"pass": eq and same_grid and no_loss and outside_ok, "x4_pixel_equal": eq,
                                      "x4_same_bounds": same_grid, "x1_class_pixels": counts,
                                      "x1_outside_alpha_ok": outside_ok}
    res = json.load(open(LSA_RESULT, encoding="utf-8"))
    sha_in = sha256(DISTRICTS_IN)
    summ = pd.read_csv(DISTRICT_SUMMARY, dtype=str)  # D3: float() of the text, same on every pandas version
    summ = summ[summ["district"] != PROVINCE_ROW]  # D1: the summary also has the province total row
    names = sorted(f["properties"]["name"] for f in districts["features"])
    vals_ok = all(
        f["properties"][k] == float(summ.loc[summ["district"] == f["properties"]["name"], k].iloc[0])
        for f in districts["features"] for k in ("valid_area_km2", "share_top10", "share_top20", "share_outside_domain"))
    g["G2_districts"] = {"pass": bool(sha_in == res["districts"]["sha256"] and len(names) == 9
                                      and names == sorted(summ["district"]) and vals_ok
                                      and checks["valid"].all() and (checks["area_rel_diff"] <= AREA_TOL).all()
                                      and checks["label_inside"].all()),
                         "input_sha256": sha_in, "expected_sha256": res["districts"]["sha256"], "n": len(names),
                         "names_match_summary": names == sorted(summ["district"]), "values_copied_exactly": vals_ok,
                         "max_area_rel_diff": float(checks["area_rel_diff"].max()),
                         "all_valid": bool(checks["valid"].all()), "labels_inside": bool(checks["label_inside"].all()),
                         "vertices_before": int(checks["n_vertices_before"].sum()),
                         "vertices_after": int(checks["n_vertices_after"].sum())}
    return g


def _hex(c):
    c = c.lstrip("#")
    return np.array([int(c[i:i + 2], 16) for i in (0, 2, 4)], dtype=np.uint8)


def build():
    t0 = datetime.now(timezone.utc)
    layer = load_layer()
    colors = json.load(open(M16_1_BOUNDS, encoding="utf-8"))
    w1, w4 = warp(layer, 1), warp(layer, 4)
    img1 = rgba(w1, colors["class_colors"], colors["alpha"])
    os.makedirs(os.path.dirname(STATIC_PNG), exist_ok=True)
    with open(STATIC_PNG, "wb") as f:
        f.write(png_bytes(img1))
    b = w1["bounds"]
    bounds = {"crs": "EPSG:4326", "bounds_folium": [[b["south"], b["west"]], [b["north"], b["east"]]], **b,
              "downscale_factor": 1, "resampling": "nearest", "source_crs": str(layer.crs),
              "source_shape": list(layer.classes.shape),
              "sources": {os.path.basename(p): v for p, v in layer.sources.items()},
              "class_colors": colors["class_colors"], "alpha": colors["alpha"], "zoom_min": ZOOM_30M,
              "url": "/app/static/" + os.path.basename(STATIC_PNG), "file": STATIC_PNG,
              "class_0": "transparent (masked or outside the province)", "provenance": PROV,
              "note": "relative susceptibility inside the province (lsa2_8), not a hazard map"}
    write_text(f"{OUT}/{P}map_30m_bounds.json", jdump(bounds, indent=2) + "\n")
    districts, checks = build_districts()
    write_text(f"{OUT}/{P}districts.geojson", jdump(districts, separators=(",", ":")) + "\n")
    checks.to_csv(f"{OUT}/{P}district_checks.csv", index=False, lineterminator="\n")
    g = gates(layer, w1, w4, img1, districts, checks)
    files = [f"{P}map_30m_bounds.json", f"{P}districts.geojson", f"{P}district_checks.csv"]
    manifest = {"files": {f: {"sha256": sha256(f"{OUT}/{f}"), "bytes": os.path.getsize(f"{OUT}/{f}")} for f in files},
                "static": {STATIC_PNG: {"sha256": sha256(STATIC_PNG), "bytes": os.path.getsize(STATIC_PNG)}}}
    write_text(f"{OUT}/{P}mirror_manifest.json", jdump(manifest, indent=2) + "\n")
    g["G3_pack"] = check(quiet=True)
    status = "M16_11_PASS" if all(v["pass"] for v in g.values()) else "M16_11_FAIL"
    gate = {"milestone": "m16_11", "status": status, "generated_utc": t0.isoformat(timespec="seconds"),
            "plan": PLAN, "plan_commit": git("log", "-1", "--format=%H", "--", PLAN), "git_head": git("rev-parse", "HEAD"),
            "gates": g, "note": "G4 (dashboard tests) and page timing are in the PR, not here."}
    write_text(f"{OUT}/{P}gate_result.json", jdump(gate, indent=2) + "\n")
    pk = {}
    for name in ("numpy", "pandas", "rasterio", "pillow", "matplotlib", "shapely"):
        try:
            pk[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            pk[name] = None
    import rasterio
    env = {"python": sys.version, "platform": platform.platform(), "packages": pk,
           "gdal": rasterio.__gdal_version__, "git_head": git("rev-parse", "HEAD"),
           "runtime_s": round((datetime.now(timezone.utc) - t0).total_seconds(), 1)}
    write_text(f"{OUT}/{P}environment.json", jdump(env, indent=2) + "\n")
    write_text(f"{OUT}/{P}report.md", report(gate, bounds, districts, env))
    print(status)
    for k, v in g.items():
        print(k, "PASS" if v["pass"] else "FAIL")
    return gate


def check(quiet=False) -> dict:
    man = json.load(open(f"{OUT}/{P}mirror_manifest.json", encoding="utf-8"))
    bad = {}
    for f, v in man["files"].items():
        got = sha256(f"{OUT}/{f}")
        if got != v["sha256"]:
            bad[f] = got
    for f, v in man["static"].items():
        got = sha256(f)
        if got != v["sha256"]:
            bad[f] = got
    r = {"pass": not bad, "mismatch": bad, "n_files": len(man["files"]) + len(man["static"])}
    if not quiet:
        print("check", "PASS" if r["pass"] else f"FAIL {bad}")
    return r


def report(gate, bounds, districts, env) -> str:
    g = gate["gates"]
    rows = "\n".join(
        f"| {f['properties']['name_vn']} | {f['properties']['valid_area_km2']:,.1f} | "
        f"{100 * f['properties']['share_top10']:.1f} % | {100 * f['properties']['share_top20']:.1f} % | "
        f"{100 * f['properties']['share_outside_domain']:.1f} % |" for f in districts["features"])
    return f"""# m16_11 report: bản đồ LSA chi tiết hơn trên dashboard

Ngày {gate['generated_utc'][:10]}. Plan `{PLAN}` (commit `{gate['plan_commit'][:7]}`). Trạng thái: **{gate['status']}**. \
Prototype thử nghiệm; lớp lsa2_8 là mức nhạy cảm tương đối, không phải bản đồ nguy cơ, không phải mức cảnh báo.

## Gói

- Ảnh 30 m `{STATIC_PNG}`: {bounds['width_px']} × {bounds['height_px']} pixel, \
{os.path.getsize(STATIC_PNG) / 1e6:.2f} MB, hiện khi zoom ≥ {ZOOM_30M}; dưới mức đó vẫn là ảnh 4× của m16_1.
- `{P}districts.geojson`: 9 huyện cũ, giản lược {SIMPLIFY_DEG}° ({g['G2_districts']['vertices_before']:,} → \
{g['G2_districts']['vertices_after']:,} đỉnh, lệch diện tích lớn nhất {100 * g['G2_districts']['max_area_rel_diff']:.3f} %).

## Gate

| Gate | Kết quả |
|---|---|
| G1 cùng quy trình m16_1 (ảnh 4× trùng từng pixel, ảnh 30 m không mất lớp) | {'PASS' if g['G1_same_pipeline_as_m16_1']['pass'] else 'FAIL'} |
| G2 huyện (SHA256 nguồn, tên, số liệu chép đúng, hình hợp lệ, diện tích ≤ 1 %, nhãn trong huyện) | {'PASS' if g['G2_districts']['pass'] else 'FAIL'} |
| G3 gói khớp manifest | {'PASS' if g['G3_pack']['pass'] else 'FAIL'} |

## Số liệu huyện (chép từ `lsa2_8_district_summary.csv`, mô tả bản đồ, không phải xếp hạng rủi ro)

| Huyện cũ | Diện tích hợp lệ (km²) | Trong top 10 % tỉnh | Trong top 20 % | Ngoài miền huấn luyện |
|---|---|---|---|---|
{rows}

{NOTE_DISTRICTS}

Môi trường: Python {env['python'].split()[0]}, rasterio {env['packages']['rasterio']}, GDAL {env['gdal']}, \
{env['platform']}.
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=("build", "check"))
    a = ap.parse_args()
    if a.stage == "build":
        gate = build()
        sys.exit(0 if gate["status"] == "M16_11_PASS" else 1)
    sys.exit(0 if check()["pass"] else 1)


if __name__ == "__main__":
    main()
