# m17_8: chỗ lệch so với plan

Plan: `m17_8_three_levels_plan.md`. Kết quả: `m17_8_result.md`. Mô hình, hệ số, ngưỡng 0,5, 0,3°, 20 s và 120 s không đổi.

- **D1. L7 chạy trên một project Docker riêng.** Cùng `docker-compose.yml` và profile `lab`, nhưng tên, cổng, image và CSDL riêng, để không chạm vào stack và CSDL đang dùng trên máy Quynh. Stack đang dùng chưa lên bản m17_8.
- **D2. Ảnh L7 không vào git.** Ảnh có đồ thị số đo thật của Anh Nhật. File gate chỉ giữ SHA256; ảnh nằm trong `backend/results/lab/m17_8_shots/` trên máy Quynh.
- **D3. Trang có câu riêng cho cảnh báo mở thẳng ở Critical** ("đất trong máng đã dịch nhiều"). Plan chỉ nêu nội dung tin nhắn. Câu "AI đoán có thể sạt trong 2 phút tới" không dùng được ở đây, vì V4 có thể chưa báo.
- **D4. Phiên phát lại đã xong được xử lý như mất kết nối.** Trang hiện "Đã phát xong" và ghi mức của lần đo cuối không phải mức hiện tại.
- **D5. Ở L5, "service dừng giữa chừng" được dựng lại** bằng cách đặt trạng thái tin về `PENDING` rồi mở lại service, không tắt tiến trình đúng lúc đang gửi.
- **D6. Câu nghĩa của Normal ở mục 1 của plan đổi trong hai trường hợp** (lews-app PR #39, sau lần chạy gate đầu). Khi luật nghiêng đang bật, trang ghi "Góc đang đổi nhanh, nhưng AI chưa báo có thể sạt". Khi phiên đã từng lên mức cao hơn, trang ghi "Chưa thấy dấu hiệu mới" và nhắc phiên đã lên mức nào, lúc nào. Vạch màu ở hai trường hợp này là xám. Luật tính mức không đổi, nên chỉ L7 được chạy lại.
