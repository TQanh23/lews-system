# m17_5 plan: hai cảnh báo tách riêng, khu vực theo tuần (LSA) và sensor

Ngày 2026-12-25. Viết trước khi có code. Code ở `TQanh23/lews-app` (nhánh `claude/project-thread-yh9864`), plan và chỗ lệch ở repo này. Thay plan m17_4. Chỉ để chạy demo ĐATN.

## 1. Yêu cầu

Quynh, 25/12: "Mình muốn kiểu lsa phân riêng với sensor. Kiểu lsa sẽ báo khu vực có thể sạt trong tuần còn sensor báo realize, không gộp 2 phần với nhau" và "Nút thật ghép với hệ thống". Đề xuất ghép LSA với mưa dự báo 7 ngày đã được Quynh đồng ý ("Theo hướng đấy").

| | Khu vực trong tuần | Sensor |
|---|---|---|
| Trả lời | nơi nào có thể sạt trong 7 ngày tới | nút nào đang có dấu hiệu bất thường |
| Đầu vào | lsa2_8 + mưa dự báo Open-Meteo | số đo của chính nút (nút mô phỏng: thêm mưa 72 h của WSR như cũ) |
| Đơn vị | huyện cũ, kèm km² lớp High | từng nút, gồm nút thật |
| Nhịp | mỗi 3 giờ | mỗi gói tin |
| Tin nhắn | không, chỉ hiện trên app | như cũ (m16_10, m17_3) |

Hai bên không đọc kết quả của nhau. Không còn mức chung.

## 2. Cảnh báo khu vực trong tuần

**Luật.** Lưới 0,1° (gần cỡ ô của các mô hình thời tiết toàn cầu), chỉ lấy ô có ít nhất một pixel lớp High của lsa2_8. Với mỗi ô, tính tổng mưa 72 giờ lớn nhất trong các cửa sổ kết thúc trong 7 ngày tới; cửa sổ được tính cả mưa đã rơi trước lúc ra bản tin. Ô vượt khi tổng này ≥ 80 mm. Huyện được báo khi có pixel High nằm trong ô vượt; km² High trong các ô vượt dùng để xếp thứ tự.

**Vì sao 80 mm / 72 h.** Lấy đúng tham số `r_mm` của WSR (m14_4), để không đặt thêm một ngưỡng mới không có căn cứ. Nó được chọn trên chuỗi HYDRUS-1D cho luật có thêm điều kiện độ ẩm đất. Dùng riêng cho mưa vùng là mượn, **chưa kiểm chứng**: không có số liệu sạt lở theo tuần để đo tỉ lệ đúng hay báo thừa. Không trích con số phát hiện nào cho cảnh báo này.

**Báo cáo lsa2_8 ghi bản đồ "must not be used for warning".** Câu đó vẫn đúng: bản đồ đứng một mình không nói được thời điểm và không phải xác suất. Ở đây LSA chỉ chọn nơi, mưa dự báo chọn thời gian, và kết quả là minh họa cho luồng xử lý của prototype. Trang luôn ghi "minh họa, chưa kiểm chứng", không gửi tin nhắn từ phần này, và nói rõ nơi ngoài lớp High vẫn có thể sạt.

**Dữ liệu.** Open-Meteo Forecast API, `hourly=precipitation` (tổng của giờ trước đó, mm), `past_days=3`, `forecast_days=8`, một yêu cầu cho mọi ô. Nhãn `WEATHER_MODEL`. Mất mạng thì giữ bản tin cũ và trang ghi bản tin đã cũ (quá 12 giờ). Ô thiếu mưa thì không kết luận.

**Chế độ phát lại để demo.** Mùa khô thì danh sách thường trống. Lệnh `python -m lews.area replay --date 2024-09-07` lấy mưa lưu trữ của Historical Forecast API và ghi một bản tin riêng, trang ghi rõ "phát lại". Chuỗi này ghép từ những giờ đầu của mỗi lần chạy mô hình, nên **không** cho thấy độ đúng của dự báo trước 7 ngày. Ngày trên chọn vì bão Yagi, đã biết là mưa lớn: đây là minh họa, không phải đánh giá.

