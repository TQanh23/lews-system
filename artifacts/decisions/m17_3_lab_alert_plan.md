# m17_3 plan: cảnh báo thử nghiệm của nút thật trong máng

Ngày 2026-12-24. Viết trước khi có code. Code ở `TQanh23/lews-app` (nhánh `m17_3_lab_alert`), plan và kết quả gate ở repo này. Chỉ để chạy demo ĐATN trong phòng, không cho triển khai thực địa.

## 1. Thay đổi so với m17_2

Đã có: service `lews.lab`, bridge từ `server.js` của Hoàng Khắc Anh Nhật, trang `/nut-that`. Thiếu: cảnh báo bật lên khi góc đổi nhanh và giữ tới khi có người xác nhận, và phép đo với nút thật.

**m17_3 thay quyết định 4 của plan m17_2** ("Đây là trạng thái hiển thị, không gửi tin, không phải mức cảnh báo"), và chỉ thay phần "không gửi tin":

| | m17_2 | m17_3 |
|---|---|---|
| Luật 0,3° trong 20 s | trạng thái hiển thị | bật **cảnh báo thử nghiệm** riêng của `lews.lab`, lưu ở bảng `lab_alert` |
| Tin nhắn | không có | có thể gửi SMS hoặc Zalo thử nghiệm, **mặc định tắt** |
| Mức NORMAL…DANGER, WSR, R7, LSA | không vào | **vẫn không vào** |

Không đổi:

- Nút thật không vào mức cảnh báo, WSR, R7, LSA hay bảng `live_*`. Độ ẩm và cột áp lực nước lỗ rỗng của AI không được dùng để cảnh báo.
- Ngưỡng 0,3° và 20 s giữ như m17_2, không chỉnh sau khi xem kết quả đo. Ghi chú thí nghiệm ngày 23 và 24/12 có mốc 1°; mốc đó chỉ để mô tả từng lần đo, **không dùng trong hệ thống**.
- Trang không dùng chữ NORMAL, ADVISORY, WATCH, WARNING, DANGER.
- Không chạm `backend/lews/{api,live,ai,fusion,temporal,iot,notify,engine}` và `backend/tests/api/openapi.json`. `lews.lab` được import thêm đúng một chỗ ngoài `lews.db.migrate`: `lews.notify.notifier`, để dùng lại kênh SMS/Zalo.
- CSV của Anh Nhật chỉ để trên máy đo. Không commit CSV, IP của lab, số điện thoại hay mật khẩu.

`CLAUDE.md` của lews-app đang ghi nút thật "never enters the levels or messages". PR code sửa câu này theo bảng trên.

## 2. Cách cảnh báo hoạt động

```
nút ─LoRa─> ESP32 nhận ─Wi-Fi─> server.js ─bridge, 2 s─> service lab ─> lab_packet
                                                             └─ góc đổi ≥ 0,3° trong 20 s ─> lab_alert ─┬─> dải đỏ + âm báo trên /nut-that (2 s)
                                                                                                       └─> SMS/Zalo thử nghiệm (mặc định tắt)
```

- **Bật:** gói vừa nhận, hoặc gói sau nó trong phiên, đạt luật cũ (`change >= RULE_DEG`).
- **Giữ:** mỗi phiên có nhiều nhất một cảnh báo chờ xác nhận. Góc quay về cũng không tự tắt.
- **Xác nhận:** bấm nút trên trang. Sau đó đất vẫn đang trượt thì không báo lại từng gói: phải có ít nhất một gói dưới ngưỡng rồi vượt lại mới có cảnh báo mới.
- **Gói cũ:** lần hỏi đầu, bridge đọc tới 300 gói cũ trong MongoDB. Gói già hơn 120 s chỉ được lưu, không bật cảnh báo. Tuổi gói tính bằng header `Date` của chính `server.js`, nên hai máy lệch giờ cũng không sao.
- **Phát lại CSV:** có cảnh báo, ghi "phát lại", không bao giờ gửi tin.
- **Tin nhắn:** một tin cho một cảnh báo, lưu `PENDING` trước khi gửi, không gửi lại. Gửi thật cần cả `LEWS_LAB_CHANNEL=sms` (hoặc `zalo`) và `LEWS_NOTIFY_SEND=1`. Test và gate chỉ dùng `dry_run`.

## 3. Việc trong lews-app (một PR)

