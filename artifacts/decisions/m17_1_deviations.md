# m17_1: các lệch so với plan

Plan: `artifacts/decisions/m17_1_fe_be_plan.md`. Kết quả đo: `artifacts/results/m17_1/`. Không ngưỡng gate nào bị nới.

## D1. Golden trên Linux kiểm exact thu hẹp

CI Linux đặt `LEWS_GOLDEN_EXACT=0`. Hai trường được lệch tới một cận cố định: `theta_20` ≤ 1e-14 (đo được 3,6e-15) và `rain_input` ≤ 1e-16 (đo được 2,8e-17). Mọi trường khác vẫn phải trùng từng bit. Fixture được sinh trên Windows; CPU và libm khác làm tròn `exp`/`log` lệch 1–2 ulp. Trên Windows (`golden-windows.yml` và máy phát triển) vẫn kiểm trùng từng bit toàn bộ.

## D2. Web ở cổng 8088

Plan ghi 8080. Cổng này đang do Apache trên máy phát triển giữ, nên service `web` mở ở `127.0.0.1:8088`. Mọi chỗ ghi 8080 trong G1 và G3 đọc là 8088.

## D3. Repo và Release là public

Plan ghi repo lews-app và Release asset `model-r7-s17` là private. Thực tế cả hai là public.

## D4. Nhịp hỏi lại khi lỗi

Plan: lùi lên 15 s sau 3 lần lỗi liên tiếp. Web lùi lên 15 s ngay sau một lần lấy dữ liệu thất bại (lần đó đã tự thử lại 1 lần), rồi về 5 s khi gọi lại được.

## D5. Phần thêm ngoài plan

- `/api/alerts` có thêm bộ lọc `run_id`, dùng cho bảng "Thông báo của nút".
- `model-gate.yml` chạy thêm khi đổi `requirements-lock.txt` hoặc `pyproject.toml` (và khi đổi chính nó).

## D6. G4: "R7" trong file build

Mẫu quét giữ nguyên. Trong `src/`, `labels.test.ts` tìm `R7` như một từ riêng và ra 0 khớp. Khi quét file build như plan ghi (không phân biệt hoa thường, khớp cả chuỗi con), có các khớp sau, không chỗ nào nói về mô hình R7:

- tên hàm do trình rút gọn sinh: `function r7(e)`, `function R7(e,t)` và các chỗ gọi chúng;
- khóa dữ liệu `r72` (mưa 72 giờ) của đồ thị nút;
- một chuỗi mã hóa base64 trong file CSS.

Các từ cấm khác: 0 khớp trong file build. Chữ hiện trên 5 trang: 0 khớp với mọi từ cấm, kể cả R7. Ngữ cảnh từng khớp nằm trong `g4_run*.json`, mục `served_file_hits`.

## D7. G4 trượt lần đầu ở trang Bản đồ

