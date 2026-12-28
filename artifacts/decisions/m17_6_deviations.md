# m17_6: chỗ lệch và chỗ phải đoán

Plan: `m17_6_lab_ai2_plan.md`. Kết quả: `artifacts/gates/m17_6_gate_result.json`. Mô hình, ngưỡng, bảng số ở mục 3 của plan và câu giới hạn trên trang không đổi.

## Trạng thái ngày 2026-12-28

B1–B4 đạt, nhãn là `M17_6_REPLAY_ONLY`. B5 chờ buổi đo với anh Nhật. Tất cả đo trên lews-app `743b076` (nhánh `m17_6_lab_ai2`, chưa merge), cây làm việc sạch.

| Gate | Kết quả | Số đo chính |
|---|---|---|
| B1 | đạt | Mọi số bằng mục 3 của plan: 415 gói, 214 / 193 / 8, macro-F1 mô phỏng 0,9975, 0/415 gói trong miền dữ liệu học |
| B2 | đạt | Nhãn từ `/ai2` bằng nhãn chấm trực tiếp ở 9/9 file |
| B3 | đạt | Cảnh báo giống hệt nhau khi bật và khi tắt AI2 ở 9/9 file |
| B4 | đạt | run8: 14 / 15 / 7 gói, 1 cảnh báo ở gói 8. Lệnh dừng `lab_ai2` mất 2,8 s, khi lệnh xong trang đã ghi AI2 chưa bật. Nút "Xác nhận" chạy. run6: 1 cảnh báo, gói 7. Bỏ profile: 5 trang cũ mở được, không lỗi trang |

B1–B4 cho thấy code chạy đúng. Chúng không cho thấy AI2 nhận ra đất sắp sụt (mục 3 của plan).

## D1. `/ai2` trả thêm `packet_seq` và `window_end_ms`

B5 ghép nhãn theo `packetSeq` và `windowEndMillis`, nhưng bản `f54593f` chỉ trả `ts_utc`, nên không ghép được. Đã thêm hai trường, có test.

## D2. `ask` chỉ nhận câu trả lời đủ trường

Bản `f54593f` chỉ kiểm số nhãn. Nếu câu trả lời thiếu `proba` hoặc có lớp lạ thì trang "Nút thật" sẽ lỗi, mất cả dải cảnh báo và nút xác nhận. Địa chỉ AI2 sai dạng cũng làm `/ai2` trả 500. Nay cả hai trường hợp được coi là AI2 tắt, có test.

## D3. Màu của Warning và Critical

Màu Critical ban đầu (`#542788`) trùng màu "WSR bật" ở biểu đồ nút mô phỏng, trái với quy tắc không dùng màu cảnh báo. Đổi Warning thành `#80CDC1`, Critical thành `#01665E`. Normal giữ nguyên.

## D4. README của lews-app

Thêm một đoạn: AI2 là gì, để file mô hình ở đâu, lệnh chạy khi không dùng Docker.

## D5. Cách chạy B4

- Tên project, volume, nhãn image và log gửi tin riêng, như m17_3 D3; cổng `db` là 55432. Đã xóa sau khi đo. Cơ sở dữ liệu vì vậy là dữ liệu mô phỏng mới nạp.
- Docker Hub trả lỗi 429, nên image nền `nginx:1.30.8-alpine` và `node:22.12.0-alpine3.21` lấy từ `mirror.gcr.io`. Các lớp của nginx giống hệt nền của `lews-web:m17_1`. Image node chưa được đối chiếu.
- "Không có profile" được đo bằng cách xóa `lab` và `lab_ai2` khỏi stack đang chạy, không phải bật lại từ đầu.
- B4 chạy bằng `experiments/m17/run_m17_6_docker.py` thay vì ghi tay, để đo lại được.

## D6. File đo

`run8_2512.csv` chép từ `landslideds_sensors_data5 1.csv` trong Downloads (tên có thêm " 1"), `run9_2512.csv` từ `landslideds_sensors_data6.csv`. SHA256 khớp với script.
