"""Thông báo (operator app, m16_13): every test notification event of the live loop (live_alert), newest first.
Reads only; the worker decides and sends (alert_events of m16_10 + Notifier)."""
import pandas as pd
import streamlit as st

from src.dashboard import ops

st.title("Thông báo")
try:
    S = ops.store()
except Exception as e:  # noqa: BLE001
    st.error(f"Không mở được cơ sở dữ liệu: {type(e).__name__}: {e}")
    st.stop()
rule = ops.notify_rule()
st.caption(f"Một tin được tạo khi mức của một nút lên **{rule['min_level']}** trở lên; không tạo tin mới ở mức không "
           f"cao hơn trong {rule['cooldown_h']} giờ (giờ dữ liệu); lên mức cao hơn thì tạo tin ngay. Gửi thật cần cấu "
           "hình kênh (SMS hoặc Zalo) của người vận hành; nếu không, tin chỉ ghi nhật ký (dry-run).")
show_backfill = st.checkbox("Hiện cả đoạn lịch sử", value=False, key="ops_backfill",
                            help="Sự kiện nằm trong đoạn lịch sử phát ngay khi nút bắt đầu: ghi lại, không gửi.")


@st.fragment(run_every=ops.REFRESH_S)
def panel():
    al = S.all_alerts()
    node_of = {r["run_id"]: r["node_id"] for r in S.runs(limit=500)}
    al["nút"] = [node_of.get(r) or "–" for r in al["run_id"]]
    if not show_backfill:
        al = al[al["status"] != "BACKFILL"]
    c1, c2 = st.columns(2)  # inside the fragment: a fragment rerun may only draw into its own body
    pick_n = c1.multiselect("Nút", sorted(set(al["nút"])), key="ops_al_nodes", placeholder="tất cả")
    pick_s = c2.multiselect("Trạng thái", sorted(set(al["status"])), key="ops_al_status", placeholder="tất cả",
                            format_func=lambda x: ops.ALERT_VI.get(x, x))
    if pick_n:
        al = al[al["nút"].isin(pick_n)]
    if pick_s:
        al = al[al["status"].isin(pick_s)]
    st.markdown(f"**{len(al)}** sự kiện")
    if not len(al):
        st.caption("Chưa có thông báo.")
        return
    st.dataframe(ops.highlight_new(pd.DataFrame({
        "mới": ops.new_marks(al["detected_wall"]), "thời điểm dữ liệu (giờ VN)": [ops.vn(t) for t in al["ts_utc"]], "nút": al["nút"], "mức": al["level"],
        "trước đó": al["prev_level"], "loại": al["kind"], "trạng thái": [ops.ALERT_VI.get(x, x) for x in al["status"]],
        "kênh": al["channel"].fillna("–"), "nội dung": al["text"].fillna("")})),
        hide_index=True, width="stretch", height=min(38 + 35 * len(al), 600))


panel()
ops.source_lines()
