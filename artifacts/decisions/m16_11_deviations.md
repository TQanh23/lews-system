# m16_11 deviations

## D1 (2026-12-15): G2 so tên với các dòng huyện của bảng tóm tắt, bỏ dòng tổng tỉnh

Lần build đầu: G2 FAIL chỉ vì `names_match_summary` = false. `lsa2_8_district_summary.csv` có 10 dòng: 9 huyện và dòng tổng `Yen Bai (province)`; code so 9 tên huyện với cả 10 dòng. Đây là lỗi của phép so trong script, không phải của dữ liệu: SHA256 nguồn khớp, 9 huyện, số liệu chép đúng, hình hợp lệ, lệch diện tích lớn nhất 0,20 %, nhãn trong huyện. Sửa: so với các dòng khác `Yen Bai (province)`. Ngưỡng và các điều kiện khác của G2 không đổi.
