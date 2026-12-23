# m17_2: chỗ lệch và chỗ phải đoán

Plan: `m17_2_lab_node_plan.md`. Kết quả: `artifacts/gates/m17_2_gate_result.json`. Không ngưỡng hay gate nào bị đổi; 0,3° và 20 s giữ như plan.

## Trạng thái ngày 2026-12-22

L1, L2, L3, L5 đạt, đo trên SQLite. L4 chờ kết quả m17_1 bước 10 vì cần build Docker. L6 chờ có nút thật. Nhãn hiện là `INCOMPLETE`: chưa được dùng câu nào trong mục "Câu được viết" của plan cho tới khi có `M17_2_REPLAY_ONLY` hoặc `M17_2_PASS`.

## D1. Ba file CSV

Ba file chưa có sẵn trong `backend/results/lab/`. Bản dùng để đo được chép từ thư mục Downloads: `landslide_sensor_data.csv` → run1, `landslide_sensor_data1.csv` → run2, `landslide_sensor_data1 (1).csv` → run3. Nhận ra bằng ngày giờ và số dòng (62, 89, 31), khớp bảng ở phụ lục B. SHA256 nằm trong plan và được script gate kiểm mỗi lần chạy.

## D2. Thêm vào cách chọn phiên (ở store, lõi giữ nguyên)

- Gói đã lưu được nhận ra thêm bằng `received_at`. Nếu không, khi bridge khởi động lại và gửi lại một gói từng tới trễ hơn 75 s, gói đó sẽ mở một phiên sai.
- Gói có `bootCount` mà trễ và sai thứ tự được xếp vào phiên cùng `bootCount` gần nhất, trong giới hạn 600 s.

Giới hạn còn lại: khi ESP32 gửi thẳng tới service (không qua bridge), `received_at` là giờ service nhận. Một gói gửi lại sau hơn 75 s mà không có `bootCount` vẫn có thể mở phiên sai.

## D3. Kiểm thêm ở service

Từ chối (400) số đếm vượt 32 bit, `receivedAt` không đọc được, `bootCount` không phải số nguyên, và `X-LEWS-Source` khác hai dạng trong plan.

## D4. Tin bật lên

Trên trang "Nút thật", tin bật lên của nút mô phỏng cũng bị tắt, cùng với `StatusBar`. Nếu để nguyên, mức WARNING của nút mô phỏng sẽ hiện ngay trên trang của nút thật (trái gate L5).

## D5. Cách đo L3

Bảng của `lab` được tạo trong một bản sao của `live.sqlite` có sẵn dữ liệu, để đếm sáu bảng `live_*` trước và sau khi phát lại trong cùng một CSDL, như trên PostgreSQL.

## D6. Số migration

Dùng 008. Plan m17_1 cũng dành 008 cho index nếu G5 trượt. Nếu bước 10 dùng số đó thì file của `lab` đổi thành 009 trước khi merge; chưa CSDL nào của stack áp file này.

## D7. Tin đã hiện sẵn khi chuyển trang (2026-12-23)

D4 chỉ chặn tin mới. Tin của nút mô phỏng đã bật lên trước khi chuyển sang `/nut-that` vẫn nằm lại vài giây, nên WARNING/DANGER còn thấy trên trang nút thật (trái L5). Test L5 trước đó không bắt được lỗi này, nên kết quả L5 ngày 22/12 trên `8827cfd` được thay bằng lần đo dưới đây.

Sửa ở lews-app `fd2be5a`: tắt mọi tin bật lên khi vào trang. Có thêm một test trong `LabPage.test.tsx`, đỏ khi chưa có bản sửa. L5 chạy lại trên `fd2be5a`: đạt, 122 test. Backend không đổi so với `8827cfd` nên L1, L2, L3 giữ kết quả cũ.

PR #15 của lews-app đã vào `main` trước khi có bản sửa, nên bản sửa nằm ở PR #16.

## Lưu ý cho L6

p95 lấy hiệu giữa giờ `server.js` nhận và giờ service lưu. Nếu hai chương trình chạy trên hai máy, lệch đồng hồ sẽ lẫn vào số đo: đồng bộ giờ trước khi đo, hoặc chạy cả hai trên một máy.
