# m17_7 A7: học thêm lần đo 30/12 (run15), thử nghiệm so sánh

Ngày 2026-12-30. Quynh: "có thể thêm vào để tiếp tục finetune mô hình không", rồi "chạy thử xem". File này và `m17_7_a7_run15.py` được commit **trước lần học đầu tiên**. Chỉ để so sánh: V4 trong hệ thống không đổi dù kết quả thế nào, V4 vẫn là bản dùng trong báo cáo.

`m17_7_run15_scoring.md` mục 4 từng ghi run15 không đưa vào học. Lý do ở đó vẫn đúng và chính là điều thử nghiệm này đo thử: run15 đã được chấm xong bằng bản khóa, nên học thêm bây giờ không làm hỏng điểm ấy.

## 1. Đã biết trước khi chạy

- Điểm của V4, V0, V4b trên run15 (`m17_7_run15_scoring.md` mục 5) và diễn biến góc, rung của nó.
- Kết quả bỏ từng lần đo của V4 trên 8 lần cũ: trúng 6/7, báo sớm hoặc sai 3/8 (120 s).
- Chưa học thử bản nào có run15.

## 2. Dữ liệu và nhãn

Dùng đoạn `packetSeq` liên tục dài nhất, gói 38 đến 99; mốc nền là gói 38 đến 43, lúc chưa tưới. t tính từ lúc mở nước (16:19:22).

| Bản | Lấy từ run15 | Nhãn | Vai trò |
|---|---|---|---|
| V4c | gói trước vết nứt đầu tiên (t ≤ 122 s) | 0 | **chính** |
| V4c-hết | mọi gói | 0, đúng câu chữ của định nghĩa "không sạt" | kiểm nhãn |
| V4c-yên | gói trước khi góc lệch 0,3° so với mốc nền lần đầu | 0 | kiểm nhãn |
| V4c-sạt | gói tới t = 288 s, coi 4:48 là mốc sạt | 1 khi còn ≤ 120 s, còn lại 0 | chỉ có nghĩa nếu đốm trắng A được xác nhận là đáy hộp |

Chọn bản cắt ở vết nứt làm chính vì sau lúc đó đất đã hỏng một phần: gán 0 là dạy mô hình rằng nghiêng 34° vẫn an toàn, gán 1 là trái định nghĩa. Ngay cả đoạn trước vết nứt góc cũng đã tới khoảng 4,6°, nên nhãn 0 ở vài gói cuối vẫn đáng ngờ.

## 3. Cách học và chấm

- Giữ nguyên của V4: 7 đầu vào, logistic C = 1, ngưỡng 0,5, 10 bản biến đổi mỗi lần đo, 5 seed.
- Bỏ từng lần đo trên 8 lần cũ; run15 chỉ nằm trong phần học. Khi giữ run15 lại thì mọi bản trùng V4, nên không tính thêm được gì.
- Số chính: số lần trúng và số lần báo sớm hoặc sai, cửa sổ 120 s, trung vị 5 seed. Kèm 180 s, thời gian báo trước, phép thử giữ góc đứng yên.
- Mô tả: accuracy, precision, recall, F1, ROC-AUC theo gói trên 141 gói của 8 lần cũ; hệ số; bốn lần không tưới (run10, 11, 13, 14) và run12 chấm bằng bản học trên cả 9 lần; run15 chấm lại bằng chính bản đã học nó, ghi rõ là **trong tập học**.

## 4. Quy tắc

- Nhãn `BETTER`, `EQUAL`, `WORSE` so với V4 theo A1: hơn hoặc kém ít nhất 2 lần đo ở một số và không ngược chiều ở số kia.
- Chỉ bản V4c quyết định câu kết luận. Ba bản kia không được chọn làm bản tốt nhất.
- Kể cả `BETTER` cũng không thay V4: không còn lần đo độc lập nào để kiểm.
- Dự đoán trước: V4c và V4c-yên `EQUAL`; V4c-hết giảm hệ số của góc và có thể trúng ít hơn; V4c-sạt `EQUAL`.
- Không thêm bản nào sau khi xem kết quả.

