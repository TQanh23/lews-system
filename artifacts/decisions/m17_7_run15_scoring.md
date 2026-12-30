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

## 5. Kết quả (30/12/2026, sau khi có CSV và ảnh)

CSV 69 gói, SHA256 `46fc845ac1320c8ad702a202fa6a4f9a3148da7ebfae9e1ffb1da1ff8cdc0c84`, không khởi động lại. CSV và ảnh không đưa vào git. Phần 1 đến 4 giữ nguyên như lúc commit `a6f80a1`.

**Xếp loại tạm: không sạt (xem mục 7, chờ thêm ảnh).** Ảnh phút 2:12, 4:48 và 6:00 (không có ảnh 3:00) cho thấy các vết nứt rời nhau ở hai bên cảm biến. Vết dài nhất, bên phải, chiếm khoảng 4/10 bề rộng hộp (ước bằng mắt trên ảnh 4:48). Không có một bậc hở liền quá nửa bề rộng, không lộ đáy, khối đất phía dưới chưa tụt. Người đọc ảnh đã biết mức cảnh báo từ file mốc, nên đây không phải đọc mù.

| Bộ báo | Gói báo lúc chưa tưới | Bắt đầu báo (giây sau khi tưới) | Số gói báo trong 36 gói từ lúc tưới | Kết quả |
|---|---|---|---|---|
| V4 (mức Warning đang dùng) | 0 | 27 (p = 0,505), giữ liên tục từ 57 | 32 | báo sai |
| Critical | 0 | 87, giữ tới hết | 28 | báo sai |
| V0 | 0 | 67 | 30 | báo sai |
| V4b | 0 | 27 | 34 | báo sai |
| Luật nghiêng 0,3° | 0 | 27, giữ liên tục từ 57 | 32 | báo sai |
| Đồng hồ 90 s | 0 | 90 | không đếm | báo sai |

- **Đọc ảnh khác đi cũng không cứu được V4.** Nếu coi mốc sạt là bất kỳ lúc nào từ 2:27 trở đi, gói báo đầu tiên của V4 và của luật nghiêng vẫn sớm hơn 120 s, tức vẫn là báo sớm (khi đó đồng thời tính là trúng). Với Critical thì ranh giới là 3:27.
- **V4 không hơn luật nghiêng ở lần này.** Hai bên báo cùng gói đầu tiên và cùng số gói.
- Báo sai theo định nghĩa không có nghĩa là đất đứng yên: góc tăng một chiều từ khoảng 0:57 tới 34°, và nứt hiện từ khoảng 2:02. Lần này không tách được "báo vì nước" khỏi "báo vì đất dịch". Gói 0:27 và 0:57 có p sát 0,5 trong khi rung vừa tăng khoảng 7 lần.
- So với vết nứt đầu tiên (2:02 đến 2:12), chỉ mô tả: Warning giữ liên tục sớm hơn khoảng 65 đến 75 s, Critical khoảng 35 đến 45 s.

**So với máy chủ lúc đo:** 55/55 gói cùng có p thì p của V4 và Critical lệch không quá 3e-16, mức trùng 68/68. Gói 38 tới sau gói 49 nên dịch vụ dự báo từ chối (`packet arrived out of order`), không có mức. Nhãn AI2 trùng 69/69, độ tin cậy lệch không quá 4e-16. Phần B5 (m17_6) về nhãn trực tiếp như vậy đạt trên file này; SHA256 của file AI2 trên máy đo vẫn chưa có nên B5 chưa đóng.

**Nếu cho gói này qua `lews-app`:** gói 38 vừa trễ hơn 75 s vừa sai thứ tự nên mở nhầm một phiên mới chỉ có một gói. Đây là giới hạn đã ghi ở đầu `lews/lab/core.py`. Đoạn tưới không bị ảnh hưởng.

**Tổng số liệu ngoài tập học của V4:** bốn lần không tưới không báo lần nào; hai lần có tưới mà không đạt định nghĩa sạt (run12, run15) đều báo, và cả hai lần cảm biến đều nghiêng nhiều. Chưa có lần có tưới mà cảm biến đứng yên. Nhãn `M17_7_REPLAY_ONLY` và `M17_8_REPLAY_ONLY` giữ nguyên cho tới khi biết `lews-app` có được nối lúc đo hay không. Không đổi mô hình, ngưỡng hay định nghĩa.

## 6. Ghi chú thêm của người đo (nhận 30/12 lúc 17:12, sau khi đã chấm)

Quynh: "ở 30s giây cuối đất có sạt nhẹ", hiểu là phút 5:32 đến 6:02 của video. File mốc ghi đoạn này không thấy nứt hay bùn tiến triển rõ.

