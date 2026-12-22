# m17_2 plan: nối nút cảm biến thật của Anh Nhật vào lews-app

Ngày 2026-12-22. Viết trước khi có code. Code ở `TQanh23/lews-app`, plan và kết quả gate ở repo này. Chỉ để chạy demo ĐATN, không cho triển khai thực địa. Mục 1 là nội dung được duyệt; phụ lục chép lại các phần khác của đề bài mà mục 1 dẫn tới.

## 1. Plan

### Việc cần đạt
Gói tin của nút thật đi vào lews-app, hiện trên một trang riêng của app React (cổng 8088). Khi không có phần cứng, phát lại CSV đã đo qua đúng đường đó.

### Kiến trúc
```
nút ESP32 ─LoRa─> ESP32 nhận ─Wi-Fi─> server.js của Anh Nhật ─┐
                                                            bridge (hỏi mỗi 2 s) ─> POST /api/sensor ─> service lab (8700) ─> lab_session, lab_packet
CSV đã đo ─────────────────────────────────────────────────> replay ─┘                                         └─ GET /lab-api/* ─> trang "Nút thật"
```
- **Service riêng `lews.lab`** (FastAPI, cổng 8700), bảng riêng, tắt được. `api`, `worker`, `simulator` không đổi.
- **Mặc định dùng `bridge`**: đọc `GET /api/sensor/history` của `server.js`. Không phải nạp lại firmware, MongoDB của Anh Nhật vẫn chạy như cũ.
- **Cách phụ:** ESP32 nhận gửi thẳng tới service, vì `POST /api/sensor` nhận đúng JSON của `server.js`. Cách này phải đổi `serverUrl` rồi nạp lại nút nhận, và mở cổng ra mạng LAN.

### Quyết định
1. **Nhãn nguồn:** `provenance = PHYSICAL_SENSOR_LAB`; `transmission = RADIO` khi nhận trực tiếp hoặc qua bridge, `SIMULATED_REPLAY` khi phát lại CSV. Nút là của Anh Nhật, ghi công trên trang và trong ĐATN.
2. **Độ ẩm:** dùng hiệu chỉnh hai điểm của Anh Nhật, `100 × (2377 − ADC) / (2377 − 1620)`, cắt về 0–100 %. Công thức suy từ ba file CSV (182 gói, lệch tối đa 0,0001 điểm %), chưa thấy trong code trên GitHub, cần Anh Nhật xác nhận. Đây là độ ẩm **tương đối**, không phải độ ẩm thể tích.
3. **Không dùng các mức NORMAL…DANGER.** WSR cần mưa 72 giờ, máng không có số đo mưa, một lần đo chỉ dài vài phút. Không dùng R7, không ghép LSA.
4. **Luật hiển thị:** độ nghiêng đổi ít nhất 0,3° trong 20 s thì trang ghi "Đang dịch chuyển nhanh". Đây là trạng thái hiển thị, không gửi tin, không phải mức cảnh báo.
5. **Không chạy QC của m12_1 trên nút này.** Giới hạn tốc độ thay đổi của nó đặt cho chu kỳ 10 phút. Tính ở chu kỳ 10 s thì nó đánh dấu OUTLIER cho 17/31 gói nghiêng của lần đo 40°, tức loại đúng tín hiệu trượt. Ở đây chỉ kiểm khoảng giá trị, gói trùng và gói mất.
6. **Bỏ cột áp lực nước lỗ rỗng của AI** (`predictedPorePressureKpa`): không lưu, không hiện. Trong lần đo 40° nó nằm trong 3,74–3,81 kPa suốt cả lần, và giảm khi đất ướt hơn.

### Bằng chứng của luật 0,3°/20 s
| Lần đo | Kết quả | Vai trò |
|---|---|---|
| 21/12, đáy phẳng, không trượt | 0 lần bật; lớn nhất 0,156° | dùng khi chọn ngưỡng |
| 22/12 15:44, trượt ghi tay lúc 15:51, 15:53, 15:56 | bật ở 15:51:52 và 15:56:32; **bỏ sót** 15:53 | dùng khi chọn ngưỡng |
| 22/12 16:26, đáy 40° | bật từ 16:28:56; vết nứt đầu tiên trên video khoảng 16:29:59 (±10 s) | ngoài mẫu, **chỉ một lần đo** |

Giờ ở lần thứ ba dựa trên giả định video bắt đầu 16:28:29. Lần không trượt và hai lần có trượt khác cách dựng hộp, nên bảng này không chứng minh được luật phân biệt trượt với không trượt.

