# m16_11 report: bản đồ LSA chi tiết hơn trên dashboard

Ngày 2026-12-16. Plan `artifacts/decisions/m16_11_plan.md` (commit `2ea0edf`). Trạng thái: **M16_11_PASS**. Prototype thử nghiệm; lớp lsa2_8 là mức nhạy cảm tương đối, không phải bản đồ nguy cơ, không phải mức cảnh báo.

## Gói

- Ảnh 30 m `src/dashboard/static/m16_11_map_30m.png`: 4311 × 3435 pixel, 1.42 MB, hiện khi zoom ≥ 11; dưới mức đó vẫn là ảnh 4× của m16_1.
- `m16_11_districts.geojson`: 9 huyện cũ, giản lược 0.0005° (9,364 → 2,602 đỉnh, lệch diện tích lớn nhất 0.200 %).

## Gate

| Gate | Kết quả |
|---|---|
| G1 cùng quy trình m16_1 (ảnh 4× trùng từng pixel, ảnh 30 m không mất lớp) | PASS |
| G2 huyện (SHA256 nguồn, tên, số liệu chép đúng, hình hợp lệ, diện tích ≤ 1 %, nhãn trong huyện) | PASS |
| G3 gói khớp manifest | PASS |

## Số liệu huyện (chép từ `lsa2_8_district_summary.csv`, mô tả bản đồ, không phải xếp hạng rủi ro)

| Huyện cũ | Diện tích hợp lệ (km²) | Trong top 10 % tỉnh | Trong top 20 % | Ngoài miền huấn luyện |
|---|---|---|---|---|
| Lục Yên | 767.4 | 5.2 % | 11.7 % | 25.9 % |
| Mù Cang Chải | 1,197.4 | 21.4 % | 38.2 % | 0.3 % |
| TX Nghĩa Lộ | 11.1 | 0.4 % | 1.1 % | 0.1 % |
| Trạm Tấu | 744.2 | 19.4 % | 34.0 % | 0.4 % |
| Trấn Yên | 674.9 | 3.9 % | 9.3 % | 42.0 % |
| Văn Chấn | 1,225.3 | 8.5 % | 17.6 % | 1.1 % |
| Văn Yên | 1,370.8 | 7.4 % | 16.5 % | 17.7 % |
| TP Yên Bái | 53.3 | 0.0 % | 0.4 % | 95.9 % |
| Yên Bình | 562.2 | 2.5 % | 5.9 % | 54.0 % |

Huyện cũ, ranh giới GAUL 2015 (gần đúng); cấp huyện đã bỏ từ 1/7/2025 (Yên Bái nay thuộc tỉnh Lào Cai). Số liệu mô tả bản đồ lsa2_8, không phải xếp hạng rủi ro.

Môi trường: Python 3.13.18, rasterio 1.5.2, GDAL 3.12.2, Linux-6.18.44-fc-v2641-x86_64-with-glibc2.39.