- **Backend:** migration `009_lab_alert.sql` (bảng `lab_alert`; chỉ mục duy nhất giữ "nhiều nhất một cảnh báo chờ" cho mỗi phiên), `core.alert_packet`, `store`, `service` (`GET /lab-api/alerts`, `POST /lab-api/alerts/{id}/ack`), `lab/message.py`, và tuổi gói trong `clients.bridge`.
- **nginx:** trình duyệt chỉ được ghi đúng một đường, `POST /lab-api/alerts/{id}/ack`. Các POST khác vẫn 403.
- **Docker:** service `lab` đọc `.env` như `worker`. `.env.example` thêm `LEWS_LAB_CHANNEL=` (để trống là tắt). `LEWS_NOTIFY_SEND=1` là khóa chung với `worker`, nên giữ `LEWS_LIVE_AUTOSTART_SEND=0` để nút mô phỏng không gửi tin thật.
- **Trang `/nut-that`:** dải đỏ (`role="alert"`) cho mỗi cảnh báo chưa xác nhận, kèm nút "Xác nhận"; nút "Bật âm báo" (WebAudio, kêu lặp tới khi xác nhận, vẫn hỏi service khi tab chạy nền); bảng "Cảnh báo"; dòng "Đã mất tín hiệu từ nút" khi mất kết nối lúc đang có cảnh báo. Câu luật trên trang ghi thẳng giới hạn: "Chưa phân biệt được đất trượt với rung do bắt đầu tưới."
- **Tài liệu:** `docs/kien_truc.md`, README, `CLAUDE.md`.

## 4. Gate

| Gate | Đạt khi |
|---|---|
| A1 PHÁT LẠI | Phát 7 CSV qua HTTP thật, không xác nhận: đúng bảng dưới, mỗi phiên nhiều nhất một cảnh báo |
| A2 GIỮ VÀ XÁC NHẬN | Phát run6, chờ góc về 3,7° và đứng yên: dải đỏ vẫn còn; bấm xác nhận thì mất; phát run6 lần nữa có cảnh báo mới |
| A3 GÓI CŨ | Bridge bật khi `server.js` đang có run7 cũ hơn 120 s: gói vào đủ, 0 cảnh báo, 0 tin |
| A4 TIN NHẮN | `dry_run`: một cảnh báo trực tiếp có đúng một dòng tin; phát lại: 0 tin. Thiếu một trong hai khóa thì không gửi thật |
| A5 TÁCH BIỆT | Kiểm lại L3 và L4 của m17_2: bảng `live_*` không đổi, tắt `lab` thì 5 trang cũ chạy như thường |
| A6 NÚT THẬT | Mục 5 |

| File | Lần đo | Cảnh báo phải ra (gói, giờ VN, lệch tối đa 1 s) | SHA256 |
|---|---|---|---|
| run1 | 21/12, đáy phẳng | không có | `6f8b1457009b15bea7a044cf639a7db69a7f8e61c153857ddb9209d1ecba4907` |
| run2 | 22/12 15:44 | gói 52, 15:51:52 | `ee4269879d175b2bfb8cc81cc9f8682214812687fcb4e31579b047c4af1fb530` |
| run3 | 22/12 16:26 | gói 13, 16:28:56 | `ef0dff0576d99d38bf9ba73e249cebd758f8c1d8bb053674ed27e7b9637d11dd` |
| run4 | 23/12 17:00 | gói 10, 17:01:43 | `8eb5c9bc5bc1acc27cc5dd90933de638f0f72e754a859d58819f76ff111ce6d7` |
| run5 | 23/12 17:23 | gói 17, 17:26:30 | `1e9da75fad5d08189c263361415bc44469de1ccff4e1354197bc785baaaffe34` |
| run6 | 24/12 14:43 | gói 7, 14:44:58 | `735c08d5e0e527625818eb7d934d6565a2d0aae5a8a6707ed997b7af84bf93ab` |
| run7 | 24/12 15:19 | gói 7, 15:20:16 | `e958ca05e3cac11f6d2b34aae992f6c4b41f160011e1986b283648d44af87d7e` |

Bảng này là kết quả tính trước của một luật đã cố định trên dữ liệu đã có. A1 vì vậy kiểm **code chạy đúng luật**, không phải bằng chứng mới rằng luật phân biệt được trượt với không trượt.

Nhãn: `M17_3_PASS` (A1–A6), `M17_3_REPLAY_ONLY` (A1–A5 đạt, A6 chưa chạy), `M17_3_FAIL`. Gate trượt thì ghi số đo, dừng, báo Quynh.

### Cách đo A1–A5

Script `experiments/m17/run_m17_3.py`. Trước A1, script đối chiếu SHA256 của cả 7 file với bảng trên; một file lệch thì dừng.

