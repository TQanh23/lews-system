# m17_2: chỗ lệch và chỗ phải đoán

Plan: `m17_2_lab_node_plan.md`. Kết quả: `artifacts/gates/m17_2_gate_result.json`. Không ngưỡng hay gate nào bị đổi; 0,3° và 20 s giữ như plan.

## Trạng thái ngày 2026-12-23

L1–L5 đạt, nhãn là `M17_2_REPLAY_ONLY`. L6 chờ có nút thật. L1, L2, L3 đo trên `8827cfd`, L5 trên `fd2be5a`, L4 trên `720694d`; từ `8827cfd` tới `720694d` không file nào trong `backend/` đổi.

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

## D8. L4 đo hai lần, và một lỗi tên máy

Lần 1 (lews-app `2fd46cc`) đạt theo đúng câu chữ của gate, nhưng trang "Nút thật" mất 21,5 s mới báo "chưa bật". Khi service `lab` tắt, Docker hỏi tên trần `lab` ra DNS của máy chủ, và hậu tố tìm kiếm của mạng đã biến nó thành một máy khác; nginx chờ máy đó. `lab_bridge` dùng cùng tên nên cũng có thể gửi gói nhầm chỗ.

Sửa ở lews-app `720694d` (PR #17): service có thêm tên `lews-lab.internal`, nginx và `lab_bridge` gọi tên này. Sau khi sửa: nginx trả 502 sau 0,02 s, trang báo "chưa bật" sau 1,7 s. Lần 2 trên bản này đạt và là kết quả trong file gate. Gate không có ngưỡng thời gian cho dòng chữ này và không được thêm sau khi đo.

Kiểm thêm ngoài gate, trên Docker: bật `lab` thì trang tự chuyển sang "chưa nhận gói tin nào", POST qua nginx bị chặn (403), container `lab_bridge` gọi được service. Chưa phát lại CSV vào PostgreSQL của stack.

## D9. Chạy lại G3, G4 và thời gian tải trang của m17_1

Theo mục "Không sửa" của plan. Cả ba đạt:

- G3 (`720694d`, `artifacts/results/m17_2/g3_after_merge.json`): volume mới, đủ điều kiện sau 92,5 s (ngưỡng 180 s), có nút qua nginx sau 88,6 s (ngưỡng 120 s). Chạy dưới tên project riêng để không đụng volume đang dùng; image lấy từ bộ đệm build nên thời gian này không gồm việc tải và cài thư viện. Số đo này bổ sung cho D14 của m17_1.
- G4 và tải trang (`2fd46cc`, `artifacts/results/m17_2/g4_g5_pages_after_merge.json`): cả 5 trang đúng nhãn; dữ liệu đầu tiên hiện sau nhiều nhất 0,39 s (trung vị, ngưỡng 3 s); JS gzip 314 KB (ngưỡng 450). Script chạy với `--dry` vì stack mới bật 2 phút, nên phần API trong file này không phải kết quả gate G5. CSDL giữ nguyên dữ liệu của các lần chạy trước.

## Lưu ý cho L6

p95 lấy hiệu giữa giờ `server.js` nhận và giờ service lưu. Nếu hai chương trình chạy trên hai máy, lệch đồng hồ sẽ lẫn vào số đo: đồng bộ giờ trước khi đo, hoặc chạy cả hai trên một máy.
