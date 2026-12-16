"""m16_2 test dashboard (Streamlit + Folium + Plotly); entry point. Since m16_13 the dev app (port 8502 in Docker);
the operator app is src/dashboard/ops_app.py.

Run from the repo root:  streamlit run src/dashboard/app.py
Reads only the m16_1 data pack (artifacts/results/m16_1/, or M16_1_DATA_DIR); recomputes no detector or level.
Experimental prototype on a local machine: the levels shown are display states, not warnings; the truth in the
scenarios is model FS < 1, not a real landslide. No user input except the filters and no network service; data is
read from the m16_1 pack or, when LEWS_DB_URL is set, from a read-only PostgreSQL copy of it (m16_4).
"""
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:  # `streamlit run` puts src/dashboard on the path, not the repo root
    sys.path.insert(0, str(ROOT))

import streamlit as st  # noqa: E402

from src.dashboard import charts, ui  # noqa: E402,F401  (charts: plotly)

import folium  # noqa: E402,F401  imported once at app start, not on the first map view
import streamlit_folium  # noqa: E402,F401

VIEWS = Path(__file__).resolve().parent / "views"
PAGES = [st.Page(str(VIEWS / "map.py"), title="Bản đồ", url_path="ban-do", default=True),
         st.Page(str(VIEWS / "node.py"), title="Nút", url_path="nut"),
         st.Page(str(VIEWS / "replay.py"), title="Phát lại TT 10/2017", url_path="phat-lai"),
         st.Page(str(VIEWS / "about.py"), title="Về hệ thống", url_path="he-thong"),
         st.Page(str(VIEWS / "simulate.py"), title="Mô phỏng", url_path="mo-phong"),  # m16_6: calls src/ functions
         st.Page(str(VIEWS / "live.py"), title="Điều khiển mô phỏng", url_path="truc-tiep")]  # m16_12/m16_13: run control

st.set_page_config(page_title="LandslideAI · dashboard thử nghiệm", layout="wide")
nav = st.navigation(PAGES)
ui.banner()
st.sidebar.caption("App dev (m16_13): điều khiển mô phỏng, trang Mô phỏng và dữ liệu nghiên cứu m16_1. "
                   "App vận hành: `src/dashboard/ops_app.py`, cổng 8501.")
sel = ui.sidebar() if nav.url_path not in ("mo-phong", "truc-tiep") else {"t_end": True}  # m16_6 D4, m16_12: own sidebar
nav.run()
if st.session_state.get("playing") and not sel["t_end"]:
    time.sleep(0.5)
    st.rerun()
