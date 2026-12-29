# m17_8: nút thật cảnh báo theo ba mức Normal, Warning, Critical

Ngày 2026-12-29. Quynh: "vậy khi cảnh báo có theo 3 mức độ không", "mình muốn cảnh báo theo nhãn đấy". Chọn ba mức là quyết định của Quynh. Cách chia mức dưới đây là đề xuất, được duyệt khi PR này merge. Code chỉ viết sau đó, ở `lews-app`.

## 1. Cách chia

Mỗi gói 10 giây có một mức, xét từ trên xuống:

| Mức | Khi nào | Nghĩa hiện cho người xem |
|---|---|---|
| Critical | mô hình chỉ học mô phỏng cho p ≥ 0,5 | Đất đã dịch nhiều |
| Warning | V4 cho p ≥ 0,5; hoặc, khi không tính được p, góc đổi ≥ 0,3° trong 20 s | Có thể sạt trong 2 phút tới |
| Normal | còn lại | Chưa thấy dấu hiệu. Không viết "an toàn" |

- Critical: `m17_7_a5_sim_only_model.json`, SHA256 `05358cdb04781bb36e0c32661acb852feda3d5438d68cbb1e1c4704165fe4d89`, học từ nhãn `Critical` của bộ mô phỏng Hoàng Khắc Anh Nhật. V4 giữ nguyên. Không học lại, không đổi ngưỡng.
- Mục 6 của A5 ghi không dùng mô hình đó trong sản phẩm. Plan này thay câu đó, theo yêu cầu ba mức của Quynh.
- Hai mô hình dùng cùng bảy đầu vào, nên mỗi gói vẫn chỉ hỏi AI2 một lần.
- **Không lấy thẳng lớp của AI2 làm mức.** Trên 7 lần có tưới, AI2 ra Warning 1 đến 20 giây sau khi mở nước, và cả ở lần không sạt 21/12. Nó báo nước chảy, không báo đất.
- Ba mức này chỉ của nút thật. Không đổi thành NORMAL..DANGER, không vào `live_alert`.

## 2. Phát lại các lần đo

Warning tính bằng cách bỏ từng lần đo (V4 đã học các lần này). Critical chưa học lần đo thật nào. Số giây trước lúc sạt, mốc sai số 5 đến 10 s.

| Lần đo | Warning | Critical | Ghi chú |
|---|---|---|---|
| run3 | 53 | 73 | Critical tới trước Warning 20 s |
| run4 | 150 | 60 | |
| run5 | 61 | 51 | |
| run6 | 150 | 120 | |
| run7, sạt nhanh | 6 | 6 | thực tế không kịp báo trước |
| run8 | 182 | 112 | |
| run9, sạt nhanh | 22 | 2 | Critical gần như cùng lúc sạt |
| run2, 3 lần sạt nhỏ | có báo | **không bao giờ** | mốc chỉ tới phút; góc lệch tối đa 2,7° |
| run1 và 4 lần không tưới | không | không | |
| run12, phủ nilon có tưới | có | sau Warning 20 s | góc lệch tới 12,1°; không biết có phải báo sai |

Nhận xét:

- Trong 7 lần đo có mốc sạt rõ, Critical tới trước lúc sạt từ 51 đến 120 s ở 5 lần; 2 lần sạt nhanh thì không.
- Critical gần như là "góc đã lệch khoảng 3°". Nó **không có nghĩa là chắc chắn sạt**, và khối trượt nhỏ có thể không lên tới Critical.
- Với file V4 đang chạy, mọi phiên đều lên Warning trước hoặc cùng lúc Critical. Khi bỏ từng lần đo thì có 3 gói Critical mà V4 chưa báo. Vì vậy Critical được phép lên thẳng từ Normal.
- Chưa có lần đo nào có tưới mà cảm biến đứng yên, nên chưa biết mức nào báo sai trong trường hợp đó.
- Tám lần đo đã xem nhiều lần: bảng này mô tả, không phải kiểm định.

Số để so ở gate là của file đang khóa: `experiments/live/m17_8/m17_8_levels.json`, sinh bởi `m17_8_levels.py`, 15 phiên của 14 file, có và không có AI2.

## 3. Khi không tính được

