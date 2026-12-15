"""Trực tiếp (m16_12, artifacts/decisions/m16_12_plan.md): the live loop seen from the operator's seat.

The page starts, stops and speeds up runs (it writes live_run requests) and shows, refreshed every 2 s, what the
simulator and worker services have done: the simulated clock, the packets received, the last fused level, the
60 cm moisture, rain and tilt of the last days, and the test notifications. It computes no detector, level or
threshold: the worker does (core.process = the Mô phỏng chain). Simulated node (SIMULATED_SENSOR), GPM rain
(HISTORICAL_REMOTE_SENSING) or Markov rain (SIMULATED); a prototype, not a warning system.
"""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from src.dashboard import charts, data
from src.dashboard.sim_runner import QC
from src.live import core
from src.live.store import Store, now
from src.notify.message import local_time

REFRESH_S = 2
FRESH_S = 10  # a service whose heartbeat is older is shown as stopped
WINDOW_DAYS = (3, 7, 14, 60)
SPEEDS = {"Tạm dừng": 0.0, "0,5 giờ/giây": 0.5, "1 giờ/giây": 1.0, "6 giờ/giây": 6.0, "1 ngày/giây": 24.0}
STATUS_VI = {"REQUESTED": "đang chờ simulator", "RUNNING": "đang chạy", "FINISHED": "đã chạy hết",
             "STOPPED": "đã dừng", "FAILED": "lỗi"}
ALERT_VI = {"DRY_RUN": "dry-run (không gửi ra ngoài)", "SENT": "đã gửi", "FAILED": "gửi lỗi", "PARTIAL": "gửi một phần",
            "BACKFILL": "trong đoạn lịch sử, không gửi", "COOLDOWN": "trong cooldown, không gửi",
            "PENDING": "đang gửi", "SKIPPED_CAP": "quá trần tin/lần chạy", "SKIPPED_DUPLICATE": "đã gửi trước đó",
            "INTERRUPTED": "worker dừng khi đang gửi, không gửi lại"}
LIMITS = ("Nút và gói tin là **mô phỏng** (SIMULATED_SENSOR), phát theo đồng hồ tua nhanh; mưa GPM là dữ liệu vệ tinh "
          "lịch sử 2017. Mức là trạng thái hiển thị của một prototype, không phải cảnh báo. Tin nhắn là thông báo thử "
          "nghiệm cho người vận hành; phát tin cho cộng đồng do cơ quan có thẩm quyền thực hiện (QĐ 18/2021/QĐ-TTg).")


@st.cache_resource
def store() -> Store:
    return Store().ensure_schema()


def _age(t) -> float:
    return (pd.Timestamp(now()) - pd.Timestamp(t)).total_seconds() if t is not None else float("inf")


def sim_time(run, b) -> pd.Timestamp:
    return pd.Timestamp(run["t0_utc"]) + pd.Timedelta(minutes=10 * int(b))


def vn(t) -> str:
    return f"{local_time(t):%d/%m/%Y %H:%M}" if t is not None else "–"


