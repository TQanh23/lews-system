# m16_13 plan: tách app vận hành khỏi app dev (mô phỏng, điều khiển, trang nghiên cứu)

Ngày 2026-12-16. Plan được commit trước khi viết code và không sửa sau khi commit; deviation ghi vào `artifacts/decisions/m16_13_deviations.md`. Base: `main` tại `e76a956` (sau m16_12). Quynh yêu cầu ngày 16/12: "phần mô phỏng đang làm rối dashboard. Nếu mình muốn dashboard thuần những thứ user cần cho 1 hệ thống cảnh báo thôi còn mô phỏng là cho mình dev để test hệ thống", và chọn phương án **hai app riêng, hai cổng** trên thẻ quyết định. Prototype thử nghiệm trên dữ liệu mô phỏng, không tuyên bố vận hành (invariant 5).

## 0. Vì sao và giới hạn

Dashboard hiện có 6 trang trong một app (`src/dashboard/app.py`): ba trang đọc gói nghiên cứu m16_1 (Bản đồ, Nút, Phát lại) có bộ lọc kịch bản/QC/rule, trang Về hệ thống trích kết luận nghiên cứu, trang Mô phỏng (m16_6) và trang Trực tiếp (m16_12) có nút bắt đầu, tốc độ, dừng lần chạy. Người vận hành chỉ cần biết: nút nào đang ở mức nào, số liệu nút đó ra sao, tin nào đã gửi, và giới hạn của hệ thống. Các thứ còn lại là công cụ của người phát triển.

| App | Cổng | Khởi động | Trang |
|---|---|---|---|
| **Vận hành** `src/dashboard/ops_app.py` (mới) | 8501 | `docker compose up -d --build` (mặc định) | Tổng quan · Theo dõi nút · Thông báo · Giới thiệu |
| **Dev** `src/dashboard/app.py` (đã có) | 8502 | `docker compose --profile dev up -d` | 6 trang hiện có, trang Trực tiếp đổi tên "Điều khiển mô phỏng" |

**Không làm:** không gộp hay sửa trang nghiên cứu (map, node, replay, about, simulate); không đổi QC, health, detector, ngưỡng, `fuse()`, `node_temporal_states`, `src/notify/`, `src/live/core.py`, `src/live/worker.py`, migration 001–005, các gói m16_1/m16_5/m16_7/m16_11. Không thêm R7 vào app vận hành (ngoài miền huấn luyện, như m16_12). Không có nút gạt dev trên app vận hành.

## 1. App vận hành (chỉ đọc cơ sở dữ liệu trực tiếp)

Bốn trang trong `src/dashboard/ops_views/`, đọc `Store` của m16_12 (`LEWS_LIVE_DB_URL` > `LEWS_DB_URL` > SQLite), không gọi hàm tính nào (không import `src.iot`, `src.temporal`, `src.fusion`, `src.live.core`, `sim_runner`), không ghi gì vào cơ sở dữ liệu. Tự làm mới mỗi 2 s (`st.fragment`).

- **Tổng quan** (`tong-quan`, mặc định): bản đồ tỉnh lsa2_8 (cùng nền, ranh giới huyện của trang Bản đồ m16_9/m16_11) có chấm cho mỗi nút đang có dữ liệu, tô theo mức ghép hiện tại; bảng nút (nút, lớp nhạy cảm, mức, thời điểm, tuổi gói cuối, sức khoẻ cảm biến, tin gần nhất); 5 tin gần nhất; trạng thái simulator/worker/cơ sở dữ liệu. Nút = lần chạy mới nhất của mỗi `node_id`. Vị trí chấm = vị trí nút m16_1 `MCC_S1` có cùng lớp nhạy cảm (`SITE_HIGH|MEDIUM|LOW`, lớp đọc từ raster 30 m), ghi rõ là vị trí minh hoạ theo lớp.
- **Theo dõi nút** (`theo-doi-nut`): chọn nút; ô mức hiện tại, độ ẩm 60 cm, mưa 72 h, gói nhận/mất, cảnh báo mất tín hiệu; đồ thị 60 cm + WSR, mưa 10 phút, R72 với vạch r = 80 mm, nghiêng, dải mức (cùng hình của trang Trực tiếp, chuyển sang `charts.live_figure` để hai app dùng chung).
- **Thông báo** (`thong-bao`): mọi `live_alert`, mới nhất trước; lọc theo nút và trạng thái; mặc định ẩn sự kiện `BACKFILL` (có ô hiện). Kênh, chế độ (dry-run/gửi thật), nội dung.
- **Giới thiệu** (`gioi-thieu`): chuỗi xử lý (gói → QC → health → WSR/W3 → ghép mức → tin), ý nghĩa 5 mức, quy tắc gửi (WARNING, cooldown 6 h), nguồn dữ liệu, giới hạn.

Mọi trang có banner: "Hệ thống thử nghiệm, chưa kiểm chứng ngoài thực địa. Dữ liệu từ nút mô phỏng (SIMULATED_SENSOR), mưa GPM 2017 (HISTORICAL_REMOTE_SENSING), phát theo đồng hồ tua nhanh. Mức và tin nhắn là thông báo thử nghiệm cho người vận hành, không phải cảnh báo chính thức." Ngoài banner và dòng nguồn này, giao diện vận hành không dùng chữ "mô phỏng"; thời điểm ghi là "thời điểm dữ liệu (giờ VN)".

