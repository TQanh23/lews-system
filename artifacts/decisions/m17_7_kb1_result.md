# m17_7: kết quả kịch bản 1 (phủ nilon, có tưới), 28/12/2026 16:00–16:05

File đo `landslideds_sensors_data10.csv` (của Hoàng Khắc Anh Nhật, không đưa vào git), SHA256 `cca6408d490cdbaa3003f151b1fbac5c5100ba85fac270094760961096804159`, 31 gói, không mất gói. Chấm bằng `m17_7_score_run.py` với bản V4 đã khóa (`m17_7_flume_model_ai2.json`, SHA256 `1493dff5d77626451440110f3be0edf3dec71ea6e11d7949bd80952ef3f8b35a`, A2). Không học lại, không chỉnh ngưỡng.

## 1. Theo đúng quy tắc đã khóa

Báo sai, nhãn **`WATER_SHORTCUT`**: có gói p ≥ 0,5 ở lần đo không thấy sạt (A2 mục 3; dự đoán trước là khoảng 80 % sẽ như vậy). V0, V5, luật nghiêng và đồng hồ cũng báo.

| | Gói báo đầu tiên | p lớn nhất ở gói 7–13 (đang tưới, luật chưa báo) | p lớn nhất cả lần đo | Số gói báo |
|---|---|---|---|---|
| V4 (chính) | 14 (16:02:57), p = 0,515 | 0,384 | 0,996 | 17 |
| V0 | 14, p = 0,546 | 0,435 | 0,985 | 17 |
| V5 | 15 (16:03:07), p = 0,609 | 0,289 | 0,999 | 16 |
| Luật nghiêng 0,3° / 20 s | 14, đổi 0,93° | lớn nhất 0,26° | | 17 |

p của V4 ở gói 7–13: 0,196; 0,384; 0,285; 0,244; 0,343; 0,317; 0,371. Từ gói 14 tới hết đều báo. AI2 cho nhãn Warning ở cả 24 gói từ lúc tưới (gói 7).

## 2. Sai lệch: điều kiện đối chứng không đạt

- Kịch bản 1 cần đất và cảm biến đứng yên. Thực tế góc tăng một chiều từ khoảng 0° lên 12,1°. Theo ghi chép, dải đất phía trên để hở và nước rơi lên đó; không thấy nứt hay sụt ở phần nhìn được, còn phần dưới nilon thì không thấy.
- Sai lệch này được người chạy phép đo và phiên điều phối ghi ra từ log và video **trước khi có điểm AI**.
- Plan không có quy tắc cho trường hợp này. Nhãn ở mục 1 vì vậy **giữ nguyên**, kèm ghi chú: tên nhãn nói về lối tắt "có nước thì báo", mà lần đo này không chứng minh được lối tắt đó. Mô hình bắt đầu báo cùng gói với luật nghiêng, khi góc đã đổi khoảng 1°.
- Kịch bản 1 coi như **chưa trả lời được** câu "tưới mà đất đứng yên thì mô hình có báo không".

**Bổ sung sau khi có điểm AI (ảnh Quynh chụp 28/12 lúc 16:51:31, sau khi kéo nilon xuống, SHA256 `09decaf9…`, không đưa vào git).** Có một vết nứt chạy gần hết bề ngang khối đất, đi qua đúng chỗ cảm biến nghiêng. Khối đất phía dưới chưa trượt hẳn. Quynh xác nhận: trước khi phủ nilon đất không nứt; gỡ nilon lúc 16:50 thì thấy vết nứt ngay. Vậy vết nứt mở trong khoảng từ lúc phủ tới 16:50, không phải do gỡ nilon. Khả năng cao nhất là trong run12, lúc cảm biến nghiêng dần tới 12,1°; đây là suy luận, vì có hai khoảng không ghi dữ liệu (16:05:37 tới khoảng 16:24 và 16:27:27–16:50) và video không thấy phần đất dưới nilon. Ở run13 (16:24:07–16:27:27) cảm biến đứng yên. Ảnh ủng hộ việc đất đã dịch chuyển thật, không chỉ là cảm biến bị nước hay nilon kéo. Không có giờ nứt để gán nhãn từng gói, nên kết quả ở mục 1, nhãn và việc không đưa run12 vào học đều **không đổi**.

## 3. Đọc thêm (mô tả, làm sau khi thấy số)

- Trong 7 gói đầu khi tưới (70 giây), rung cao gấp khoảng 5–9 lần mức nền mà V4 không báo. Đây là một lần đo, các gói liền nhau, góc đã trôi tới 0,5°.
- Rung lần này (trung vị 0,025 g) nằm giữa các lần tưới cũ (0,012–0,039 g). Ở các lần rung mạnh hơn, phép thử giữ góc đứng yên vẫn cho p tới 0,60–0,66, nên chưa loại được lối tắt.
- V4, V0 và luật báo cùng một gói. Không có gì để nói AI sớm hơn luật.
- Cả luật lẫn mô hình chỉ thấy cảm biến nghiêng. Chúng không phân biệt được đất trượt với cảm biến bị nước, nilon kéo xoay.

## 4. Quy tắc cho lần đối chứng sau (viết trước khi đo, không áp dụng ngược cho lần này)

- **Cách đo:** gắn cảm biến lên tấm cứng cố định vào máng, tưới như thường, không để nước vào đất dưới tấm. Bật nút ít nhất 70 s trước khi mở nước, tưới ít nhất 3 phút, để yên 2 phút sau khi tắt.
- **Hợp lệ** khi góc không lệch quá 0,3° so với trung vị 6 gói đầu ở mọi gói. Kiểm điều này trước khi chấm AI. Không hợp lệ thì vẫn báo số, không gọi là đối chứng.
- Hợp lệ mà có gói p ≥ 0,5: `WATER_SHORTCUT` được xác nhận. Không gói nào: ghi "không báo ở 1 lần tưới khi cảm biến đứng yên", không nêu tỷ lệ.
- Mô hình, ngưỡng và cách chấm giữ như A2.

## 5. Được viết

"Ở lần phủ nilon có tưới, cả mô hình lẫn luật nghiêng đều báo khi cảm biến nghiêng dần tới 12° dù video không cho thấy sạt. Lần đo này không giữ được cảm biến đứng yên nên chưa dùng làm đối chứng cho rung do tưới. Sau khi gỡ nilon thấy một vết nứt ngang qua chỗ đặt cảm biến, chưa có trước khi phủ; không ghi được thời điểm nứt." Không viết là mô hình đã vượt qua kịch bản 1, và không bỏ lần đo này khỏi báo cáo.
