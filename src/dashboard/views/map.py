"""Bản đồ: lsa2_8 class map (m16_1_map.png) and the node sites coloured by their fused level at the selected time.

m16_9: the map opens on the whole province (the m16_2 ~1 km node frame was removed, D1), layer control.
m16_11: former district boundaries and names, "Phóng tới huyện", and the 30 m image from zoom 11 on (static PNG,
loaded only when zoomed in); without the m16_11 pack the page is the m16_9 one.
"""
import base64

import folium
import streamlit as st
from branca.element import Element
from streamlit_folium import st_folium

from src.dashboard import data, ui
from src.dashboard.maplayers import ZoomSwitch, district_tooltip

SUSC = "Mức nhạy cảm (LSA v2, mô hình không gian)"
NOT_WARNING = ("Đây là mức nhạy cảm tương đối của địa hình, không phải mức cảnh báo và không phải xác suất sạt lở.")
CLASS_RULE = {"High": "10 % điểm cao nhất toàn tỉnh", "Medium": "10–20 % điểm cao nhất", "Low": "phần còn lại"}
OUTSIDE_SHARE = "16,6"  # % of the valid province area outside the training domain (lsa2_8_report.md)
PROVINCE = "Toàn tỉnh"
DISTRICT_NOTE = ("Ranh giới huyện cũ theo GAUL 2015, gần đúng; cấp huyện đã bỏ từ 1/7/2025 (Yên Bái nay thuộc tỉnh "
                 "Lào Cai). Số liệu huyện mô tả bản đồ lsa2_8, không phải xếp hạng rủi ro.")
MAX_ZOOM = 15  # 30 m cell ~7 screen px at lat 21.5


sel = st.session_state["sel"]
st.title("Bản đồ")
ui.context_line(sel)

if sel["scenario"] == "PUKRONGTA":
    st.info("`PUKRONGTA` là dữ liệu Pukrongta (Thái Lan), không có vị trí trong Yên Bái nên không có trên bản đồ "
            "và không có mức ghép. Xem trang Nút.")
    st.stop()

lv = data.levels()
tl = data.timeline(sel["scenario"], sel["qc"], sel["rule"], sel["node"])
at = data.levels_at(tl, sel["t"])
b = data.map_bounds()
feats = data.sites(sel["scenario"])
dist = data.districts()  # [] without the m16_11 pack
hi = data.map_30m_bounds()
(s_, w_), (n_, e_) = b["bounds_folium"]
fit = None  # district frame, m16_11
if dist:
    names = {f["properties"]["name_vn"]: f for f in dist}
    pick = st.selectbox("Phóng tới huyện", [PROVINCE, *sorted(names)], key="map_district",
                        help="Khung bản đồ theo ranh giới huyện cũ (GAUL 2015). Phóng to (zoom ≥ 11) để thấy ảnh 30 m.")
    if pick != PROVINCE:
        w0, s0, e0, n0 = names[pick]["properties"]["bbox"]
        fit = [[s0, w0], [n0, e0]]
else:
    pick = PROVINCE

m = folium.Map(location=[(s_ + n_) / 2, (w_ + e_) / 2], zoom_start=9, tiles=None, control_scale=True,
               zoom_snap=0.25, max_zoom=MAX_ZOOM)  # no tile service; quarter zoom steps so the province fills the frame
# local Leaflet 1.9.3 and jQuery 3.7.1 (folium's map script uses $) instead of the CDNs (src/dashboard/static)
m.default_js = [("jquery", "/app/static/jquery-3.7.1.min.js"), ("leaflet", "/app/static/leaflet.js")]
m.default_css = [("leaflet_css", "/app/static/leaflet.css")]
png = base64.b64encode(data.map_png().read_bytes()).decode()
base = folium.FeatureGroup(name="Mức nhạy cảm (LSA v2)").add_to(m)
lo = folium.raster_layers.ImageOverlay(f"data:image/png;base64,{png}", bounds=b["bounds_folium"], opacity=1.0)
lo.add_to(base)
if hi:
    m.get_root().header.add_child(Element("<style>.lews-px{image-rendering:pixelated}</style>"))
    m.add_child(ZoomSwitch(base, lo, hi["url"], hi["bounds_folium"], hi["zoom_min"]))
