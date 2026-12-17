# Kiến trúc lews-system

Bản đồ module của hệ thống (m16_15, viết trên `main` `371b7eb`, 17/12/2026; cập nhật sau R2). Luật phân tầng ở dưới được kiểm bằng `tests/architecture/` mỗi lần chạy pytest. Prototype thử nghiệm trên dữ liệu mô phỏng, chưa kiểm chứng ngoài thực địa.

![Kiến trúc bốn tầng](kien_truc_lews_system.svg)

Đường chính: `simulator` dựng nút bằng `iot/simulator` và ghi gói vào `live_packet`; `worker` đọc gói, chạy pipeline IoT → bộ phát hiện → ghép mức, ghi `live_state` và `live_alert`, rồi `notify` gửi tin; app vận hành chỉ đọc các bảng đó. Nét cam đứt là chỗ rối (mục "Chỗ rối"); chỗ rối 1 (`sim_runner`) đã gỡ ở m16_15 R2: `simulator`, `worker` và trang Mô phỏng cùng gọi `src/engine/reservoir.py`.

## Tầng và luật import

| Tầng | Gói `src/` | Không được import |
|---|---|---|
| Lõi xử lý (hàm thuần, không mở CSDL hay mạng) | `iot`, `temporal`, `fusion`, `engine` (m16_15 R2) | `live`, `notify`, `db`, `dashboard`, `ai`; `iot`/`temporal` không import `fusion`; `temporal` không import `iot` |
| Dịch vụ nền | `live` (simulator, worker), `notify`, `ai` (m16_14) | `live` không import `dashboard`, `ai`, `db` (trừ `store` → `db.migrate`); `notify` không import lõi, `live`, `db`; `ai` không import `fusion`, `notify`, `db`, `dashboard` |
| Lưu trữ | `db` (+ `db/migrations/`) | mọi gói khác trừ `dashboard.data` (chỗ rối 2) |
| Giao diện | `dashboard` (app vận hành 8501, app dev 8502) | không giới hạn; app vận hành tự giới hạn ở `tests/dashboard/ops_check.py` |

Ngoại lệ đang có nằm trong `KNOWN` của `tests/architecture/test_layers.py`, mỗi cái có lý do; thêm import trái luật làm test đỏ, gỡ một ngoại lệ mà quên xoá khỏi `KNOWN` cũng làm test đỏ. `tests/architecture/test_contracts.py` giữ bằng nhau hai thứ được viết hai nơi: lược đồ bảng live (`005_live.sql` và `src/live/store.py`) và thứ tự 5 mức.

## Từng module

| Module | Làm gì | Vào → ra | Chạy ở | Test, gate | Chương ĐATN |
|---|---|---|---|---|---|
| `iot/simulator` (m13_1) | Sinh một nút mô phỏng: mưa Markov hoặc GPM, 3 bể ẩm, biến dạng, cảm biến nhiễu và mất gói | `NodeConfig` → `SimNode` → gói payload v2 | simulator, trang Mô phỏng | `tests/iot/test_m13_1_simulator.py` (G1 bằng m12_14), m13_4 | 4 |
| `iot/ingestion` (m12_6) | Giải mã payload 32 byte, envelope gateway, kiểm hợp đồng v2, cách ly gói lỗi hoặc trùng, lưới 10 phút | envelope → gói + quarantine → bảng dài | worker | `test_payload_v2`, `test_ingest_quarantine`, `test_regularize`, m13_5 | 3 |
| `iot/quality`, `iot/health` | Cờ QC (MISSING > OUTLIER > STUCK > VALID), sức khoẻ VALID/DEGRADED/FAILED | bảng dài → `quality_flag`, `health_state` | worker | `test_qc_priority`, `test_stuck_*`, `test_m12_30_*`, `test_health_transitions` | 3, 6 |
| `iot/pipeline.py`, `iot/features` | `run_pipeline`: giải mã → kiểm → lưới → QC → health; đặc trưng nhân quả | envelopes → `qc_health`, `features`, `quarantine` | worker | `test_pipeline_end_to_end`, `test_feature_causality` | 3 |
| `temporal/warning/detectors.py` | W1, W3, WS, R72, WSR (κ = 1, r = 80 mm) | chuỗi 10 phút → cờ báo động | worker | `test_m13_1_detectors`, `test_m15_2_wsr` | 3, 5 |
| `engine/reservoir.py` (m16_15 R2) | Chuỗi xử lý một nút mô phỏng dùng chung: kiểm tham số, tiêm lỗi, `process()` = pipeline → trạng thái → `node_frame` → mức | gói nhận được → khung nút có mức | simulator, worker, trang Mô phỏng | `tests/live` (live bằng batch), `test_simulate` (m16_6 G1) | 3 |
| `fusion` | `node_state` (lớp thời gian, `health_ok`), `fuse()` (5 mức, NODE_DEGRADED, SPATIAL_UNKNOWN), `spatial_lookup` (lsa2_8) | `qc_health` + cờ → mức | worker | `tests/fusion` | 3 |
| `live` (m16_12) | `store` (6 bảng), `clock`, `simulator`, `worker` (ghi mỗi bin một lần, tin PENDING trước khi gửi), `core`, `check`, CLI | `live_run` → `live_packet`, `live_rain` → `live_state`, `live_alert` | simulator, worker | `tests/live`, gate m16_12, m16_13 | 3, 6 |
| `notify` (m16_10) | RAISE, ESCALATE, cooldown; tin Zalo, SMS ≤ 160 ký tự; DryRun, Zalo Bot, SMS Gateway; log không gửi lại | mức → sự kiện → tin | worker | `tests/notify`, gate m16_10 | 6 |
| `db` (m16_4) | Migration có khoá SHA256, nạp pack m16_1 vào 15 bảng, ERD | pack → PostgreSQL | loader | `tests/db` (cần `LEWS_DB_URL`) | 3, 6 |
| `dashboard/data.py`, `repository.py` | Đọc pack m16_1, m16_5, m16_7, m16_11 có kiểm SHA256; parquet hoặc PostgreSQL | file pack → DataFrame | app dev, loader, notify CLI | `test_data`, `test_repository`, `tests/db/test_parity.py` | 6 |
| App dev (`app.py`, `views/`, `charts`, `ui`, `maplayers`, `sim_runner`) | Bản đồ, Nút (R7 song song), Phát lại, Mô phỏng (bể chứa, HYDRUS), Điều khiển mô phỏng, Giới thiệu | pack + `live_*` → trang; ghi `live_run` | dashboard (profile dev, 8502) | `test_app`, `test_simulate`, `test_map_*`, `test_shadow_r7`, `test_live_page` | 5, 6 |
| App vận hành (`ops_app.py`, `ops.py`, `ops_views/`, `live_charts.py`) | Tổng quan, Theo dõi nút, Thông báo, Giới thiệu; chỉ đọc `live_*` | `live_*` → trang | ops (8501) | `test_ops_app`, `ops_check` | 6 |
| `experiments/` | Script nghiên cứu m11–m16, pwp | `data/` → `results/` | chạy tay | `tests/temporal`, `tests/pwp` | 4, 5 |

