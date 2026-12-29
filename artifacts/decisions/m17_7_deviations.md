# m17_7: chỗ lệch so với plan

Plan: `m17_7_ai_primary_plan.md`, nút thật: `m17_7_plan_amendment_A2.md`. Kết quả: `m17_7_result.md`. Mô hình, hệ số, đặc trưng, τ, ngưỡng 0,3°, κ và r không đổi. Riêng P3 được hiểu rộng hơn plan: "giờ bị tắt" gồm mọi giờ nằm trong lần hỏi bị hỏng (56 giờ thay vì 50, xem D6).

- **D1. `lab_forecast` có thêm cột `reason`.** Ghi vì sao một gói dùng luật (`WARMUP`, `GAP`, `AI2_OFF`, `AI2_FILE`, `MODEL`), để trang nói được lý do.
- **D2. `HYD_AI_2025` không có chấm trên bản đồ.** Đây là cột đất HYDRUS, không gắn với tọa độ nào, nên `spatial_class` để trống.
- **D3. Dịch vụ AI không trả trường `role` nữa.** Trước đây trường này luôn là "chạy song song". Nay bên gọi tự quyết theo miền dữ liệu.
- **D4. 5 ô đầu của lần chạy mang `WSR_FALLBACK`.** Giờ đầu tiên chưa đủ số đo nên chưa có điểm AI. `ai_p` so với sai số 1e−12 vì rừng ngẫu nhiên cộng cây theo nhiều luồng; các cột khác so từng bit.
- **D5. Tra tên máy trong Docker mất 4 giây khi `ai` tắt.** Giới hạn 2 giây của plan không tính bước này. Sửa bằng tên `lews-ai.internal` (tra hỏng mất 0,01 giây), cách `lab` và `lab_ai2` đã dùng. Phát hiện lúc chạy P6: độ trễ trung vị khi `ai` tắt giảm từ 7,2 còn 2,8 giây (lần đo đầu máy đang chạy thêm việc khác).
- **D6. Khi AI tắt, số giờ dùng luật nhiều hơn số giờ tắt.** Worker hỏi nhiều giờ trong một lần, lần đó hỏng thì cả nhóm dùng luật (P3: tắt giờ 1050–1099, luật quyết định giờ 1046–1101). Trong Docker còn cộng thời gian `ai` nạp lại mô hình, khoảng 10 giây thật, tức hơn 10 giờ mô phỏng.
- **D7. P5 chạy trên 14 file, plan yêu cầu 10.** Thêm 4 file còn lại của ngày 28/12.
- **D8. P5 có phần AI2 treo và mất gói chỉ thử với AI2 giả.** Hai ca này nằm trong `tests/lab/test_forecast.py` của lews-app.
- **D9. Câu "mưa năm 2017" trên trang đổi thành "các năm trước".** Nút AI phát lại năm 2025.
