# m17_7 A6: SVM học từ dữ liệu gộp đo thật và mô phỏng, và một SVM ba lớp thay cho hai mô hình

Ngày 2026-12-30. Quynh: "tại sao phải tách thành 2 mô hình v4 và critical và có thể thử gộp data và sử dụng svm không". File này và `experiments/live/m17_7/m17_7_a6_svm.py` được commit **trước lần chạy đầu tiên**; kết quả thêm ở mục 7.

**Chỉ để so sánh.** V4 (mức Warning) và mô hình chỉ học mô phỏng (mức Critical) giữ nguyên trong hệ thống dù kết quả ra sao. A5 đã chốt "không thử thêm cách gộp hay tỷ lệ khác"; A6 giữ đúng ba cách gộp và tỷ lệ của A5, chỉ đổi loại mô hình theo yêu cầu của Quynh.

## 1. Đã biết trước khi chốt

- A4: SVM hai lớp chỉ học đo thật trúng 6/7, sớm hoặc sai 3/8 (7 đầu vào) và 2/8 (5 đầu vào). A5: gộp mô phỏng không cải thiện hồi quy logistic.
- Đã đếm số gói theo thời gian tới lúc sạt (chưa học gì): mỗi lần sạt có khoảng 6 gói trong 60 s cuối và 6 gói trong 60 s đầu sau mốc sạt.

## 2. Nhãn ba lớp cho dữ liệu đo thật

Dữ liệu đo thật không có nhãn Normal, Warning, Critical; chỉ có mốc sạt đọc từ video (sai số 5 đến 10 s). Nhãn gốc của Hoàng Khắc Anh Nhật chia theo phần trăm thời gian: Warning kéo dài 45 đến 60 phút, Critical là trạng thái `sliding`, tức **đang sạt**. Không chép thẳng tỷ lệ đó sang máng được. Thử hai cách gán, chốt trước:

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

**Mốc:** V4, cặp V4 + Critical (Critical nếu mô hình chỉ học mô phỏng cho p ≥ 0,5, không thì Warning nếu V4 cho p ≥ 0,5), và SVM chỉ học đo thật. Kiểm tra: SVM chỉ đo thật và V4 phải ra lại đúng số A4 ở mọi lần đo.

## 4. Cách chấm

- Như A4 và A5: bỏ từng lần đo thật, 8 lần (7 sạt), 5 seed lấy trung vị, cửa sổ 120 đến 20 s, kèm 180 s, phép thử góc đứng yên, 4 lần không tưới. Không chấm trên mô phỏng.
- Với ba lớp, "báo" là mức Warning trở lên. Thêm cho riêng Critical: số lần có Critical trong đoạn 120 đến 20 s trước lúc sạt, số lần Critical sớm hơn 120 s hoặc ở lần không sạt, số lần Critical trong 60 s sau mốc sạt.
- Số theo gói (F1, AUC, ma trận nhầm lẫn 3 × 3) chỉ mô tả.

## 5. Quy tắc

`BETTER` / `WORSE` / `EQUAL` như A1: tốt hơn khi không kém ở cả hai số đếm và hơn ít nhất 2 lần đo ở một số đếm.
- Hai lớp: so với V4, và so với SVM chỉ đo thật cùng cấu hình (câu hỏi "gộp có giúp SVM không").
- Ba lớp: so với cặp V4 + Critical, một lần ở mức báo chung, một lần ở riêng mức Critical (trúng và sớm).
- Tám lần đo đã xem nhiều lần nên kết quả chỉ mô tả. Dù có `BETTER` cũng không thay mô hình; cần lần đo mới. Không thử thêm cách gộp, nhãn hay tham số sau khi thấy kết quả.

## 6. Dự đoán trước

- Hai lớp: gộp phần lớn `EQUAL` so với SVM chỉ đo thật. Chỉ mô phỏng kém ổn định hơn logistic, vì SVM RBF không ngoại suy: gói đo thật xa vùng mô phỏng nhận điểm gần hằng số.
- Ba lớp D1: Critical hiếm khi bật trước lúc sạt, chủ yếu sau mốc sạt. D2: hay nhầm Warning với Critical vì mốc 60 s không có dấu hiệu vật lý riêng.
- Số lần báo sớm không giảm rõ, vì các mô hình sai ở cùng các lần đo.

Dữ liệu mô phỏng (`landside`, `d3e86b0`) và dữ liệu đo là của Hoàng Khắc Anh Nhật. Dòng mô phỏng gắn `SIMULATED_SENSOR`, đo thật `PHYSICAL_SENSOR_LAB`, không ghi chung vào file nào.
