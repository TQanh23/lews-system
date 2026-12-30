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