## Chỗ rối

1. **Đã gỡ (m16_15 R2).** Trước đây `src/live/core.py` import `src.dashboard.sim_runner`, và `sim_runner.run_simulation` với `live.core.process` mỗi bên chạy một bản `run_pipeline` → `node_temporal_states` → `node_frame` → `levels`. Nay hai bên cùng gọi `src.engine.reservoir.process`; `sim_runner` giữ tên cũ bằng re-export. Còn `src/live/check.py` dùng `sim_runner.run_simulation` làm bản batch để so (ngoại lệ có tên).
2. **Trình đọc pack nằm trong `dashboard`** nhưng `src/db/load.py` và lệnh `python -m src.notify replay` dùng nó. Giữ: chuyển đi đụng hai app, `db`, `notify` và file bảo vệ của hai gate mà không thêm gì cho hệ thống.
3. **Lược đồ bảng live viết hai lần** (`005_live.sql`, `store.TABLES`). Từ m16_15 có `test_contracts.py` so hai bản mà không cần PostgreSQL.

Vết nhỏ, giữ nguyên: `node_health` dùng `_check_period` của `qc_checks`; `live_charts` dùng `_strip` của `charts`; `ingestion/contract_v2` gọi `validate_single_provenance` của tầng QC; chế độ HYDRUS của trang Mô phỏng nạp `experiments/temporal/m14/run_m14_7_hourly_rain.py` lúc chạy (cần khoảng 32 MB không có trong git).

## Đọc hệ thống theo một gói tin

1. `docker-compose.yml`: các service và thứ tự khởi động.
2. `src/live/core.py` (`PRESETS`, `source()`) và `src/engine/reservoir.py`: nút DEMO_I6 được dựng và xử lý thế nào.
3. `src/live/simulator.py`: đồng hồ tăng tốc ghi gói vào `live_packet`.
4. `src/iot/pipeline.py`: năm bước; mở từng bước khi cần.
5. `src/temporal/warning/detectors.py` (`wsr`) và `src/fusion/warning/node_state.py`: lớp Medium từ đâu ra.
6. `src/fusion/spatial_temporal/matrix_fusion.py`: toàn bộ luật ra mức.
7. `src/live/worker.py`: mỗi nhịp, ghi mỗi bin một lần, tin PENDING trước khi gửi.
8. `src/notify/events.py` rồi `notifier.py`: khi nào gửi, vì sao không gửi lại.
9. `src/dashboard/ops.py` và `ops_views/`: người vận hành thấy gì.
10. `db/migrations/005_live.sql`: các bảng là hợp đồng giữa các service.