- **Số đo có dấu hiệu phù hợp:** từ phút 5:27 đến 5:37 góc tăng 3,3° trong một gói, bước lớn nhất cả lần đo, rồi thêm 1,1° và dừng ở khoảng 34°. Đây là suy luận, góc không cho biết khối đất trượt bao xa.
- **Xếp loại không đổi.** Ảnh 6:00 chưa có bậc hở quá nửa bề rộng hộp và chưa lộ đáy, nên "sạt nhẹ" này không đạt định nghĩa mốc sạt. Định nghĩa giữ nguyên.
- **Nếu vẫn thử coi đó là mốc sạt** (bất kỳ lúc nào trong 5:32 đến 6:02): Warning giữ từ 0:57 tức sớm hơn 275 đến 305 s, Critical từ 1:27 tức sớm hơn 245 đến 275 s. Cả hai, và cả luật nghiêng, đều báo sớm ngoài cửa sổ 120 s lẫn 180 s. Vì mức được giữ liên tục nên cách chấm đồng thời tính là trúng, giống các lần đo khác vừa trúng vừa báo sớm. Kết luận "có báo quá sớm hoặc sai" như vậy không phụ thuộc cách đọc này.

## 7. Xếp loại chuyển thành CHƯA CHẮC (30/12, 17:20)

Lúc 17:13 Quynh nói thêm: "có lộ đáy nhưng có thể do góc quay". Lộ đáy là một vế của định nghĩa mốc sạt, nên chữ "không sạt" ở mục 5 và 6 chỉ còn là xếp loại tạm theo ba ảnh. Định nghĩa không đổi; chờ ảnh hoặc đoạn video lúc thấy đáy.

Xem lại ảnh phóng to (528 × 938 điểm ảnh):
- Không nhận ra chỗ nào lộ đáy ở phút 2:12, 4:48, 6:00.
- Mục 5 viết "các vết nứt rời nhau", vẫn đúng, nhưng thiếu một ý: ở 4:48 vết bên phải chạy từ gần cảm biến tới thành hộp (khoảng 43 % bề rộng), các vết bên trái chạy từ thành hộp tới sát cảm biến (khoảng 35 %). Cộng lại chiếm phần lớn bề rộng, chỉ đứt ở chỗ cảm biến. Chưa thấy chênh cao rõ giữa hai mép để gọi là bậc hở.

Kết quả cho mọi cách đọc, t_s tính bằng giây sau khi tưới, cửa sổ 120 s:

| | Không có mốc sạt | Có mốc sạt tại t_s |
|---|---|---|
| V4 (Warning), luật nghiêng 0,3° | báo sai | trúng; đồng thời báo quá sớm nếu t_s > 147 (2:27) |
| Critical | báo sai | trúng nếu t_s từ 107 (1:47) trở đi; đồng thời báo quá sớm nếu t_s > 207 (3:27) |
| Đồng hồ 90 s | báo sai | trúng nếu t_s từ 110 (1:50) trở đi; đồng thời báo quá sớm nếu t_s > 210 (3:30) |

- Vết nứt rõ hai bên chỉ có từ 2:45, nên mốc sạt nếu có cũng khó sớm hơn 2:45. Khi đó V4 và luật nghiêng **luôn bị tính là báo quá sớm hoặc sai**. Điều chưa biết chỉ là có được cộng thêm một lần "báo trúng" hay không.
- Nếu lộ đáy ở 30 giây cuối (5:32 trở đi) thì Critical cũng vừa trúng vừa báo quá sớm.
- Dù cách nào, run15 vẫn là lần đo ngoài tập học, ghi riêng, không cộng vào 6/7 và 3/8.

## 8. Xét 8 ảnh từ phút 5:10 đến 6:01 (30/12, 17:30)

Ảnh ở phút 5:10, 5:20, 5:27, 5:32, 5:37, 5:45, 5:55, 6:01, không đưa vào git.

- **Bậc hở:** không có. Hệ vết nứt ở 6:01 gần như ở 4:48, không thấy chênh cao rõ, khối đất phía dưới không tụt. Lưỡi bùn dưới đèn đỏ có thêm vài nhánh từ 5:20 rồi dừng.
- **Lộ đáy:** không có mảng đáy nào nhìn rõ. Có hai đốm trắng nhỏ sát ống tưới dưới, mỗi đốm khoảng 2 đến 3 % bề rộng hộp. Đốm A (trái) là một vệt dài bị ống che một phần nên lúc thấy lúc không theo góc máy, có từ 4:48. Đốm B (phải) có hình khối gọn, màu ấm hơn thành hộp, giống một viên đá. Ảnh không đủ nét để khẳng định đốm A là đáy hộp hay đá.

**Chốt: không sạt**, vì định nghĩa cần vách sụt mở rõ. Chỉ đổi nếu người đo xác nhận tại hộp rằng đốm A hoặc B là đáy hộp. Khi đó mốc sạt là khung hình đầu tiên thấy đốm ấy, không muộn hơn 4:48 với đốm A và 5:10 với đốm B; V4, luật nghiêng và Critical đều vừa trúng vừa báo quá sớm theo bảng ở mục 7, trừ khi video cho thấy đốm ấy có từ trước 3:27 (Critical) hoặc trước 2:27 (V4). Quy tắc này ghi trước khi có câu trả lời.
