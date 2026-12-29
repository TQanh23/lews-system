# m17_7 A5: gộp dữ liệu mô phỏng máng vào phần học của mô hình nút thật

Ngày 2026-12-29. Quynh: "gộp dl mô phỏng". Hiểu là đưa dữ liệu mô phỏng máng của Hoàng Khắc Anh Nhật (repo `landside`, `d3e86b0`) vào phần học, cùng dữ liệu đo. File này và `experiments/live/m17_7/m17_7_a5_sim.py` được commit **trước lần chạy đầu tiên**; kết quả thêm ở mục 6.

**V4 đã khóa vẫn là mô hình chính** cho tới khi Quynh quyết khác, dù kết quả ra sao.

## 1. Đã biết trước khi chốt (chỉ xem dữ liệu, chưa học gì)

- Module 4 của `landside` sinh đúng năm đại lượng nút thật gửi, cùng cửa sổ 10 s, nên tính được năm đầu vào của mô hình nhỏ. Về kỹ thuật thì gộp được.
- Mô phỏng chỉ có 3 lần chạy (70, 80, 90 phút). Trạng thái chia theo phần trăm thời gian (20, 50, 85 %), không theo cơ học. Trong từng trạng thái, rung và gyro gần như không đổi.
- Lệch so với đo thật: gyro tăng thêm trước lúc sạt khoảng 0,53 độ/s ở mô phỏng, 0,08 độ/s ở đo thật (trung vị); góc đổi trong 20 s khoảng 0,1° so với 1,3°. Từ lúc bắt đầu rung tới lúc sạt là 45 đến 60 phút ở mô phỏng, 1 đến 4 phút ở đo thật.
- AI2 học từ chính ba lần chạy này, nên V4 đã mang sẵn thông tin mô phỏng. Trên dòng mô phỏng, hai xác suất AI2 gần như chép lại nhãn trạng thái.

## 2. Ba cách đưa mô phỏng vào

| Mã | Dữ liệu mô phỏng | Nhãn 1 |
|---|---|---|
| S1 | 3 lần chạy có sẵn, cắt tại lúc bắt đầu `sliding` | còn không quá 120 s tới lúc `sliding`, cùng nghĩa với nhãn đo thật |
| S2 | 3 lần chạy có sẵn, giữ hết | trạng thái `Critical` (nhãn gốc của Anh Nhật; nghĩa là "đang sạt", không phải "sắp sạt") |
| S3 | 40 lần sinh lại bằng mã module 4, co thời gian: yên 70 s, rồi từ mở nước tới `sliding` dài ngẫu nhiên trong khoảng ngắn nhất đến dài nhất của **các lần đo trong phần học** | như S1 |

S3 giữ nguyên biên độ rung, gyro, góc, tỷ lệ `disturbance` : `pre_sliding` (30 : 35) và phần `sliding` 15 % của Anh Nhật; chỉ đổi thời gian. Độ ẩm theo công thức module 2 (20 % + 0,25 %/mm, 40 mm/h).

Mỗi cách chạy **gộp** (đo thật + mô phỏng) và **chỉ mô phỏng**, ở hai cấu hình như A4: (a) 7 đầu vào có AI2, phần đo thật có 10 bản biến đổi, là bảng chính; (b) 5 đầu vào, không tăng cường. Mốc là cùng cấu hình không có mô phỏng: V4 ở (a), V0 ở (b).

Không dùng `landside_v2` (nhãn theo hệ số an toàn): ở đó sạt xảy ra 45 đến 93 phút sau mưa và góc chỉ đổi khoảng 0,09° trước lúc sạt (ghi nhận 23/12), nên dạy mô hình rằng góc gần như đứng yên cũng là sắp sạt.

## 3. Cách học

Hồi quy logistic C = 1, ngưỡng 0,5, như V4. Trong mỗi nguồn (đo thật, mô phỏng) hai lớp được cân bằng; tổng trọng số của mô phỏng bằng tổng trọng số của đo thật. Không dò tỷ lệ này. Không dò tham số nào khác. Kiểm tra: bỏ mô phỏng đi phải ra lại đúng V4 và V0 của A1.

## 4. Cách chấm và quy tắc

- Chỉ chấm trên **lần đo thật bị bỏ ra**, như A4: 8 lần (7 sạt, 1 không), cửa sổ chính 120 s, kèm 180 s, 5 seed lấy trung vị, phép thử góc đứng yên, 4 lần không tưới. Không báo cáo điểm nào chấm trên mô phỏng.
- Nhãn `BETTER` / `WORSE` / `EQUAL` theo quy tắc A1 so với mốc cùng cấu hình, ở 120 s.
- Nếu một cách gộp ở cấu hình (a) ra `BETTER`: báo Quynh và đề xuất chấm trên lần đo mới trước khi thay V4. Nếu không: giữ V4, không thử thêm cách gộp hay tỷ lệ khác.
- Tám lần đo đã xem nhiều lần, nên kết quả chỉ mô tả.