## 5. Kết quả (30/12, 18:06 giờ VN): V4c `EQUAL`, giữ V4

Kế hoạch commit `6781219` trước khi chạy. Bản V4 học lại ở đây trùng file khóa (lệch 0). Bỏ từng lần đo trên 8 lần cũ, trung vị 5 seed:

| Bản | Trúng, 120 s | Sớm hoặc sai, 120 s | Sớm hoặc sai, 180 s | Báo khi giữ góc đứng yên | Báo trước, trung vị (s) | So với V4 |
|---|---|---|---|---|---|---|
| V4 (giữ) | 6/7 | 3/8 | 1/8 | 6/7 | 86,5 | |
| **V4c**, tới vết nứt đầu tiên | 6/7 | 3/8 | 1/8 | 0/7 | 90,5 | `EQUAL` |
| V4c-hết, mọi gói nhãn 0 | 6/7 | 5/8 | 4/8 | 6/7 | 90,5 | `WORSE` |
| V4c-yên, trước khi góc lệch 0,3° | 6/7 | 3/8 | 2/8 | 6/7 | 92,5 | `EQUAL` |
| V4c-sạt, coi 4:48 là mốc sạt | 5/7 | 3/8 | 2/8 | 0/7 | 80,0 | `EQUAL` |

Theo gói (chỉ mô tả, 141 gói của 8 lần cũ):

| Bản | Accuracy | Precision | Recall | F1 | ROC-AUC |
|---|---|---|---|---|---|
| V4 | 0,794 | 0,873 | 0,724 | 0,791 | 0,843 |
| V4c | 0,787 | 0,859 | 0,724 | 0,786 | 0,796 |
| V4c-hết | 0,426 | 0,469 | 0,500 | 0,484 | 0,497 |
| V4c-yên | 0,759 | 0,789 | 0,763 | 0,776 | 0,843 |
| V4c-sạt | 0,610 | 0,652 | 0,592 | 0,621 | 0,718 |

- **V4c trúng và báo sớm ở đúng những lần đo như V4.** Từng seed: trúng 5 đến 6, sớm hoặc sai 2 đến 3.
- **Nhãn "không sạt" cho mọi gói làm hỏng mô hình.** Hệ số của độ lệch góc đổi từ 3,30 xuống −0,50, tức mô hình học rằng nghiêng nhiều thì an toàn. AUC còn 0,497, bằng đoán mò. Đúng điều đã lo ở mục 2.
- **Điểm đáng chú ý:** phép thử giả định "có rung do tưới, góc đứng yên" giảm từ 6/7 xuống 0/7 với V4c. Đây là dữ liệu do mình đặt ra, không phải số đo, và V4c-yên thì không giảm. Nó là gợi ý, chưa phải bằng chứng, rằng V4c bớt nhầm nước với đất dịch. Phải kiểm bằng lần đo có tưới với cảm biến trên tấm cứng.
- Bốn lần không tưới: V4c không báo lần nào. run12: V4c và V4 cùng báo từ 140 s sau gói đầu. run15 (**trong tập học**): V4c vẫn báo từ 97 s sau khi tưới, 3 gói trước vết nứt, dù các gói ấy được dạy nhãn 0.
- Dự đoán: đúng ở V4c, V4c-yên, V4c-sạt; với V4c-hết đúng ở hệ số góc, sai ở chỗ số lần trúng không giảm mà số lần báo sớm tăng.

**Chốt:** giữ V4. V4c không đưa vào hệ thống, không đóng băng thành file mô hình. Không thử thêm nhãn hay cách cắt nào cho tới khi có lần đo mới. Lần đo trên tấm cứng, nếu có, chấm bằng V4 trước; V4c học lại được bằng script này với seed 17 để chấm cạnh.

**Được viết:** "Học thêm lần đo 30/12 (các gói trước vết nứt đầu tiên) không làm thay đổi kết quả khi bỏ từng lần đo: trúng 6/7, báo quá sớm hoặc sai 3/8, như trước." Không viết là đã finetune thành công hay mô hình đã phân biệt được nước với đất trượt.
