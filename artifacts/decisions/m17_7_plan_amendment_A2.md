# m17_7 A2: nút thật dùng mô hình nhỏ + AI2 + tăng cường dữ liệu

Ngày 2026-12-28, 15:17 giờ VN. Quynh chọn: "mô hình nhỏ + AI2 + tăng cường dl", tức biến thể V4 của A1. A2 thay câu "V0 giữ nguyên là mô hình chính" của A1 và mục 6 của plan. Viết và khóa **trước khi có file kịch bản 1**.

## 1. Bản khóa

- `experiments/live/m17_7/m17_7_flume_model_ai2.json`, SHA256 `1493dff5d77626451440110f3be0edf3dec71ea6e11d7949bd80952ef3f8b35a`. Hệ số là đúng V4 đã khóa ở A1 (seed 17, học trên cả 8 lần đo và 10 bản biến đổi mỗi lần). Không học lại.
- 7 đầu vào: 5 đặc trưng nghiêng và rung như V0, thêm P(Warning) và P(Critical) của AI2 (file `77f9dbf2…`). Ngưỡng 0,5.
- V0 (`m17_7_flume_model.json`) giữ làm mốc so sánh, không chạy trong sản phẩm.
- AI2 từ nay là một đầu vào của dự báo chính. Lớp Normal / Warning / Critical của nó vẫn không phải cảnh báo.

## 2. Số đã biết (n = 8, thăm dò, bỏ từng lần đo)

| | Bắt được | Quá sớm hoặc sai, cửa sổ 180 s | Quá sớm hoặc sai, cửa sổ 120 s |
|---|---|---|---|
| **V4 (chính)** | 6/7 | 1/8 | 3/8 |
| V0 | 6/7 | 2/8 | 3/8 |
| Luật nghiêng 0,3° | 7/7 | 3/8 | 4/8 |
| Đồng hồ 90 s sau khi mở nước | 5/7 | 0/8 | 2/8 |

V4 và V0 là `EQUAL` theo quy tắc của A1. Chọn V4 là quyết định của Quynh cho PoC, không phải vì nó tốt hơn. Ở lần không tưới 28/12, V4 không báo gói nào (p lớn nhất 0,204).

## 3. Kịch bản 1: dự đoán và cách chấm, khóa lại cho V4

- **Dự đoán: khoảng 80 % là V4 báo sai** (V0: khoảng 60 %). Giữ góc đứng yên và chỉ để rung như lúc tưới thật thì bản khóa báo ở 6/7 lần cũ, p lớn nhất 0,59–0,67, sát ngưỡng.
- Chấm bằng `m17_7_score_run.py` với bản khóa ở trên: có gói nào p ≥ 0,5 là báo sai. Báo kèm V0, luật nghiêng và đồng hồ.
- Báo sai thì ghi `WATER_SHORTCUT`, không chỉnh ngưỡng hay hệ số, không đổi sang biến thể khác rồi gọi lần đo này là kiểm tra. V5 và V6 của A1 vẫn chấm kèm.

## 4. Thiết kế nút thật (thay phần "Nút thật" ở mục 3 của plan)

- Mỗi gói mới: service `lab` tính 5 đặc trưng, hỏi service `lab_ai2` đang có (cổng 8701) cho gói đó, rồi tính p bằng numpy. Một lần AI2 chấm 1 gói mất khoảng 16 ms trên cloud.
- **Về luật nghiêng 0,3° cho gói đó** khi: AI2 tắt, lỗi, chậm quá 2 s hoặc sai SHA256; chưa đủ 6 gói trước; mất gói ở k−2 hoặc k−6; file hệ số hỏng. Không thay AI2 bằng 0 và không chuyển sang V0.
- Kết quả từng gói (p, hai xác suất của AI2, nguồn `AI` hoặc `RULE`) được lưu lúc gói tới và **không chấm lại**, để AI2 tắt hay bật sau đó không đổi lịch sử cảnh báo.
- Gọi AI2 trước khi mở giao dịch ghi CSDL. Gói vẫn được lưu và trả lời như cũ dù AI2 hỏng.
- Giữ, xác nhận, giới hạn 120 s và gửi tin của m17_3 không đổi. `forecast: rule` cho lại đúng m17_3 và không gọi AI2.

## 5. Gate P5 (thay dòng P5 của plan)

- Phát lại 9 file máng và file 28/12 qua hai service: p và nguồn từng gói bằng `m17_7_score_run.py`, sai số ≤ 1e−9.
- Tắt `lab_ai2`: mọi gói là `RULE`, cảnh báo bằng m17_3. Tắt giữa chừng rồi bật lại: chỉ các gói lúc tắt là `RULE`, các gói đã ghi không đổi.
- `forecast: rule`: đúng các cảnh báo của m17_3.

Đây là kiểm code trên dữ liệu mô hình đã học, không phải kết quả mới về AI.

## 6. Được viết

"Dự báo chính trên nút thật là hồi quy logistic nhận 5 đặc trưng nghiêng, rung và xác suất từ mô hình của Hoàng Khắc Anh Nhật, học từ 8 lần đo có tăng cường. Bỏ từng lần đo: bắt 6/7 lần sạt, báo quá sớm hoặc sai 3/8 lần khi chấm đúng 2 phút." Phải kèm luật nghiêng (7/7, 4/8) và câu "AI2 và tăng cường không cải thiện so với mô hình 5 đặc trưng". Không đếm bản tăng cường như lần đo, không nêu 1/8 mà bỏ 3/8.

## 7. Lần đo tới sau khi khóa

| Lần đo | SHA256 | Gói AI chấm | p lớn nhất, V4 | p lớn nhất, V0 | Báo (V4 / V0 / luật) |
|---|---|---|---|---|---|
| Kịch bản 2 lần 2, không tưới, 28/12 15:15–15:25 | `7f198d67…` | 55/61 | 0,088 | 0,095 | 0 / 0 / 0 |

Bản khóa V4 được commit lúc 15:20 giờ VN, file tới lúc 15:26. Chấm bằng `m17_7_score_run.py`, không học lại. Các biến thể khác của A1 cũng không báo (p lớn nhất 0,16). Đây là ca dễ: không nước thì rung nằm ở mức nền. Nó không trả lời được câu "tưới mà không sạt" của kịch bản 1.