# ----------------------------------------------------------------------------- sidebar: start a run
def start_form(st_: Store):
    sb = st.sidebar
    sb.header("Bắt đầu lần chạy")
    names = list(core.PRESETS) + ["CUSTOM"]
    preset = sb.selectbox("Kịch bản", names, format_func=lambda k: core.PRESETS[k]["label"] if k in core.PRESETS
                          else "Tự chọn nút và lớp không gian", key="live_preset")
    base = core.PRESETS.get(preset, core.PRESETS[core.DEMO])
    params = dict(base["params"])
    if preset == "CUSTOM":
        params["i"] = sb.slider("Nút i (0–47)", 0, 47, 6, key="live_i")
        params["spatial"] = sb.radio("Lớp không gian (LSA v2)", ["High", "Medium", "Low"], horizontal=True, key="live_sp")
        params["qc"] = sb.radio("Cấu hình QC", list(QC), index=1, key="live_qc")
        params["rain"] = sb.radio("Mưa", ["gpm", "markov"], horizontal=True, key="live_rain",
                                  format_func={"gpm": "GPM 2017 (vệ tinh)", "markov": "Markov (mô phỏng)"}.get)
        if params["rain"] == "markov":
            params.pop("start_date", None)
        params["loss_extra"] = sb.slider("Mất gói thêm (%)", 0, 30, 0, key="live_loss") / 100
    backfill = sb.number_input("Lịch sử phát ngay (ngày)", 0.0, 50.0, float(base["backfill_days"]), 1.0,
                               help="WSR cần độ ẩm 30 ngày và mưa 72 h trước đó; các ngày này được phát ngay khi bắt "
                                    "đầu, sự kiện trong đoạn này không gửi tin.", key="live_backfill")
    speed = sb.selectbox("Tốc độ", [k for k in SPEEDS if SPEEDS[k] > 0], index=1, key="live_speed")
    svc = st_.services()
    w = svc[svc["service"] == "worker"]
    send_ok = len(w) and "gửi thật được bật" in str(w["detail"].iloc[0])
    send = sb.checkbox("Gửi tin thật cho lần chạy này", value=False, key="live_send", disabled=not send_ok,
                       help="Cần LEWS_NOTIFY_SEND=1 và kênh sms/zalo trong .env, worker chạy với --send. "
                            + ("Worker cho phép gửi thật." if send_ok else "Worker đang ở dry-run."))
    if sb.button("▶ Bắt đầu", type="primary", use_container_width=True):
        rid = st_.request_run(params, SPEEDS[speed], backfill, send_requested=bool(send and send_ok),
                              preset=preset if preset in core.PRESETS else None)
        st.session_state["live_run_id"] = rid
        st.rerun()


# ----------------------------------------------------------------------------- figure
def live_figure(s: pd.DataFrame, run: dict, t_now) -> go.Figure:
    lv = data.levels()
    rows = [("Độ ẩm đất 60 cm (sau QC) · SIMULATED_SENSOR", 2), (f"Mưa 10 phút (mm) · {run['rain_provenance']}", 1),
            (f"Mưa 72 h (mm), vạch r = 80 mm · {run['rain_provenance']}", 1), ("Nghiêng (°) · SIMULATED_SENSOR", 1),
            ("Mức ghép", 0.5)]
    fig = make_subplots(rows=len(rows), cols=1, shared_xaxes=True, vertical_spacing=0.05,
                        row_heights=[h for _, h in rows], subplot_titles=[t for t, _ in rows])
    x = charts.ms(s["ts_utc"])
    fig.add_trace(go.Scatter(x=x, y=charts.f32(s["value_60"]), mode="lines", name="60 cm", line=dict(color="#2166AC")),
                  row=1, col=1)
    on = s["wsr_alarm"].to_numpy(bool)
    fig.add_trace(go.Scatter(x=x[on], y=charts.f32(s["value_60"])[on], mode="markers", name="WSR bật",
                             marker=dict(color=charts.ALARM_COLORS["bật"], size=4)), row=1, col=1)
    fig.add_trace(go.Bar(x=x, y=charts.f32(s["rain_10min"]), name="mưa 10 phút", marker_color="#4393C3"), row=2, col=1)
    fig.add_trace(go.Scatter(x=x, y=charts.f32(s["rain_72h"]), mode="lines", name="R72", line=dict(color="#053061")),
                  row=3, col=1)
    fig.add_hline(y=80, line=dict(color="#B2182B", dash="dash", width=1), row=3, col=1)
    fig.add_trace(go.Scatter(x=x, y=charts.f32(s["value_tilt"]), mode="lines", name="nghiêng",
                             line=dict(color="#7F3B08")), row=4, col=1)
    charts._strip(fig, 5, x, {"mức": s["level"].to_numpy(object)}, {k: v["color"] for k, v in lv.items()})
    fig.add_vline(x=charts.ms([t_now])[0], line=dict(color="#333", width=1, dash="dot"))
    fig.update_layout(height=560, showlegend=False, bargap=0, margin=dict(l=10, r=10, t=40, b=10))
    fig.update_xaxes(type="date")
    return fig


