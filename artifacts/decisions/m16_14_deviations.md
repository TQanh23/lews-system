# m16_14 deviations

Plan: `artifacts/decisions/m16_14_plan.md` (commit `8db6a81`). Mỗi mục ghi trước khi chạy gate chính thức.

**D1 (17/12, khi viết code, trước mọi gate).** G4 với service trả 500 hoặc quá chậm dùng bước đồng hồ thử lớn hơn (`step_bins` 200–800 bin thay vì 20–400) để chạy nhanh hơn: mỗi bước `ai_shadow` chờ hết timeout 0,5 s. So sánh vẫn là `live_state`/`live_alert` của lần chạy đó với lần chạy không có AI (bước 20–400). Chuỗi cảnh báo không phụ thuộc cách cắt bước (m16_12 G1: mọi tiền tố bằng batch), nên phép so sánh vẫn đúng nghĩa; nếu khác thì đó là lỗi thật.

**D2 (17/12, khi viết code).** `hourly_rain` của `src/ai/features.py`: một bin mưa thiếu làm giờ đó NaN và R72 của mọi cửa sổ chứa giờ đó NaN (thay vì cộng dồn NaN tới hết chuỗi). m14_7 không có mưa thiếu, nên ở chỗ có dữ liệu hai cách cho cùng kết quả (test `test_hourly_rain_is_m14_7_r72`); `rain_24h` trong `node_features` giữ nguyên cách m14_5 để G3 so từng bit.

**D3 (17/12).** G7: danh sách file bảo vệ là hợp của danh sách m16_12, m16_13 và các file plan mục 0 nói không sửa (`src/live/store.py`, `src/live/simulator.py`, app vận hành, `artifacts/results/m14_7`, `m14_8`), chặt hơn plan. Thêm cờ `--known-failing` như m16_13 D8: test đã fail sẵn trên `main` ở máy chạy được liệt kê trong kết quả và không làm G7 FAIL; test khác fail thì G7 FAIL.

**D4 (17/12, trước gate chính thức).** Trong lúc PR #9 mở, `main` nhận PR #7 (m16_13 A1, sửa `src/live/store.py` và app vận hành) và PR #8 (test kiến trúc); nhánh m16_14 đã merge `main`. `git diff BASE HEAD` vì vậy thấy các file bảo vệ đổi bởi PR khác. G7 chỉ xét file của các commit m16_14 (tiêu đề bắt đầu bằng `m16_14`, không tính commit merge) trong `BASE..HEAD`, như m16_13 A1-D3. Kiểm tra m16_12 live = batch và toàn bộ pytest vẫn chạy trên HEAD.
