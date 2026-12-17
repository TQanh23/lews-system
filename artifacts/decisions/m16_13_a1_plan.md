# m16_13 amendment A1: chỉ báo "cập nhật liên tục" trên app vận hành

Ngày 2026-12-16. Commit trước khi viết code, không sửa sau khi commit; deviation ghi tiếp vào `artifacts/decisions/m16_13_deviations.md` với tiền tố `A1-`. Base: `main` tại `371b7eb` (sau m16_13 PR #5 và m16_11 PR #6). Quynh hỏi ngày 16/12 "vậy trong giao diện thể hiện realtime chỗ nào", nhận đề xuất 3 bổ sung và trả lời "làm luôn".

## 0. Vì sao

App vận hành m16_13 đã tự làm mới 2 giây/lần (`st.fragment`), nhưng người xem không thấy hệ thống đang chạy: không có giờ làm mới theo giờ thật, thời điểm dữ liệu là năm 2017 tua nhanh mà không ghi tốc độ cạnh đó, bản đồ giữ màu lúc mở trang, tin mới chỉ thêm một dòng. A1 thêm ba thứ, chỉ đọc cơ sở dữ liệu như m16_13 (không import code tính toán, không ghi). Giao diện dùng chữ "cập nhật liên tục", không dùng "realtime" (từ cấm của dashboard; dữ liệu là bản phát tua nhanh, không phải giờ thật).

## 1. Thay đổi

1. **Thanh trạng thái** trên đầu cả 4 trang (fragment 2 s trong `ops_app.py`, hàm `ops.status_bar`): một chấm và một dòng.
   - `LIVE` (chấm xanh nhấp nháy, "Đang cập nhật liên tục"): heartbeat của cả simulator và worker < 10 s và gói tin cuối (giờ thật nhận, `received_wall`) < 10 s.
   - `PAUSED` (chấm vàng, "Tạm dừng: không có gói mới"): hai dịch vụ sống nhưng không có lần chạy `RUNNING`, hoặc gói cuối ≥ 10 s (tốc độ 0 hay hết dữ liệu).
   - `DOWN` (chấm đỏ, "Dịch vụ ngừng"): heartbeat simulator hoặc worker ≥ 10 s hay chưa có.
   - Dòng chữ: "gói cuối x s trước · dữ liệu đến <thời điểm dữ liệu mới nhất, giờ VN> (tua <tốc độ> giờ dữ liệu/giây) · làm mới lúc <giờ thật VN, HH:MM:SS>".
   - Hàm thuần `ops.live_status(services, runs, last_packet_wall, now)` trả trạng thái để test; `Store.last_packet_wall()` (đọc `max(received_wall)`).
2. **Bản đồ vẽ lại khi có nút đổi mức** (Tổng quan): trang lưu chữ ký `(node_id, mức)` của các nút lúc vẽ bản đồ; fragment 2 s so chữ ký hiện tại, khác thì chạy lại cả trang (`st.rerun()`), nên màu chấm đổi đúng lúc mức đổi và mức phóng to chỉ mất khi đó. Bỏ nút "Cập nhật bản đồ". Hàm thuần `ops.map_signature(nodes)`.
3. **Thông báo nổi khi có tin mới** (`st.toast`, trong fragment của thanh trạng thái nên hiện ở mọi trang): "Tin mới: <mức> · nút <node>" cho mỗi sự kiện không phải `BACKFILL` xuất hiện sau khi phiên mở (lần chạy đầu của phiên chỉ ghi nhận, không bật thông báo cũ). Trong bảng tin của Tổng quan, Theo dõi nút và Thông báo, dòng có `detected_wall` trong 60 s gần nhất có cột "mới" = "🔔" và nền vàng nhạt. Hàm thuần `ops.new_alerts(seen, alerts)`.

Không đổi: mọi thứ trong danh sách "Không làm" của m16_13, các trang app dev, `src/live/core.py`/`worker.py`/`simulator.py`.

## 2. Gate

| Gate | Điều kiện PASS |
|---|---|
| A1-G1 STATUS | `live_status` cho đúng `LIVE`/`PAUSED`/`DOWN` ở 5 tình huống (cả hai dịch vụ sống + gói 2 s; sống + gói 30 s; sống + không lần chạy RUNNING; worker heartbeat 30 s; chưa có heartbeat); AppTest: cả 4 trang có thanh trạng thái, chữ "Đang cập nhật liên tục" khi CSDL thử có heartbeat và gói mới |
| A1-G2 MAP_REDRAW | `map_signature` đổi khi một nút đổi mức hoặc thêm nút, không đổi khi chỉ thời điểm đổi; trang Tổng quan lưu chữ ký trong `session_state` bằng chữ ký của dữ liệu lúc vẽ |
| A1-G3 NEW_ALERT | AppTest: lần chạy đầu 0 toast; thêm một sự kiện WARNING không phải BACKFILL vào CSDL rồi chạy lại → đúng 1 toast có mức và nút; chạy lại lần nữa → 0 toast; sự kiện BACKFILL không bật toast; bảng Thông báo có cột "mới" đánh dấu đúng dòng đó |
| A1-G4 NO_REGRESSION | Gate m16_13 G1–G6 vẫn PASS (G3: vẫn không import cấm, không gọi hàm ghi; G5: không từ cấm, "mô phỏng" chỉ trong banner/dòng nguồn); test `tests/dashboard`, `tests/live` đạt |

Kết luận: `M16_13_A1_PASS` nếu A1-G1 đến A1-G4 PASS, ngược lại `M16_13_A1_FAIL`. G8 (Docker) và G7 chính thức vẫn chạy trên máy Quynh bằng prompt m16_13.
