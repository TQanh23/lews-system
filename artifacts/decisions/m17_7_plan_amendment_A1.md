# m17_7 A1: thử kết hợp AI2 và tăng cường dữ liệu cho mô hình máng

Ngày 2026-12-28. Quynh hỏi: "có thể kết hợp option 1 và 2 không. Có thể tăng cường dl không". File này và script `experiments/live/m17_7/m17_7_a1_variants.py` được commit **trước lần chạy đầu tiên** của các biến thể. Kết quả thêm ở mục 4 sau khi chạy.

**Không đổi:** `m17_7_flume_model.json` (V0) vẫn là mô hình chính cho phép thử kịch bản 1, dù kết quả ở đây ra sao.

## 1. Biến thể (chốt, không thêm sau khi xem kết quả)

| Mã | Nội dung |
|---|---|
| V0 | Mô hình đã khóa: 5 đặc trưng nghiêng và rung |
| V1 | V0 thêm 2 đầu vào: xác suất Warning và Critical của AI2 |
| V2 | V0 báo **và** AI2 khác Normal thì mới báo |
| V3 | V0 học thêm dữ liệu tăng cường |
| V4 | V3 thêm 2 đầu vào của AI2 |
| V5 | V3 học thêm các lần giả định "có tưới, đất đứng yên" |
| V6 | V5 thêm 2 đầu vào của AI2 |

- **Tăng cường (V3–V6):** 10 bản biến đổi cho mỗi lần đo: kéo giãn thời gian sau khi mở nước × 0,75–1,33; biên độ nghiêng × 0,7–1,4; mức rung thay đổi theo thang log với hệ số lấy từ 0,5–2; nhiễu góc 0,03°.
- **Đứng yên giả định (V5, V6):** 5 bản cho mỗi lần sạt: giữ rung đo được, góc giữ ở giá trị ban đầu cộng nhiễu 0,03°, gyro không quá 0,2 °/s, nhãn 0. Đây là dữ liệu do mình đặt ra, không phải đo.
- Bản tăng cường chỉ sinh từ các lần đo trong phần học. AI2 chấm lại trên số đã biến đổi. Các biến thể có tăng cường chạy 5 seed (17, 29, 41, 53, 67), lấy trung vị.
- Hồi quy logistic, C = 1, ngưỡng 0,5 cho mọi biến thể.

## 2. Cách chấm

- Bỏ từng lần đo, bắt được và báo sai như mục 2 của plan.
- Phép thử phụ (mô tả): trên lần đo được giữ lại, giữ góc đứng yên như trên và xem mô hình có báo không (đếm trên 7 lần có tưới). V5 và V6 học đúng dạng dữ liệu này nên có lợi sẵn ở phép thử phụ. Chỉ kịch bản 1 đo thật mới trả lời được.
- `BETTER`: không kém V0 ở cả hai số, và hơn ít nhất 2 lần đo ở một số. `WORSE`: ngược lại. Còn lại `EQUAL`. Chênh 1 lần đo không được coi là khác nhau.

## 3. Dùng kết quả

- Kịch bản 1 chấm bằng V0 trước. Các biến thể, đã khóa hệ số trong `m17_7_a1_models.json`, chấm kèm để so sánh.
- Muốn thay V0 bằng một biến thể thì cần kịch bản 1 đo thật ủng hộ và một amendment mới.

## 4. Kết quả

(chưa chạy)