### Gate
| Gate | Đạt khi |
|---|---|
| L1 PHÁT LẠI | Phát ba CSV qua HTTP thật, kết quả đúng bảng số ở mục 6 |
| L2 TRÙNG VÀ TRỄ | Gửi lại đúng dữ liệu cũ: 0 dòng mới. Gói tới trễ, sai thứ tự (lần 21/12: gói 19 tới sau gói 23) vẫn vào đúng phiên |
| L3 TÁCH BIỆT | Không gói nào import `lews.lab`; `lews.lab` chỉ import `lews.db.migrate`; trước và sau khi phát lại, số dòng 6 bảng `live_*` không đổi; `git diff --stat origin/main` không chạm các thư mục cấm ở mục 0 |
| L4 TẮT ĐƯỢC | Không bật service lab: `docker compose up` như cũ, 5 trang cũ chạy bình thường, trang mới báo "chưa bật" |
| L5 CÂU CHỮ | Trang mới qua `labels.test.ts`; banner chứa "mô phỏng" và "không phải cảnh báo chính thức"; không có mức NORMAL…DANGER |
| L6 NÚT THẬT | Nút chạy 10 phút qua bridge: tập (`packetSeq`, `windowEndMillis`) trong `lab_packet` bằng tập trong MongoDB; p95 từ lúc `server.js` nhận tới lúc lưu ≤ 5 s; nghiêng nút bằng tay hơn 1° thì trạng thái đổi trong ≤ 30 s |

Nhãn: `M17_2_PASS` (L1–L6), `M17_2_REPLAY_ONLY` (L1–L5 đạt, L6 chưa chạy), `M17_2_FAIL`. Gate trượt thì ghi số đo, dừng, báo Quynh; không nới ngưỡng. Không chỉnh 0,3° hay 20 s sau khi xem kết quả.

### Câu được và không được viết trong ĐATN
- **Được:** "Hệ thống nhận được dữ liệu từ một nút cảm biến thật trong máng thí nghiệm (nút của Hoàng Khắc Anh Nhật), hiển thị cập nhật liên tục." Nếu mới đạt `M17_2_REPLAY_ONLY` thì viết: "Hệ thống phát lại dữ liệu đo thật từ máng qua cùng đường nhận tin."
- **Không được:** "hệ thống dự báo được sạt lở", "cảnh báo sớm 1 phút", "đã kiểm chứng thực địa", "đo độ ẩm thể tích", "đo áp lực nước lỗ rỗng".

## Phụ lục A. Thư mục không được chạm ("mục 0" trong bảng gate)

`backend/lews/{api,live,ai,fusion,temporal,iot,notify,engine}` và `backend/tests/api/openapi.json`. Nhờ vậy số đo của m17_1 bước 10 cho API và chuỗi cảnh báo vẫn ứng với code sau khi merge. Phần khác đi là gói JS, `Layout`, `nginx.conf` và `docker-compose.yml`: sau khi merge chạy lại G3, G4 và phần thời gian tải trang của G5.

Tới khi kết quả bước 10 được commit vào repo này: không build, up hay down stack Docker, không migrate PostgreSQL của stack, không merge vào `main` của lews-app. Phát triển và test bằng SQLite.

## Phụ lục B. Số phải ra ở gate L1 ("mục 6" trong bảng gate)

| File | Phiên | Gói | Mất | Đợt dịch chuyển (giờ VN theo đồng hồ nút, lệch tối đa 1 s) |
|---|---|---|---|---|
| `run1_2112.csv` | 2 | 23 và 39 | 31 và 2 | không có |
| `run2_2212.csv` | 1 | 89 | 0 | gói 52, 15:51:52 → 15:52:12, lớn nhất 0,901°; gói 80, 15:56:32 → 15:56:42, 0,416° |
| `run3_2212.csv` | 1 | 31 | 0 | gói 13, 16:28:56 → 16:31:36, 5,403° |

Độ ẩm tính từ ADC lệch cột `soilMoistureRelativePct` không quá 0,0001 điểm %. Script gate: `experiments/m17/run_m17_2_lab.py`, dùng service thật và SQLite tạm.

Ba file CSV là dữ liệu của Anh Nhật, không commit vào repo nào khi chưa được đồng ý. SHA256 của bản dùng để đo:

| File | SHA256 |
|---|---|
| `run1_2112.csv` | `6f8b1457009b15bea7a044cf639a7db69a7f8e61c153857ddb9209d1ecba4907` |
| `run2_2212.csv` | `ee4269879d175b2bfb8cc81cc9f8682214812687fcb4e31579b047c4af1fb530` |
| `run3_2212.csv` | `ef0dff0576d99d38bf9ba73e249cebd758f8c1d8bb053674ed27e7b9637d11dd` |

## Phụ lục C. Câu cần Anh Nhật trả lời

1. Công thức độ ẩm 2377 → 0 %, 1620 → 100 % có đúng là bản đang chạy không, và hai số đó đo ở đất khô, đất bão hòa hay ở không khí, nước?
2. `server.js` đang chạy còn `GET /api/sensor/history` không, chạy trên máy nào?
3. Có đồng ý cho đưa ba file CSV vào repo public và ghi tên trong ĐATN không?
