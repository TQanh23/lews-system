# m16_15 plan: module hóa có kiểm (test kiến trúc, tách chuỗi lõi)

Ngày 2026-12-17. Plan được commit trước khi viết code và không sửa sau khi commit; deviation ghi vào `artifacts/decisions/m16_15_deviations.md`. Base: `main` tại `371b7eb`. Quynh yêu cầu ngày 17/12: "mình muốn module hóa các chức năng để dễ maintain cũng như để mình rà lại hệ thống đồ án", và chọn trên thẻ quyết định **R1 rồi R2**. Bản đồ hệ thống làm trước bước này: trang "Bản đồ hệ thống lews-system" (claude.ai, riêng của Quynh) và sơ đồ `docs/kien_truc_lews_system.svg`. Prototype thử nghiệm trên dữ liệu mô phỏng, không tuyên bố vận hành (invariant 5).

## 0. Vì sao và giới hạn

Rà `src/` trên `371b7eb` (75 file, 6 120 dòng không trống) thấy ba chỗ rối:

1. **Chuỗi lõi nằm trong gói giao diện và viết hai lần.** `src/live/core.py` và `src/live/check.py` import `src.dashboard.sim_runner`; `sim_runner.run_simulation` và `live.core.process` cùng chạy `run_pipeline` → `node_temporal_states` → `node_frame` → `levels`, chỉ được giữ bằng nhau bởi check G1 của m16_12.
2. **Trình đọc pack nằm trong dashboard** nhưng `src/db/load.py` và `src/notify/__main__.py` (lệnh replay) dùng nó.
3. **Lược đồ bảng live viết hai lần:** `db/migrations/005_live.sql` và `src/live/store.py` `TABLES`; chỉ test PostgreSQL (cần `LEWS_DB_URL`) so được hai bản.

Không làm: không viết lại, không đổi cấu trúc thư mục, không chuyển `data.py`/`repository.py`, không đưa code HYDRUS m14 vào `src/`, không đổi bất kỳ giá trị, ngưỡng, QC, detector, `fuse()`, migration, gói dữ liệu nào. Không đụng `src/ai/` của m16_14.

## 1. R1: test kiến trúc và tài liệu (PR 1, không sửa file nào trong `src/`)

- `tests/architecture/test_layers.py`: đọc mọi import (cả import trong hàm) của `src/**/*.py` bằng `ast`.
  - **Luật tầng** (gói nguồn → gói không được import):
    `iot`, `temporal` → `fusion`, `live`, `notify`, `db`, `dashboard`, `ai`, `engine`; `temporal` thêm `iot`;
    `fusion` → `live`, `notify`, `db`, `dashboard`, `ai`, `engine`;
    `engine` (R2) → `live`, `notify`, `db`, `dashboard`, `ai`;
    `notify` → `iot`, `temporal`, `fusion`, `live`, `db`, `dashboard`, `ai`, `engine`;
    `db` → `iot`, `temporal`, `fusion`, `live`, `notify`, `dashboard`, `ai`, `engine`;
    `live` → `dashboard`, `db` (trừ `store` gọi `src.db.migrate`), `ai`;
    `ai` (m16_14) → `fusion`, `notify`, `db`, `dashboard`, `engine`.
  - **Ngoại lệ có tên**, mỗi cái kèm lý do: `live/core.py` và `live/check.py` → `src.dashboard.sim_runner` (chỗ rối 1, gỡ ở R2); `db/load.py` và `notify/__main__.py` → `src.dashboard.data` (chỗ rối 2, giữ); `live/store.py` → `src.db.migrate`. Một test riêng đòi mọi ngoại lệ vẫn còn trong code, để danh sách không cũ đi.
  - Mọi gói con của `src/` phải có trong bảng tầng (gói mới phải được xếp chỗ). `ai` có trong bảng dù chưa merge.
