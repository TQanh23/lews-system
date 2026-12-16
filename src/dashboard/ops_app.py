"""Operator app of the LEWS prototype (m16_13, artifacts/decisions/m16_13_plan.md); entry point.

Run from the repo root:  streamlit run src/dashboard/ops_app.py --server.port 8501
(Docker Compose: service `ops`, http://127.0.0.1:8501). Four pages read the live database of m16_12 (simulator and
worker services) read only: Tổng quan, Theo dõi nút, Thông báo, Giới thiệu. The developer tools (run control, Mô phỏng,
the m16_1 research pages) are a separate app, src/dashboard/app.py on port 8502 (`docker compose --profile dev up`).
Experimental prototype on a simulated node: levels and messages are test notifications to the operator.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:  # `streamlit run` puts src/dashboard on the path, not the repo root
    sys.path.insert(0, str(ROOT))

import streamlit as st  # noqa: E402

from src.dashboard import ops  # noqa: E402

VIEWS = Path(__file__).resolve().parent / "ops_views"
PAGES = [st.Page(str(VIEWS / "overview.py"), title="Tổng quan", url_path="tong-quan", default=True),
         st.Page(str(VIEWS / "node.py"), title="Theo dõi nút", url_path="theo-doi-nut"),
         st.Page(str(VIEWS / "alerts.py"), title="Thông báo", url_path="thong-bao"),
         st.Page(str(VIEWS / "about.py"), title="Giới thiệu", url_path="gioi-thieu")]

st.set_page_config(page_title="LEWS Yên Bái · hệ thống thử nghiệm", layout="wide")
nav = st.navigation(PAGES)
ops.banner()
ops.status_bar()  # m16_13 A1: "Đang cập nhật liên tục" bar and new-message pop-ups on every page
nav.run()
