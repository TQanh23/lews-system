# m17_5: chỗ lệch và chỗ phải đoán

Plan: `m17_5_separate_alerts_plan.md`. Kết quả: `artifacts/gates/m17_5_gate_result.json`, số liệu và ảnh ở `artifacts/results/m17_5/`. Không ngưỡng hay gate nào bị đổi.

## Trạng thái ngày 2026-12-25

S1–S8 đạt, nhãn `M17_5_PASS`. Đo trên lews-app `fbd4485` (PR #20, chưa merge), trên stack Docker đang dùng của máy Quynh.

| Gate | Số đo chính |
|---|---|
| S1 | `FAULTS_I20`, 60 ngày, ba lớp LSA: mọi cột bằng nhau. `area` và chuỗi sensor không import nhau |
| S2 | WARNING đầu tiên 2017-07-03 08:10 UTC trên lượt live 61; live = batch từng bin (`tests/live`) |
| S3 | 79,9 mm không báo, 80 mm báo, thiếu mưa thì không kết luận |
| S4 | Lệch nhiều nhất 0,18 % ở 7 huyện trên 100 km² (giới hạn 1 %) |
| S5 | Mất mạng: lệnh báo lỗi, hai bản tin cũ giữ nguyên SHA256; năm trang không gửi yêu cầu nào ra ngoài máy |
| S6 | Backend 394 đạt, 68 bỏ qua; `frontend/tests` 46; vitest 157; lint, build, CI đạt |
| S7 | Đủ service; `now` và `replay` đủ 9 huyện, không huyện nào thiếu mưa; tính tay 396,9 mm = bản tin 396,9 mm |
| S8 | Trung vị 470 ms khi tắt `lab`, 458 ms khi bật (giới hạn 3000 ms) |

Backend nhiều hơn số ở đám mây (389): máy này có model R7 nên 3 test chạy thay vì bỏ qua, và có thêm 2 test mới (D1, D5).

**Hai bản tin** (mưa 72 h lớn nhất, mm):

| Huyện cũ | `now` 25/12/2026 | báo | `replay` 07/09/2024 | báo |
|---|---|---|---|---|
| Mù Cang Chải | 8,2 | không | 396,9 | có |
| Trạm Tấu | 14,6 | không | 367,0 | có |
| Văn Chấn | 14,6 | không | 383,6 | có |
| Văn Yên | 7,2 | không | 398,5 | có |
| Lục Yên | 7,1 | không | 325,7 | có |
| Trấn Yên | 5,7 | không | 345,4 | có |
| Yên Bình | 6,0 | không | 265,5 | có |
| TX Nghĩa Lộ | 14,6 | không | 317,7 | có |
| TP Yên Bái | 2,4 | không | 227,7 | có |

Tuần bão Yagi báo cả 9 huyện, tức là cảnh báo này không phân biệt được huyện nào với huyện nào trong tuần đó. Ghi đúng như ra, không đổi ngưỡng hay chọn tuần khác.

**Số tin 60 ngày, trước → sau:** `DEMO_I6` 5 → 5, `FAULTS_I20` 15 → 23, `MARKOV_I3` 1 → 1. Lượt live 61 (`DEMO_I6`) cũng ra 5 tin, tới 04/08/2017 21:10 UTC.

## Sửa trong lews-app so với code thử (PR #19)

- **D1. Test cho ranh giới `area`.** Tài liệu nói `area` chỉ dùng `spatial_lookup` của `fusion`, và bên ngoài chỉ đọc `area.bulletin`, nhưng chưa có test nào giữ điều đó. Đã thêm.
- **D2. Tài liệu.** `CLAUDE.md` và `README.md` thêm service `area`, ghi rõ cột `level` nay khác lews-system theo thiết kế.
- **D3. Mưa trong bảng huyện hiện 1 chữ số thập phân.** Trước đó 79,6 mm hiện thành "80" cạnh "chưa báo".
- **D5. Service `area` không chạy được trong Docker.** Image `lews-backend` thiếu `rasterio`, `pyproj` và `libexpat`; test không bắt được vì chạy trong venv. Thêm các gói (đúng bản trong lock) rồi thì lưới ô lại rỗng: gói huyện m16_11 trả danh sách rỗng khi không thấy ảnh PNG 30 m, mà compose chỉ mount ảnh này cho `api`. Đã mount cho `area`, và thiếu huyện nay là lỗi rõ ràng (có test).

## Lệch so với đề bài khi đo

- **D4. Script tính tay thiếu `cell_selection=nearest`.** Bản trong đề bài ra 443,9 mm so với 396,9 mm của bản tin. `feed.py` xin ô lưới gần nhất, còn script để mặc định `land`, nên API trả mưa của ô khác. So từng ô trên cả hai kiểu: với cùng tham số, tính tay ra đúng 396,9 mm. Đã thêm tham số vào script, không sửa `feed.py`. Hệ quả: mưa của một ô đổi theo cách chọn ô lưới, ở huyện này tới khoảng 50 mm.
- **D6. Stack đang tắt lúc nâng cấp.** `docker compose exec` không dùng được, nên hai lượt RUNNING (2 và 60) được dừng bằng simulator và worker chạy tạm từ image cũ, không autostart. Cả hai ghi đủ bin rồi mới build.
- **D7. Mất mạng chỉ thử ở từng phần.** Không rút mạng cả máy: `area now` chạy trong container không có mạng, còn năm trang được mở với mọi yêu cầu ra ngoài máy bị chặn.
- **D8. Test chạy song song theo thư mục** ở nửa sau, thay vì lần lượt. Sau D5 chỉ chạy lại `area` và `architecture` trên máy; CI chạy lại toàn bộ backend.
- **D9. Script trang riêng** `run_m17_5_pages.py`, chờ đường dẫn tới một nút như plan mục 6 yêu cầu. `run_m17_1_g5.py` giữ nguyên.

## Giới hạn đã biết

- **Dữ liệu cũ còn hiện trên trang.** Tin gần nhất ở Tổng quan và danh sách ở Thông báo lấy cả các lượt trước m17_5, tính bằng mức ghép. Các dòng DANGER ngày 05/08/2017 trong ảnh chụp thuộc loại này. Muốn ảnh cho ĐATN không lẫn dữ liệu cũ thì chụp trên CSDL mới.
- **S1, chiều mưa dự báo → `live_*`:** dựa vào luật import và việc `area` không có cấu hình CSDL, không có phép đo riêng.
- **Nút thật** chỉ thử bằng phát lại run3 (1 cảnh báo, gói 13, tin tắt), chưa thử với nút đang chạy.