# ----------------------------------------------------------------------------- live panel
@st.fragment(run_every=REFRESH_S)
def panel():
    st_ = store()
    rid = st.session_state.get("live_run_id")
    run = st_.run(rid) if rid else None
    svc = st_.services()
    cols = st.columns(3)
    for c, name, label in zip(cols, ("simulator", "worker"), ("Simulator (nút + gateway)", "Worker (QC → WSR → mức → tin)")):
        r = svc[svc["service"] == name]
        age = _age(r["updated_wall"].iloc[0]) if len(r) else float("inf")
        ok = age < FRESH_S
        c.markdown(f"{'🟢' if ok else '🔴'} **{label}**  \n"
                   + (f"nhịp tim {age:.0f} s trước · {r['detail'].iloc[0]}" if len(r) else "chưa chạy"))
    cols[2].markdown(f"🗄️ **Cơ sở dữ liệu**  \n`{st_.engine.dialect.name}`")
    if run is None:
        st.info("Chưa chọn lần chạy. Bấm **▶ Bắt đầu** ở thanh bên (kịch bản demo đặt sẵn), hoặc chọn một lần chạy cũ.")
        return
    lvdef = data.levels()
    st.markdown(f"**Lần chạy {run['run_id']}** · {STATUS_VI.get(run['status'], run['status'])}"
                + (f" · nút `{run['node_id']}` · lớp không gian **{run['spatial_class']}** · QC `{run['params']['qc']}`"
                   if run["node_id"] else "") + (f" · ⚠️ {run['detail']}" if run["detail"] else ""))
    if run["n_bins"] is None:
        st.caption("Simulator chưa nhận lần chạy này.")
        return
    em, wr, n = int(run["last_bin_emitted"]), int(run["last_bin_written"]), int(run["n_bins"])
    st.progress(max(em + 1, 0) / n, text=f"Giờ mô phỏng {vn(sim_time(run, max(em, 0)))} (giờ VN) · "
                                         f"{max(em + 1, 0)}/{n} bin 10 phút đã phát · tốc độ {run['speed_h_per_s']:g} giờ/giây")
    s = st_.states(run["run_id"])
    pk = st_.packets(run["run_id"])
    last_pkt = int(pk["bin"].max()) if len(pk) else -1
    k = st.columns(4)
    if len(s):
        cur = s.iloc[-1]
        d = lvdef.get(cur["level"], {"name": cur["level"], "color": "#999"})
        k[0].markdown(f"<div style='background:{d['color']};color:white;padding:10px 14px;border-radius:6px'>"
                      f"<div style='font-size:13px'>Mức ghép lúc {vn(cur['ts_utc'])}</div>"
                      f"<div style='font-size:26px;font-weight:700'>{cur['level']}</div>"
                      f"<div style='font-size:13px'>{d['name']}</div></div>", unsafe_allow_html=True)
        k[1].metric("Độ ẩm 60 cm", f"{cur['value_60']:.1f}" if pd.notna(cur["value_60"]) else "–",
                    help="Giá trị sau QC của bin cuối đã xử lý")
        k[1].caption(f"WSR {'bật' if cur['wsr_alarm'] else 'tắt'} · W3 {'bật' if cur['w3_alarm'] else 'tắt'} · "
                     f"health {'OK' if cur['health_ok'] else 'không OK'}")
        k[2].metric("Mưa 72 h (mm)", f"{cur['rain_72h']:.0f}" if pd.notna(cur["rain_72h"]) else "–")
    lost = (em + 1) - len(pk)
    k[3].metric("Gói nhận / mất", f"{len(pk)} / {max(lost, 0)}")
    silent_min = (em - last_pkt) * 10 if last_pkt >= 0 else None
    if silent_min is not None and silent_min >= 60 and run["status"] == "RUNNING":
        k[3].warning(f"Mất tín hiệu nút {silent_min / 60:.1f} giờ (giờ mô phỏng)")
    if len(s):
        wd = st.radio("Khung đồ thị (ngày mô phỏng)", WINDOW_DAYS, index=1, horizontal=True, key="live_window")
        t_end = s["ts_utc"].iloc[-1]
        w = s[s["ts_utc"] > t_end - pd.Timedelta(days=wd)]
        st.plotly_chart(live_figure(w, run, t_end), use_container_width=True, key="live_fig")
        st.markdown("&nbsp;&nbsp;".join(_sw(v["color"], k_) for k_, v in lvdef.items()), unsafe_allow_html=True)
    al = st_.alerts(run["run_id"])
    st.subheader(f"Thông báo thử nghiệm ({int((al['status'].isin(['SENT', 'DRY_RUN', 'PARTIAL'])).sum())} đã xử lý gửi)"
                 if len(al) else "Thông báo thử nghiệm")
    if len(al):
        show = al.sort_values("ts_utc", ascending=False)
        st.dataframe(pd.DataFrame({
            "giờ mô phỏng (VN)": [vn(t) for t in show["ts_utc"]], "mức": show["level"], "trước đó": show["prev_level"],
            "loại": show["kind"], "trạng thái": [ALERT_VI.get(x, x) for x in show["status"]],
            "kênh": show["channel"].fillna("–"), "nội dung": show["text"].fillna("")}),
            hide_index=True, use_container_width=True, height=min(38 + 35 * len(show), 300))
    else:
        st.caption("Chưa có sự kiện. Worker gửi khi mức lên WARNING trở lên (config/notify_config.yaml, cooldown 6 giờ).")


