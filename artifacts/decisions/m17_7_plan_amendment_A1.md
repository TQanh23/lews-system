# m17_7 A1: thử kết hợp AI2 và tăng cường dữ liệu cho mô hình máng

Ngày 2026-12-28. Quynh hỏi: "có thể kết hợp option 1 và 2 không. Có thể tăng cường dl không". File này và script `experiments/live/m17_7/m17_7_a1_variants.py` được commit **trước lần chạy đầu tiên** của các biến thể. Kết quả thêm ở mục 4 sau khi chạy.

Lần chạy đầu (08:09 UTC) bị cắt sau 100 giây, chưa in ra kết quả nào. Script sau đó chỉ sửa cho nhanh (gom lần gọi AI2, chạy song song), không đổi biến thể, khoảng giá trị hay cách chấm.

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

## 4. Kết quả (28/12, 08:12 UTC)

Bảy lần có sạt, một lần không sạt. Biến thể có tăng cường: trung vị của 5 seed.

| Biến thể | Bắt được | Báo quá sớm hoặc sai | Báo trước, trung vị (s) | Phép thử phụ: báo khi góc giữ yên | So với V0 |
|---|---|---|---|---|---|
| V0 đã khóa | 6/7 | 2/8 | 115,5 | 3/7 | mốc |
| V1 thêm AI2 | 6/7 | 2/8 | 121,5 | 3/7 | `EQUAL` |
| V2 cả hai cùng báo | 6/7 | 2/8 | 115,5 | 3/7 | `EQUAL` |
| V3 tăng cường | 6/7 | 2/8 | 106,5 | 6/7 | `EQUAL` |
| V4 tăng cường + AI2 | 6/7 | 1/8 | 105,5 | 6/7 | `EQUAL` |
| V5 tăng cường + đứng yên giả định | 5/7 | 1/8 | 110,0 | 0/7 | `EQUAL` |
| V6 = V5 + AI2 | 5/7 | 1/8 | 110,0 | 0/7 | `EQUAL` |

- **AI2 không thêm được gì đo được.** V2 cho kết quả trùng V0 ở cả 8 lần đo: lúc V0 bắt đầu báo thì AI2 đã khác Normal. m17_6 cho thấy ranh giới Normal của AI2 là một ngưỡng rung, mà rung đã là đầu vào của V0.
- **Tăng cường thường (V3, V4) không hơn**, và ở phép thử phụ còn báo khi góc giữ yên nhiều hơn (6/7 so với 3/7).
- **V5, V6 đổi lấy:** lần đo 4 hết báo quá sớm, lần đo 9 (sạt nhanh) bị bỏ lỡ. 0/7 ở phép thử phụ là do cách dạy, không phải bằng chứng. Hệ số cho thấy mô hình dồn trọng số sang góc nghiêng (4,56 so với 2,14).
- Không biến thể nào báo ở lần không tưới 28/12 (p lớn nhất 0,14–0,20).
- Kiểm tra: V0 tính lại trong script này có hệ số bằng file đã khóa (lệch lớn nhất của mean, scale, coef, intercept, τ là 0).

- **Chấm lại với cửa sổ 120 s** (bằng nhãn học; thêm sau góp ý trên PR): số bắt được không đổi, báo quá sớm hoặc sai là 3/8 cho V0–V4 và 2/8 cho V5, V6. Lợi thế 1/8 của V4 biến mất. Không biến thể nào hơn V0 từ 2 lần đo.
- V2 ban đầu tính bằng P(Warning) + P(Critical) > 0,5; đã sửa thành nhãn AI2 khác Normal như mục 1. Kết quả từng lần đo không đổi.

**Kết luận** (28/12 Quynh sau đó chọn V4 cho PoC, xem A2; phần dưới là kết luận lúc chạy)**:** V0 giữ nguyên là mô hình chính. Hệ số của 6 mô hình học trên cả 8 lần đo đã khóa trong `m17_7_a1_models.json` để chấm kèm ở kịch bản 1. V5 là biến thể đáng xem nhất ở kịch bản 1: nếu đo thật mà V0 báo sai còn V5 thì không, đó là lý do để mở một amendment mới, không phải để đổi ngay.

**Được viết:** "Thêm xác suất của AI2 và tăng cường dữ liệu không cải thiện mô hình trên 8 lần đo (thăm dò)." **Không viết:** số bản tăng cường như số mẫu đo; 0/7 ở phép thử phụ như tỷ lệ báo sai.
