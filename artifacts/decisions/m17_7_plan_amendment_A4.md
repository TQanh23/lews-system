# m17_7 A4: so sánh các mô hình khác cho nút thật (mô tả, để viết báo cáo)

Ngày 2026-12-29. Quynh hỏi: "tại sao lại chọn mô hình đó", "có thể so sánh các mô hình khác để viết vào báo cáo không". File này và `experiments/live/m17_7/m17_7_a4_compare.py` được commit **trước lần chạy đầu tiên**. Kết quả thêm ở mục 5.

**V4 đã khóa vẫn là mô hình chính dù mô hình nào ra số cao hơn.** V4 là lựa chọn của Quynh ngày 28/12, trước bảng này. Tám lần đo đã được xem nhiều lần, nên bảng chỉ mô tả, không phải kiểm định, và không dùng để chọn lại mô hình.

## 1. Mô hình và tham số (chốt, không dò, không thêm sau khi xem kết quả)

| Mã | Mô hình | Tham số |
|---|---|---|
| LR | Hồi quy logistic (V4 / V0) | C = 1, cân bằng lớp |
| RF | Random Forest | 500 cây, lá ≥ 3, cân bằng lớp (như `forest()` đã có) |
| GB | Gradient boosting | 100 cây sâu 3, tốc độ học 0,1, trọng số cân bằng lớp |
| SVM | SVM nhân RBF | C = 1, gamma `scale`, cân bằng lớp; báo khi hàm quyết định ≥ 0 |
| KNN | k láng giềng gần nhất | k = 5 |
| MLP | Mạng nơ-ron một lớp ẩn | 8 nút, alpha = 0,01, tối đa 2 000 vòng, trọng số cân bằng lớp |
| MAHA | Khoảng cách Mahalanobis, không nhãn | báo khi d² vượt phân vị 99,9 % của χ² 5 bậc tự do |
| IF | Isolation Forest, không nhãn | 500 cây, ngưỡng mặc định của scikit-learn |

- LR, RF, GB, SVM, KNN, MLP chạy ở **hai cấu hình**: (a) như V4, 7 đầu vào có AI2 và 10 bản biến đổi mỗi lần đo, là bảng chính; (b) như V0, 5 đầu vào, không tăng cường.
- Mọi mô hình có nhãn báo khi điểm ≥ 0,5 (SVM: ≥ 0). Đầu vào được chuẩn hóa, trừ RF và GB.
- MAHA và IF chỉ học "trạng thái bình thường" từ 4 lần không tưới ngày 28/12 (run10, 11, 13, 14), 5 đầu vào, không dùng nhãn sạt nào và không học từ 8 lần đo dùng để chấm. Bốn lần này cùng một khối đất.
- Mốc không học: luật nghiêng 0,3° trong 20 s, đồng hồ 90 s sau khi mở nước.

## 2. Cách chấm

- Bỏ từng lần đo trên 8 lần như A1 (7 lần sạt, 1 lần không). Cửa sổ chính **120 s**, kèm 180 s. Bản biến đổi chỉ sinh từ lần đo trong phần học.
- Mô hình có yếu tố ngẫu nhiên hoặc có tăng cường: 5 seed (17, 29, 41, 53, 67), lấy trung vị, kèm nhỏ nhất và lớn nhất.
- Phép thử giữ góc đứng yên của A1 (rung như lúc tưới, góc không đổi), đếm trên 7 lần có tưới. Đây là dữ liệu đặt ra.
- Số lần báo ở 4 lần không tưới 28/12, mô hình học trên cả 8 lần cũ. MAHA và IF đã học từ chính các lần này nên không tính.
- Theo từng gói, gộp 8 lần đo: ROC-AUC và F1 của nhãn "sạt trong 120 s tới". Các gói trong một lần đo phụ thuộc nhau nên không có khoảng tin cậy và không dùng làm kết luận.
- So với V4 theo quy tắc `BETTER` / `WORSE` / `EQUAL` của A1, ở cửa sổ 120 s. Với 8 lần đo và nhiều mô hình, một nhãn `BETTER` đơn lẻ có thể do may rủi.

## 3. Dự đoán trước

- Các mô hình có nhãn: phần lớn `EQUAL` với V4. RF ở cấu hình (b) đã biết trước từ mục 2 của plan (6/7, 3/8 ở 120 s, 2/8 ở 180 s), nên dòng đó không mới.
- MAHA và IF: báo ngay khi nước bắt đầu làm rung nút, tức bắt đủ nhưng báo quá sớm ở hầu hết các lần, vì chúng chỉ biết "khác lúc yên" chứ không biết "sắp sạt".

## 4. Dùng kết quả

- Được đưa cả bảng vào báo cáo, gồm cả mô hình tốt hơn V4 nếu có, luật nghiêng, đồng hồ và n = 8.
- Không viết "V4 được chọn vì tốt nhất". Lý do chọn là lý do thiết kế: ít tham số so với 8 lần đo, đọc được hệ số, chạy bằng numpy không cần nạp file joblib.

## 5. Kết quả

Chưa chạy.
