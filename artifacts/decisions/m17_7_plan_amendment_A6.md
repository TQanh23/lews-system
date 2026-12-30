# m17_7 A6: SVM học từ dữ liệu gộp đo thật và mô phỏng, và một SVM ba lớp thay cho hai mô hình

Ngày 2026-12-30. Quynh: "tại sao phải tách thành 2 mô hình v4 và critical và có thể thử gộp data và sử dụng svm không". File này và `experiments/live/m17_7/m17_7_a6_svm.py` được commit **trước lần chạy đầu tiên**; kết quả thêm ở mục 7.

**Bổ sung 15:06, vẫn trước khi xem số nào** (Quynh: "gộp 2 cái được không", "ý mình là cái svm"). Hiểu là một SVM ba lớp học từ dữ liệu gộp, cho cả Warning lẫn Critical. Phép này là chính; SVM hai lớp chỉ làm mốc đối chiếu. Lần chạy đầu (sau commit `df07fa8`) dừng ở lỗi in bảng, chưa in ra số nào. Thêm: biến thể chính (mục 3) và phép kiểm nguồn dữ liệu (mục 4).

**Chỉ để so sánh.** V4 (mức Warning) và mô hình chỉ học mô phỏng (mức Critical) giữ nguyên trong hệ thống dù kết quả ra sao. A5 đã chốt "không thử thêm cách gộp hay tỷ lệ khác"; A6 giữ đúng ba cách gộp và tỷ lệ của A5, chỉ đổi loại mô hình theo yêu cầu của Quynh.

## 1. Đã biết trước khi chốt

- A4: SVM hai lớp chỉ học đo thật trúng 6/7, sớm hoặc sai 3/8 (7 đầu vào) và 2/8 (5 đầu vào). A5: gộp mô phỏng không cải thiện hồi quy logistic.
- Đã đếm số gói theo thời gian tới lúc sạt (chưa học gì): mỗi lần sạt có khoảng 6 gói trong 60 s cuối và 6 gói trong 60 s đầu sau mốc sạt.

## 2. Nhãn ba lớp cho dữ liệu đo thật

**Đây là quy ước đặt ra để thử, không phải nhãn đo được.** Dữ liệu đo thật không có nhãn Normal, Warning, Critical; chỉ có mốc sạt đọc từ video (sai số 5 đến 10 s). Nhãn gốc của Hoàng Khắc Anh Nhật chia theo phần trăm thời gian: Warning kéo dài 45 đến 60 phút, Critical là trạng thái `sliding`, tức **đang sạt**. Không chép thẳng tỷ lệ đó sang máng được. Thử hai cách gán, chốt trước:

| Mã | Normal | Warning | Critical |
|---|---|---|---|
| D1, cùng nghĩa với nhãn gốc | còn hơn 120 s, hoặc lần không sạt | còn không quá 120 s | 60 s đầu tính từ sau mốc sạt (đang sạt) |
| D2, theo thời gian còn lại | như D1 | còn 60 đến 120 s | còn không quá 60 s |

D1 dùng các gói sau mốc sạt, V4 không dùng. Gói muộn hơn 60 s sau mốc sạt bị bỏ vì không rõ đất còn chuyển động không. Không gán Critical theo góc nghiêng, vì khi đó mô hình chỉ chép lại ngưỡng góc đã đặt.

## 3. Mô hình

SVM RBF của A4: C = 1, gamma `scale`, chuẩn hóa đầu vào, cân bằng lớp. Không dò tham số. Ba lớp: `SVC` một-đấu-một của scikit-learn, mức là lớp `predict` trả về, không có ngưỡng nào để chỉnh. Cân bằng và gộp như A5: trong mỗi nguồn các lớp nặng bằng nhau, tổng trọng số mô phỏng bằng tổng trọng số đo thật.

**Hai lớp (mức Warning):** chỉ đo thật, gộp S1, S2, S3, chỉ mô phỏng S1, S2, S3; ở cả hai cấu hình của A4 (a: 7 đầu vào có tăng cường; b: 5 đầu vào).

