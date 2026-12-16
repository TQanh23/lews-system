"""Shared pieces of the operator app (m16_13, artifacts/decisions/m16_13_plan.md section 1).

The operator app reads the live database of m16_12 (src.live.store.Store) and the static files of the m16_1 pack
(map, level colours). It computes no detector, level or threshold and writes no row: the simulator and worker
services do the work. It must not import src.iot, src.temporal, src.fusion, src.live.core or sim_runner (G3).
The data come from a simulated node (SIMULATED_SENSOR) on an accelerated clock; the word "mô phỏng" appears only in
BANNER and SOURCE_LINES (G5), so the operator pages read as the system and still say plainly what the data are.
"""
import base64

import folium
import pandas as pd
import streamlit as st
import yaml
from branca.element import Element

from src.dashboard import data
from src.dashboard.maplayers import ZoomSwitch, district_tooltip
from src.live.store import Store, live_url, now
from src.notify.message import local_time

REFRESH_S = 2
FRESH_S = 10  # a service whose heartbeat is older is shown as stopped
BANNER = ("Hệ thống thử nghiệm, chưa kiểm chứng ngoài thực địa. Dữ liệu từ nút mô phỏng (SIMULATED_SENSOR) và mưa vệ "
          "tinh GPM 2017 (HISTORICAL_REMOTE_SENSING), phát theo đồng hồ tua nhanh. Mức và tin nhắn là thông báo thử "
          "nghiệm cho người vận hành, không phải cảnh báo chính thức.")
SOURCE_LINES = {
    "node": "Nút: nút cảm biến mô phỏng (SIMULATED_SENSOR, bộ sinh m13_1), gói tin payload v2 qua gateway giả lập.",
    "rain": "Mưa: GPM IMERG ngày 2017 tại Yên Bái chia về bin 10 phút (HISTORICAL_REMOTE_SENSING), hoặc mưa Markov "
            "mô phỏng (SIMULATED).",
    "clock": "Thời điểm dữ liệu là giờ của chuỗi mô phỏng (2017), phát theo đồng hồ tua nhanh (mặc định 1 giờ dữ liệu "
             "mỗi giây), không phải giờ hiện tại.",
    "site": "Vị trí nút trên bản đồ là vị trí minh hoạ theo lớp nhạy cảm của nút (vị trí m16_1 cùng lớp), không phải "
            "vị trí lắp đặt.",
}
STATUS_VI = {"REQUESTED": "đang chờ simulator", "RUNNING": "đang chạy", "FINISHED": "đã chạy hết",
             "STOPPED": "đã dừng", "FAILED": "lỗi"}
NODE_STATUS = {"REQUESTED": "đang khởi động", "RUNNING": "đang nhận dữ liệu", "FINISHED": "ngừng nhận dữ liệu",
               "STOPPED": "ngừng nhận dữ liệu", "FAILED": "lỗi"}
ALERT_VI = {"DRY_RUN": "dry-run (không gửi ra ngoài)", "SENT": "đã gửi", "FAILED": "gửi lỗi", "PARTIAL": "gửi một phần",
            "BACKFILL": "trong đoạn lịch sử, không gửi", "COOLDOWN": "trong cooldown, không gửi",
            "PENDING": "đang gửi", "SKIPPED_CAP": "quá trần tin/lần chạy", "SKIPPED_DUPLICATE": "đã gửi trước đó",
            "INTERRUPTED": "worker dừng khi đang gửi, không gửi lại"}
HEALTH_VI = {"VALID": "tốt", "DEGRADED": "suy giảm", "FAILED": "hỏng", "MISSING": "mất dữ liệu"}
SUSC = "Mức nhạy cảm (LSA v2, mô hình không gian)"
MAX_ZOOM = 15


@st.cache_resource
def _store(url: str) -> Store:
    return Store(url).ensure_schema()  # creates missing tables only (SQLite without Docker); writes no row