- **A1:** service thật trên SQLite tạm, `lews.lab replay` gửi từng gói theo thứ tự trong file.
- **A2:** trên stack Docker (PostgreSQL, nginx), bằng trình duyệt thật ở `http://127.0.0.1:8088/nut-that`. "Đứng yên" là gói cuối có độ nghiêng làm tròn 3,7–3,9° và thay đổi trong 20 s dưới 0,3°. Nút "Xác nhận" được bấm trên trang, đi qua nginx. Kiểm thêm: trang không có tên năm mức, POST khác qua nginx vẫn 403.
- **A3:** `lews.lab bridge` thật, đọc từ một **server thay thế** trả đúng dạng `GET /api/sensor/history`, vì máy đo không có `server.js` và MongoDB. `server.js` thật được đo ở A6. Service chạy với `LEWS_LAB_CHANNEL=dry_run`, để "0 tin" không phải do kênh đang tắt.
- **A4:** gói của run6 gửi như gói trực tiếp vào một CSDL tạm, xóa sau khi đo. Chạy ba cấu hình: `dry_run`; `sms` mà không có `LEWS_NOTIFY_SEND`; `LEWS_NOTIFY_SEND=1` mà không có `LEWS_LAB_CHANNEL`. Địa chỉ cổng SMS trỏ vào một server đếm trên máy đo, phải nhận 0 yêu cầu. Không cấu hình nào bật cả hai khóa, và script không đọc `.env`.
- **A5:** phần L3 dùng bản sao của một `live.sqlite` có dữ liệu, đếm sáu bảng `live_*` trước và sau A1. Import được phép ngoài `lews.lab` là `lews.db.migrate` và `lews.notify.notifier`. Phần L4 chạy trên Docker không bật profile nào.

## 5. Buổi đo với nút thật (A6, làm sau, cùng L6 của m17_2)

**Sửa `server.js` trước.** Bản `891528c` coi gói trùng chỉ theo `packetSeq`. Nút đếm lại từ 0 mỗi lần bật nguồn, nên gói mới bị bỏ mà vẫn trả 200, và cảnh báo sẽ không bao giờ bật. So thêm `windowStartMillis`/`windowEndMillis` không đủ: nút bật lên theo cùng nhịp, run6 và run7 trùng cả ba trường ở 35/35 gói. Phải so thêm số đo:

```js
const duplicate = await Sensor.findOne({
  dataType: SENSOR_SCHEMA, packetSeq: data.packetSeq, windowEndMillis: data.windowEndMillis,
  acc_magnitude_mean_g: data.acc_magnitude_mean_g, tilt_reference_mean_deg: data.tilt_reference_mean_deg,
}).lean();
```

Trên 7 file (347 gói) khóa này không trùng lần nào. Nếu nhánh `run/1-server` đã chống trùng bằng khóa có cả số đo thì dùng nhánh đó. Repo là của Anh Nhật: sửa trên máy chạy, không push khi chưa được đồng ý. Chưa sửa được thì dùng tên CSDL mới cho mỗi lần bật nút (PowerShell): `$env:MONGODB_URI="mongodb://127.0.0.1:27017/landslide_a6_1"; node src/server.js`.

**Chạy** (cùng một máy, `server.js` cổng 5000): đặt `LEWS_LAB_SOURCE=http://host.docker.internal:5000` trong `.env`, rồi `docker compose --profile lab --profile lab-bridge up -d --build`. Mở `http://127.0.0.1:8088/nut-that`, bấm "Bật âm báo".

1. **Đường truyền, 10 phút, nút đứng yên:** tập (`packetSeq`, `windowEndMillis`) trong `lab_packet` bằng tập trong MongoDB và có khoảng 60 gói; p95 từ lúc `server.js` nhận tới lúc lưu ≤ 5 s; 0 cảnh báo.
2. **Nghiêng tay, 5 lần:** nghiêng hơn 1° rồi giữ. Dải đỏ phải hiện trong ≤ 30 s ở cả 5 lần, bấm giờ từ lúc nghiêng. Xác nhận, để yên 40 s, làm lần sau. (1° ở đây là độ nghiêng của tay người đo, không phải ngưỡng.)
3. **Tắt bật nguồn nút gửi:** có phiên mới, và nghiêng tay vẫn báo.
4. **Ngắt bridge 30 s rồi bật lại:** không mất gói, không báo lặp.
5. **Một lần tưới thật ở 40°:** quay cả màn hình và máng. Ghi giờ mở nước, giờ báo, giờ nứt, giờ sụt. Đây là số ghi nhận, không phải điều kiện đạt.
6. **Đối chứng tưới không trượt:** phủ màng nhựa lên mặt đất, tưới cùng lưu lượng 3 phút ở 40°. Ghi số cảnh báo. Đây cũng là số ghi nhận. **Làm trước bước 5**, vì nó quyết định câu được viết trong ĐATN.

`ai_service.py` thì hoặc chạy bình thường, hoặc tắt hẳn: `server.js` chờ nó tới 5 s rồi mới lưu gói.