def _sw(color, label):
    return (f"<span style='display:inline-block;width:12px;height:12px;background:{color};border:1px solid #999;"
            f"vertical-align:middle;margin-right:4px'></span>{label}")


# ----------------------------------------------------------------------------- page
st.title("Trực tiếp")
st.caption("Hệ thống chạy liên tục: simulator phát gói tin của nút mô phỏng theo đồng hồ tua nhanh → worker nhận gói, "
           "chạy QC, health, WSR và ghép mức → trang này tự làm mới mỗi 2 giây → khi mức lên WARNING, worker gửi "
           "thông báo thử nghiệm.")
try:
    S = store()
except Exception as e:  # noqa: BLE001
    st.error(f"Không mở được cơ sở dữ liệu trực tiếp: {type(e).__name__}: {e}")
    st.stop()
start_form(S)
runs = S.runs(limit=20)
if runs and "live_run_id" not in st.session_state:
    st.session_state["live_run_id"] = runs[0]["run_id"]
if runs:
    c1, c2, c3 = st.columns([2, 3, 1])
    ids = [r["run_id"] for r in runs]
    cur = st.session_state.get("live_run_id")
    pick = c1.selectbox("Lần chạy", ids, index=ids.index(cur) if cur in ids else 0,
                        format_func=lambda i: next(f"#{r['run_id']} · {r['preset'] or 'tự chọn'} · "
                                                   f"{STATUS_VI.get(r['status'], r['status'])}" for r in runs
                                                   if r["run_id"] == i))
    st.session_state["live_run_id"] = pick
    sel = next(r for r in runs if r["run_id"] == pick)
    if sel["status"] in ("REQUESTED", "RUNNING"):
        sp = c2.segmented_control("Tốc độ", list(SPEEDS), default=next((k for k, v in SPEEDS.items()
                                                                        if v == sel["speed_h_per_s"]), None),
                                  key=f"live_sp_{pick}")
        if sp is not None and SPEEDS[sp] != sel["speed_h_per_s"]:
            S.set_speed(pick, SPEEDS[sp])
        if c3.button("■ Dừng", key=f"live_stop_{pick}", use_container_width=True):
            S.request_stop(pick)
panel()
st.caption(LIMITS)