def store() -> Store:
    """One Store per database URL (LEWS_LIVE_DB_URL > LEWS_DB_URL > SQLite), cached for the server process."""
    return _store(live_url())


def banner():
    st.warning(BANNER, icon="⚠️")


def source_lines(keys=("node", "rain", "clock")):
    st.caption(" ".join(SOURCE_LINES[k] for k in keys))


def vn(t) -> str:
    return f"{local_time(t):%d/%m/%Y %H:%M}" if t is not None and not pd.isna(t) else "–"


def age_s(t) -> float:
    return (pd.Timestamp(now()) - pd.Timestamp(t)).total_seconds() if t is not None else float("inf")


def notify_rule() -> dict:
    return yaml.safe_load((data.REPO / "config" / "notify_config.yaml").read_text(encoding="utf-8"))["notify"]


def level_badge(level: str, when, size=26) -> str:
    d = data.levels().get(level, {"name": level, "color": "#999999"})
    return (f"<div style='background:{d['color']};color:white;padding:10px 14px;border-radius:6px'>"
            f"<div style='font-size:13px'>Mức lúc {vn(when)}</div>"
            f"<div style='font-size:{size}px;font-weight:700'>{level}</div>"
            f"<div style='font-size:13px'>{d['name']}</div></div>")


def services(st_: Store):
    """Heartbeats of the two services and the database kind, in one row of columns."""
    svc = st_.services()
    cols = st.columns(3)
    for c, name, label in zip(cols, ("simulator", "worker"), ("Nguồn dữ liệu nút + gateway", "Xử lý và gửi tin")):
        r = svc[svc["service"] == name]
        ok = len(r) and age_s(r["updated_wall"].iloc[0]) < FRESH_S
        c.markdown(f"{'🟢' if ok else '🔴'} **{label}**  \n"
                   + (f"nhịp tim {age_s(r['updated_wall'].iloc[0]):.0f} s trước" if len(r) else "chưa chạy"))
    cols[2].markdown(f"🗄️ **Cơ sở dữ liệu**  \n`{st_.engine.dialect.name}`")


def nodes(st_: Store) -> list:
    """One row per node_id: its latest run (by run_id), the last written bin and the packet counts. Reads only."""
    latest = {}
    for r in st_.runs(limit=500):  # newest run first
        if r["node_id"]:
            latest.setdefault(r["node_id"], r)
    al = st_.all_alerts()
    out = []
    for nid, r in latest.items():
        s = st_.last_state(r["run_id"])
        n_pk, last_pk = st_.packet_stats(r["run_id"])
        em = int(r["last_bin_emitted"])
        a = al[(al["run_id"] == r["run_id"]) & (al["status"] != "BACKFILL")]
        out.append({"node_id": nid, "run": r, "state": s, "packets": n_pk, "last_packet_bin": last_pk,
                    "lost": max(em + 1 - n_pk, 0), "silent_min": (em - last_pk) * 10 if last_pk >= 0 else None,
                    "last_alert": a.iloc[0].to_dict() if len(a) else None})
    return sorted(out, key=lambda x: (x["run"]["status"] != "RUNNING", x["node_id"]))


def node_label(n: dict) -> str:
    return f"{n['node_id']} · lớp {n['run']['spatial_class']}"


def node_table(ns: list) -> pd.DataFrame:
    lv = data.levels()
    rows = []
    for n in ns:
        s = n["state"] or {}
        lev = s.get("level")
        rows.append({
            "nút": n["node_id"], "lớp nhạy cảm": n["run"]["spatial_class"],
            "mức": f"{lev} ({lv[lev]['name']})" if lev in lv else "–",
            "thời điểm dữ liệu (giờ VN)": vn(s.get("ts_utc")),
            "trạng thái": NODE_STATUS.get(n["run"]["status"], n["run"]["status"]),
            "gói nhận / mất": f"{n['packets']} / {n['lost']}",
            "cảm biến 60 cm / nghiêng": (f"{HEALTH_VI.get(s.get('health_60'), s.get('health_60'))} / "
                                        f"{HEALTH_VI.get(s.get('health_tilt'), s.get('health_tilt'))}") if s else "–",
            "tin gần nhất": (f"{n['last_alert']['level']} lúc {vn(n['last_alert']['ts_utc'])}"
                             if n["last_alert"] else "–")})
    return pd.DataFrame(rows)