**Nơi đặt.** Gói mới `lews.area` (service `area` trong compose), ghi `results/m17_5/area_week_{now,replay}.json`; API đọc file qua `GET /api/area`. Không thêm bảng, không migration.

## 3. Mức sensor

`fuse()` không còn được gọi trong vòng live. Mức của nút mô phỏng lấy thẳng từ lớp thời gian:

| Lớp thời gian | Trước (nút lớp High) | Trước (Medium / Low) | Nay, mọi nút |
|---|---|---|---|
| Low: không luật nào bật | WATCH | ADVISORY / NORMAL | **NORMAL** |
| Medium: WSR bật | WARNING | WATCH / ADVISORY | **WARNING** |
| High: W3 (nghiêng) bật | DANGER | WARNING | **DANGER** |
| UNKNOWN: sensor không đủ tin cậy | NODE_DEGRADED | NODE_DEGRADED | **NODE_DEGRADED** |

Chọn cách này vì WSR là luật cảnh báo chính của đồ án, và nó giữ nguyên thời điểm WARNING/DANGER của nút lớp High (`DEMO_I6`). Nút lớp Medium và Low nay cũng báo khi WSR bật, nên số tin của chúng tăng; ghi số thật ở mục 6. `ADVISORY`, `WATCH`, `SPATIAL_UNKNOWN` không còn được tạo mới, chỉ còn trong dữ liệu cũ.

- Tin nhắn bỏ phần "vị trí SITE_HIGH", vì đó là lớp LSA. Do đó `event_id` đổi. Ngưỡng gửi, thời gian chờ và kênh giữ nguyên.
- `fuse()`, ma trận 3 × 3 và test của nó **giữ lại** trong code, vì pack m16_1 và các gate cũ được tính bằng nó.

**Nút thật.** Vào chung phần "Cảnh báo sensor" ở Tổng quan và Thông báo, với tên trạng thái và cảnh báo thử nghiệm riêng của m17_3. Không gán NORMAL..DANGER: luật 0,3° / 20 s chưa phân biệt được đất trượt với rung do bắt đầu tưới. Không gán vị trí trên bản đồ, không WSR, không R7. `lews.lab`, bảng, ngưỡng và tin nhắn của nó không đổi, nên **A1–A5 của m17_3 còn giá trị và buổi đo A6 không bị ảnh hưởng**. Dịch vụ tắt thì chỉ hiện một dòng, các phần khác vẫn chạy.

## 4. Giao diện (React)

- **Tổng quan:** phần 1 khu vực trong tuần (bản đồ tô viền huyện được báo, bảng huyện), phần 2 sensor (bảng nút, dòng nút thật, thanh đỏ khi nút thật có cảnh báo chưa xác nhận, tin gần nhất).
- **Bản đồ:** thêm viền huyện được báo; chấm nút chỉ hiện mức sensor.
- **Theo dõi nút:** mức sensor kèm một câu lý do; bỏ lớp nhạy cảm.
- **Thông báo:** thêm bảng cảnh báo của nút thật.
- **Giới thiệu:** hai chuỗi xử lý, bảng luật mới thay ma trận.
- App Streamlit cũ: chỉ sửa chữ cho khớp luật mới, không thêm phần khu vực.

## 5. Kiểm tra

