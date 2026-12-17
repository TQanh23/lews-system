"""Theo dõi nút (operator app, m16_13): the current state and the last days of one node, from live_state (the
worker's output). Same figure as the Điều khiển mô phỏng page of the dev app (live_charts.live_figure). Reads only."""
import pandas as pd
import streamlit as st

from src.dashboard import data, live_charts, ops

WINDOW_DAYS = (3, 7, 14, 60)

st.title("Theo dõi nút")
try:
    S = ops.store()
except Exception as e:  # noqa: BLE001
    st.error(f"Không mở được cơ sở dữ liệu: {type(e).__name__}: {e}")
    st.stop()
ns = ops.nodes(S)
if not ns:
    st.info("Chưa có nút nào gửi dữ liệu.")
    ops.source_lines()
    st.stop()
ids = [n["node_id"] for n in ns]
q = st.query_params.get("node")
if q in ids and "ops_node" not in st.session_state:
    st.session_state["ops_node"] = q
nid = st.selectbox("Nút", ids, key="ops_node", format_func=lambda i: ops.node_label(next(n for n in ns
                                                                                       if n["node_id"] == i)))


@st.fragment(run_every=ops.REFRESH_S)
def panel():
    n = next((x for x in ops.nodes(S) if x["node_id"] == nid), None)
    if n is None:
        st.warning("Nút không còn trong danh sách.")
        return
    run = n["run"]
    st.markdown(f"Nút `{nid}` · lớp nhạy cảm **{run['spatial_class']}** · "
                f"{ops.NODE_STATUS.get(run['status'], run['status'])} · QC `{run['params'].get('qc', '–')}`")
    cur = n["state"]
    k = st.columns(4)
    if cur:
        k[0].markdown(ops.level_badge(cur["level"], cur["ts_utc"]), unsafe_allow_html=True)
        k[1].metric("Độ ẩm 60 cm", f"{cur['value_60']:.1f}" if pd.notna(cur["value_60"]) else "–",
                    help="Giá trị sau QC của bin cuối đã xử lý")
        k[1].caption(f"WSR {'bật' if cur['wsr_alarm'] else 'tắt'} · nghiêng W3 {'bật' if cur['w3_alarm'] else 'tắt'}"
                     f" · cảm biến {'OK' if cur['health_ok'] else 'không OK'}")
        k[2].metric("Mưa 72 h (mm)", f"{cur['rain_72h']:.0f}" if pd.notna(cur["rain_72h"]) else "–")
    else:
        k[0].info("Chưa có bin nào được xử lý.")
    k[3].metric("Gói nhận / mất", f"{n['packets']} / {n['lost']}")
    if n["silent_min"] is not None and n["silent_min"] >= 60 and run["status"] == "RUNNING":
        k[3].warning(f"Mất tín hiệu nút {n['silent_min'] / 60:.1f} giờ")
    if cur:
        wd = st.radio("Khung đồ thị (ngày)", WINDOW_DAYS, index=1, horizontal=True, key="ops_window")
        s = S.states(run["run_id"], since_bin=max(int(run["last_bin_written"]) - wd * 144 + 1, 0))
        st.plotly_chart(live_charts.live_figure(s, run["rain_provenance"], s["ts_utc"].iloc[-1]),
                        width="stretch", key="ops_fig")
        st.markdown(ops.swatches((v["color"], k_) for k_, v in data.levels().items()), unsafe_allow_html=True)
    al = S.alerts(run["run_id"])
    al = al[al["status"] != "BACKFILL"].sort_values("ts_utc", ascending=False)
    st.subheader("Thông báo của nút")
    if len(al):
        st.dataframe(ops.highlight_new(pd.DataFrame({
            "mới": ops.new_marks(al["detected_wall"]), "thời điểm dữ liệu (giờ VN)": [ops.vn(t) for t in al["ts_utc"]], "mức": al["level"],
            "trước đó": al["prev_level"], "trạng thái": [ops.ALERT_VI.get(x, x) for x in al["status"]],
            "kênh": al["channel"].fillna("–"), "nội dung": al["text"].fillna("")})),
            hide_index=True, width="stretch", height=min(38 + 35 * len(al), 300))
    else:
        st.caption("Chưa có thông báo cho nút này.")


panel()
ops.source_lines()
