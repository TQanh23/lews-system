# sys_split2 plan: tách sản phẩm (backend, frontend) sang repo `lews-app`

Ngày 2026-12-17. Plan được commit trước khi dựng repo sản phẩm. Không phải thí nghiệm: không đổi gate, nhãn milestone hay gói `artifacts/results/` nào của repo này. Prototype thử nghiệm, không tuyên bố vận hành (invariant 5).

## 0. Quyết định và nguồn gốc

Quynh chọn (17/12, thẻ quyết định): **hai repo**. Repo mới, private, `TQanh23/lews-app` chỉ chứa mã nguồn sản phẩm: `backend/`, `frontend/`, test của chúng, Docker. Repo này (`lews-system`) giữ nguyên toàn bộ lịch sử và là kho dev/nghiên cứu: plan, gate, artifacts, experiments, app dev 8502 (nghiên cứu m16_1, Mô phỏng + HYDRUS, Điều khiển mô phỏng).

Tag `pre-split-2026-12-17` = `516eb48` (main sau PR #11). `lews-app` được dựng từ tag này bằng `git filter-repo --paths-from-file` (giữ lịch sử các đường dẫn được chọn, hash đổi), rồi **một** commit dời file + đổi import. Mọi SHA, đường dẫn và kết quả gate đã trích (ĐATN chương 3/6, m11–m16) vẫn tra ở repo này. Các lần chạy local còn treo (m16_13 A1, m16_14, m16_16, rerun m16_8) chạy ở repo này tại tag, không bị việc tách ảnh hưởng.

## 1. Ranh giới (đo trên `516eb48`)

Từ các điểm vào của `docker compose up` (ops 8501, loader, simulator, rainfeed, worker, ai, ai_shadow), đồ thị import không chạm `src/dashboard/app.py`, `views/*`, `sim_runner.py`, `src/db/docs.py`, `src/notify/__main__.py`, `node_simulator.py`, `nan_aware.py`. Đó là phần dev của `src/`.

| lews-app | Nội dung |
|---|---|
| `backend/lews/` | `src/{ai,db,engine,fusion,iot,live,notify,temporal}` + `lews/packs/` (= `src/dashboard/data.py`, `repository.py`: phần đọc gói, vì `db/load.py` và app vận hành cùng dùng) + `lews/engine/batch.py` (mới, mục 2.4) |
| `backend/config/`, `backend/db/migrations/` | như cũ; migration 001–006 giữ nguyên từng byte |
| `backend/packs/` | gói dữ liệu đầu vào lúc chạy, bằng byte với tag: `m16_1/` (cả thư mục), `m16_11/`, `lsa2_8/` (2 raster + `lsa2_8_artifact_manifest.csv`), `m14_7/` (`m14_7_model_manifest.json`, `m14_7_selected.json`), `gpm_imerg_csv/` (các file `config/simulator_v1.yaml` liệt kê) |
| `backend/tests/` | test của backend không import `experiments/` |
| `frontend/lews_ui/` | `ops_app.py`, `ops_views/`, `ops.py`, `live_charts.py`, `charts.py`, `maplayers.py`, `ui.py`, `static/`; `frontend/.streamlit/`, `frontend/tests/` |
| gốc | `docker-compose.yml` (không còn profile dev), `pyproject.toml`, `README.md`, `CLAUDE.md`, `docs/kien_truc.md`, `.env.example` |

Ở lại repo này: app dev và các trang của nó, `sim_runner.py`, `experiments/`, `artifacts/`, `scratch/`, `satelite_data/`, test import `experiments/` (pwp 13, temporal 10, iot 4, dashboard 3, ai 2) hoặc trang dev.

## 2. Sửa trong lews-app (ngoài dời file)

1. Đổi tên gói: `src.dashboard.{data,repository}` → `lews.packs.{data,repository}`; các module dashboard còn lại → `lews_ui.*`; `src.*` → `lews.*`.
2. Đường dẫn: `REPO/"artifacts"/"results"/X` → `REPO/"packs"/X` (`REPO` = `backend/`). `config/simulator_v1.yaml`: chỉ đổi tiền tố đường dẫn GPM `satelite_data/data/gpm_imerg_csv/` → `packs/gpm_imerg_csv/`, giữ nguyên SHA256. Manifest m16_11 ghi PNG ở `src/dashboard/static/`: `data.py` ánh xạ tiền tố này sang `frontend/lews_ui/static/` (gói giữ nguyên byte).
3. Mã backend chạy với thư mục làm việc `backend/` (đường dẫn tương đối `config/…`, `results/…`, như quy ước cũ "chạy từ gốc repo"). Output lúc chạy (`results/m16_12`, `m16_16`, `m14_7/models`) nằm trong `backend/results/`, bị gitignore.
4. `src/live/check.py` gọi `sim_runner.run_simulation(...)["states"]` (dev). Thay bằng `lews/engine/batch.py::run_states(params)`: các dòng chế độ hồ chứa của `run_simulation` dẫn tới `states`, chép nguyên văn. G5 chứng minh bằng nhau.
5. `src/live/__main__.py up`: bỏ `--dev` (app dev), đường dẫn app vận hành mới. `ops_app.py`: `sys.path` thêm `backend/` và `frontend/`.
6. `tests/architecture`: luật tầng theo hai gói `lews`, `lews_ui`; thêm luật `lews` không import `lews_ui`.

Không sửa logic: không đổi detector, ngưỡng, `fuse()`, schema, rng. Mọi khác biệt khác với tag phải nằm trong danh sách lệch (D1, D2…) của báo cáo.

## 3. Gate

- **G1 bằng mã.** Mỗi file `.py` của lews-app có bản gốc ở tag: áp đúng các phép thay của mục 2.1–2.2 lên bản gốc thì phải bằng file lews-app; phần còn lệch chỉ được là các mục 2.3–2.6 và D đã ghi.
- **G2 ranh giới.** lews-app không có chuỗi `experiments`, `src.`, `artifacts/` trong mã; `lews` không import `lews_ui`; test kiến trúc PASS.
- **G3 test.** Test lews-app PASS trên cloud; mỗi test chép sang cũng PASS ở tag (cùng môi trường). Ghi số pass/skip.
- **G4 Docker.** `docker compose up -d --build` trên bản checkout sạch của lews-app: 8501 trả 200, simulator → worker ghi `live_state`, `ai /health` trả 503 `MODEL_MISSING` khi chưa có model (service vẫn sống). Rainfeed Open-Meteo không kiểm được trên cloud (mạng chặn) → ghi lại.
- **G5 live = batch.** `lews.engine.batch.run_states` bằng `sim_runner.run_simulation(...)["states"]` ở tag từng ô (NaN-aware) trên các preset của `lews.live.check`.
- **G6 gói dữ liệu.** Mỗi file trong `backend/packs/` bằng byte file tương ứng ở tag.
- **G7 repo dev.** Tag trỏ đúng `516eb48`; README hai repo trỏ nhau.

Bước trên máy Quynh (Windows, model R7 thật, PostgreSQL): prompt riêng sau khi PR lews-app mở.

## 4. Kết quả gate trên máy Quynh (18/12) và các lệch

Windows 11, Python 3.12.7, lews-app `063d645`, tag `516eb48`. G1, G2, G5, G6 PASS ở lần chạy thứ hai (`SYS_SPLIT2_CODE_PASS`: 114 file bằng mã, 15 file sửa tay, 32 file gói, 7 preset không lệch). G3 không có PostgreSQL: 331 pass, 66 skip. G3 có PostgreSQL: 101 pass, 10 skip, 1 FAIL (D5). G4 PASS với model R7 thật (`/health` OK, ai_shadow AI_OK). G7 PASS. Báo cáo đầy đủ nằm ở `results/sys_split2/sys_split2_local_report.md` trên máy Quynh, không commit.

- **D1** `test_seed_equivalence_one_node_per_site` (so golden từng bit) fail với numpy 2.5.5, pandas 3.1.2, scipy 1.18.1 và pass với 2.4.4, 3.0.2, 1.17.1, ở cả tag lẫn lews-app. Trên Linux (Python 3.13, AVX-512), dù dùng đúng các bản cũ, test vẫn lệch 1 ulp: `theta_20` 3.6e-15, `rain_input` 2.8e-17. Cột `equal` (có dung sai) vẫn đúng hết. Sửa: lews-app PR #1 khóa ba gói và thêm `requirements-lock.txt`; job CI so bit chạy trên Windows, đưa vào kế hoạch m17_1.
- **D2** Lần đầu G1 quét cả `.venv` nằm trong bản checkout. **D3** Lần đầu G6 gặp CSV GPM của worktree tag bị đổi sang CRLF (`core.autocrlf`). Sửa: `sys_split2_check.py` đọc G1, G2, G6 từ file đã commit (`git ls-tree`, `git cat-file`) và ghi lại việc working tree có bẩn hay không. Đã kiểm lại trên cloud, có `.venv` và CSV CRLF: vẫn PASS, số đếm như trên.
- **D4** Cổng 5432 trùng PostgreSQL 18 trên máy. Dùng override cục bộ sang 5434, không commit.
- **D5** `test_every_table_and_column_has_a_comment` fail ở cả tag: 005, 006 thiếu chú thích cho 72 cột. Sửa: lews-app PR #1 thêm migration `007_column_comments.sql`, không sửa 005/006. Test PostgreSQL trên cloud: 57 pass, 10 skip, 0 fail. Ở lews-system, test này vẫn fail như cũ: code ở đây giữ nguyên như lúc các milestone chạy.
- **D6** VM Docker khởi động lại khi loader chạy lúc RAM máy còn khoảng 0,5 GB. Đây là giới hạn của máy.
- **D7** Hai file compose cùng tên project `lews`, nên dùng chung volume CSDL. Sửa: lews-app PR #1 đặt `name: lews-app`.
