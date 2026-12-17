"""Tổng quan (operator app, m16_13): every node on the province map with its current level, the node table, the
latest notifications and the service heartbeats. Reads the live database only."""
import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

from src.dashboard import data, ops

st.title("Tổng quan")
try:
    S = ops.store()
except Exception as e:  # noqa: BLE001
    st.error(f"Không mở được cơ sở dữ liệu: {type(e).__name__}: {e}")
    st.stop()

ns = ops.nodes(S)
lv = data.levels()
st.session_state["ops_map_sig"] = ops.map_signature(ns)  # A1: the map is drawn again when a node's level changes
c1, c2 = st.columns([1, 1])
with c1:
    st_folium(ops.province_map(ns), height=520, use_container_width=True, returned_objects=[], key="ops_map")
    st.markdown(f"**{ops.SUSC}** (nền): " + ops.swatches((v["color"], k) for k, v in
                                                       data.map_bounds()["class_colors"].items()), unsafe_allow_html=True)
    st.markdown("**Mức của nút** (chấm viền đen): " + ops.swatches((v["color"], f"{k} ({v['name']})")
                                                                   for k, v in lv.items()), unsafe_allow_html=True)
    st.caption("Bản đồ tự vẽ lại khi có nút đổi mức; bảng bên phải cập nhật liên tục mỗi 2 giây.")
    ops.source_lines(("site",))


@st.fragment(run_every=ops.REFRESH_S)
def panel():
    ns_ = ops.nodes(S)
    if ops.map_signature(ns_) != st.session_state.get("ops_map_sig"):
        st.rerun()  # whole page: new dot colours on the map (A1 plan 1.2)
    ops.services(S)
    if not ns_:
        st.info("Chưa có nút nào gửi dữ liệu. Khi dịch vụ nguồn dữ liệu chạy (`docker compose up`), nút đầu tiên xuất "
                "hiện sau vài giây.")
        return
    active = [n for n in ns_ if n["run"]["status"] == "RUNNING"]
    worst = max((n for n in active if n["state"]), key=lambda n: lv.get(n["state"]["level"], {}).get("level") or -1,
                default=None)
    k = st.columns(3)
    k[0].metric("Nút có dữ liệu", f"{len(active)} / {len(ns_)}")
    if worst:
        k[1].markdown(ops.level_badge(worst["state"]["level"], worst["state"]["ts_utc"], size=20)
                      + f"<div style='font-size:12px'>mức cao nhất, nút {worst['node_id']}</div>",
                      unsafe_allow_html=True)
    silent = [n for n in active if n["silent_min"] is not None and n["silent_min"] >= 60]
    k[2].metric("Mất tín hiệu ≥ 1 h", len(silent), help="Số nút đang chạy mà gói cuối cách đây từ 1 giờ dữ liệu trở lên")
    st.dataframe(ops.node_table(ns_), hide_index=True, width="stretch")
    al = S.all_alerts(limit=50)
    al = al[al["status"] != "BACKFILL"].head(5)
    st.subheader("Thông báo gần nhất")
    if len(al):
        node_of = {n["run"]["run_id"]: n["node_id"] for n in ns_}
        df = pd.DataFrame([{"mới": m, "thời điểm dữ liệu (giờ VN)": ops.vn(r["ts_utc"]),
                            "nút": node_of.get(r["run_id"], "–"), "mức": r["level"],
                            "trạng thái": ops.ALERT_VI.get(r["status"], r["status"]), "kênh": r["channel"] or "–"}
                           for m, r in zip(ops.new_marks(al["detected_wall"]), al.to_dict("records"))])
        st.dataframe(ops.highlight_new(df), hide_index=True, width="stretch")
    else:
        st.caption("Chưa có thông báo. Tin được tạo khi mức của một nút lên WARNING trở lên.")


with c2:
    panel()
ops.source_lines()
