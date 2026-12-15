# m16_12 deviations

Plan: `artifacts/decisions/m16_12_plan.md` (commit `71359cd`). Each deviation was written when it was made.

- **D1 (bảng `live_rain`).** Plan mục 1 liệt kê 5 bảng. Thêm bảng thứ 6 `live_rain(run_id, bin, ts_utc, rain_mm)`: WSR cần chuỗi mưa mm theo bin, nút không có kênh mưa mm (`node_state.py`: "a series of its own"), nên simulator phát mưa song song với gói, cùng một transaction mỗi lượt. Không đổi gate.
- **D2 (`app.py` đổi 2 dòng).** Plan: "thêm 1 dòng vào `PAGES`". Thêm dòng trang Trực tiếp và sửa dòng `ui.sidebar()` để trang này có thanh bên riêng như trang Mô phỏng (m16_6 D4); không có dòng này, thanh bên đọc gói m16_1 và đè lên form Bắt đầu. G7 ghi `numstat` của `app.py`.
- **D3 (G5 chỉ tính bin sau backfill).** Plan không nói. Đoạn backfill (2 448 bin của DEMO_I6) được phát cùng một lúc khi bắt đầu, độ trễ của nó là lần xử lý đầu chứ không phải vòng trực tiếp; G5 đo trên các bin phát theo đồng hồ.
- **D4 (sự kiện G5 chỉ tính NOTIFY).** Độ trễ "bin ghi → sự kiện" của G5 lấy các sự kiện NOTIFY sau backfill (đã qua bước gửi, `done_wall`); COOLDOWN/BACKFILL không qua bước gửi.
- **D5 (không chạy được Docker trên cloud).** Thử `docker compose` trên máy cloud ngày 15/12: Docker Hub trả 429 cho `postgres:16.15` và `pip install` trong `docker build` không ra được mạng. G4 vẫn là bước thủ công trên máy Quynh như plan; compose được kiểm bằng `docker compose config`.
- **D6 (test có sẵn lỗi trên Linux cloud).** `tests/iot/test_m13_1_simulator.py::test_seed_equivalence_one_node_per_site` lỗi 1/72 dòng trên máy cloud, kể cả trên `main` sạch (`a9231bf`), không liên quan m16_12 (không đụng simulator). Trên cloud còn 3 test `tests/pwp` lỗi vì venv cloud không cài `torch`. G7 chính thức lấy từ máy Quynh (Windows, môi trường của fixture G1 m13_1 và đủ thư viện).
- **D7 (nhãn `M16_12_NOT_FINAL`).** Plan mục 2 có PASS/PARTIAL/FAIL. Script gate thêm nhãn `M16_12_NOT_FINAL` khi chạy với `--skip-tests` (G7 không chạy) và không gate nào FAIL; chỉ dùng cho lần kiểm tra trên cloud (15/12: G1, G2, G3, G5 PASS trên PostgreSQL 16, G5 p95 gói → bin 1,35 s). Kết quả chính thức chạy đủ G7 trên máy Quynh.