def site_points() -> dict:
    """{spatial class: (lat, lon)}: the m16_1 MCC_S1 site of that class (class read from the 30 m raster)."""
    return {f["properties"]["spatial_class"]: (f["geometry"]["coordinates"][1], f["geometry"]["coordinates"][0])
            for f in data.sites("MCC_S1")}


def province_map(ns: list) -> folium.Map:
    """lsa2_8 province map (same base, 30 m switch and districts as the Bản đồ page) with one dot per node."""
    lv = data.levels()
    b = data.map_bounds()
    dist = data.districts()
    hi = data.map_30m_bounds()
    (s_, w_), (n_, e_) = b["bounds_folium"]
    m = folium.Map(location=[(s_ + n_) / 2, (w_ + e_) / 2], zoom_start=9, tiles=None, control_scale=True,
                   zoom_snap=0.25, max_zoom=MAX_ZOOM)
    m.default_js = [("jquery", "/app/static/jquery-3.7.1.min.js"), ("leaflet", "/app/static/leaflet.js")]
    m.default_css = [("leaflet_css", "/app/static/leaflet.css")]
    png = base64.b64encode(data.map_png().read_bytes()).decode()
    base = folium.FeatureGroup(name=SUSC).add_to(m)
    lo = folium.raster_layers.ImageOverlay(f"data:image/png;base64,{png}", bounds=b["bounds_folium"], opacity=1.0)
    lo.add_to(base)
    if hi:
        m.get_root().header.add_child(Element("<style>.lews-px{image-rendering:pixelated}</style>"))
        m.add_child(ZoomSwitch(base, lo, hi["url"], hi["bounds_folium"], hi["zoom_min"]))
    if dist:
        dg = folium.FeatureGroup(name="Ranh giới huyện cũ").add_to(m)
        for f in dist:
            folium.GeoJson(f, style_function=lambda _: {"color": "#222222", "weight": 1.5, "fill": True,
                                                        "fillOpacity": 0},
                           tooltip=district_tooltip(f["properties"])).add_to(dg)
    pts = site_points()
    grp = folium.FeatureGroup(name="Nút").add_to(m)
    for n in ns:
        cls = n["run"]["spatial_class"]
        if cls not in pts:
            continue
        s = n["state"] or {}
        lev = s.get("level")
        color = lv.get(lev, {}).get("color", "#FFFFFF")
        folium.CircleMarker(list(pts[cls]), radius=8, color="#000000", weight=2, fill=True, fill_color=color,
                            fill_opacity=1.0, tooltip=f"{n['node_id']}: lớp {cls} · mức {lev or '–'}",
                            popup=folium.Popup(f"<b>{n['node_id']}</b><br>Lớp nhạy cảm: {cls}<br>Mức: <b>{lev or '–'}"
                                               f"</b><br>Thời điểm dữ liệu: {vn(s.get('ts_utc'))} (giờ VN)",
                                               max_width=300)).add_to(grp)
    folium.LayerControl(collapsed=True).add_to(m)
    m.fit_bounds(b["bounds_folium"], padding=(12, 12))
    return m


def swatches(items) -> str:
    return "&nbsp;&nbsp;".join(f"<span style='display:inline-block;width:12px;height:12px;background:{c};"
                               f"border:1px solid #999;vertical-align:middle;margin-right:4px'></span>{t}"
                               for c, t in items)

