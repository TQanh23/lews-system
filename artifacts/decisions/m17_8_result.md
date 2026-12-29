# m17_8: kết quả gate, 29/12/2026

Nhãn **`M17_8_REPLAY_ONLY`**: L1 đến L6 đạt trên lews-app `821de64` (PR #37, #38), L7 đạt trên `e95c959` (thêm PR #39, chỉ đổi giao diện). Chưa thử với nút thật đang đo; việc đó làm chung buổi P7 của m17_7. Số đầy đủ: `artifacts/gates/m17_8_gate_result.json`. Chỗ lệch: `m17_8_deviations.md`.

Gate này cho thấy code làm đúng cách chia mức trong plan. Nó **không** cho thấy ba mức cảnh báo đúng tới đâu: các lần đo đều đã xem trước khi viết plan.

| Gate | Kết quả | Đã kiểm |
|---|---|---|
| L1 | đạt | 14 file, 15 phiên, 651 gói qua service với AI2 thật: hash chuỗi mức và số gói từng mức trùng `m17_8_levels.json`. Chạy lại `m17_8_levels.py` trên máy này cũng ra đúng file đó |
| L2 | đạt | Không xác nhận gì: mỗi phiên nhiều nhất một cảnh báo; 9 phiên có cảnh báo, 8 phiên lên Critical, đúng gói |
| L3 | đạt | AI2 tắt cả phiên: trùng dòng `ai2_off`, không gói nào Critical |
| L4 | đạt | Xác nhận dọc đường ở cả 15 phiên: 13 cảnh báo, đúng quy tắc mục 4 được viết lại độc lập trong script. Hỏng từng file hệ số, AI2 tắt sau Critical, gói cũ hơn 120 s, khởi động lại giữa chừng: đúng như plan |
| L5 | đạt | Kênh giả, có AI2: 8 tin Warning, 8 tin Critical; không AI2: 9 tin theo luật. Đúng nội dung, dài nhất 148 ký tự. Phát lại không gửi, khởi động lại không gửi lại |
| L6 | đạt | Bản sao CSDL đang dùng (2 cảnh báo cũ) từ 011 lên 012 và file SQLite do code cũ ghi: dữ liệu cũ không đổi, cảnh báo cũ là Warning |
| L7 | đạt | Docker, profile `lab`: trang đúng ở Normal, Warning, Critical, lúc về lại Normal sau Critical và lúc AI2 tắt, không lỗi console |

**Hai điều thấy khi xem trang ở lần chạy đầu.** Cả hai đúng luật tính mức trong plan, nhưng câu "Chưa thấy dấu hiệu" dễ gây hiểu sai. PR #39 đổi câu chữ (D6), không đổi luật:

- Mức có thể là Normal trong lúc luật nghiêng đang bật: góc đã đổi mà V4 chưa tới 0,5, và khi có p thì luật không quyết định mức. Trang nay ghi "Góc đang đổi nhanh, nhưng AI chưa báo có thể sạt". Trên 7 lần có mốc sạt rõ, cảnh báo đầu tiên vẫn tới sau luật nghiêng 0 đến 130 s (tính từ `m17_8_levels.json`; có từ m17_7, không do ba mức).
- Sau khi đất đã sạt và nằm yên, mức có thể về Normal dù góc vẫn lệch so với lúc đầu. Trang nay ghi "Chưa thấy dấu hiệu mới", kèm "Phiên này đã lên Critical lúc HH:MM:SS. Mức giảm không có nghĩa là đất đã trở lại như cũ.", cả sau khi xác nhận. Cảnh báo vẫn giữ Critical tới khi xác nhận.

**Giới hạn.** Critical không có nghĩa là chắc chắn sạt: nó tới trước lúc sạt 51 đến 120 s ở 5/7 lần có mốc rõ, và không lên ở 3 lần sạt nhỏ của run2. Normal không có nghĩa là an toàn. Chưa có lần đo nào có tưới mà cảm biến đứng yên.

**Chạy lại.** `experiments/live/m17_8/run_m17_8_gate.py`; cách chạy từng phần ghi ở đầu file.

Nút thật, bộ mô phỏng máng và AI2 là của Hoàng Khắc Anh Nhật.
