# m16_11 plan: bản đồ LSA chi tiết hơn (ranh giới huyện cũ, ảnh 30 m khi phóng to)

Ngày 2026-12-15. Plan được commit trước khi viết code và không sửa sau khi commit; deviation ghi vào `artifacts/decisions/m16_11_deviations.md`. Base: `main` tại `a9231bf`. Quynh hỏi "map lsa có thể chi tiết địa điểm hơn không" và chọn phương án "Huyện + ảnh 30 m khi phóng to" (thẻ quyết định, 15/12). Prototype thử nghiệm, không tuyên bố vận hành (invariant 5). Lớp không gian lsa2_8 là đầu vào cố định, chỉ đọc; không dựng lại, không học lại.

## 0. Hiện trạng và điều đã thấy trước

Trang Bản đồ (m16_9) phủ `m16_1_map.png`: lớp lsa2_8 chiếu WGS84, giảm 4× (ô ~125 m), không có tên địa danh hay ranh giới, không có bản đồ nền (dashboard không gọi dịch vụ trực tuyến). Phóng to chỉ thấy ô vuông màu.

Thử trước khi viết plan (container Linux, rasterio 1.5.2, GDAL 3.12.2): chép logic `build_map` của m16_1 thì ảnh 4× khác `m16_1_map.png` ở 843 637 / 926 002 pixel, vì GDAL mới đổi pixel hợp lệ trùng giá trị nodata đích (0) thành 1 khi `src_nodata=None`. Khai báo nodata cho nguồn (classes: 0; outside: 255) thì ảnh 4× **trùng từng pixel** với `m16_1_map.png`. m16_1 không sửa (gói đã chốt); m16_11 dùng cách khai báo nodata này. Ảnh 30 m (hệ số 1): 4311 × 3435 pixel, PNG ~1,4 MB.

## 1. Gói m16_11 (dựng trong repo, không cần dữ liệu ngoài git)

Script `experiments/dashboard/m16/run_m16_11_map_detail.py` (`build` → `check`). Đầu vào: `artifacts/results/lsa2_8/` (raster lớp, raster ngoài miền, manifest; `SpatialLayer.from_tif` kiểm SHA256), `artifacts/results/m16_1/m16_1_map_bounds.json` (màu và alpha của lớp, m16_1 D7), `artifacts/results/lsa2_8/lsa2_8_district_summary.csv`, và ranh giới huyện GAUL 2015 `artifacts/decisions/lsa2_8_yenbai_districts_gaul2015.geojson` chép nguyên byte từ landslide_ai (SHA256 `0de821b3…` ghi trong `lsa2_8_result.json`).

- `src/dashboard/static/m16_11_map_30m.png`: lớp lsa2_8 chiếu WGS84, **không giảm** (ô 30 m), cùng màu, alpha, nearest như m16_1. Đặt ở `static/` để Streamlit phục vụ bằng URL `/app/static/…` (trình duyệt tải một lần, có cache), không nhúng base64.
- `artifacts/results/m16_11/m16_11_map_30m_bounds.json`: bounds, kích thước, nguồn, như `m16_1_map_bounds.json`.
- `artifacts/results/m16_11/m16_11_districts.geojson`: 9 huyện cũ, ranh giới giản lược (Douglas–Peucker 0,0005°, giữ topology từng huyện), tên tiếng Việt có dấu, điểm đặt nhãn (`representative_point`), bbox, và số liệu của `lsa2_8_district_summary.csv` chép nguyên (diện tích hợp lệ, tỷ lệ trong top 10 %, top 20 %, ngoài miền huấn luyện).
- `m16_11_mirror_manifest.json` (SHA256 mọi file, kể cả PNG trong `static/`), `m16_11_gate_result.json`, `m16_11_environment.json`, `m16_11_report.md` (≤ 1 trang).

## 2. Dashboard (`src/dashboard/`)

- `data.py`: `map_detail_available()`, `districts()`, `map_30m_bounds()`, kiểm SHA256 theo manifest; không có gói thì trả rỗng và trang như m16_9.
- `views/map.py`:
  - Lớp nền là một nhóm "Mức nhạy cảm (LSA v2)": ảnh 125 m của m16_1 khi zoom < 11, ảnh 30 m khi zoom ≥ 11 (đổi bằng sự kiện `zoomend` của Leaflet; ảnh 30 m chỉ tải khi phóng tới). Pixel hiển thị sắc cạnh (`image-rendering: pixelated`).
  - Lớp "Ranh giới huyện cũ": đường viền mảnh, nhãn tên huyện, rê chuột hiện tên và số liệu lsa2_8 của huyện kèm câu "mô tả bản đồ, không phải xếp hạng rủi ro".
  - Ô chọn "Phóng tới huyện" (Toàn tỉnh mặc định, 9 huyện): khung bản đồ = bbox của huyện.
  - Chú giải thêm: "Ranh giới huyện cũ theo GAUL 2015, gần đúng; cấp huyện đã bỏ từ 1/7/2025 (Yên Bái nay thuộc tỉnh Lào Cai)."
- Không đổi: gói m16_1, nút, mức, `fuse()`, QC, WSR, R7, `config/`, `db/`.

## 3. Gate

- **G1 (cùng quy trình với m16_1):** ảnh dựng bằng hàm của m16_11 với hệ số 4 trùng từng pixel RGBA với `m16_1_map.png`; với hệ số 1, số pixel mỗi lớp (và ngoài miền) bằng số pixel của lớp đó sau khi chiếu (không mất lớp).
- **G2 (huyện):** SHA256 file huyện = giá trị trong `lsa2_8_result.json`; 9 huyện, tên khớp `lsa2_8_district_summary.csv`; số liệu chép đúng từng giá trị; ranh giới giản lược còn hợp lệ, diện tích mỗi huyện lệch ≤ 1 % so với bản gốc; điểm nhãn nằm trong huyện.
- **G3 (gói):** mọi file trong manifest khớp SHA256; `data.verify()` của m16_1 vẫn PASS.
- **G4 (dashboard):** `tests/dashboard/test_map_detail.py`: trang Bản đồ dựng không lỗi ở `MCC_S1`, `TT_2017` với mọi lựa chọn huyện, có và không có gói m16_11 (`M16_11_DATA_DIR` trỏ thư mục rỗng); chữ "không phải mức cảnh báo", "GAUL 2015" có trên trang; không chữ cấm của m16_2; test cũ của `tests/dashboard` vẫn PASS.
- **Thời gian trang (mô tả):** đo trang Bản đồ ở khung mặc định bằng Playwright trong container, 3 lần; ngưỡng 5 s của m16_2 chỉ để đối chiếu. Số chính thức lấy từ lần chạy lại m16_8 trên máy Quynh sau khi merge.

**Dự đoán (viết trước):** G1–G4 PASS khoảng 85 %; rủi ro chính là G2 (giản lược làm lệch diện tích) và ảnh 30 m làm chậm khi phóng to trên máy yếu.

Sau khi merge: chạy lại m16_8 trên `main` mới (prompt m16_8 của Quynh) để có commit freeze mới.
