"""Điều khiển mô phỏng (m16_12 "Trực tiếp", renamed in m16_13; dev app only): start, speed up and stop live runs.

The page starts, stops and speeds up runs (it writes live_run requests) and shows, refreshed every 2 s, what the
simulator and worker services have done: the simulated clock, the packets received, the last fused level, the
60 cm moisture, rain and tilt of the last days, and the test notifications. It computes no detector, level or
threshold: the worker does (core.process = the Mô phỏng chain). Simulated node (SIMULATED_SENSOR), GPM rain
(HISTORICAL_REMOTE_SENSING) or Markov rain (SIMULATED); a prototype, not a warning system.
"""
import pandas as pd
import streamlit as st

from src.ai import shadow as ai_shadow  # m16_14: reads ai_score only; the model is in the `ai` service
from src.dashboard import data, live_charts
from src.dashboard.ops import ALERT_VI, STATUS_VI  # m16_13: shared with the operator app
from src.dashboard.sim_runner import QC
from src.live import core
from src.live.store import Store, now
from src.notify.message import local_time

REFRESH_S = 2
FRESH_S = 10  # a service whose heartbeat is older is shown as stopped
WINDOW_DAYS = (3, 7, 14, 60)
SPEEDS = {"Tạm dừng": 0.0, "0,5 giờ/giây": 0.5, "1 giờ/giây": 1.0, "6 giờ/giây": 6.0, "1 ngày/giây": 24.0}
LIMITS = ("Nút và gói tin là **mô phỏng** (SIMULATED_SENSOR), phát theo đồng hồ tua nhanh; mưa GPM là dữ liệu vệ tinh "
          "lịch sử 2017. Mức là trạng thái hiển thị của một prototype, không phải cảnh báo. Tin nhắn là thông báo thử "
          "nghiệm cho người vận hành; phát tin cho cộng đồng do cơ quan có thẩm quyền thực hiện (QĐ 18/2021/QĐ-TTg).")


AI_TEXT = ("R7 chạy song song trong một service riêng, chỉ để minh họa kiến trúc. Nút này **nằm ngoài miền huấn "
           "luyện** của R7 (R7 học trên nút HYDRUS với mưa IMERG trong ngày, m14_7); điểm không dùng cho mức và không "
           "được đánh giá. WSR là luật quyết định.")  # m16_14 plan section 3, verbatim
AI_NONE = ("AI không khả dụng: chưa có điểm R7 cho lần chạy này (service `ai` chưa chạy, thiếu file mô hình, hoặc "
           "`ai_shadow` chưa chạy). Mức và thông báo không phụ thuộc AI.")


@st.cache_resource
def store() -> Store:
    return ai_shadow.ensure_schema(Store())  # m16_14: + ai_score on SQLite (PostgreSQL: migration 006)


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
    if params.get("mode") == "now":  # m16_16: clock = real time, history = 30 days before today
        sb.caption("Lần chạy theo giờ hiện tại: đồng hồ chạy theo giờ thật, dữ liệu đến mốc mưa mới nhất "
                   f"({base['backfill_days']:g} ngày lịch sử).")
        speed = None
    else:
        speed = sb.selectbox("Tốc độ", [k for k in SPEEDS if SPEEDS[k] > 0], index=1, key="live_speed")
    svc = st_.services()
    w = svc[svc["service"] == "worker"]
    send_ok = len(w) and "gửi thật được bật" in str(w["detail"].iloc[0])
    send = sb.checkbox("Gửi tin thật cho lần chạy này", value=False, key="live_send", disabled=not send_ok,
                       help="Cần LEWS_NOTIFY_SEND=1 và kênh sms/zalo trong .env, worker chạy với --send. "
                            + ("Worker cho phép gửi thật." if send_ok else "Worker đang ở dry-run."))
    if sb.button("▶ Bắt đầu", type="primary", use_container_width=True):
        rid = st_.request_run(params, SPEEDS[speed] if speed else base["speed_h_per_s"], backfill, send_requested=bool(send and send_ok),
                              preset=preset if preset in core.PRESETS else None)
        st.session_state["live_run_id"] = rid
        st.rerun()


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
                                         f"{max(em + 1, 0)}/{n} bin 10 phút đã phát · "
                                         + ("theo giờ thật" if (run["params"] or {}).get("mode") == "now"
                                            else f"tốc độ {run['speed_h_per_s']:g} giờ/giây"))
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
        st.plotly_chart(live_charts.live_figure(w, run["rain_provenance"], t_end), use_container_width=True, key="live_fig")
        st.markdown("&nbsp;&nbsp;".join(_sw(v["color"], k_) for k_, v in lvdef.items()), unsafe_allow_html=True)
        ai_section(st_, run, w, t_end, svc)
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


def ai_section(st_: Store, run: dict, w: pd.DataFrame, t_end, svc: pd.DataFrame):
    """m16_14: R7 scores of this run from ai_score (written by ai_shadow through the AI service), in shadow."""
    st.subheader("AI chạy song song (R7) · ngoài miền huấn luyện")
    r = svc[svc["service"] == ai_shadow.SERVICE]
    age = _age(r["updated_wall"].iloc[0]) if len(r) else float("inf")
    detail = str(r["detail"].iloc[0]) if len(r) else ""
    ok = age < FRESH_S and detail.startswith("AI_OK")
    st.markdown(f"{'🟢' if ok else '🔴'} **Service AI (R7)**  \n"
                + (f"ai_shadow nhịp tim {age:.0f} s trước · {detail}" if len(r) else "ai_shadow chưa chạy"))
    sc = ai_shadow.scores(st_, run["run_id"])
    if not len(sc):
        st.info(AI_NONE)
        return
    sc = sc[(sc["ts_utc"] >= w["ts_utc"].iloc[0]) & (sc["ts_utc"] <= t_end)]  # the window of the main figure
    st.caption(AI_TEXT)
    if len(sc):
        st.plotly_chart(live_charts.ai_figure(sc, w, t_end), use_container_width=True, key="live_ai_fig")
        last = sc.iloc[-1]
        st.caption(f"Giờ chấm cuối {vn(last['ts_utc'])} (giờ VN): p = {last['p']:.4f}, τ = {last['tau']:.4f} · "
                   f"`{last['model']}` sha256 `{str(last['model_sha256'])[:12]}…` · {last['domain']} · {last['role']}")


def _sw(color, label):
    return (f"<span style='display:inline-block;width:12px;height:12px;background:{color};border:1px solid #999;"
            f"vertical-align:middle;margin-right:4px'></span>{label}")


# ----------------------------------------------------------------------------- page
st.title("Điều khiển mô phỏng")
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
        sp = None
        if (sel["params"] or {}).get("mode") == "now":  # m16_16: a speed change would leave real time
            c2.caption("Theo giờ thật: không đổi tốc độ.")
        else:
            sp = c2.segmented_control("Tốc độ", list(SPEEDS), default=next((k for k, v in SPEEDS.items()
                                                                        if v == sel["speed_h_per_s"]), None),
                                      key=f"live_sp_{pick}")
        if sp is not None and SPEEDS[sp] != sel["speed_h_per_s"]:
            S.set_speed(pick, SPEEDS[sp])
        if c3.button("■ Dừng", key=f"live_stop_{pick}", use_container_width=True):
            S.request_stop(pick)
panel()
st.caption(LIMITS)
