# m17_7: cách chấm lần đo có tưới 30/12/2026 (run15), chốt trước khi có CSV

**Ghi lúc 30/12/2026, khoảng 16:50 giờ VN.** Lúc này mới có file mốc, chưa có CSV. File mốc đã kèm mức mà máy chủ ghi trong lúc đo, nên người viết đã biết đại khái kết quả của V4 và Critical. Vì vậy bản này chỉ áp dụng các định nghĩa đã commit hoặc đã viết từ trước, không đặt định nghĩa mới.

## 1. Lần đo này là gì

- 30/12, tưới từ 16:19:22, tắt máy bơm khoảng 16:24:54 (Quynh xác nhận "tắt máy" là tắt máy bơm), video dừng 16:25:24. "Setup như cũ", không đo lại góc và lưu lượng.
- Nứt đầu tiên thấy ở phút 2:02 đến 2:12, nứt rõ hai bên ở 2:45 đến 3:00, mảng bùn nhỏ chảy ở 4:32 đến 4:56. File mốc ghi không thấy sụt cả khối hay lộ đáy.
- Cảm biến xoay tới khoảng 34° so với đầu lần đo.

## 2. Xếp loại theo quy tắc cũ

| Quy tắc | Nguồn | Áp vào run15 |
|---|---|---|
| Mốc sạt = khung hình đầu tiên có bậc hở quá nửa bề rộng hộp, hoặc lộ đáy | `flume_lr_plan.md` mục 2, 23/12 | Theo chữ trong file mốc thì không có, nên là lần **không sạt**. Cần xem ảnh 3:00, 4:48 và 6:00 để chắc vết nứt hai bên không phải bậc hở quá nửa bề rộng. |
| Lần không sạt có bất kỳ gói báo nào là báo sai | cùng file, mục 6 | V4, Critical, luật nghiêng và đồng hồ 90 s đều chấm theo câu này |
| Cảm biến trên tấm cứng, góc lệch không quá 0,3° | `m17_8_three_levels_plan.md` mục 5 | Không phải lần đó. Đối chứng này vẫn thiếu. |
| P7: nút thật chạy trực tiếp với LEWS, có tưới | `m17_7_ai_primary_plan.md` mục 6 | Chưa tính, trừ khi `lews-app` được nối trong lúc đo. Lần này chạy qua `server.js` và dịch vụ dự báo của Hoàng Khắc Anh Nhật. Nhãn `*_REPLAY_ONLY` giữ nguyên. |

Nếu ảnh cho thấy có bậc hở đạt định nghĩa thì mốc sạt là khung hình đầu tiên đạt, và chấm như lần có sạt: trúng khi có báo trong 120 đến 20 s trước mốc, báo sớm khi có báo trước 120 s. Người đọc ảnh chỉ dựa vào ảnh, không dựa vào mức cảnh báo.

## 3. Khi có CSV

1. Ghi SHA256, đếm gói, kiểm khởi động lại.
2. Chạy `m17_7_score_run.py` (V4, V0, V4b, luật nghiêng) và mức của `m17_8_levels.py` với hệ số đã khóa. Không học lại, không đổi ngưỡng.
3. So từng gói với `flumeForecast` máy chủ đã ghi (p và mức). Khớp thì xem như file AI2 và hệ số trên máy đo cho cùng kết quả ở lần này; SHA256 của file AI2 trên máy đó vẫn phải kiểm riêng (B5 của m17_6).
4. Báo kèm luật nghiêng và đồng hồ cạnh mô hình.
5. Khoảng cách tới vết nứt đầu tiên và tới lúc bùn chảy chỉ mô tả. Không gọi là thời gian báo trước lúc sạt, không cộng vào 6/7.

Gói mất: 5–9, 11–35, 37, đều trước khi tưới khoảng 4 phút. Mốc nền là 6 gói tới đầu tiên (0–4 và 10), đều lúc chưa tưới. Từ gói 44 trở đi đủ gói k−2 và k−6, tức cả đoạn tưới chấm được bằng mô hình.

## 4. Không dùng để học

run15 không đưa vào tập học, giống run12 (A3). Theo định nghĩa thì mọi gói có nhãn 0, trong khi đất nứt và cảm biến xoay 34°; học như vậy là dạy mô hình bỏ qua góc nghiêng. Gán nhãn 1 thì trái định nghĩa.