Lần 1 (`g4_run1.json`, lews-app `7c57e01`): **FAIL**. Ở chế độ `mixed`, `/ban-do` không có "mô hình thời tiết"; bốn trang kia đạt. Sửa ở lews-app `2747d72` (PR #11): dòng nguồn của trang thêm khóa `rain`, câu chữ vẫn theo `mode` và `replay_now` của `/api/status`.

Lần 2 (`g4_run2.json`, lews-app `2747d72`): **PASS** trên cả 5 trang, chế độ `mixed`, với các khớp `r7` trong file build nêu ở D6. Một lần đo ở giữa bị đứt trước trang `/gioi-thieu` vì Docker bị tắt do thiếu bộ nhớ; lần đó không được tính.

Khi build lại `web` bằng `docker compose up -d --build --no-deps web`, chỉ `web` được tạo lại (`web_rebuild_before.txt`, `web_rebuild_after.txt`).

## D8. "Thông báo gần nhất" ở Tổng quan khác nhau giữa hai app

Bảng này không nằm trong danh sách trường của G1b. Hai khác biệt:

- Tin của lượt chạy cũ: 8501 ghi nút là "–", 8088 ghi đúng tên nút. Mã 8501 chỉ tra tên trong lượt chạy mới nhất của mỗi nút.
- Tin không có kênh: 8501 để ô trống, 8088 ghi "–".

## D9. Cách đọc bảng 8501 trong G1b

`st.dataframe` vẽ bằng canvas nên không có chữ trong trang. Script lấy dòng của bảng bằng nút "Download as CSV" của chính bảng đó. Các trường khác đọc từ chữ hiện trên trang.

## D10. Môi trường đo

- Service `db` tạm mở ở cổng 55432 phía Windows, vì PostgreSQL 18 của máy giữ 5432. File ghi đè nằm ngoài repo. Các container vẫn nối với `db:5432` qua mạng nội bộ.
- WSL được giới hạn 4 GB (`.wslconfig`). Với mức mặc định 8 GB, Windows cạn RAM khi loader nạp dữ liệu.
- Edge và VS Code mở trong lúc đo. RAM trống và CPU được ghi trong kết quả G5.
- Các lần bật stack để lấy đủ 2 giờ (giờ VN; giờ khởi động của từng container nằm trong `stack_start*.txt`). Không lần nào trong bốn lần đầu được đo G5 hay G1b:

| Bật | Dừng | Lý do dừng |
|---|---|---|
| 22/12 15:00 | 22/12 16:03 | cạn bộ nhớ ảo, ổ C gần đầy |
| 22/12 17:57 | 22/12 18:57 | máy khởi động lại |
| 23/12 khoảng 11:23 | 23/12 11:25 | RAM trống dưới 500 MB lúc loader chạy (loader thoát 137) |
| 23/12 11:31 | 23/12 11:58 | bộ nhớ ảo còn 0,55 GB, ổ C còn 1,2 GB |
| 23/12 13:49 | 23/12 15:54 | đủ 2 giờ: đo G5, rồi dừng simulator và worker để đo G1b |

- Trước lần cuối, máy được thêm pagefile cố định 16 GB trên ổ D và tắt SQL Server cùng vài ứng dụng nền. Mã, image và ngưỡng gate không đổi.

## D11. "Hiện cả đoạn lịch sử" được kiểm trên CSDL test

Lúc chạy thử, CSDL của stack không có tin lịch sử nào (`BACKFILL`), nên bật hay tắt ô này đều ra cùng một số. Ô này được kiểm riêng trên một CSDL SQLite do simulator và worker sinh ra (`g1b_test_db.json`), không chèn dòng nào bằng tay và không đụng CSDL đang đo.

Kết quả: 98 tin khi tắt, 112 tin khi bật (14 tin lịch sử), hai app khớp từng dòng. Bảng "Thông báo của nút" khớp 17 dòng (nút có hai lượt chạy) và 64 dòng. Ở đây bản web chạy qua `vite preview`, không qua nginx, và API chạy với lớp bọc nêu ở D12.

## D12. Lỗi tìm thấy: API sập trên SQLite khi có yêu cầu song song

Sửa ở một PR riêng của lews-app (nhánh `fix_api_sqlite_pool`), không nằm trong bản được đo gate. `read_only_engine` (`backend/lews/api/app.py`) gọi `create_engine("sqlite://", creator=...)` mà không chỉ định loại pool. SQLAlchemy coi URL này là CSDL trong bộ nhớ và dùng `SingletonThreadPool`, loại pool có thể đóng kết nối mà luồng khác đang dùng.

Thử với 8 luồng gọi song song, tối đa 20 s mỗi lần:

| Bản | Lần 1 | Lần 2 |
|---|---|---|
| nguyên gốc | sập sau 3 s (`0xC0000005`) | sập sau 3 s (`0xC0000005`) |
| chỉ đổi pool thành `NullPool` | 201 yêu cầu, đều 200 | 227 yêu cầu, đều 200 |

Ảnh hưởng: chạy API không qua Docker trên file SQLite. Stack Docker dùng PostgreSQL, đi qua nhánh khác của hàm này, nên các gate đo trên stack không dính lỗi.

## D13. Môi trường Python của script gate

`run_m17_1_g5.py` cần `psutil`, thư viện không có trong `.venv` của lews-app. G5 và G1b chạy bằng `.venv` của lews-system. Script chỉ gọi HTTP và đọc trang nên không dùng mã của hai repo.

## D14. G3 không được đo lại

G3 được ghi PASS trong commit `bbcac43` của lews-app (bước 8), không kèm file số đo. Các lần bật ở D10 dùng volume CSDL và image có sẵn, nên không thay cho G3 ("máy sạch, volume mới").

## D15. Một lỗi đọc file mưa trong lúc chạy

Lúc 14:18:25 (giờ VN) ngày 2026-12-23, simulator ghi một lần `FileNotFoundError` với `rain_feed_openmeteo.parquet`, cách lúc `rainfeed` ghi xong file khoảng 0,01 giây. `rainfeed` thay file bằng `os.replace`; khả năng là thư mục chia sẻ giữa Windows và container cho thấy file vắng mặt trong khoảnh khắc đó (chưa kiểm chứng). Simulator bắt lỗi và chạy tiếp ở nhịp sau; lỗi không lặp lại trong hơn 2 giờ. Không sửa mã trong lần đo này.
