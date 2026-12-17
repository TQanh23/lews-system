# m16_14 plan: tách mô hình AI (R7) thành service riêng, chấm nút trực tiếp chạy song song

Ngày 2026-12-17. Plan được commit trước khi viết code và không sửa sau khi commit; deviation ghi vào `artifacts/decisions/m16_14_deviations.md`. Base: `main` tại `371b7eb` (sau m16_13 và m16_11 D2/D3; PR #7 m16_13 A1 đang mở, m16_14 không sửa file nào của nó). Quynh yêu cầu ngày 17/12: "tách ra làm service riêng", và chọn trên thẻ quyết định phương án **"Chấm nút trực tiếp, chỉ app dev"**. Prototype thử nghiệm trên dữ liệu mô phỏng, không tuyên bố vận hành (invariant 5). Không gọi tầng nào là digital twin.

## 0. Hiện trạng và giới hạn

R7 (RF của m14_7, `models/R7_s17.joblib`, 214 MB, chỉ có trên máy Quynh) hiện không chạy lúc vận hành ở đâu cả: trang Nút đọc điểm đã chấm sẵn của gói m16_7; chế độ HYDRUS của trang Mô phỏng đọc bảng m14_8 hoặc nạp `Models7` ngay trong tiến trình Streamlit (`sim_runner.hydrus_models`, không có trong Docker vì `results/` không được mount). Vòng trực tiếp m16_12 cố ý không có R7.

**Không làm:** không học lại, không chọn lại τ, không đổi đặc trưng; R7 không đi vào `fuse()`, `node_temporal_states`, mức, `live_state`, `live_alert` hay thông báo; WSR vẫn là luật quyết định. Không sửa `src/iot`, `src/temporal`, `src/fusion`, `src/notify`, `src/db`, `src/live/*` (kể cả `store.py`, file của PR #7), `config/`, migration 001–005, `sim_runner.py`, `charts.py`, `data.py`, các trang nghiên cứu, app vận hành (`ops_app.py`, `ops.py`, `ops_views/`), các gói m16_1/m16_5/m16_7/m16_11. Chế độ HYDRUS của trang Mô phỏng giữ cách cũ (file bảo vệ của m16_12/m16_13); script dựng gói m16_7 giữ nguyên.

**Ngoài miền huấn luyện.** R7 học trên chuỗi nút của m14_7 (HYDRUS, đất ROSETTA, mưa IMERG trong ngày). Nút trực tiếp là nút bể chứa m13_1 (`simulate_node`), mưa GPM ngày 2017 hoặc Markov, giá trị đã lượng tử hóa 0,1 % qua payload v2. Mọi điểm R7 trên nút trực tiếp mang nhãn `OUT_OF_DOMAIN` và chỉ để minh họa kiến trúc; không tính lead, phát hiện hay báo sai từ chúng.

Provenance: gói tin `SIMULATED_SENSOR`; mưa GPM `HISTORICAL_REMOTE_SENSING` hoặc Markov `SIMULATED`; xác suất R7 `MODEL_OUTPUT`.

## 1. Kiến trúc

| Thành phần | Mới | Việc | Đọc / ghi |
|---|---|---|---|
| `ai` (service Docker, `Dockerfile.ai`, 127.0.0.1:8600) | `src/ai/service.py`, `src/ai/model.py` | FastAPI: `GET /health`, `GET /model`, `POST /predict`; nạp R7 một lần khi khởi động | đọc manifest + file mô hình (mount chỉ đọc); **không** kết nối cơ sở dữ liệu |
| `ai_shadow` (service Docker, image `lews-app`) | `src/ai/shadow.py`, `src/ai/features.py`, `src/ai/client.py` | mỗi giây: với lần chạy đang chạy, giải mã gói đã nhận, dựng 21 đặc trưng cho các giờ đã đủ, gọi `/predict`, ghi `ai_score` | đọc `live_run`, `live_packet`, `live_rain`; ghi `ai_score` và nhịp `live_service` (`ai_shadow`) |
| Trang "Điều khiển mô phỏng" (app dev 8502) | `views/live.py`, `live_charts.ai_figure` | hình p của R7 với vạch τ, dải WSR cạnh nhau, trạng thái service, nhãn ngoài miền | đọc `ai_score`, `live_service` |

`worker` không gọi service AI và không đọc `ai_score`: service hỏng, chậm hay chưa có mô hình thì WSR, mức và thông báo không đổi (gate G4). Không có mô hình → `ai` vẫn chạy, `/health` trả 503 `MODEL_MISSING`, `ai_shadow` không ghi điểm và ghi nhịp `AI_DOWN`; trang hiện "AI không khả dụng".

**Model (`src/ai/model.py`, invariant 7).** Đọc `m14_7_model_manifest.json` (mặc định `artifacts/results/m14_7/`, `LEWS_AI_MANIFEST`), file theo `models.R7.files` dưới `LEWS_AI_MODEL_DIR` (mặc định `results/m14_7`). Từ chối nạp nếu SHA256 file khác manifest, hoặc `feature_names_in_` khác `training_table.predictor_columns` (21 cột, đúng thứ tự). τ = `Q14_7a.R7.tau` của `m14_7_selected.json` (0,02758531617629184, chọn trên SELECT ở m14_7). Điểm = trung bình `predict_proba[:, 1]` của các file (như `Models7.predict`).

**API.** `POST /predict` nhận `{"source": str, "rows": [{21 đặc trưng: số hoặc null}]}` (tối đa 5 000 dòng; thiếu hay thừa cột → 422; null → NaN như khi học). Trả `{"p": [...], "alarm": [p ≥ τ], "tau", "model": "m14_7_R7", "model_sha256", "manifest_sha256", "role": "SHADOW", "output_type": "MODEL_OUTPUT", "domain"}`; `domain` = `IN_DOMAIN_M14_7` chỉ khi `source` = `m14_7_hydrus_imerg`, còn lại `OUT_OF_DOMAIN`. `GET /model` trả thẻ mô hình (tên, SHA256, đặc trưng, τ, miền huấn luyện, câu giới hạn).

**Đặc trưng (`src/ai/features.py`).** Port của `node_features` m14_5 (dùng `layer0`, `compensate`, `baseline`, `ws_score` của `src/temporal/warning/detectors.py`, các hằng `X_WIN` 36, `R3_LAG` 18, `R24_LAG` 144, `V_WIN` 144 bin) và R72 theo giờ của m14_4/m14_7 (tổng 72 giờ, cửa sổ ngắn ở đầu chuỗi). Đầu vào trực tiếp: giá trị 20/40/60 cm giải mã từ `live_packet.payload_hex` (`decode_payload_v2`, bin mất gói = NaN), như R7 học trên chuỗi đo thô, không qua QC; mưa giờ = tổng 6 bin của `live_rain`. Giờ k (bin 6k…6k+5 tính từ `t0`) được chấm khi đã phát bin 6k+5; mỗi giờ ghi một lần, service hỏng thì giờ đó chờ và được chấm khi service trở lại (`scored_wall` ghi giờ thật chấm).

**Bảng `ai_score`** (migration mới `006_ai_score.sql`; SQLite: cùng bảng trong `src/ai/shadow.py`): khóa (`run_id`, `hour_k`), `bin`, `ts_utc`, `p` ∈ [0, 1], `alarm`, `tau`, `model`, `model_sha256`, `domain` CHECK ∈ {`OUT_OF_DOMAIN`, `IN_DOMAIN_M14_7`}, `role` CHECK = `SHADOW`, `output_type` = `MODEL_OUTPUT`, `scored_wall`. Không khóa nào nối sang `live_state`/`live_alert`; không view nào ghép p với mức.

**Docker Compose.** Thêm `ai` (build `Dockerfile.ai`: core + extra `ai` mới của `pyproject.toml`: `scikit-learn==1.8.0`, `joblib==1.5.3` (bản đã lưu mô hình), `fastapi==0.165.0`, `uvicorn==0.55.0`; healthcheck `/health`) với mount `./results/m14_7/models` chỉ đọc, và `ai_shadow` (`python -m src.ai shadow`, `LEWS_AI_URL=http://ai:8600`, `restart: unless-stopped`). `worker`, `ops`, `simulator` không phụ thuộc (`depends_on`) vào `ai`.

## 2. Gate

- **G1 MODEL_IDENTITY** (máy Quynh, mô hình thật): SHA256 của `R7_s17.joblib` và manifest khớp; `feature_names_in_` = 21 cột của manifest = `FEATURES` m14_5; τ = `Q14_7a.R7.tau`. `/model` trả đúng các giá trị đó.
- **G2 SERVICE_EQUALS_INPROCESS** (máy Quynh): trên lần chạy m16_7 (`TT_ROSETTA3_Ks1_B2p_150_ET0_2025`, nút k = 0, chế độ measured): đặc trưng `run_rows` của m14_7 → `POST /predict` qua HTTP thật (uvicorn) so với `Models7.predict` trong tiến trình và với `p` của `m16_7_series.parquet` ở ô cuối giờ: |Δ| ≤ 1e−12 mọi giờ (m16_7 D10: không so SHA256), alarm trùng hết.
- **G3 FEATURE_PORT**: `src.ai.features` bằng `node_features` của script m14_5 (NaN-aware, chính xác từng bit): (a) cloud và máy Quynh: chuỗi tổng hợp có mất gói, bước nhảy, giá trị sàn; (b) máy Quynh: 5 nút measured của lần chạy G2 (`run_rows`).
- **G4 ISOLATION**: chạy `DEMO_I6` và `FAULTS_I20` (simulator + worker trong tiến trình, SQLite) theo 4 cách: không có AI; `ai` chạy + `ai_shadow`; `ai` tắt (kết nối bị từ chối) + `ai_shadow`; `ai` trả lỗi 500 / quá thời gian + `ai_shadow`. `live_state` và `live_alert` (mọi cột trừ giờ thật) bằng nhau ở cả 4 cách. Khi `ai` tắt: 0 dòng `ai_score`, nhịp `AI_DOWN`; bật lại thì số dòng = số giờ đủ, mỗi giờ một dòng.
- **G5 DOMAIN_AND_SEPARATION**: mọi dòng `ai_score` của nút trực tiếp là `OUT_OF_DOMAIN`, `role` `SHADOW`; `src/fusion`, `src/temporal`, `src/live`, `src/notify`, `src/dashboard/ops*` không import `src.ai`; `worker` chạy được khi không cài `fastapi`/`scikit-learn`; trang Điều khiển mô phỏng (AppTest) hiện câu ngoài miền khi có điểm và "AI không khả dụng" khi không có; app vận hành không nhắc R7.
- **G6 LATENCY**: `POST /predict` 1 dòng qua HTTP, 200 lần: p95 ≤ 1 s (m14_11: p99 50 ms trong tiến trình). Độ trễ chấm (giờ thật từ khi phát bin cuối giờ đến `scored_wall`) chỉ mô tả.
- **G7 NO_REGRESSION**: không đổi file bảo vệ của m16_12 và m16_13 so với base, ngoại trừ file mới `db/migrations/006_ai_score.sql`; `pytest tests/` PASS (trừ các test đã fail sẵn trên cloud, m16_13 D8), gồm `tests/ai/` mới; kiểm tra m16_12 live = batch trên 3 preset vẫn bằng.
- **G8 DOCKER** (thủ công, máy Quynh): `docker compose up -d --build` → `ai` healthy, `ai_shadow` ghi điểm, trang 8502 hiện hình R7; `docker compose stop ai` → worker vẫn ghi bin, thông báo vẫn đi, trang hiện "AI không khả dụng"; `start ai` → điểm được bù.

Nhãn tổng: `M16_14_PASS` (G1–G8 PASS), `M16_14_PARTIAL` (G1–G7 PASS, G8 chưa chạy), `M16_14_NOT_FINAL` (chạy trên cloud với mô hình giả: G1, G2, G3b chưa chạy), `M16_14_FAIL` (gate nào FAIL). Gate FAIL: dừng, ghi deviation, báo Quynh. Script `experiments/dashboard/m16/run_m16_14_ai_service.py` (`--mirror` chép kết quả sang `artifacts/results/m16_14/`, gate sang `artifacts/gates/`, report sang `reports/`); test `tests/ai/`.

## 3. Câu chữ (chốt trước)

Trên trang: "R7 chạy song song trong một service riêng, chỉ để minh họa kiến trúc. Nút này **nằm ngoài miền huấn luyện** của R7 (R7 học trên nút HYDRUS với mưa IMERG trong ngày, m14_7); điểm không dùng cho mức và không được đánh giá. WSR là luật quyết định."

Chương 3 được viết: "Mô hình AI chạy trong một service riêng (HTTP), tách khỏi chuỗi cảnh báo; service hỏng không ảnh hưởng mức và thông báo (G4)." **Không được viết:** "AI cảnh báo", "AI dự báo sạt lở trên nút trực tiếp", "realtime AI", "sẵn sàng vận hành", "digital twin", hay bất kỳ số lead/phát hiện nào từ điểm của nút trực tiếp.