if dist:
    dg = folium.FeatureGroup(name="Ranh giới huyện cũ").add_to(m)
    for f in dist:
        p = f["properties"]
        folium.GeoJson(f, style_function=lambda _: {"color": "#222222", "weight": 1.5, "fill": True, "fillOpacity": 0},
                       highlight_function=lambda _: {"weight": 3}, tooltip=district_tooltip(p)).add_to(dg)
        folium.Marker([p["label_lat"], p["label_lon"]], icon=folium.DivIcon(
            html=f"<div class='lews-lbl'>{p['name_vn']}</div>", icon_size=(110, 18), icon_anchor=(55, 9))).add_to(dg)
    m.get_root().header.add_child(Element(
        "<style>.lews-lbl{font:600 12px sans-serif;color:#111;text-align:center;white-space:nowrap;"
        "text-shadow:0 0 3px #fff,0 0 3px #fff,0 0 3px #fff;pointer-events:none}</style>"))
nodes = folium.FeatureGroup(name="Vị trí nút").add_to(m)
for f in feats:
    p = f["properties"]
    level = at.get(p["site_id"])
    color = lv.get(level, {}).get("color", "#FFFFFF")
    popup = (f"<b>{p['site_id']}</b><br>{SUSC} tại vị trí (raster gốc 30 m): <b>{p['spatial_class']}</b><br>"
             f"Ngoài miền huấn luyện: {'có' if p['outside_training_domain'] else 'không'}<br>"
             f"Mức ghép lúc {sel['t']:%Y-%m-%d %H:%M} UTC: <b>{level}</b><br>Nút: {sel['node']} · dict QC {sel['qc']}"
             f"<br>Provenance: nút {p['node_provenance']}; bản đồ {p['spatial_provenance']}")
    folium.CircleMarker([f["geometry"]["coordinates"][1], f["geometry"]["coordinates"][0]],
                        radius=6, color="#000000", weight=2, fill=True,
                        fill_color=color, fill_opacity=1.0, popup=folium.Popup(popup, max_width=320),
                        tooltip=f"{p['site_id']}: nhạy cảm {p['spatial_class']} · mức {level}").add_to(nodes)
folium.LayerControl(collapsed=False).add_to(m)
m.fit_bounds(b["bounds_folium"] if fit is None else fit, padding=(12, 12))

c1, c2 = st.columns([3, 1])
with c1:
    st_folium(m, height=560, use_container_width=True, returned_objects=[], key=f"map_{sel['scenario']}_{pick}")
    st.caption(f"Nền: {SUSC}, lsa2_8 Yên Bái, chiếu WGS84, giảm độ phân giải {b['downscale_factor']}× (m16_1 D7); "
               f"không dùng bản đồ nền trực tuyến. Provenance: bản đồ {b['provenance']}; nút "
               f"{feats[0]['properties']['node_provenance']}. Lớp của vị trí lấy từ raster gốc 30 m (xem popup), "
               f"có thể khác màu nền đã giảm độ phân giải."
               + " Các vị trí nút cách nhau vài chục đến vài trăm mét nên chồng lên nhau ở tỉ lệ tỉnh; "
                 "mức của từng vị trí xem ở bảng bên phải hoặc rê chuột vào chấm."
               + (f" Phóng to tới zoom ≥ {hi['zoom_min']} thì nền đổi sang ảnh 30 m gốc (m16_11)." if hi else "")
               + (f" {DISTRICT_NOTE}" if dist else ""))
with c2:
    st.markdown(f"**{SUSC}** (nền, lsa2_8)")
    cc = b["class_colors"]
    st.markdown("<br>".join(ui.swatch(v["color"], f"{k}: {CLASS_RULE.get(k, '')}") for k, v in cc.items()) +
                f"<br><span style='font-size:0.8em'>{NOT_WARNING} Nhạt hơn: ngoài miền huấn luyện "
                f"({OUTSIDE_SHARE} % diện tích hợp lệ, kém tin cậy hơn). Trống: nước (hồ Thác Bà, sông Hồng) hoặc "
                "thiếu dữ liệu. Nền dùng lại màu của mức "
                + ", ".join(f"{k} → {v['level']}" for k, v in cc.items())
                + " (m16_1 D7) nhưng không phải mức của nút.</span>", unsafe_allow_html=True)
    st.markdown("**Mức của nút** (vòng tròn viền đen)")
    st.markdown("<br>".join(ui.swatch(v["color"], f"{k} ({v['name']})", border="#000000") for k, v in lv.items()),
                unsafe_allow_html=True)
    st.markdown("**Mức tại thời điểm đang chọn**")
    st.dataframe([{"vị trí": f["properties"]["site_id"], "lớp": f["properties"]["spatial_class"],
                   "mức": at.get(f["properties"]["site_id"])} for f in feats], hide_index=True)
