# m17_7: kết quả gate, 29/12/2026

Nhãn **`M17_7_REPLAY_ONLY`**: P1–P6 đạt, P7 chưa chạy vì cần nút thật và một lần đo có tưới. Số đầy đủ: `artifacts/gates/m17_7_gate_result.json`. Chỗ lệch: `m17_7_deviations.md`.

Kết quả này cho thấy luồng cảm biến → AI → mức → tin thử chạy được từ đầu tới cuối, và hệ thống vẫn báo khi AI hỏng. Nó **không** cho thấy AI dự báo tốt tới đâu: P2, P3 và P5 kiểm code trên số đã biết trước.

| Gate | Kết quả | Số đo chính |
|---|---|---|
| P1 | đạt | SHA256 của R7, `ai_node.parquet` và file hệ số máng khớp. p chạy trực tiếp lệch p chấm một lần nhiều nhất 1,4e−17 |
| P2 | đạt | 7 659 `NORMAL`, 837 `NODE_DEGRADED`, 144 `WARNING`. Lần báo đầu sau 25/9: 29/9/2025 05:50 UTC |
| P3 | đạt | Tắt AI cả lần chạy: 7 424 / 837 / 379, bằng WSR ở cả 8 640 ô. Tắt rồi bật: chỉ các giờ hỏi hỏng dùng luật, không giờ nào chấm hai lần, không tin nào gửi hai lần |
| P4 | đạt | `DEMO_I6` (8 640 ô, 5 tin thử) và `NOW_REPLAY2017` (4 332 ô, 1 lần báo) giống hệt lews-app trước m17_7 (`2bd229a`) |
| P5 | đạt | 14 file đo, 651 gói: nguồn trùng ở mọi gói, p lệch nhiều nhất 2,2e−16. Tắt AI2, tắt giữa chừng và `forecast: rule` đều đúng như A2 mục 5 |
| P6 | đạt | Docker: báo 29/9 05:50 UTC, 4 tin thử đều có chữ mô phỏng. Dừng `ai`: 162 ô dùng luật dự phòng, không thiếu ô nào, `DEMO_I6` vẫn ghi đều, bật lại thì về AI. Độ trễ từ gói cuối giờ tới lúc ghi mức: trung vị 2,9 giây, p95 4,1 giây khi có AI; 2,8 và 3,9 giây khi AI tắt (đồng hồ 1 giờ mô phỏng mỗi giây) |

**Nút thật.** Dự báo chính trên nút thật là hồi quy logistic nhận 5 đặc trưng nghiêng, rung và xác suất từ mô hình của Hoàng Khắc Anh Nhật, học từ 8 lần đo có tăng cường. Bỏ từng lần đo: bắt 6/7 lần sạt, báo quá sớm hoặc sai 3/8 lần khi chấm đúng 2 phút. Luật nghiêng: 7/7 và 4/8. AI2 và tăng cường không cải thiện so với mô hình 5 đặc trưng.

**Chạy lại.** `experiments/live/m17_7/run_m17_7_gate.py` (P1–P5 khoảng 8 phút; P6 cần làm demo Docker trước, các bước ghi ở đầu file). Ảnh trang nút khi AI báo và khi dùng luật dự phòng: `artifacts/results/m17_7/shots/`.

Code: lews-app PR #28, #34, #35.