## 2. App dev và khởi động

- `app.py`: trang Trực tiếp đổi tiêu đề thành "Điều khiển mô phỏng" (giữ `url_path` `truc-tiep` và file `views/live.py`); banner nói rõ "app dev". Các trang khác không đổi, nên m16_2/m16_8 vẫn đo đúng các trang cũ.
- `live_figure` chuyển từ `views/live.py` sang `charts.py` (không đổi hình).
- **Tự khởi chạy:** simulator nhận `--autostart PRESET[,PRESET]` và `--autostart-loop`. Khi dịch vụ khởi động: với mỗi preset, nếu không có lần chạy `REQUESTED|RUNNING` của preset đó thì yêu cầu một lần chạy (tham số, tốc độ, backfill của preset). Khi đang chạy, với `--autostart-loop`: lần chạy mới nhất của preset `FINISHED` thì yêu cầu lần mới; `STOPPED` hoặc `FAILED` thì không (người dev đã dừng). Lần chạy tự khởi `send_requested` = `LEWS_LIVE_AUTOSTART_SEND=1` (mặc định tắt; gửi thật vẫn cần đủ ba khoá của m16_12). Compose đặt `--autostart ${LEWS_LIVE_AUTOSTART:-DEMO_I6} --autostart-loop`. Không cần migration.
- `docker-compose.yml`: dịch vụ mới `ops` (app vận hành, `127.0.0.1:8501`); dịch vụ `dashboard` (app dev) chuyển sang `127.0.0.1:8502` và `profiles: [dev]`. `python -m src.live up` chạy app vận hành ở 8501, thêm `--dev` thì chạy cả app dev ở 8502.
- README, CLAUDE.md, `.env.example` (`LEWS_LIVE_AUTOSTART`, `LEWS_LIVE_AUTOSTART_SEND`).

## 3. Gate

| Gate | Điều kiện PASS | Ai chạy |
|---|---|---|
| G1 OPS_PAGES | App vận hành có đúng 4 trang ở trên; app dev có đúng 6 trang hiện có (url không đổi) | script (AppTest) |
| G2 PAGES_RENDER | Mỗi trang vận hành chạy không lỗi với (a) cơ sở dữ liệu rỗng (hiện hướng dẫn, không lỗi) và (b) sau một lần chạy DEMO_I6 và một FAULTS_I20 qua vòng trực tiếp (đồng hồ thử) | script |
| G3 READ_ONLY | File trong `ops_views/` và `ops_app.py` không import module tính toán liệt kê ở mục 1 và không gọi hàm ghi của `Store` (kiểm tra AST); số dòng mọi bảng live không đổi sau khi mở hết các trang | script |
| G4 VALUES_FROM_STORE | Mức, thời điểm của từng nút trên Tổng quan = dòng `live_state` cuối của lần chạy mới nhất của nút; bảng Thông báo = `live_alert` (số dòng, trạng thái) khi hiện cả BACKFILL | script |
| G5 HONEST_LABEL | Mỗi trang vận hành có banner với `SIMULATED_SENSOR`; không có từ cấm (`real-time`, `emergency`, `evacuat`, `báo động`, `sơ tán`, `khẩn cấp`); chữ "mô phỏng" chỉ xuất hiện trong banner và dòng nguồn | script |
| G6 AUTOSTART | Trên SQLite rỗng: khởi động → đúng 1 lần chạy DEMO_I6 `send_requested` false; bước tiếp không thêm; sau `FINISHED` với loop → thêm 1; sau `STOPPED` → không thêm khi đang chạy, thêm 1 khi khởi động lại dịch vụ | script |
| G7 NO_REGRESSION | Toàn bộ test hiện có đạt; gate m16_12 G1–G3 vẫn PASS; `git diff` trên các file trong "Không làm" rỗng | script |
| G8 ONE_COMMAND | Trên máy Quynh: `docker compose up -d --build` → 8501 mở Tổng quan có 1 nút đang chạy, 8502 không mở; `--profile dev` → 8502 mở app dev | Quynh, thủ công |

Kết luận: `M16_13_PASS` nếu G1–G8 PASS; `M16_13_PARTIAL` nếu G1–G7 PASS và G8 chưa chạy; `M16_13_FAIL` nếu một trong G1–G7 FAIL. Thời gian mở trang vận hành đo trên cloud để tham khảo (Playwright, trung vị), không là gate.

## 4. Sau khi merge

Chạy G8 trên máy Quynh, rồi m16_8 chạy lại trên `main` mới (đo các trang app dev như cũ). Video demo và ảnh chương 3 dùng app vận hành cho phần "hệ thống"; app dev chỉ xuất hiện ở phần kiểm thử. Câu được viết trong ĐATN: "Giao diện người vận hành tách khỏi công cụ phát triển; công cụ phát triển gồm điều khiển nút mô phỏng và các trang dữ liệu nghiên cứu." Không gọi app vận hành là hệ thống cảnh báo vận hành.
