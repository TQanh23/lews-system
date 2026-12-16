# m16_11 deviations

## D1 (2026-12-15): G2 so tên với các dòng huyện của bảng tóm tắt, bỏ dòng tổng tỉnh

Lần build đầu: G2 FAIL chỉ vì `names_match_summary` = false. `lsa2_8_district_summary.csv` có 10 dòng: 9 huyện và dòng tổng `Yen Bai (province)`; code so 9 tên huyện với cả 10 dòng. Đây là lỗi của phép so trong script, không phải của dữ liệu: SHA256 nguồn khớp, 9 huyện, số liệu chép đúng, hình hợp lệ, lệch diện tích lớn nhất 0,20 %, nhãn trong huyện. Sửa: so với các dòng khác `Yen Bai (province)`. Ngưỡng và các điều kiện khác của G2 không đổi.

## D2 (2026-12-16): điểm đặt tên huyện = tâm khó tiếp cận (polylabel), không phải representative_point

Kiểm trên máy Quynh (16/12): ở khung toàn tỉnh, nhãn "TX Nghĩa Lộ" và "Văn Chấn" chồng lên nhau. Nguyên nhân: `representative_point()` đặt nhãn Văn Chấn ở 104,574° E, 21,569° N, chỉ cách nhãn Nghĩa Lộ khoảng 33 × 13 px ở zoom 9,25 (Nghĩa Lộ là vùng lọt trong Văn Chấn). Sửa trong builder: nhãn đặt ở `shapely.ops.polylabel` của phần lớn nhất của hình đã giản lược, sai số 0,0005° (bằng mức giản lược). Văn Chấn chuyển về 104,807° E, 21,454° N; tám huyện kia xê dịch ít. Không còn cặp nhãn nào cách nhau dưới 100 × 18 px ở zoom 9,25 (test `test_labels_do_not_overlap_at_province_zoom`). Điều kiện G2 "nhãn nằm trong huyện" không đổi và vẫn PASS. Ảnh PNG 30 m và mọi số liệu huyện không đổi (cùng SHA256); chỉ `label_lon`/`label_lat` trong `m16_11_districts.geojson` đổi.

## D3 (2026-12-16): đọc bảng tóm tắt lsa2_8 dạng chữ rồi `float()`

Trên máy Quynh (pandas 3.0.2) test `test_districts_match_lsa2_8_summary` FAIL: `0.051676252850052076 == 0.051676252850052`. Bộ đọc số thực mặc định của pandas 3.0 lệch khoảng 1 ulp; pandas 3.1 đọc đúng và gói được dựng bằng 3.1.2. `float_precision="round_trip"` sửa được nhưng pandas 3.1 báo tham số này sắp bỏ. Sửa: builder (cả `build_districts` và G2) và test đọc `lsa2_8_district_summary.csv` với `dtype=str`, rồi `float()` của Python đổi từng ô, kết quả làm tròn đúng trên mọi phiên bản. Đã chạy lại builder với pandas 3.0.2 và 3.1.2: `m16_11_districts.geojson` giống hệt từng byte, test PASS ở cả hai.

Kèm theo (không đổi gói): lớp ranh giới + tên huyện được tách thành `maplayers.add_districts`, dùng chung cho trang Bản đồ (app dev) và bản đồ trang Tổng quan của app vận hành m16_13 (trước đó Tổng quan có ranh giới và tooltip nhưng không có tên huyện).