| Mã | Đạt khi |
|---|---|
| S1 TÁCH | Đổi lớp LSA của nút, mọi cột của vòng live giữ nguyên. Đổi mưa dự báo, bảng `live_*` giữ nguyên |
| S2 MỨC | Bảng mục 3 đúng trên mọi tổ hợp; `DEMO_I6` vẫn WARNING 2017-07-03 08:10 UTC; live = batch từng bin (m16_12 G1, G2) |
| S3 LUẬT MƯA | Chuỗi tự đặt: 79,9 mm không báo, 80 mm báo; mưa rơi hết trước khi ra bản tin và cửa sổ đã qua thì không báo; ô thiếu dữ liệu không thành "không báo" |
| S4 DIỆN TÍCH | Tổng km² High theo huyện lệch dưới 1 % so với `share_top10 × valid_area_km2` của lsa2_8 (huyện trên 100 km²) |
| S5 MẤT MẠNG | API trả lỗi: giữ bản tin cũ, đánh dấu cũ; chưa có bản tin nào: trang nói rõ, không hiện "an toàn" |
| S6 | Toàn bộ test cũ (trừ phần luật đã đổi), lint, build, CI đạt |
| S7 MÁY QUYNH | Gọi Open-Meteo thật một lần `now`, một lần `replay`; Docker lên đủ service. Môi trường đám mây không gọi được Open-Meteo nên không đo ở đó |

## 6. Ảnh hưởng tới phần đã có

- **Gate cũ:** sys_split2 G5 (lews-app = lews-system từng ô) từ nay lệch ở cột `level`, theo thiết kế; các cột khác phải còn bằng. m17_1 G1/G4 và số đo tin nhắn m16_10/m16_12 thuộc bản trước. m14 (WSR, R7) và m12 (W3) không liên quan.
- **Đồ án:** đoạn mô tả ghép mức 3 × 3, sơ đồ kiến trúc và ảnh màn hình phải viết lại. Số thời lượng mức, số tin theo lớp vị trí của pack m16_1 chỉ được trích là "thiết kế ghép trước đó".
- **Nâng cấp máy đang chạy:** dừng các lượt đang chạy (`python -m lews.live status`, rồi `python -m lews.live stop <RUN_ID>` cho từng lượt) trước khi build lại, để một lượt không chứa cả mức cũ lẫn mức mới.
- **CLAUDE.md của lews-app** sửa trong cùng PR: nút thật có mặt ở Tổng quan và Thông báo nhưng vẫn không vào mức NORMAL..DANGER.

## 7. Kết quả ở môi trường đám mây và chỗ lệch (thêm sau khi có code)

**Số tin, 60 ngày, luật gửi giữ nguyên** (cùng chuỗi trạng thái, đổi mỗi cách ra mức):

| Preset | Trước | Nay |
|---|---|---|
| `DEMO_I6` (lớp High) | 5 tin | 5 tin, cùng thời điểm và mức |
| `FAULTS_I20` (lớp Medium) | 15 tin, đều WARNING | 23 tin: 8 WARNING, 15 DANGER |
| `MARKOV_I3` (lớp High) | 1 tin | 1 tin |

Đếm trên cả 60 ngày; vòng live không gửi 17 ngày lịch sử đầu. `FAULTS_I20` vượt trần 20 tin mỗi lượt nếu bật gửi thật cho cả chuỗi, trần giữ nguyên.

| Mã | Kết quả |
|---|---|
| S1 | PASS. `process()` không còn nhận lớp LSA; `area` và chuỗi sensor không import nhau (test kiến trúc) |
| S2 | PASS. `DEMO_I6` WARNING 2017-07-03 08:10 UTC, live = batch |
| S3 | PASS |
| S4 | PASS. Lệch tối đa 0,2 % ở các huyện lớn. TX Nghĩa Lộ và TP Yên Bái có dưới 0,1 km² lớp High mà vẫn có thể được báo, trang ghi "< 0,1" |
| S5 | PASS, với phần thay thế cho Open-Meteo |
| S6 | PASS trên SQLite. Test PostgreSQL (`pg`) bị bỏ qua ở đây, chạy trên CI |
| S7 | CHƯA ĐO. Môi trường đám mây không gọi được Open-Meteo và không build Docker; đo trên máy Quynh |

**Lệch so với mục 4.** D1: "Không có phần khu vực" ở app Streamlit như dự kiến, nhưng chú giải bản đồ của nó vẫn liệt kê cả các mức cũ. D2: tên hàng "Mức ghép" trên đồ thị đổi thành "Mức của nút" ở cả hai app.