| Tình huống | Mức |
|---|---|
| AI2 tắt, chậm quá 2 s, sai file; mất gói k−2 hoặc k−6; chưa đủ 6 gói | luật nghiêng 0,3°: Warning hoặc Normal. **Không có Critical** |
| File V4 hỏng | như trên |
| File Critical hỏng, V4 còn | Warning hoặc Normal theo V4, trang ghi "Không đánh giá được mức Critical" |
| AI tắt sau khi cảnh báo đã lên Critical | cảnh báo giữ Critical tới khi xác nhận |

Trang luôn nói rõ khi không đánh giá được Critical, để không ai hiểu Normal hay Warning là "không nghiêm trọng".

## 4. Cảnh báo và tin nhắn

- Mỗi phiên vẫn có nhiều nhất một cảnh báo chưa xác nhận. Cảnh báo giữ **mức cao nhất đã tới** và không tự hạ; mức của gói mới nhất hiện riêng.
- Đang Warning mà có gói Critical thì cùng cảnh báo đó lên Critical, một lần.
- Xác nhận lúc Warning không tắt được Critical: sau đó có gói Critical thì mở cảnh báo mới ngay, không cần gói Normal ở giữa.
- Xác nhận lúc Critical thì cần có gói Normal rồi mới báo lại, như m17_3.
- Gói cũ hơn 120 s không mở và không nâng cảnh báo, như m17_3.
- Tin nhắn: một tin khi mở, một tin khi lên Critical, nhiều nhất hai tin mỗi cảnh báo. Mở thẳng ở Critical thì một tin. Phát lại không gửi, mặc định vẫn tắt.

| Lúc | Nội dung (không dấu, dưới 160 ký tự) |
|---|---|
| Warning do AI | `[THU NGHIEM] LEWS hop dat: WARNING, AI doan co the sat trong 2 phut toi, luc … Thi nghiem trong phong, khong phai canh bao chinh thuc.` |
| Warning do luật | `[THU NGHIEM] LEWS hop dat: WARNING, goc nghieng doi … do trong 20 s, luc … Thi nghiem trong phong, khong phai canh bao chinh thuc.` |
| Critical | `[THU NGHIEM] LEWS hop dat: CRITICAL, AI thay dat da dich nhieu, luc … Thi nghiem trong phong, khong phai canh bao chinh thuc.` |

## 5. Gate

| Mã | Đạt khi |
|---|---|
| L1 | Phát lại 14 file qua service với AI2 thật: số gói từng mức và hash chuỗi mức trùng `m17_8_levels.json` ở cả 15 phiên |
| L2 | Không xác nhận gì: mỗi phiên nhiều nhất một cảnh báo; gói mở và gói lên Critical trùng `first_alert_seq`, `first_critical_seq` |
| L3 | AI2 tắt cả phiên: trùng dòng `ai2_off`, không gói nào Critical |
| L4 | Các tình huống mục 3 và mục 4 (hỏng từng file hệ số, xác nhận lúc Warning rồi Critical, xác nhận lúc Critical, gói cũ 120 s, khởi động lại giữa chừng) đúng như viết |
| L5 | Kênh giả: đúng số tin và nội dung; phát lại không gửi; service dừng giữa chừng không gửi lại |
| L6 | Migration 012 chạy trên bản sao CSDL có cảnh báo cũ, và file SQLite cũ mở được; cảnh báo cũ hiện là Warning |
| L7 | Docker trên máy Quynh: ảnh trang ở Normal, Warning, Critical và lúc AI2 tắt |

Nhãn khi xong: `M17_8_REPLAY_ONLY`. Lần đo thật dùng chung buổi P7 của m17_7.

**Chốt trước cho lần đo có tưới, cảm biến trên tấm cứng** (chỉ hợp lệ khi góc lệch không quá 0,3° so với 6 gói đầu): gói Warning hay Critical nào cũng là báo sai của mức đó. Dự đoán: Critical không báo; Warning có thể báo do rung. Không đổi ngưỡng sau khi xem kết quả.

## 6. Câu dùng trong báo cáo

- Được viết: "Nút thật cảnh báo theo ba mức. Warning lấy từ mô hình học trên lần đo thật, Critical lấy từ mô hình học trên dữ liệu mô phỏng của Hoàng Khắc Anh Nhật."
- Kèm số thì ghi cả 5/7 và 3 lần sạt nhỏ ở run2 không lên Critical.
- Không viết: "Critical là chắc chắn sạt", "ba mức giúp báo sớm hơn", "Normal là an toàn".