**Ba lớp (thay cặp V4 + Critical):** cấu hình (a), là đầu vào của cặp đang dùng.
- D1: chỉ đo thật; gộp và chỉ mô phỏng với S1 (3 lần chạy có sẵn, nhãn tính như đo thật), S2 (3 lần chạy có sẵn, nhãn gốc Normal/Warning/Critical), S3 (40 lần co thời gian như A5, nhãn tính như đo thật).
- D2: chỉ đo thật; gộp và chỉ mô phỏng với S1, S3. Không có S2 vì nhãn gốc khác nghĩa.

**Biến thể chính: D1, gộp S3.** Lý do chọn trước: hai nguồn dùng cùng nghĩa nhãn và cùng thang thời gian. Các biến thể ba lớp khác là phụ, để xem kết quả có phụ thuộc cách gán nhãn hay cách gộp không.

**Mốc:** V4, cặp V4 + Critical (Critical nếu mô hình chỉ học mô phỏng cho p ≥ 0,5, không thì Warning nếu V4 cho p ≥ 0,5), và SVM chỉ học đo thật. Kiểm tra: SVM chỉ đo thật và V4 phải ra lại đúng số A4 ở mọi lần đo.

## 4. Cách chấm

- Như A4 và A5: bỏ từng lần đo thật, 8 lần (7 sạt), 5 seed lấy trung vị, cửa sổ 120 đến 20 s, kèm 180 s, phép thử góc đứng yên, 4 lần không tưới. Không chấm trên mô phỏng.
- Với ba lớp, "báo" là mức Warning trở lên. Thêm cho riêng Critical: số lần có Critical trong đoạn 120 đến 20 s trước lúc sạt, số lần Critical sớm hơn 120 s hoặc ở lần không sạt, số lần Critical trong 60 s sau mốc sạt.
- **Mô hình có chỉ phân biệt mô phỏng với đo thật không.** Trọng số đã làm hai nguồn có cùng tỷ lệ ba lớp, nên biết nguồn không giúp đoán lớp. Vẫn kiểm hai số: (1) một SVM cùng đầu vào đoán nguồn của gói, chấm trên lần đo thật bị bỏ ra và mô phỏng không dùng khi học (S3 sinh với seed khác; S1, S2 bỏ ra một trong ba lần chạy); AUC gần 1 nghĩa là hai nguồn nằm ở hai vùng tách rời; (2) tỷ lệ gói đo thật mà SVM gộp và SVM chỉ đo thật cho cùng mức. Nếu (1) gần 1 và (2) rất cao thì phần mô phỏng hầu như không tác động lên dự báo ở nút thật.
- Số theo gói (F1, AUC, ma trận nhầm lẫn 3 × 3) chỉ mô tả.

## 5. Quy tắc

`BETTER` / `WORSE` / `EQUAL` như A1: tốt hơn khi không kém ở cả hai số đếm và hơn ít nhất 2 lần đo ở một số đếm.
- Hai lớp: so với V4, và so với SVM chỉ đo thật cùng cấu hình (câu hỏi "gộp có giúp SVM không").
- Ba lớp: so với cặp V4 + Critical, một lần ở mức báo chung, một lần ở riêng mức Critical (trúng và sớm).
- Tám lần đo đã xem nhiều lần nên kết quả chỉ mô tả. Dù có `BETTER` cũng không thay mô hình; cần lần đo mới. Không thử thêm cách gộp, nhãn hay tham số sau khi thấy kết quả.

## 6. Dự đoán trước

- Hai lớp: gộp phần lớn `EQUAL` so với SVM chỉ đo thật. Chỉ mô phỏng kém ổn định hơn logistic, vì SVM RBF không ngoại suy: gói đo thật xa vùng mô phỏng nhận điểm gần hằng số.
- Ba lớp D1: Critical hiếm khi bật trước lúc sạt, chủ yếu sau mốc sạt. D2: hay nhầm Warning với Critical vì mốc 60 s không có dấu hiệu vật lý riêng.
- Kiểm nguồn: AUC trên 0,95, vì gyro và góc của hai nguồn khác thang (A5 mục 1).
- Số lần báo sớm không giảm rõ, vì các mô hình sai ở cùng các lần đo.

