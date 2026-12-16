"""Giới thiệu (operator app, m16_13): processing chain, the five levels, the notification rule, the data sources and
the limits of the prototype. Static text plus config files; no database write."""
import pandas as pd
import streamlit as st
import yaml

from src.dashboard import data, ops

st.title("Giới thiệu")
st.subheader("Hệ thống làm gì")
st.markdown("Mỗi nút đo độ ẩm đất ở 20, 40, 60 cm và độ nghiêng, gửi một gói tin mỗi 10 phút qua gateway LoRa. "
            "Máy chủ nhận gói, kiểm tra chất lượng (QC) và sức khoẻ cảm biến, chạy hai luật thời gian rồi ghép với "
            "lớp nhạy cảm của vị trí nút thành một trong năm mức. Khi mức lên WARNING trở lên, hệ thống gửi tin "
            "thử nghiệm cho người vận hành.")
st.graphviz_chart("""
digraph {
  rankdir=LR; node [shape=box, style="rounded,filled", fillcolor="#F5F5F5", fontsize=10];
  n [label="Nút cảm biến\\nSIMULATED_SENSOR"]; g [label="Gateway LoRa\\npayload v2"];
  p [label="QC + sức khoẻ\\ncảm biến"]; r [label="Mưa 10 phút\\nGPM 2017"];
  w [label="WSR (độ ẩm 60 cm + mưa 72 h)\\nW3 (nghiêng)"]; m [label="Lớp nhạy cảm\\nLSA v2 (lsa2_8)"];
  f [label="Ghép mức\\nma trận 3 × 3"]; t [label="Tin cho\\nngười vận hành"]; d [label="Giao diện này"];
  n -> g -> p -> w -> f; r -> w; m -> f; f -> t; f -> d;
}
""")

st.subheader("Năm mức và hai trạng thái đặc biệt")
lv = data.levels()
wc = yaml.safe_load((data.REPO / "config" / "warning_config.yaml").read_text(encoding="utf-8"))
mx = wc["warning_engine"]["fusion_rules"]["matrix"]
st.markdown(ops.swatches((v["color"], f"**{k}** ({v['name']})") for k, v in lv.items()), unsafe_allow_html=True)
st.markdown("Thứ tự quyết định: cảm biến không đủ tin cậy → **NODE_DEGRADED** (không bao giờ kết luận NORMAL); vị trí "
            "ngoài bản đồ → **SPATIAL_UNKNOWN**; còn lại theo bảng dưới; nghiêng W3 bật → ít nhất **WARNING**.")
TEMP = {"Low": "Low: không luật nào bật", "Medium": "Medium: WSR bật", "High": "High: nghiêng W3 bật"}
st.dataframe(pd.DataFrame([{"lớp nhạy cảm \\ luật thời gian": sp, **{TEMP[t]: mx[f"{sp}_{t}"] for t in TEMP}}
                           for sp in ("High", "Medium", "Low")]), hide_index=True, width="stretch")
st.caption("Nguồn: `config/warning_config.yaml` (fusion_rules.matrix), `src/fusion/spatial_temporal/matrix_fusion.py`.")

st.subheader("Quy tắc gửi tin")
rule = ops.notify_rule()
st.dataframe(pd.DataFrame([
    {"quy tắc": "Mức tối thiểu để gửi", "giá trị": rule["min_level"]},
    {"quy tắc": "Không gửi lại ở mức không cao hơn trong", "giá trị": f"{rule['cooldown_h']} giờ (giờ dữ liệu)"},
    {"quy tắc": "Lên mức cao hơn", "giá trị": "gửi ngay, bỏ qua thời gian chờ"},
    {"quy tắc": "Tin khi cảm biến suy giảm", "giá trị": "bật" if rule["notify_degraded"] else "tắt"},
    {"quy tắc": "Trần tin gửi thật mỗi lần chạy", "giá trị": str(rule["max_messages_per_run"])},
    {"quy tắc": "Kênh", "giá trị": "SMS (SMS Gateway for Android) hoặc Zalo Bot; mặc định chỉ ghi nhật ký"},
]), hide_index=True, width="stretch")

wsr = wc.get("temporal_detectors", {}).get("WSR", {})
st.subheader("Tham số luật")
st.dataframe(pd.DataFrame([
    {"tham số": "WSR κ", "giá trị": str(wsr.get("kappa", "–")), "nguồn": "config/warning_config.yaml (m14_4)"},
    {"tham số": "WSR r (mm mưa 72 h)", "giá trị": str(wsr.get("r_mm", "–")), "nguồn": "config/warning_config.yaml (m14_4)"},
    {"tham số": "Ngưỡng QC", "giá trị": "CALIBRATED_THIRD_PARTY_M12_30 (mặc định)",
     "nguồn": "src/iot/quality/thresholds.py; hiệu chỉnh một phần trên dữ liệu Pukrongta (m12_30 PARTIAL)"},
]), hide_index=True, width="stretch")

st.subheader("Nguồn dữ liệu")
ops.source_lines(("node", "rain", "clock", "site"))
st.markdown("Bản đồ nhạy cảm: LSA v2 (lsa2_8) Yên Bái, raster 30 m (HISTORICAL_EVENT); là mức nhạy cảm tương đối "
            "của địa hình, không phải xác suất sạt lở.")

st.subheader("Giới hạn")
st.markdown("""
- Prototype thử nghiệm: chưa lắp nút thật, chưa kiểm chứng ngoài thực địa; không dùng để ra quyết định an toàn.
- Ngưỡng QC mới hiệu chỉnh một phần trên dữ liệu bên thứ ba; WSR chọn trên chuỗi HYDRUS-1D, không trên sạt lở thật.
- Tin nhắn chỉ gửi người vận hành. Phát tin cho cộng đồng do cơ quan có thẩm quyền thực hiện (QĐ 18/2021/QĐ-TTg).
- Không có mô hình AI trong chuỗi ra mức; luật WSR là luật chính.
""")
