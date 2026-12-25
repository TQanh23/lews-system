# m17_4 plan: hiện hai lớp cảnh báo (sensor và LSA) tách riêng trên app vận hành

> **Đã thay bằng m17_5** (`m17_5_separate_alerts_plan.md`, cùng ngày): Quynh làm rõ là hai cảnh báo tách hẳn, không có mức ghép. Phần code của plan này được gỡ trước khi merge; giữ file làm hồ sơ.

Ngày 2026-12-25. Viết trước khi có code. Code ở `TQanh23/lews-app` (nhánh `claude/project-thread-yh9864`), plan và chỗ lệch ở repo này. Yêu cầu của Quynh: "2 lớp cảnh báo, 1 là từ sensor, 2 là lsa". Chỉ để chạy demo ĐATN.

## 1. Hiện trạng (lews-app main `0604d6b`)

`fuse()` đã ghép hai lớp từ m15_1, nhưng app React chỉ hiện rõ kết quả cuối:

| | Có trong CSDL | Hiện trên app |
|---|---|---|
| Lớp sensor (`live_state.temporal_class`: Low / Medium / High / UNKNOWN) | có | không; chỉ có dòng nhỏ "WSR bật/tắt, W3 bật/tắt" ở trang Theo dõi nút |
| Lớp LSA (`live_run.spatial_class`, lsa2_8) | có | cột "lớp nhạy cảm" và nền bản đồ |
| Mức ghép (`live_state.level`) | có | có, là thứ nổi nhất |
| Thông báo vì lớp nào | suy ra được từ `live_state` | không |

Hệ quả: nút ở lớp High luôn hiện ít nhất WATCH ("Cảnh giác") dù sensor không báo gì, và người xem không biết mức đó đến từ địa hình.

## 2. Quyết định

1. **Lớp 1, sensor:** trạng thái theo thời gian của nút, từ `temporal_class`. Tên hiện: Low "Bình thường", Medium "Độ ẩm vượt ngưỡng", High "Nghiêng bất thường", UNKNOWN "Sensor không đủ tin cậy".
2. **Lớp 2, LSA:** mức nhạy cảm của địa hình tại vị trí nút, từ `spatial_class`. Tên hiện: "Nhạy cảm cao / trung bình / thấp", kèm quy tắc chia lớp (10 % cao nhất, 10 đến 20 %, phần còn lại).
3. **Lớp LSA không tự phát cảnh báo.** Bản đồ lsa2_8 là tĩnh, và báo cáo lsa2_8 ghi bản đồ "must not be used for warning". Nó chỉ nâng hoặc hạ mức ghép khi đọc cùng sensor. Trang luôn gọi lớp 2 là "nhạy cảm", không gọi là "cảnh báo".
4. **Giữ nguyên** `fuse()`, ma trận 3 × 3, ngưỡng W1/W3/WSR, QC, luật thông báo, nội dung tin Zalo/SMS. Không có migration mới.
5. **Nút thật trong máng không đổi:** không gán lớp LSA (đất trong máng không có vị trí trên bản đồ). Muốn đổi thì Quynh quyết, bằng plan riêng.

## 3. Việc trong lews-app (một PR)

- **API (chỉ đọc):** `NodeState.temporal_class`; `Alert.spatial_class` và `Alert.temporal_class` (lớp sensor của đúng bin phát sinh sự kiện, tra theo khoá chính `(run_id, bin)`; null nếu bin chưa có dòng). Sinh lại `openapi.json` và `types.ts`.
- **Theo dõi nút:** một hàng ba ô "Lớp 1 · Sensor", "Lớp 2 · LSA", "Mức ghép", và một câu giải thích mức đến từ lớp nào.
- **Tổng quan:** bảng nút có cột sensor, LSA, mức ghép; chú thích của chấm trên bản đồ có đủ hai lớp.
- **Thông báo:** hai cột sensor và LSA tại lúc phát sinh.
- App Streamlit cũ (`lews_ui`) không sửa.

## 4. Kiểm tra

| Mã | Đạt khi |
|---|---|
| T1 KHỚP MỨC | Mọi sự kiện RAISE/ESCALATE của `DEMO_I6` và `FAULTS_I20`: ghép `spatial_class` và `temporal_class` mà API trả về bằng `DECISION_TABLE` cho đúng `level` của sự kiện |
| T2 KHỚP CSDL | `temporal_class` của `/api/nodes` bằng `live_state` (thêm vào phép so G1 của m17_1) |
| T3 GIAO DIỆN | Vitest: đủ hai lớp ở ba trang; nút lớp High, sensor Low hiện câu "chỉ do địa hình"; sensor UNKNOWN không hiện "Bình thường" |
| T4 KHÔNG ĐỔI LÕI | `git diff` không chạm `lews/{fusion,temporal,iot,engine,live,notify,lab,ai,db}` và `db/migrations` |
| T5 | Toàn bộ test cũ, lint, build đạt |

Thời gian trả lời của `/api/alerts` (G5 của m17_1) phải đo lại trên máy Quynh trước khi trích số cũ, vì endpoint có thêm một truy vấn.
