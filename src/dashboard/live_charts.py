"""Figure of the live loop (m16_12 Trực tiếp page, m16_13 operator app): one run's live_state rows as stored.

Kept apart from charts.py so the m16_12 protected files stay unchanged (m16_13 plan section 2). Every subplot title
names the provenance of its series; nothing is recomputed.
"""
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from src.dashboard import data
from src.dashboard.charts import AI_COLORS, ALARM_COLORS, SHADOW_COLOR, _strip, f32, ms


def live_figure(s: pd.DataFrame, rain_provenance: str, t_now) -> go.Figure:
    """m16_12/m16_13: live_state rows of one run (60 cm + WSR, rain, R72 with r = 80 mm, tilt, level strip);
    drawn as stored, nothing recomputed. Used by the Trực tiếp page (dev app) and the operator app."""
    lv = data.levels()
    rows = [("Độ ẩm đất 60 cm (sau QC) · SIMULATED_SENSOR", 2), (f"Mưa 10 phút (mm) · {rain_provenance}", 1),
            (f"Mưa 72 h (mm), vạch r = 80 mm · {rain_provenance}", 1), ("Nghiêng (°) · SIMULATED_SENSOR", 1),
            ("Mức ghép", 0.5)]
    fig = make_subplots(rows=len(rows), cols=1, shared_xaxes=True, vertical_spacing=0.05,
                        row_heights=[h for _, h in rows], subplot_titles=[t for t, _ in rows])
    x = ms(s["ts_utc"])
    fig.add_trace(go.Scatter(x=x, y=f32(s["value_60"]), mode="lines", name="60 cm", line=dict(color="#2166AC")),
                  row=1, col=1)
    on = s["wsr_alarm"].to_numpy(bool)
    fig.add_trace(go.Scatter(x=x[on], y=f32(s["value_60"])[on], mode="markers", name="WSR bật",
                             marker=dict(color=ALARM_COLORS["bật"], size=4)), row=1, col=1)
    fig.add_trace(go.Bar(x=x, y=f32(s["rain_10min"]), name="mưa 10 phút", marker_color="#4393C3"), row=2, col=1)
    fig.add_trace(go.Scatter(x=x, y=f32(s["rain_72h"]), mode="lines", name="R72", line=dict(color="#053061")),
                  row=3, col=1)
    fig.add_hline(y=80, line=dict(color="#B2182B", dash="dash", width=1), row=3, col=1)
    fig.add_trace(go.Scatter(x=x, y=f32(s["value_tilt"]), mode="lines", name="nghiêng",
                             line=dict(color="#7F3B08")), row=4, col=1)
    _strip(fig, 5, x, {"mức": s["level"].to_numpy(object)}, {k: v["color"] for k, v in lv.items()})
    fig.add_vline(x=ms([t_now])[0], line=dict(color="#333", width=1, dash="dot"))
    fig.update_layout(height=560, showlegend=False, bargap=0, margin=dict(l=10, r=10, t=40, b=10))
    fig.update_xaxes(type="date")
    return fig


def ai_figure(sc: pd.DataFrame, s: pd.DataFrame, t_now) -> go.Figure:
    """m16_14: R7 p per hour of the live node (ai_score rows, from the AI service) with its tau, and the WSR and R7
    alarm strips side by side in neutral colours (not level colours). Shadow only; OUT_OF_DOMAIN (dev app)."""
    rows = [("R7 p theo giờ, vạch τ · MODEL_OUTPUT · ngoài miền huấn luyện", 2), ("Alarm WSR / R7 (thô)", 0.6)]
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.08, row_heights=[h for _, h in rows],
                        subplot_titles=[t for t, _ in rows])
    x = ms(sc["ts_utc"])
    fig.add_trace(go.Scatter(x=x, y=sc["p"].to_numpy(float), mode="lines", name="R7 p",
                             line=dict(color=SHADOW_COLOR, width=1.5)), row=1, col=1)
    if len(sc):
        fig.add_hline(y=float(sc["tau"].iloc[-1]), line=dict(color="#333", dash="dash", width=1), row=1, col=1)
    xs = ms(s["ts_utc"])
    r7_on = pd.Series(False, index=s.index)
    if len(sc):
        on_hours = set(sc.loc[sc["alarm"].astype(bool), "hour_k"].astype(int))
        # R7 is scored at the hour-end bin 6k + 5 and holds until the next score: bins 6k+5 .. 6k+10 show hour k
        r7_on = ((s["bin"].astype(int) - 5) // 6).isin(on_hours)
    _strip(fig, 2, xs, {"WSR": s["wsr_alarm"].map({True: "WSR bật", False: "tắt"}).to_numpy(object),
                        "R7": r7_on.map({True: "R7 bật", False: "tắt"}).to_numpy(object)}, AI_COLORS)
    fig.add_vline(x=ms([t_now])[0], line=dict(color="#333", width=1, dash="dot"))
    fig.update_layout(height=300, showlegend=False, margin=dict(l=10, r=10, t=40, b=10))
    fig.update_xaxes(type="date")
    return fig