Dữ liệu mô phỏng (`landside`, `d3e86b0`) và dữ liệu đo là của Hoàng Khắc Anh Nhật. Dòng mô phỏng gắn `SIMULATED_SENSOR`, đo thật `PHYSICAL_SENSOR_LAB`, không ghi chung vào file nào.

## 7. Kết quả (chạy 30/12, sau commit `880c8d4`)

SVM chỉ đo thật và V4 ra lại đúng số A4 ở mọi lần đo. Sau khi chốt chỉ sửa phần in bảng, thêm bảng Excel và hình; số đếm của hai lần chạy trùng nhau. Trung vị 5 seed, chấm trên lần đo thật bị bỏ ra.

**Ba lớp**

| Mô hình | Báo trúng | Sớm/sai, 120 s | Góc đứng yên | Không tưới | Critical trước sạt | Critical sớm/sai | Critical trong 60 s sau | So với cặp: báo chung / Critical |
|---|---|---|---|---|---|---|---|---|
| **Cặp V4 + Critical (đang dùng)** | 6/7 | 3/8 | 6/7 | 0/4 | 5/7 | 0/8 | 7/7 | mốc |
| **D1, gộp S3 (phép chính)** | 4/7 | 3/8 | 2/7 | 0/4 | 2/7 | 0/8 | 6/7 | WORSE / WORSE |
| D1, gộp S1 | 4/7 | 3/8 | 2/7 | 0/4 | 2/7 | 0/8 | 6/7 | WORSE / WORSE |
| D1, gộp S2 | 4/7 | 2/8 | 2/7 | 0/4 | 3/7 | 0/8 | 6/7 | EQUAL / WORSE |
| D1, chỉ đo thật | 4/7 | 4/8 | 3/7 | 0/4 | 3/7 | 1/8 | 6/7 | WORSE / WORSE |
| D1, chỉ mô phỏng S1 / S2 / S3 | 6, 7, 7 | 4, 6, 5 | 1, 7, 7 | 0, 1, 4 | 5, 5, 5 | 4, 2, 5 | 7, 7, 7 | EQUAL / WORSE cả ba |
| D2, gộp S1 | 5/7 | 3/8 | 1/7 | 0/4 | 4/7 | 1/8 | 6/7 | EQUAL / EQUAL |
| D2, gộp S3 | 5/7 | 3/8 | 2/7 | 0/4 | 4/7 | 1/8 | 6/7 | EQUAL / EQUAL |
| D2, chỉ đo thật | 6/7 | 3/8 | 6/7 | 0/4 | 3/7 | 1/8 | 6/7 | EQUAL / WORSE |
| D2, chỉ mô phỏng S1 / S3 | 7, 2 | 5, 1 | 4, 2 | 0, 0 | 7, 0 | 5, 0 | 7, 0 | EQUAL / EQUAL; EQUAL / WORSE |

**Hai lớp (đối chiếu)**

| Học từ | (a) trúng | (a) sớm/sai | (a) góc đứng yên | (b) trúng | (b) sớm/sai | (b) góc đứng yên |
|---|---|---|---|---|---|---|
| Hồi quy logistic (V4 ở a, V0 ở b) | 6/7 | 3/8 | 6/7 | 6/7 | 3/8 | 3/7 |
| SVM, chỉ đo thật | 6/7 | 3/8 | 5/7 | 6/7 | 2/8 | 1/7 |
| SVM, gộp S1 / S2 / S3 | 5, 5, 5 | 3, 3, 3 | 1, 1, 1 | 5, 5, 5 | 2, 2, 2 | 2, 0, 2 |
| SVM, chỉ mô phỏng S1 / S2 / S3 | 7, 5, 7 | 5, 2, 6 | 4, 0, 7 | 6, 5, 7 | 4, 2, 4 | 0, 0, 6 |

