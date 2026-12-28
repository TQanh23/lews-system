# m17_6 plan: AI2 của Anh Nhật chạy song song trên nút thật

Ngày 2026-12-28. Quynh quyết định đưa AI2 vào ĐATN. Plan này định cách đưa: AI2 chạy trên trang "Nút thật" và có một mục đánh giá trong báo cáo, nhưng không bật cảnh báo và không gửi tin. Code ở `TQanh23/lews-app` (nhánh `m17_6_lab_ai2`), kết quả gate ở repo này.

## 1. AI2 là gì

- **Nguồn:** module 8 của `HoangKhacAnhNhat/landside`, commit `d3e86b0`, tác giả Hoàng Khắc Anh Nhật. File `best_landslide_classifier.joblib`, SHA256 `77f9dbf2719519e29d47ef125d0e760381800b1eb65a521a114917fa1f2d6a82`.
- **Mô hình:** rừng ngẫu nhiên, 3 lớp Normal / Warning / Critical, 7 đặc trưng của một gói 10 s: độ ẩm, áp lực nước lỗ rỗng do AI1 tính từ độ ẩm, và 5 đặc trưng MPU6050.
- **Dữ liệu học:** 3 kịch bản mô phỏng (419 cửa sổ để học). Nhãn gán theo tỷ lệ thời gian của kịch bản (0,20 / 0,50 / 0,85), không theo sạt lở. Báo cáo của chính module 8 cũng ghi giới hạn này.
- **Chưa xác nhận:** service `ai_classifier_service.py` trên máy anh Nhật (`prediction-landslide` `31d2b09`) dùng cùng tên file và cùng 7 đặc trưng, nhưng file mô hình không có trên repo đó. B5 so SHA256.

## 2. Thiết kế

| Phần | Cách làm |
|---|---|
| `lews/lab/ai2.py` | Nạp mô hình, kiểm SHA256, tên và thứ tự đặc trưng, tên lớp với `packs/lab_ai2/manifest.json`; chấm điểm; service nhỏ cổng 8701 |
| Service `lab_ai2` | Image `lews-ai` có sẵn, profile `lab`, không cổng ra ngoài, không CSDL |
| `GET /lab-api/sessions/{id}/ai2` | Chấm khi trang hỏi. Không bảng mới, không migration. Service AI2 tắt thì trả `OFF` |
| Trang "Nút thật" | Mục "AI2 chạy song song (thử nghiệm)": lớp của gói cuối, dải màu theo gói, số gói mỗi lớp, câu giới hạn. Màu riêng, không dùng màu cảnh báo |

Luật nghiêng 0,3° trong 20 s vẫn là thứ duy nhất bật cảnh báo của nút. `core`, `store`, `message` không import `ai2` (có test). File `.joblib` không vào git, để ở `backend/results/lab/ai2/`.

Phương án đã loại:
- **Đọc `landslideClass` từ `server.js`:** các CSV đo trước 27/12 không có trường này, và không kiểm được file mô hình.
- **Thay bằng bản nhãn vật lý v2_1:** bản đó cần 60 cửa sổ (10 phút) lịch sử. Tám trong chín lần đo có dưới 60 gói liên tục, nên nó không ra điểm.
- **Học lại trên dữ liệu máng:** 9 lần đo là quá ít, và chưa có lần nào tưới ở 40° mà không trượt.

## 3. Số đã biết trước khi viết plan

Đã chạy đúng file mô hình trên 9 file đo (415 gói) ngày 28/12. Đây là đánh giá **mô tả, làm sau khi có dữ liệu**, không phải kết quả đăng ký trước.

| | Kết quả |
|---|---|
| Trên mô phỏng (test) | macro-F1 0,9975 |
| Gói đo thật trong miền dữ liệu học | 0/415 |
| Trước khi tưới (7 lần có giờ mở nước) | 49/52 gói là Normal |
| Từ lúc tưới tới lúc sụt | 107/112 gói là Warning hoặc Critical; Warning đầu tiên 1–20 s sau khi mở nước ở cả 7 lần |
| Lần không sụt (run1) | 28/62 gói là Warning |
| Critical trước lúc sụt | 1/7 lần (run8, trước 72 s); run7 báo sau 24 s; 5 lần không báo |
| So với một ngưỡng rung | `dynamic_rms_g` > 0,00637 g (giữa khoảng trống của tập học) cho cùng kết quả Normal / không Normal ở 415/415 gói đo và 1437/1437 cửa sổ mô phỏng |

Nói gọn: trên máng, AI2 nhận ra rung do tưới, không nhận ra đất sắp sụt. Điểm 0,9975 trên mô phỏng không chuyển sang số đo thật.

## 4. Gate

| Gate | Điều kiện đạt |
|---|---|
| B1 | `run_m17_6_ai2.py` cho đúng các số ở mục 3 (SHA256 của 9 CSV và của mô hình khớp). Kiểm code, không phải bằng chứng mới |
| B2 | 9 file phát lại qua service thật: nhãn từ `/ai2` bằng nhãn chấm trực tiếp ở mọi gói |
| B3 | Cảnh báo của 9 file giống hệt nhau khi bật và khi tắt AI2 |
| B4 | Docker, profile `lab`: phát lại run8, trang hiện mục AI2 với 14 / 15 / 7 gói; dừng `lab_ai2` thì trang ghi AI2 chưa bật, cảnh báo và nút xác nhận vẫn chạy; tắt cả profile thì 5 trang cũ chạy như thường |
| B5 | Có mặt anh Nhật: SHA256 của file mô hình trên máy anh ấy bằng mục 1, và ≥ 30 gói trực tiếp có `landslideClass` bằng nhãn của LEWS. File khác thì ghi SHA256 mới và dừng, không tự đổi manifest |

Nhãn: `M17_6_PASS` (B1–B5), `M17_6_REPLAY_ONLY` (B1–B4), `M17_6_INCOMPLETE`, `M17_6_FAIL`. Gate trượt thì ghi số đo, dừng, báo Quynh. Không đổi mô hình, ngưỡng hay câu chữ để gate đạt.

## 5. Được viết và không được viết trong ĐATN

- **Được:** AI2 là mô hình của Hoàng Khắc Anh Nhật; phần của ĐATN là tích hợp và đánh giá. Mô hình đạt 0,9975 trên mô phỏng nhưng trên máng chỉ phản ứng với rung; một ngưỡng rung cho cùng kết quả. Vì vậy AI2 chạy song song, không quyết định cảnh báo.
- **Không:** "AI2 cảnh báo sớm", "AI2 đạt 99,7 %" mà không nói đó là mô phỏng với nhãn theo thời gian, hoặc nêu riêng run8 như bằng chứng AI2 báo trước 72 s.
- Chưa có lần đối chứng tưới mà không trượt ở 40° (A6 của m17_3). Khi có, chạy lại script và thêm một dòng vào bảng.
