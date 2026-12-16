# m16_13 deviations (plan `artifacts/decisions/m16_13_plan.md`, commit 82e62a7)

- **D1 (G5, chữ "mô phỏng"):** cột "nội dung" của bảng tin (văn bản đã gửi của từng tin) được bỏ khỏi phép kiểm "mô phỏng" của G5, vì m16_10 bắt mọi tin phải nói dữ liệu là mô phỏng. Từ cấm vẫn được kiểm trên cả cột này.
- **D2 (hình dùng chung):** plan mục 2 chuyển `live_figure` sang `charts.py`. `charts.py` nằm trong danh sách file bảo vệ của gate m16_12 (G7, diff so với `a9231bf`), nên sửa nó sẽ làm G7 của m16_12 FAIL khi Quynh chạy gate m16_12 trên `main` mới. Hình được chuyển sang module mới `src/dashboard/live_charts.py`, không đổi hình; `charts.py` không đổi.
- **D3 (Store):** thêm ba hàm chỉ đọc vào `src/live/store.py` cho app vận hành (`last_state`, `packet_stats`, `all_alerts`); plan không nêu. Không đổi bảng, không đổi hàm cũ.
- **D4 (test cũ):** `tests/dashboard/test_live_page.py` kiểm tiêu đề trang; đổi chuỗi "Trực tiếp" thành "Điều khiển mô phỏng" theo plan mục 2.
- **D5 (`python -m src.live up`):** mặc định `--autostart DEMO_I6` (hoặc `LEWS_LIVE_AUTOSTART`) và luôn lặp, như Docker Compose, để chạy không Docker cũng mở thẳng vào app vận hành có một nút. `--autostart ""` tắt.
- **D6 (bộ nhớ đệm Store):** `ops.store()` giữ một `Store` cho mỗi URL cơ sở dữ liệu (`st.cache_resource` theo URL) thay vì một `Store` cho cả tiến trình; nếu không, các lần chạy AppTest trong cùng tiến trình dùng nhầm cơ sở dữ liệu của lần trước.
