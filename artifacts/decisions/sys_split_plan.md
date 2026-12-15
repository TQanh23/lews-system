# sys_split plan: tách hệ thống ĐATN khỏi landslide_ai

Ngày 2026-12-15. Plan được commit trước các sửa đổi trong PR này. Không phải thí nghiệm: không ghi `results/`, không đổi gate, nhãn milestone hay gói `artifacts/results/` nào. Prototype thử nghiệm, không tuyên bố vận hành (invariant 5).

## 0. Nguồn gốc

Repo này được tách từ `TQanh23/landslide_ai` tại commit `d48e7b9` (main, sau m16_10) bằng `git filter-repo --paths-from-file`. Lịch sử của các đường dẫn được giữ, nhưng hash commit đều đổi. landslide_ai giữ nguyên mọi file và lịch sử: LSA v1/v2, NCKH, AI4CONS, notebook và các thư mục dữ liệu cũ. Mọi SHA và đường dẫn đã trích trước ngày tách đều tra trong landslide_ai.

Ranh giới dựa trên báo cáo `lews_split_audit.md`, do agent chạy trên máy Quynh ngày 15/12: lúc chạy, hệ thống (SYS) không đọc file WHERE (LSA) hay LEGACY nào (0/2 015 dòng trace, gồm 8 thư mục test và 7 trang). Hệ thống chỉ phụ thuộc vào WHEN (code và gói kết quả m11–m16, pwp) và dữ liệu dùng chung: `artifacts/results/lsa2_8`, `satelite_data/data/{gpm_imerg_csv,era5_land_csv,geotechnical_csv}`, `data/raw/iot_physical`.

## 1. Sửa trong PR này

1. `scratch/test_src_imports.py`: bỏ phần `src.lsa` và kiểm manifest `models/lsa/v1`. Giữ nguyên đường dẫn, vì 25 script gate gọi file này bằng `subprocess`.
2. `experiments/dashboard/m16/run_m16_8_freeze.py`: `FOLDERS` và `SRC_PACKAGES` bỏ `lsa`, thêm `notify` (m16_10 ra đời sau m16_8); bỏ kiểm `scratch/verify_frozen_integrity.py` (LSA v1, không có ở đây). Lần chạy lại m16_8 trong repo này ghi deviation tương ứng.
3. `config/`: xóa `model_config.yaml`, `data_sources.yaml`, `temporal_validity_contract.yaml` (chỉ README nhắc tới, đều thuộc LSA v1). Trong `project.yaml`, phần LSA chỉ còn một dòng trỏ về landslide_ai.
4. `pyproject.toml`: thêm `pyproj` và `rasterio` vào dependencies. `pyproj` được `run_m12_13`, `run_m13_1_port` import, mà trang Mô phỏng nạp hai script này; `rasterio` được `spatial_lookup.py` dùng. Trên cloud, thiếu `pyproj` làm 8 file test temporal lỗi và 4 test fusion fail.
5. `README.md`, `CLAUDE.md`: viết lại cho repo hệ thống.

## 2. Giới hạn đã biết (ghi lại, không sửa)

- `build_m13_3_sim_dataset.py`, `run_m13_2_ensemble.py`, `run_m13_3a1_psi_flag.py` đọc file cũ bằng `git show 4073c51` / `34fc583` / `d2441d0`. Các hash này chỉ có trong landslide_ai, nên muốn chạy lại thì chạy ở đó. Cả ba milestone đều đã đóng.
- Chế độ HYDRUS của trang Mô phỏng cần khoảng 32 MB không có trong git: `results/m14_1`, `m14_2`, `m14_7`, `m14_8`, `data/m14_2`, `m14_5`, `m14_6`. Thiếu thì trang hiện cảnh báo và `tests/dashboard/test_simulate.py` bị skip.
- Từ ngày tách, code chỉ sửa ở repo này. Phần WHEN trong landslide_ai coi như đóng băng.

## 3. Kiểm tra

Chạy pytest từng thư mục ở chế độ parquet (`fusion`, `iot`, `temporal`, `dashboard`, `db`, `notify`, `pwp`), trước và sau PR. Kết quả phải giống nhau. Ngoài ra `python scratch/test_src_imports.py` phải PASS.
