# m17_1 report: giao diện React và API chỉ đọc cho lews-app

Ngày 2026-12-23. Plan `artifacts/decisions/m17_1_fe_be_plan.md`, lệch `artifacts/decisions/m17_1_deviations.md`. Bản được đo: lews-app `2747d72`. Trạng thái: **PASS**. Prototype thử nghiệm chạy trên dữ liệu mô phỏng, không phải hệ thống cảnh báo chính thức.

## Gate

| Gate | Kết quả | Ghi chú |
|---|---|---|
| G1a API = 8501 (fixture) | PASS | nằm trong pytest của G2 |
| G1b giao diện 8088 = 8501 (stack) | PASS | 20 phép so, 0 khác biệt; stack chạy liền 2.076 giờ rồi dừng simulator và worker; dữ liệu không đổi trong lúc đọc |
| G2 test | PASS | Windows 376 đạt, 0 trượt, 67 bỏ qua (`7c57e01`); CI Linux đạt trên `2747d72` |
| G3 compose | PASS | ghi nhận ở bước 8 (`bbcac43`), không đo lại trên `2747d72` |
| G4 nhãn | PASS | đạt ở lần 2 (D7); lặp lại sau 2 giờ cũng đạt trên cả 5 trang |
| G5 tốc độ | PASS | stack chạy liền 2.049 giờ |

## G5

200 lần gọi tuần tự mỗi endpoint (ms):

| Endpoint | p50 | p95 | Ngưỡng p95 |
|---|---|---|---|
| `/api/status` | 27.4 | 33.3 | 200 |
| `/api/nodes` | 17.0 | 21.6 | 200 |
| `/api/alerts?limit=50` | 10.5 | 12.1 | 200 |
| `/api/nodes/YB_NOW_I6/states?days=14` | 41.6 | 53.0 | 500 |
| `/api/nodes/YB_NOW_I6/states?days=60` | 91.8 | 156.7 | 1000 |

5 lần tải mỗi trang, bộ nhớ đệm trống, trung vị (ms); ngưỡng 1 500 và 3 000:

| Trang | DOMContentLoaded | Dữ liệu đầu tiên |
|---|---|---|
| `/tong-quan` | 139 | 348 |
| `/theo-doi-nut` | 146 | 322 |
| `/ban-do` | 141 | 370 |
| `/thong-bao` | 140 | 313 |
| `/gioi-thieu` | 141 | 294 |

JS gzip 312.0 KB (ngưỡng 450). RAM trống 4823 MB trước và 4744 MB sau khi đo.

G5 đạt nên không thêm migration index và không rút gọn đồ thị 60 ngày.

## Giới hạn

- G1b so hai nút. Lúc đó không nút nào mất tín hiệu, WSR và W3 đều tắt, và CSDL không có tin lịch sử (`BACKFILL`). Phần tin lịch sử được kiểm trên CSDL test (D11).
- "Thông báo gần nhất" ở Tổng quan khác nhau giữa hai app (D8). Bảng này nằm ngoài danh sách trường của gate.
- G5 đo trên một máy, một người dùng, gọi tuần tự; không nói gì về tải nhiều người dùng.