## 5. Dự đoán trước

- Gộp: phần lớn `EQUAL`. S1 có thể làm mô hình bớt dựa vào rung, vì mô phỏng rung mạnh hàng chục phút mà nhãn vẫn 0.
- Chỉ mô phỏng: S2 gần như không báo trước lúc sạt, vì gyro đo thật chưa bao giờ tới mức `Critical` của mô phỏng. S3 báo ngay khi nước làm rung nút.

## 6. Kết quả (chạy 29/12, sau commit `5268120`)

Bỏ mô phỏng đi thì ra lại đúng V4 và V0 của A1 ở mọi lần đo. Trung vị 5 seed, chấm trên lần đo thật bị bỏ ra.

| Học từ | Báo trúng | Sớm/sai, 120 s | Sớm/sai, 180 s | Góc đứng yên | Không tưới | So với mốc |
|---|---|---|---|---|---|---|
| **(a) 7 đầu vào, có tăng cường** | | | | | | |
| Chỉ đo thật (V4, đang dùng) | 6/7 | 3/8 | 1/8 | 6/7 | 0/4 | mốc |
| Gộp S1 | 5/7 | 3/8 | 2/8 | 1/7 | 0/4 | EQUAL |
| Gộp S2 | 5/7 | 3/8 | 2/8 | 2/7 | 0/4 | EQUAL |
| Gộp S3 | 6/7 | 3/8 | 2/8 | 3/7 | 0/4 | EQUAL |
| Chỉ mô phỏng S1 | 5/7 | 2/8 | 1/8 | 0/7 | 0/4 | EQUAL |
| Chỉ mô phỏng S2 | 5/7 | 0/8 | 0/8 | 0/7 | 0/4 | EQUAL |
| Chỉ mô phỏng S3 | 7/7 | 3/8 | 2/8 | 3/7 | 0/4 | EQUAL |
| **(b) 5 đầu vào, không tăng cường** | | | | | | |
| Chỉ đo thật (V0) | 6/7 | 3/8 | 2/8 | 3/7 | 0/4 | mốc |
| Gộp S1 | 5/7 | 3/8 | 2/8 | 2/7 | 0/4 | EQUAL |
| Gộp S2 | 5/7 | 3/8 | 2/8 | 2/7 | 0/4 | EQUAL |
| Gộp S3 | 6/7 | 3/8 | 2/8 | 3/7 | 0/4 | EQUAL |
| Chỉ mô phỏng S1 | 5/7 | 2/8 | 1/8 | 0/7 | 0/4 | EQUAL |
| Chỉ mô phỏng S2 | 5/7 | 1/8 | 1/8 | 0/7 | 0/4 | EQUAL |
| Chỉ mô phỏng S3 | 7/7 | 4/8 | 3/8 | 5/7 | 0/4 | EQUAL |

S3 học chỉ từ mô phỏng dao động mạnh theo seed: cấu hình (a) trúng 5 đến 7, sớm hoặc sai 3 đến 6.

- **Gộp không cải thiện.** Không cách gộp nào `BETTER`; số lần báo sớm vẫn là 3 và vẫn ở run4, run6, run8. S1 và S2 còn bỏ sót thêm run9. S3 không đổi hai số đếm ở 120 s. Giữ V4, không thử thêm cách gộp hay tỷ lệ khác.
- Điểm được duy nhất là phép thử góc đứng yên giảm từ 6/7 xuống 1 đến 3/7. Đó là dữ liệu đặt ra, chưa có lần đo thật nào kiểm.
- **Dự đoán sai ở S2.** Mô hình chỉ học mô phỏng, nhãn `Critical`, trúng 5/7 và không báo sớm lần nào ở (a). Xem lại sau khi chạy: nó gần như một ngưỡng "góc đã lệch khoảng 3° so với lúc đầu" (trùng 98 % số gói). Tức nó xác nhận khối đất đang dịch nhiều, và bỏ sót đúng hai lần sạt nhanh (run7, run9). Số 0/8 cũng sát mép: ở run6 nó báo đúng 120 s trước lúc sạt, trong khi mốc sạt sai số 5 đến 10 s.
- Theo quy tắc đã chốt nó là `EQUAL` (kém một lần trúng, hơn ba lần báo sớm), không phải tốt hơn.

**Chốt cho lần đo mới (P7):** ngoài V4 và V4b, chấm thêm mô hình chỉ học mô phỏng S2 cấu hình (a), hệ số đã đóng băng ở `experiments/live/m17_7/m17_7_a5_sim_only_model.json`. Không dùng nó trong sản phẩm. (Thay ngày 29/12 bởi `m17_8_three_levels_plan.md`: dùng cho mức Critical của nút thật.)

Dữ liệu mô phỏng không ghi chung vào file dữ liệu đo nào; script đọc thẳng từ repo `landside` và gắn `SIMULATED_SENSOR`.