Tất cả `EQUAL` so với V4. So với SVM chỉ đo thật: `EQUAL`, trừ chỉ mô phỏng S1 ở (b) là `WORSE`.

**Kiểm nguồn:** đoán được gói là đo thật hay mô phỏng gần như tuyệt đối, ROC-AUC 0,998 đến 0,999. SVM gộp cho cùng mức với SVM chỉ đo thật ở 90 đến 95 % số gói (ba lớp; phép chính 91 %) và 95 đến 98 % (hai lớp).

- **Một SVM ba lớp thay được cặp về mặt kỹ thuật, nhưng không tốt hơn ở biến thể nào.** Phép chính kém cặp đang dùng ở cả hai mức: bỏ sót thêm run5 và run9 (báo 11 và 12 s trước lúc sạt, sau mép 20 s), và Critical bật trước lúc sạt ở 2 thay vì 5 lần.
- Critical ít bật trước lúc sạt một phần do quy ước D1: ở đó Critical nghĩa là "đang sạt". Đổi sang D2 thì Critical trước sạt lên 4/7 nhưng có một lần quá sớm, và mức báo chung vẫn thiếu một lần trúng so với cặp. Kết quả phụ thuộc vào quy ước nhãn, trong khi không có quy ước nào đo được.
- **Gộp mô phỏng hầu như không đổi dự báo.** Hai nguồn nằm ở hai vùng tách rời, nên SVM RBF học hai vùng riêng. Mô hình không đoán lớp bằng cách nhận ra nguồn (hai nguồn có cùng tỷ lệ lớp), nhưng phần học từ mô phỏng cũng ít chuyển sang đo thật. Chỉ mô phỏng S3, nhãn D1, báo cả 4 lần không tưới.
- Điểm được: báo ở phép thử góc đứng yên giảm từ 6/7 còn 2/7, đi kèm bỏ sót nhiều hơn. Giống A5, đây là dữ liệu đặt ra.
- Dự đoán: đúng ở hai lớp (gộp `EQUAL`), ở kiểm nguồn, ở số lần báo sớm không giảm rõ. D1 đúng một phần: Critical chủ yếu sau mốc sạt nhưng vẫn bật trước ở 5 lần, trong đó 3 lần chỉ 3 đến 12 s trước.

**Số theo gói của ba lớp (thêm 15:25 theo yêu cầu của Quynh, chỉ mô tả, seed có macro-F1 đứng giữa).** Chỉ so hai dòng cùng nhãn.

| Mô hình | Nhãn | Số gói | Accuracy | Balanced accuracy | Macro-F1 | F1 Normal | F1 Warning | F1 Critical |
|---|---|---|---|---|---|---|---|---|
| Cặp V4 + Critical | D1 | 183 | 0,557 | 0,617 | 0,518 | 0,797 | 0,186 | 0,571 |
| SVM ba lớp, gộp S3 (phép chính) | D1 | 183 | 0,667 | 0,690 | 0,662 | 0,744 | 0,513 | 0,729 |
| SVM ba lớp, chỉ đo thật | D1 | 183 | 0,667 | 0,685 | 0,659 | 0,771 | 0,532 | 0,674 |
| Cặp V4 + Critical | D2 | 141 | 0,695 | 0,623 | 0,611 | 0,809 | 0,286 | 0,739 |
| SVM ba lớp, gộp S3 | D2 | 141 | 0,638 | 0,563 | 0,560 | 0,825 | 0,305 | 0,550 |

Theo gói, SVM hơn cặp ở D1 và kém ở D2. Ở D1, 48 trong 76 gói Warning được cặp báo Critical trước lúc sạt; quy ước D1 tính đó là sai, còn cách chấm theo lần đo tính là báo trước. Cặp cũng không học theo D1 hay D2. Vì vậy số theo gói phản ánh quy ước nhãn nhiều hơn khả năng cảnh báo, và kết luận vẫn theo lần đo.

**Chốt:** giữ cặp V4 + Critical. Không thử thêm nhãn, cách gộp hay tham số cho tới khi có lần đo mới.
