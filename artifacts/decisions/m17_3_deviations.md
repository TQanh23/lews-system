# m17_3: chỗ lệch và chỗ phải đoán

Plan: `m17_3_lab_alert_plan.md`. Kết quả: `artifacts/gates/m17_3_gate_result.json`. Không ngưỡng hay gate nào bị đổi; 0,3° và 20 s giữ như m17_2.

## Trạng thái ngày 2026-12-24

A1–A5 đạt, nhãn là `M17_3_REPLAY_ONLY`. A6 chờ buổi đo với nút thật. Tất cả đo trên lews-app `89ff9f5` (nhánh `m17_3_lab_alert`, PR #18, chưa merge), cây làm việc sạch.

| Gate | Kết quả | Số đo chính |
|---|---|---|
| A1 | đạt | 7/7 file đúng bảng, mỗi phiên nhiều nhất 1 cảnh báo: run1 không có; run2 gói 52, 15:51:52,2 (0,322°); run3 gói 13, 16:28:56,6 (0,584°); run4 gói 10, 17:01:43,6 (0,363°); run5 gói 17, 17:26:30,9 (0,308°); run6 gói 7, 14:44:59,0 (0,522°); run7 gói 7, 15:20:16,8 (0,436°) |
| A2 | đạt | Góc cuối 3,73°, đổi 0,051° trong 20 s, trang ghi "Đứng yên", dải đỏ vẫn còn; bấm xác nhận thì mất sau 0,10 s; phát lần hai có cảnh báo mới. Các lệnh ghi khác qua nginx: 403 |
| A3 | đạt | Gói mới nhất cũ 8862 s: lưu 35/35 gói, 0 cảnh báo, 0 tin. Đối chứng (D2): 1 cảnh báo ở gói 7, 1 tin thử |
| A4 | đạt | `dry_run`: trực tiếp 1 cảnh báo và 1 dòng tin, phát lại 0 tin. Thiếu một khóa: cổng SMS giả nhận 0 yêu cầu |
| A5 | đạt | Sáu bảng `live_*` không đổi (12 750 gói, 15 782 trạng thái, 18 thông báo); 19 test kiến trúc đạt; không file cấm nào đổi. Tắt `lab`: 10 service và 5 trang cũ chạy, không trang nào gọi `/lab-api` |

A1–A5 cho thấy code chạy đúng luật trên dữ liệu đã đo. Chúng không cho thấy luật phân biệt được trượt với không trượt: 6 trong 7 lần đo đều có trượt hoặc sụt, và lần không trượt duy nhất (run1) có đáy phẳng. Chưa có lần nào tưới ở 40° mà không trượt.

## D1. Bốn CSV mới

run4–run7 được chép từ thư mục Downloads vào `backend/results/lab/` (gitignored): `landslide_sensors_data2.csv` → run4, `landslideds_sensors_data3.csv` → run5, `landslideds_sensors_data3 1.csv` → run6, `landslideds_sensors_data4.csv` → run7. Hai file có tên gần giống nhau (`data3` và `data3 1`) là hai lần đo khác nhau. SHA256 nằm trong plan và được script kiểm mỗi lần chạy.

## D2. Phép đối chứng thêm vào A3

Kết quả "0 cảnh báo" cũng xảy ra nếu bridge hỏng. Script vì vậy chạy thêm một lượt: cùng các gói run7 nhưng dời giờ nhận về hiện tại (gói 7 vừa nhận 60 s trước). Lượt này phải có đúng một cảnh báo ở gói 7 và một dòng tin thử. Đối chứng chỉ làm gate chặt hơn.

## D3. Stack Docker riêng cho A2 và A5

Migration 009 chưa merge. Nếu áp nó vào volume đang dùng của lews-app rồi file SQL bị sửa khi review, SHA256 lệch và stack sẽ không lên được. Gate Docker vì vậy chạy dưới tên project, volume và nhãn image riêng, rồi được xóa. Compose của nhánh giữ nguyên, chỉ thêm nhãn image và cổng `db` của máy này. Riêng nhãn `lews-ai:sys_split2` bị build lại từ nhánh này (mã `lews.ai` không đổi); lần `up --build` sau trên `main` sẽ thay nó.

Volume mới nên phần này chạy với dữ liệu mô phỏng vừa nạp, không phải dữ liệu cũ của stack.

## D4. Thêm vào mã mẫu của đề bài

- **Test không gửi tin thật:** `backend/tests/lab/conftest.py` bỏ hai khóa gửi khỏi môi trường. Các gói bịa trong test có bật cảnh báo, nên nếu máy đang đặt cả hai khóa thì pytest đã có thể gửi SMS thật.
- **`LEWS_LAB_DB_URL` để trống trong compose:** service `lab` nay đọc `.env`, mà biến này trong `.env` dành cho lúc chạy không Docker.
- **Laptop không có mạng:** trang vẫn hỏi service và gửi được xác nhận khi trình duyệt báo mất mạng, vì service có thể chạy trên cùng máy.
- Thêm phần cảnh báo và xác nhận vào test PostgreSQL có sẵn (chạy trong CI).

## D5. Chỗ phải đoán

- **"Mất tín hiệu từ nút":** hiện khi service không trả lời, hoặc khi phiên LoRa mới nhất ở trạng thái mất kết nối và đang có cảnh báo trực tiếp. Phiên người xem đang chọn không ảnh hưởng. Phát lại xong không tính là mất tín hiệu.
- **Vị trí:** dải đỏ nằm trên tiêu đề trang, dưới banner chung. Bảng "Cảnh báo" gồm mọi phiên, mới nhất trước, tối đa 50 dòng.
- **Câu khi xác nhận lỗi:** "Chưa xác nhận được, cảnh báo vẫn còn. Bấm lại để thử."
- **Nút âm báo:** bật rồi thì đổi thành "Tắt âm báo". Tải lại trang thì phải bấm bật lại.

## Giới hạn đã biết

- **Âm báo:** gate xác nhận trình duyệt đã phát (WebAudio ở trạng thái `running`, bật và dừng đúng lúc). Chưa có ai nghe thử qua loa.
- **Tab bị ẩn:** Chrome có thể giảm nhịp của tab ẩn quá 5 phút xuống mỗi phút một lần hỏi, nên âm báo có thể trễ. Khi đo A6, giữ tab hiện trên màn hình.
- **Không có đăng nhập:** ai mở được trang đều xác nhận được. Cổng vẫn chỉ mở ở 127.0.0.1.
- **Danh sách 50 cảnh báo:** một cảnh báo chưa xác nhận sẽ rơi khỏi dải đỏ nếu có hơn 50 cảnh báo mới hơn nó.
- **Khoảng cách từ lúc tưới tới lúc báo:** xem D6.

## D6. Bổ sung ngày 2026-12-24, sau khi ba PR đã merge

Không số đo gate hay ngưỡng nào đổi.

**Giờ mở nước.** Bản trước của file này ghi rằng không lần đo nào có giờ mở nước. Quynh, người chạy thí nghiệm, sau đó xác nhận ở cả 5 lần đo đáy 40° nước bật đúng lúc bắt đầu quay video. Lấy giờ bắt đầu video làm giờ mở nước:

| Lần đo | Mở nước | Cảnh báo đầu tiên | Cách nhau |
|---|---|---|---|
| run3 | 16:28:29 | 16:28:56 | 27 s |
| run4 | 17:01:23 | 17:01:43 | 20 s |
| run5 | 17:25:46 | 17:26:30 | 44 s |
| run6 | 14:44:24 | 14:44:58 | 34 s |
| run7 | 15:19:56 | 15:20:16 | 20 s |

- Khoảng cách là 20–44 s, sai số vài giây vì giờ mở nước lấy theo điện thoại, giờ báo lấy theo log.
- run4 kém chắc hơn: độ rung vượt 0,01 g từ 17:01:03, tức 20 s trước giờ mở nước đã xác nhận. Chưa rõ vì sao.
- Độ rung (`dynamic_rms_g` ≥ 0,01) vì vậy không dùng để suy giờ mở nước.
- Cảnh báo bật ngay sau khi tưới ở cả 5 lần, nên càng cần lần đối chứng tưới mà không trượt (mục 5, bước 6 của plan).

**Câu dùng trong ĐATN.** Plan không chép phần này của đề bài:

- Được, khi A6 đạt: "Nút cảm biến thật trong máng gửi số đo về server; hệ thống bật cảnh báo thử nghiệm khi góc nghiêng đổi ít nhất 0,3° trong 20 s và giữ tới khi người trực xác nhận."
- Phải viết kèm: "Ở cả 5 lần đo với đáy 40°, cảnh báo đầu tiên bật 20–44 s sau khi bắt đầu tưới. Chưa có đối chứng tưới mà không trượt, nên chưa kết luận được cảnh báo do đất trượt hay do nước tưới." Có kết quả đối chứng thì sửa theo kết quả đó.
- Không được: "dự báo sạt lở", "cảnh báo sớm N phút", "đã kiểm chứng thực địa".

**Kiểm thêm với `server.js` thật, ngoài gate.** A3 dùng server thay thế. Khi review, cùng tình huống được chạy trên Linux với `server.js` `891528c`, MongoDB 9.0.9, và mã `lews.lab` của `89ff9f5` trên SQLite. Gói do chương trình gửi thay nút, cách nhau 10 s như thật:

| Tình huống | `server.js` nguyên bản | Đã sửa theo mục 5 của plan |
|---|---|---|
| MongoDB đang có 35 gói run7 cũ, rồi bật bridge | 35 gói, 0 cảnh báo | 35 gói, 0 cảnh báo |
| Nút bật lại, gửi 13 gói đầu của run6 | bỏ cả 13 gói, **0 cảnh báo** | nhận 13 gói, 1 cảnh báo ở gói 7, 1 tin thử |
| Gửi lại gói 7 | báo trùng | báo trùng |
| Bridge dừng 30 s giữa lúc trượt | không áp dụng | không mất gói, không báo lặp |

Vì vậy phải sửa `server.js` (hoặc dùng CSDL mới cho mỗi lần bật nút) trước A6.

**SMS khi không dùng Docker.** `lews.lab` đọc `LEWS_LAB_CHANNEL`, `LEWS_NOTIFY_SEND` và khóa của cổng tin từ biến môi trường, không tự đọc `.env`. Docker nạp `.env` nên chạy đúng như README. Chạy `python -m lews.lab serve` trực tiếp thì phải tự đặt các biến đó.