- `tests/architecture/test_contracts.py`: (a) tên cột theo thứ tự và NOT NULL của 6 bảng trong `005_live.sql` bằng `store.TABLES`, chạy không cần PostgreSQL; (b) `matrix_fusion.LEVEL_ORDER == notify.events.LEVEL_ORDER == dashboard.data.ORDERED`.
- `docs/kien_truc.md` (bản đồ module, chỗ rối, thứ tự đọc code) + `docs/kien_truc_lews_system.svg`; README trỏ tới.
- `experiments/dashboard/m16/run_m16_8_freeze.py`: thêm `"architecture"` vào `FOLDERS` để bằng chứng đóng băng chạy cả thư mục test mới. Đây là thay đổi duy nhất ngoài `tests/`, `docs/`, README, CLAUDE.md.

**Gate R1:** RG1 test mới đạt trên `371b7eb` (cloud); RG2 toàn bộ thư mục test hệ thống không thêm lỗi so với nền cloud cùng commit (586 đạt, 75 bỏ qua, 3 lỗi môi trường đã biết: `test_seed_equivalence_one_node_per_site`, hai `test_simulate::TestG1`); RG3 `git diff --stat 371b7eb -- src db config artifacts/results` rỗng.

## 2. R2: tách chuỗi lõi ra `src/engine/reservoir.py` (PR 2, sau khi PR m16_14 merge)

- Module mới `src/engine/reservoir.py` chứa, chép nguyên thân hàm từ `sim_runner`: hằng số (`SITE`, `QC`, `RULES`, `SPATIAL`, `ALLOWED_QUARANTINE`, `FAULT_SEED`, `LOSS_MAX`, `DAYS`, `STUCK_SENSORS`, `FAULT_FIELDS`, `DEFAULTS`, `PROV_RS`, `PROV_MODEL`, đường dẫn lsa2_8), `wsr_params`, `detector_thresholds`, `gpm_range`, `spatial_layer`, `check_params`, `node_config`, `inject_faults`, `node_frame`, `levels`, `spatial_class`, và một hàm mới `process(qc_health, node_id, index, rain, rain_prov, params, spatial_class) -> node frame` là phần chung của `run_simulation` và `live.core.process`.
- `sim_runner.py`: import lại đúng các tên trên từ `src.engine.reservoir` (re-export, tên giữ nguyên để trang, test, gate, `live/check.py` không phải sửa); `run_simulation` gọi `reservoir.process`. Chế độ HYDRUS, `param_table`, `inputs_sha256` ở lại `sim_runner`.
- `live/core.py`: import `src.engine.reservoir` thay `sim_runner`; `process` gọi `reservoir.process`. `PRESETS`, `Source`, `source`, `envelope`, `registry`, `STATE_MAP`, `COMPARE` giữ nguyên tên.
- Test R1: xóa ngoại lệ `live/core.py` → `sim_runner`; `live/check.py` vẫn dùng `sr.run_simulation` (bản batch để so), giữ ngoại lệ đó.
- Đổi file bảo vệ của gate m16_12 (`src/dashboard/sim_runner.py`) và m16_13 (`src/live/core.py`, `src/dashboard/sim_runner.py`): kết quả gate đã ghi vẫn thuộc commit của chúng; không chạy lại G7 cũ trên main mới, ghi D trong deviations.

**Gate R2:** RG4 `tests/live` đạt (live bằng batch, 3 preset của check m16_12 bằng nhau từng bin và từng sự kiện); RG5 `tests/dashboard/test_simulate.py` TestG1 (bằng gói m16_1 `MCC_S1` từng bin) đạt **trên máy Quynh** (cloud Linux/Python 3.13 lỗi sẵn từ trước); RG6 toàn bộ thư mục test hệ thống không thêm lỗi so với nền; RG7 test kiến trúc đạt với ngoại lệ đã gỡ; RG8 `git diff` chỉ đụng `src/engine/`, `src/dashboard/sim_runner.py`, `src/live/core.py`, `tests/architecture/`, docs.

## 3. Sau m16_15

Chạy lại m16_8 trên main sau PR code cuối cùng (bằng chứng đóng băng mới). Chương 3 dùng `docs/kien_truc_lews_system.svg` và câu: "luật phân tầng import được kiểm bằng test tự động (`tests/architecture`)".
