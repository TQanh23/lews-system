"""m16_11 map helpers for the Bản đồ page and the operator map (m16_13): zoom switch to the 30 m image, district
layer (boundaries, tooltip, names), Vietnamese numbers.

Pure (no Streamlit calls), so tests can render them without a browser.
"""
import folium
from branca.element import Element, MacroElement, Template

DISTRICT_LAYER = "Ranh giới huyện cũ"
LABEL_CSS = ("<style>.lews-lbl{font:600 12px sans-serif;color:#111;text-align:center;white-space:nowrap;"
             "text-shadow:0 0 3px #fff,0 0 3px #fff,0 0 3px #fff;pointer-events:none}</style>")


class ZoomSwitch(MacroElement):
    """Show the 30 m image instead of the 4x one at zoom >= zoom_min (Leaflet zoomend); the 30 m PNG loads on first use."""
    _template = Template("""
    {% macro script(this, kwargs) %}
    (function() {
        var map = {{ this._parent.get_name() }}, grp = {{ this.group.get_name() }}, lo = {{ this.lo.get_name() }};
        var hi = L.imageOverlay({{ this.url|tojson }}, {{ this.bounds|tojson }}, {className: "lews-px", opacity: 1});
        function sw() {
            var z = map.getZoom();
            if (z >= {{ this.zoom_min }}) { if (!grp.hasLayer(hi)) { grp.addLayer(hi); grp.removeLayer(lo); } }
            else if (!grp.hasLayer(lo)) { grp.addLayer(lo); grp.removeLayer(hi); }
        }
        map.on("zoomend", sw); map.whenReady(sw);
    })();
    {% endmacro %}
    """)

    def __init__(self, group, lo, url, bounds, zoom_min):
        super().__init__()
        self._name = "ZoomSwitch"
        self.group, self.lo, self.url, self.bounds, self.zoom_min = group, lo, url, bounds, zoom_min


def vn(x: float, d: int = 1) -> str:
    """Vietnamese number format: dot for thousands, comma for decimals."""
    return f"{x:,.{d}f}".replace(",", " ").replace(".", ",").replace(" ", ".")


def district_tooltip(p: dict) -> str:
    return (f"<b>{p['name_vn']}</b> (huyện cũ)<br>Diện tích hợp lệ: {vn(p['valid_area_km2'], 0)} km²<br>"
            f"Trong 10 % điểm cao nhất tỉnh (High): {vn(100 * p['share_top10'])} %<br>"
            f"Trong 20 % điểm cao nhất (High + Medium): {vn(100 * p['share_top20'])} %<br>"
            f"Ngoài miền huấn luyện: {vn(100 * p['share_outside_domain'])} %<br>"
            f"<span style='font-size:0.85em'>Mô tả bản đồ, không phải xếp hạng rủi ro.</span>")


def add_districts(m: folium.Map, dist: list) -> folium.FeatureGroup:
    """Former district boundaries (hover tooltip) and names at the pack label points, as one toggleable layer."""
    dg = folium.FeatureGroup(name=DISTRICT_LAYER).add_to(m)
    for f in dist:
        p = f["properties"]
        folium.GeoJson(f, style_function=lambda _: {"color": "#222222", "weight": 1.5, "fill": True, "fillOpacity": 0},
                       highlight_function=lambda _: {"weight": 3}, tooltip=district_tooltip(p)).add_to(dg)
        folium.Marker([p["label_lat"], p["label_lon"]], icon=folium.DivIcon(
            html=f"<div class='lews-lbl'>{p['name_vn']}</div>", icon_size=(110, 18), icon_anchor=(55, 9))).add_to(dg)
    m.get_root().header.add_child(Element(LABEL_CSS))
    return dg
