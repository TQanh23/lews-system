# m17_7 A3: học lại mô hình nút thật với các lần đo 28/12

Ngày 2026-12-28. Quynh: "do mình muốn dùng data này để finetune mô hình". File này và `m17_7_a3_retrain.py` được commit **trước lần học lại đầu tiên**. Bản V4 đã khóa ở A2 không bị sửa; bản học lại là một bản mới, tên V4b.

## 1. Chấm bằng bản khóa trước khi học lại

| Lần đo 28/12 | Gói AI chấm | p lớn nhất, V4 | p lớn nhất, V0 | Báo |
|---|---|---|---|---|
| run10, không tưới, 14:46 | 56/62 | 0,204 | 0,152 | không |
| run11, không tưới, 15:15 | 55/61 | 0,088 | 0,095 | không |
| run12, phủ nilon có tưới, 16:00 | 25/31 | 0,996 | 0,985 | có, từ gói 14 (`m17_7_kb1_result.md`) |
| run13, ngay sau run12, không tưới, 16:24 (`db28ec4c…`) | 15/21 | 0,056 | 0,075 | không |

## 2. Nhãn

- run10, run11, run13: không tưới, không sạt, nhãn 0 cho mọi gói.
- run12: **không đưa vào học**. Nilon che đất, cảm biến nghiêng 12°, không biết đất có trượt hay không. Gán 0 là dạy mô hình bỏ qua góc nghiêng, gán 1 là bịa ra một lần sạt.
- Nhãn 8 lần cũ giữ nguyên.

## 3. Cách học và chấm

- Giữ nguyên của V4: 7 đầu vào, logistic C = 1, ngưỡng 0,5, 10 bản biến đổi mỗi lần đo, 5 seed. Chỉ thêm 3 lần đo.
- Bỏ từng nhóm trên 11 lần đo (7 lần sạt, 4 lần không). run10, run11, run13 cùng khối đất nên chung một nhóm. Tám lần cũ tách như A1 để so được.
- Cửa sổ chính là **120 s**, bằng nhãn học. Kèm 180 s. Kèm luật nghiêng: bắt 7/7, báo quá sớm hoặc sai 4/11 (4/8 lần cũ, 0/3 lần mới).
- Khi nhóm mới bị giữ lại, V4b học đúng 8 lần cũ nên trùng V4. Khác biệt chỉ có thể xuất hiện ở 8 lần cũ.
- Mô tả thêm, không dùng để chọn: gộp run8 và run9 (cùng khối đất) thành một nhóm; phép thử giữ góc đứng yên của A1; p của run12; bản S2 thêm gói 0–13 của run12 với nhãn 0 (thăm dò, vì nhãn đó là giả định).

## 4. Quy tắc chọn

- V4b chỉ thay V4 nếu `BETTER` theo A1: không kém ở cả hai số 120 s và hơn ít nhất 2 lần đo ở một số, trung vị 5 seed. Còn lại **giữ V4**.
- Dự đoán trước: `EQUAL`. Ba lần đo thêm là ca dễ, V4 vốn đã cho p thấp ở đó.
- run10–run13 không còn là lần kiểm độc lập cho V4b. Với V4 thì run10, run11, run13 vẫn là lần đo ngoài tập học.
- Lần đo sau (cảm biến trên tấm cứng, có tưới) chấm bằng cả V4 và V4b trước khi dùng để học.

## 5. Kết quả (28/12, 16:49 giờ VN): `EQUAL`, giữ V4

Bỏ từng nhóm trên 11 lần đo, trung vị 5 seed (cả 5 seed cho cùng số ở cửa sổ 120 s):

| | Bắt được | Quá sớm hoặc sai, 120 s | Quá sớm hoặc sai, 180 s | Báo khi giữ góc đứng yên | Báo trước, trung vị (s) |
|---|---|---|---|---|---|
| V4 (giữ) | 6/7 | 3/11 | 1/11 | 6/7 | 86,5 |
| V4b, học thêm run10, 11, 13 | 6/7 | 3/11 | 3/11 | 7/7 | 111,5 |
| S2, thêm 14 gói đầu run12 (thăm dò) | 6/7 | 3/11 | 3/11 | 7/7 | 111,5 |
| Luật nghiêng 0,3° | 7/7 | 4/11 | 3/11 | 0/7 theo định nghĩa | |

- Gộp run8 và run9 thành một nhóm: kết luận như trên.
- Bốn lần không sạt: cả V4 lẫn V4b không báo lần nào khi giữ lại.
- **V4b dựa vào rung và AI2 nhiều hơn.** Hệ số của rung tăng từ 0,30 lên 0,63, của P(Warning) từ 0,33 lên 1,58; hệ số của góc giảm từ 3,30 xuống 2,76. Trên run12, V4b báo từ gói 8 (p = 0,696), lúc góc mới lệch 0,27° và luật chưa báo; V4 báo từ gói 14. Nhãn run12 không biết, nên đây là mô tả cách mô hình đổi, không tính là đúng hay sai.
- Lý do hợp lý nhất: mọi lần không tưới đều có nhãn 0, còn gần như mọi lần tưới trong tập học đều kết thúc bằng sạt. Thêm ca khô làm "có nước rung" thành dấu hiệu mạnh hơn, đúng lối tắt đang lo. Phần báo sớm hơn của V4b ở run3 và run5 cũng nên hiểu theo hướng này.

**Kết luận:** V4 vẫn là mô hình chính, prompt cho `lews-app` không đổi. V4b khóa trong `m17_7_flume_model_v4b.json`; `m17_7_score_run.py` in kèm điểm của nó ở lần đo sau. Dữ liệu cần thêm là ca **có tưới, cảm biến đứng yên, không sạt**, không phải thêm ca khô.

**Được viết:** "Học lại với 3 lần đo không tưới không cải thiện mô hình khi bỏ từng nhóm trên 11 lần đo, và làm mô hình phụ thuộc vào rung nhiều hơn." Không viết là đã finetune thành công.

## 6. Lần đo nhận sau khi học lại

| Lần đo | SHA256 | Gói AI chấm | p lớn nhất V4 / V4b / V0 | Báo |
|---|---|---|---|---|
| run14, 28/12 15:28–15:38 (đo giữa run11 và run12), rung ở mức nền; chưa có xác nhận là không tưới | `bc0384e7…` | 55/61 | 0,095 / 0,017 / 0,099 | không; luật cũng không |

Chấm bằng các bản đã khóa, không dùng để học lại. Cùng khối đất với run10, run11 và run13 nên không tính là một điều kiện mới.
