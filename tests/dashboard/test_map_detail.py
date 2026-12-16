"""m16_11 G4 (artifacts/decisions/m16_11_plan.md section 3): district layer, "Phóng tới huyện", 30 m image on zoom."""
import itertools
import json
import math

import folium
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from src.dashboard import data
from src.dashboard.maplayers import DISTRICT_LAYER, ZoomSwitch, add_districts, district_tooltip, vn

APP = str(data.REPO / "src" / "dashboard" / "app.py")
FORBIDDEN = ("real-time", "emergency", "evacuat", "báo động", "sơ tán", "khẩn cấp")
MAP_SCENARIOS = ("MCC_S1", "TT_2017")
DISTRICTS_VN = ["Lục Yên", "Mù Cang Chải", "TP Yên Bái", "TX Nghĩa Lộ", "Trạm Tấu", "Trấn Yên", "Văn Chấn", "Văn Yên",
                "Yên Bình"]


def render(scen, district=None):
    at = AppTest.from_file(APP, default_timeout=180)
    at.session_state["scenario"] = scen
    at.session_state[f"node_{scen}"] = data.options()[scen]["nodes"][0]
    if district is not None:
        at.session_state["map_district"] = district
    at.run()
    return at


def page_text(at):
    return "\n".join(str(getattr(e, "value", "")) for k in ("markdown", "caption", "info", "title") for e in getattr(at, k))


class TestPack:
    def test_available_and_verified(self):
        assert data.map_detail_available()
        v = data.verify_map_detail(str(data.map_detail_dir()))
        assert any(p.endswith("m16_11_map_30m.png") for p in v)

    def test_districts_match_lsa2_8_summary(self):
        summ = pd.read_csv(data.REPO / "artifacts" / "results" / "lsa2_8" / "lsa2_8_district_summary.csv",
                           dtype=str)  # m16_11 D3: Python float() of the text, not the pandas parser (1 ulp off on 3.0)
        summ = summ.set_index("district")
        feats = data.districts()
        assert sorted(f["properties"]["name_vn"] for f in feats) == sorted(DISTRICTS_VN)
        for f in feats:
            p = f["properties"]
            for k in ("valid_area_km2", "share_top10", "share_top20", "share_outside_domain"):
                assert p[k] == float(summ.loc[p["name"], k])
            w, s, e, n = p["bbox"]
            assert w < p["label_lon"] < e and s < p["label_lat"] < n

    def test_labels_do_not_overlap_at_province_zoom(self):
        # m16_11 D2: at the opening zoom (~9.25) no two name boxes (<= 100 x 18 px) may overlap
        def px(lon, lat, z=9.25):
            s = 256 * 2 ** z
            return ((lon + 180) / 360 * s,
                    (1 - math.log(math.tan(math.radians(lat)) + 1 / math.cos(math.radians(lat))) / math.pi) / 2 * s)
        pts = {f["properties"]["name_vn"]: px(f["properties"]["label_lon"], f["properties"]["label_lat"])
               for f in data.districts()}
        close = [(a, b) for a, b in itertools.combinations(pts, 2)
                 if abs(pts[a][0] - pts[b][0]) < 100 and abs(pts[a][1] - pts[b][1]) < 18]
        assert close == []

    def test_add_districts_draws_boundaries_and_names(self):
        m = folium.Map()
        add_districts(m, data.districts())
        folium.LayerControl().add_to(m)
        html = m.get_root().render()
        assert html.count("lews-lbl\\u0027") == 9 and ".lews-lbl{" in html
        assert json.dumps(DISTRICT_LAYER)[1:-1] in html  # layer name, \\u-escaped by folium

    def test_30m_bounds_inside_m16_1_frame(self):
        hi, lo = data.map_30m_bounds(), data.map_bounds()
        assert hi["downscale_factor"] == 1 and hi["zoom_min"] == 11
        assert hi["url"] == "/app/static/m16_11_map_30m.png"
        assert abs(hi["west"] - lo["west"]) < 1e-12 and abs(hi["north"] - lo["north"]) < 1e-12
        assert hi["class_colors"] == lo["class_colors"] and hi["alpha"] == lo["alpha"]

    def test_gate_result_pass(self):
        g = json.loads((data.REPO / "artifacts" / "results" / "m16_11" / "m16_11_gate_result.json").read_text("utf-8"))
        assert g["status"] == "M16_11_PASS"


class TestHelpers:
    def test_vn_number_format(self):
        assert vn(1197.441, 0) == "1.197" and vn(21.4486) == "21,4" and vn(0.3153) == "0,3"

    def test_tooltip_says_not_a_ranking(self):
        p = data.districts()[0]["properties"]
        t = district_tooltip(p)
        assert p["name_vn"] in t and "không phải xếp hạng rủi ro" in t

    def test_zoom_switch_renders(self):
        m = folium.Map(tiles=None)
        grp = folium.FeatureGroup(name="g").add_to(m)
        lo = folium.raster_layers.ImageOverlay("data:image/png;base64,", bounds=[[0, 0], [1, 1]]).add_to(grp)
        m.add_child(ZoomSwitch(grp, lo, "/app/static/m16_11_map_30m.png", [[0, 0], [1, 1]], 11))
        html = m.get_root().render()
        assert '"/app/static/m16_11_map_30m.png"' in html and "z >= 11" in html and "zoomend" in html


class TestPage:
    @pytest.mark.parametrize("district", ["Toàn tỉnh", *DISTRICTS_VN])
    @pytest.mark.parametrize("scen", MAP_SCENARIOS)
    def test_renders_every_district(self, scen, district):
        at = render(scen, district)
        assert not at.exception, [e.value for e in at.exception]
        assert at.selectbox(key="map_district").value == district

    @pytest.mark.parametrize("scen", MAP_SCENARIOS)
    def test_labels(self, scen):
        at = render(scen)
        assert at.selectbox(key="map_district").value == "Toàn tỉnh"
        low = page_text(at).lower()
        assert "không phải mức cảnh báo" in low and "gaul 2015" in low and "ảnh 30 m" in low
        assert not [w for w in FORBIDDEN if w in low]

    def test_without_pack_is_the_m16_9_page(self, tmp_path, monkeypatch):
        monkeypatch.setenv(data.ENV_DIR11, str(tmp_path))
        assert not data.map_detail_available() and data.districts() == [] and data.map_30m_bounds() == {}
        at = render("TT_2017")
        assert not at.exception, [e.value for e in at.exception]
        assert not [s for s in at.selectbox if s.label == "Phóng tới huyện"]
        assert "gaul 2015" not in page_text(at).lower()


def test_operator_overview_map_has_district_names():
    # m16_13 Tổng quan (app 8501) reuses add_districts: same boundaries and names as the Bản đồ page
    from src.dashboard import ops
    html = ops.province_map([]).get_root().render()
    assert html.count("lews-lbl\\u0027") == 9 and json.dumps(DISTRICT_LAYER)[1:-1] in html
    assert all(json.dumps(n)[1:-1] in html for n in DISTRICTS_VN)  # folium writes the names \\u-escaped
