# m17_1 plan: tách sản phẩm thành FE (React + Vite) và BE (FastAPI) trong lews-app

Ngày 2026-12-18. Chỉ là plan: chưa sửa code, chưa tạo repo, chưa push. Mã nằm ở `TQanh23/lews-app`; plan, gate và kết quả nằm ở repo này (lews-system), theo `lews-app/CLAUDE.md`. Đây là prototype thử nghiệm trên dữ liệu mô phỏng, không tuyên bố vận hành (invariant 5).

## 1. TL;DR

- **Làm gì:** thêm API **chỉ đọc** `lews.api` (FastAPI, cổng 8000) trên các bảng `live_*` và pack bản đồ, bật CORS. App React + Vite + TS (Tailwind + shadcn/ui, TanStack Query + axios, React Router, Recharts, react-leaflet) thay app vận hành Streamlit 8501, tự làm mới mỗi 5 s. Worker, simulator, rainfeed, ai, ai_shadow và PostgreSQL 16 giữ nguyên logic. App dev 8502 ở lews-system vẫn dùng Streamlit.
- **Repo lews-app:** thêm mới `backend/lews/api/`, `backend/tests/api/`, app React trong `frontend/` và 4 workflow trong `.github/workflows/`. `frontend/lews_ui` (Streamlit 8501) chạy song song với web 8080; Quynh quyết định sau khi nào xóa, và chỉ xóa sau G1 PASS.
- **Deploy:** FE lên Cloudflare Pages; `/api/*` đi qua Pages Function sang BE (Docker Compose trên VPS, qua Cloudflare Tunnel). Cloudflare Access chắn cả hai hostname. Image lên GHCR; model R7 lưu ở Release asset private.
- **Endpoint (tất cả GET):** `/api/health`, `/api/status`, `/api/nodes`, `/api/nodes/{node_id}/states?days=`, `/api/alerts?node_id&status&include_backfill&limit&cursor`, `/api/meta`, `/api/map`, `/api/map/districts`, `/api/map/base.png`, `/api/map/30m.png`. Không endpoint nào đọc `ai_score`.
- **5 trang:** Tổng quan, Theo dõi nút, Bản đồ, Thông báo, Giới thiệu. Giới thiệu rẻ vì chỉ là text tĩnh cộng `/api/meta`.
- **Gate:**
  - G1: FE khớp 8501 trên cùng CSDL đóng băng, 0 khác biệt.
  - G2: pytest API và test kiến trúc PASS.
  - G3: `docker compose up` chạy đủ service.
  - G4: 0 chữ cấm, nhãn mô phỏng đủ.
  - G5: p95 API ≤ 200 ms (states 14 ngày ≤ 500 ms), trang có dữ liệu ≤ 3 s.
- **Khóa phiên bản:** Docker và CI cài với `-c requirements-lock.txt`. Golden `exact` chạy trên `windows-latest`. Linux kiểm `equal` cộng `exact` thu hẹp: chỉ 2 trường đã biết lệch ở mức ulp được phép lệch, có ngưỡng. Quynh đã chốt phương án A; ghi thành lệch D1 của m17_1.
- **Lịch:** khoảng 11 ngày công. Bước 0–10 xong trước **03/01/2027**; bước 11 (gỡ Streamlit) chỉ làm sau khi quay video demo; bước 12 (CD) làm sau cùng. Plan đã được Quynh duyệt ngày 18/12/2026.
- **Phân công:** `agy` 1.6.0 chạy được, nên giao việc qua `agy-delegate`:
  - `pro` (Gemini 4 Neon High): endpoint và test API.
  - `flash` (Gemini 4 Hydrogen High): khung FE và các trang React.
  - `flash-lo` (Gemini 4 Hydrogen Low): việc cơ học.
  - Claude (Opus 5.5): plan, hợp đồng API, lớp đọc CSDL, port logic `ops.py`, CI/CD, review mọi diff và chạy gate.
  - Dự phòng: subagent Claude.

## 2. Môi trường (đo 2026-12-18 trên máy Quynh)

| Mục | Kết quả |
|---|---|
| lews-app | nhánh `main`, `2912a3a` (Merge PR #1). Có 1 file untracked: `docker-compose.override.yml` (đẩy cổng db sang 5434 vì PostgreSQL 18 của Windows giữ 5432; file ghi "do not commit"). Nên thêm file này vào `.gitignore` (bước 1). |
| lews-system | `7703655`; có 4 mục untracked của m16_13 và m16_14 (kết quả gate chưa commit, không liên quan m17_1) |
| `agy` | **chạy được** (kiểm lại cùng ngày, sau khi Quynh cài): `agy` 1.6.0 ở `C:\Users\Admin\AppData\Local\agy\bin\agy.exe`, nằm trong PATH User. `agy models` trả danh sách trong vòng 30 s: Gemini 4 Neon / Carbon / Hydrogen (Low → XHigh), Orchestrator, Claude Opus/Sonnet 5.5. Lần kiểm đầu báo không thấy vì phiên Claude Code mở trước khi cài, nên chưa có PATH mới. Phiên đó phải khởi động lại, hoặc thêm `C:\Users\Admin\AppData\Local\agy\bin` vào PATH trước khi gọi. WSL vẫn không có bash (`execvpe(bash) failed`) nhưng không cần, vì `agy` chạy thẳng trên Windows. |
| Plugin | `antigravity@antigravity-for-claude-code` 0.32.3 đã cài và đã bật. Đã thử `agy-delegate --tier flash-lo --read-only --dir .` trong Git Bash: SUCCESS, Gemini 4 Hydrogen (Low), 1 lượt, khoảng 18 s cho model (30 s tổng), trả đúng giá trị hỏi, không sửa file nào. Tier: `pro` = Gemini 4 Neon (High), `flash` = Gemini 4 Hydrogen (High), `flash-lo` = Gemini 4 Hydrogen (Low). |
| Node / npm | v22.12.0 / 11.7.0. Vite 7 cần Node ≥ 22.12, máy này vừa đủ. |
| Python | `python` trên PATH là **3.10.10**, khác venv. Luôn dùng `.venv` (3.12.7). |
| Docker | Engine 29.6.2, Compose v5.3.1 |

## 3. Hiện trạng: app vận hành 8501 → bảng/cột → endpoint mới

Mọi trang đọc `lews.live.store.Store` và `lews.packs.data`; logic dùng chung nằm ở `frontend/lews_ui/ops.py`. Không có trang "Bản đồ" riêng: bản đồ tỉnh nằm trong Tổng quan. Trang Bản đồ m16_11 (zoom huyện, ảnh 30 m) chỉ có ở app dev lews-system (`src/dashboard/views/map.py`).

| Phần (8501) | Hiển thị | Bảng / cột / nguồn | Làm mới | Endpoint mới |
|---|---|---|---|---|
| Banner mọi trang | 1 trong 3 đoạn văn theo chế độ `replay` / `now` / `mixed` | `live_run.status`, `params.mode`, `params.rain_feed` (`run_mode`) | mỗi lần chạy lại trang | `/api/status` (`mode`, `replay_now`); text nằm ở FE `labels.ts` |
| Thanh trạng thái mọi trang | LIVE / PAUSED / DOWN (chấm nhấp nháy); "gói cuối N s trước"; "dữ liệu đến … (tua x giờ/giây)"; với nút `now`: độ trễ theo giờ và "chờ mưa mới" (> 72 h); "làm mới lúc" | `live_service.updated_wall` (FRESH_S = 10), `max(live_packet.received_wall)` (LIVE_S = 10), `live_run` RUNNING (`speed_h_per_s`, `params`), `last_state(run).ts_utc` | `st.fragment` mỗi 2 s | `/api/status` |
| Toast tin mới mọi trang | "Tin mới: mức · nút · lúc", tối đa 3 | `live_alert` (200 dòng mới nhất, khác BACKFILL, khóa `(run_id, event_id)` chưa thấy trong phiên) | 2 s | `/api/alerts?limit=20`; FE so khóa |
| Tổng quan: bản đồ | nền lsa2_8 (PNG 4×, từ zoom 11 chuyển ảnh 30 m), ranh giới huyện cũ, mỗi nút một chấm màu mức (cùng lớp thì lệch 0,02° Đ), chú giải | `m16_1_map.png`, `map_bounds.json`, `m16_11_districts.geojson`, `map_30m_bounds.json`, `sites("MCC_S1")`; `live_run.spatial_class`; mức từ `live_state.level` | vẽ lại khi `(node_id, level)` đổi | `/api/map`, `/api/map/districts`, `/api/map/*.png`, `/api/nodes` (`site`) |
| Tổng quan: panel | nhịp tim simulator/worker, loại CSDL; "Nút có dữ liệu a / b"; huy hiệu mức cao nhất (nút RUNNING); "Mất tín hiệu ≥ 1 h"; bảng nút; 5 tin gần nhất (cột "mới") | `live_service`; `ops.nodes()` = run mới nhất mỗi `node_id` + `last_state` + `packet_stats` + tin gần nhất; `live_alert` 50 dòng | 2 s | `/api/status` (services, db), `/api/nodes`, `/api/alerts?limit=5` |
| Bảng nút | nút, lớp nhạy cảm, mức (tên), thời điểm dữ liệu (giờ VN), trạng thái, gói nhận / mất, health 60 cm / nghiêng, tin gần nhất | như trên; `lost = last_bin_emitted + 1 − packets`, `silent_min = (last_bin_emitted − last_packet_bin) × 10` | 2 s | `/api/nodes` |
| Theo dõi nút | chọn nút (`?node=`); dòng lớp · trạng thái · QC; huy hiệu mức; độ ẩm 60 cm; WSR / W3 / health; mưa 72 h; gói nhận/mất; cảnh báo mất tín hiệu (≥ 60 phút, RUNNING); đồ thị 5 tầng (60 cm + điểm WSR, mưa 10 phút, R72 + vạch 80 mm, nghiêng, dải mức) khung 3/7/14/60 ngày; bảng tin của nút | `live_state` (`value_60`, `rain_10min`, `rain_72h`, `value_tilt`, `wsr_alarm`, `w3_alarm`, `health_ok`, `level`, `ts_utc`) với `bin ≥ last_bin_written − days × 144 + 1`; `live_run.params.qc`, `rain_provenance`; `live_alert` theo `run_id` | 2 s | `/api/nodes`, `/api/nodes/{id}/states?days=`, `/api/alerts?node_id=` |
| Thông báo | caption quy tắc (min_level, cooldown_h); ô "Hiện cả đoạn lịch sử"; lọc theo nút và trạng thái; số sự kiện; bảng: mới, thời điểm, nút, mức, trước đó, loại, trạng thái (tiếng Việt), kênh, nội dung | `live_alert` (toàn bảng, lọc bằng pandas), `live_run.node_id`, `notify_config.yaml` | 2 s | `/api/alerts` (lọc và phân trang ở SQL), `/api/meta` (`notify`) |
| Giới thiệu | sơ đồ chuỗi xử lý, 5 mức và màu, ma trận 3 × 3, quy tắc gửi, κ / r của WSR, nguồn dữ liệu, giới hạn | `warning_config.yaml`, `notify_config.yaml`; text tĩnh | không | `/api/meta`; text ở FE |

Hiện có vài chỗ lệch nhỏ cần xử lý khi port:

- Caption Tổng quan ghi "mỗi 2 giây"; app mới làm mới mỗi 5 s.
- `ops_check.FORBIDDEN_WORDS` chưa có "realtime".
- Banner `now` có chữ "gần thời gian thực"; theo quyết định câu 7, giữ nguyên.
- Ảnh 30 m nằm trong `frontend/lews_ui/static/` (sys_split2 D2), nên khi xóa `lews_ui` phải dời ảnh về `backend/packs/m16_11/static/` (bước 11).

## 4. Cấu trúc thư mục lews-app (đích)

```text
lews-app/
  backend/
    lews/api/                  MỚI: __init__.py, __main__.py (uvicorn), app.py (create_app, CORS, GZip, lỗi 503),
                               schemas.py (Pydantic = hợp đồng), queries.py (SELECT trên bảng của lews.live.store),
                               views.py (nodes, live_status, run_mode, lag_h, vị trí nút: CHUYỂN logic từ lews_ui/ops.py)
    tests/api/                 MỚI: conftest.py (CSDL SQLite filled/mixed như frontend/tests), test_endpoints.py,
                               test_readonly.py, test_openapi.py (snapshot openapi.json), test_labels_contract.py
    tests/api/openapi.json     MỚI: snapshot hợp đồng, FE sinh type từ đây
    tests/architecture/test_layers.py   SỬA: FORBIDDEN["api"]; bước 11: UI = frontend/src (không còn .py)
    tests/iot/test_m13_1_simulator.py   SỬA (phương án A): exact theo LEWS_GOLDEN_EXACT
    tests/ai/fixtures/r7_frozen/        MỚI: mẫu đặc trưng + p đóng băng (sinh ở lews-system từ m16_7, kèm SHA256)
    packs/m16_11/static/m16_11_map_30m.png   CHUYỂN ở bước 11 (từ frontend/lews_ui/static/, giữ byte)
    Dockerfile, Dockerfile.ai  SỬA: cài với -c requirements-lock.txt
  frontend/                    THAY: app React
    package.json, package-lock.json, vite.config.ts, tsconfig*.json, eslint.config.js, components.json (shadcn),
    index.html, nginx.conf, Dockerfile.web (node build → nginx; Dockerfile Streamlit giữ tới bước 11, khi đó Dockerfile.web đổi tên thành Dockerfile)
    src/main.tsx, App.tsx (router), api/{client.ts, types.ts (sinh), hooks.ts},
         pages/{Overview,Node,Map,Alerts,About}.tsx,
         components/{Layout,Banner,StatusBar,SourceLines,LevelBadge,NodeTable,AlertTable,ProvinceMap,NodeChart,
                     ServiceTiles,Swatches}.tsx, components/ui/* (shadcn),
         lib/{labels.ts (mọi chữ "mô phỏng", BANNERS, SOURCE_LINES, ALERT_VI…), time.ts, levels.ts}
    src/test/ (vitest + Testing Library + msw: pages.test.tsx, labels.test.ts)
    functions/api/[[path]].ts   proxy /api/* của Cloudflare Pages sang API (kèm service token Access), khoảng 20 dòng
    lews_ui/, tests/*.py, .streamlit/    GIỮ; xóa ở bước 11 khi Quynh quyết định (chỉ sau G1 PASS)
  .github/workflows/{ci.yml, golden-windows.yml, model-gate.yml, cd.yml}, .github/dependabot.yml   MỚI
  docker-compose.yml           SỬA: thêm api (8000), web (8080); ở bước 11 bỏ ops và web chuyển sang 8501
  pyproject.toml               SỬA: extra `api`; bước 11: bỏ extra `dashboard`, `where` chỉ còn backend
  docs/kien_truc.md, README.md, CLAUDE.md   SỬA
```

**Từ lews-system:** không chuyển mã. Chỉ dùng `src/dashboard/views/map.py` (Bản đồ m16_11) làm mẫu giao diện cho trang Bản đồ, và sinh `r7_frozen` từ `artifacts/results/m16_7/`. Script gate G1 và G5 (`experiments/m17/`), kết quả và lệch D đều ở lews-system.

## 5. Hợp đồng API

Quy ước chung:

- **Chỉ đọc:** chỉ có GET. PostgreSQL dùng `lews.db.connection.engine(read_only=True)` (`default_transaction_read_only=on`, `TimeZone=UTC`) cộng `statement_timeout=3000`. SQLite mở `file:…?mode=ro&uri=true`. Không gọi `Store.ensure_schema` (trên PostgreSQL hàm này chạy migrate).
- **Thời gian:** ISO 8601 UTC (`Z`). FE đổi sang giờ VN bằng `Asia/Ho_Chi_Minh`, giống `notify.message.local_time` (+7, không có giờ mùa hè).
- **Lỗi:** CSDL không truy cập được thì trả `503 {"detail": {"status": "DB_DOWN", "error": "<tên lỗi>"}}`.
- **Header:** bảng live trả `Cache-Control: no-store`; meta, map và PNG trả `max-age=86400` kèm `ETag` = SHA256.
- **CORS:** origin lấy từ `LEWS_API_CORS_ORIGINS` (mặc định `http://localhost:5173,http://127.0.0.1:5173`); chỉ GET; `allow_credentials=False`. CORS chỉ để dev gọi thẳng API. Khi deploy, trình duyệt gọi cùng origin: nginx local, hoặc Pages Function trên Pages (mục 9b). Vì vậy không có cookie Access nào đi qua CORS.
- **Nén:** GZip cho response từ 1 KB trở lên.
- **Giới hạn đọc:** không endpoint nào trả quá 200 tin hoặc quá 8 640 bin (60 ngày). Nhịp chạy và nhịp tim chỉ đọc ≤ 500 run (như `runs(limit=500)` của `ops.py`).
- **AI:** không đọc `ai_score` và không import `lews.ai`. `test_endpoints` kiểm điều này bằng AST và bằng cách tìm chuỗi `ai_score` trong `lews/api`.

```python
Level = Literal["NORMAL", "ADVISORY", "WATCH", "WARNING", "DANGER", "NODE_DEGRADED", "SPATIAL_UNKNOWN"]

class Health(BaseModel):            # GET /api/health → 200 | 503
    status: Literal["OK", "DB_DOWN"]; db: Literal["postgresql", "sqlite"] | None; version: str  # "m17_1"

class Service(BaseModel):
    service: Literal["simulator", "worker"]; updated_wall: datetime | None; age_s: float | None; ok: bool  # age < 10
class NowRun(BaseModel):
    node_id: str; data_until_utc: datetime | None; lag_h: float | None; waiting_rain: bool  # lag > 72
class Status(BaseModel):            # GET /api/status
    state: Literal["LIVE", "PAUSED", "DOWN"]; server_now_utc: datetime; db: Literal["postgresql", "sqlite"]
    mode: Literal["replay", "now", "mixed"]; replay_now: bool; services: list[Service]
    last_packet_age_s: float | None; replay_data_until_utc: datetime | None; speeds_h_per_s: list[float]
    now_runs: list[NowRun]

class NodeState(BaseModel):
    ts_utc: datetime; level: Level; value_60: float | None; rain_72h: float | None; value_tilt: float | None
    wsr_alarm: bool; w3_alarm: bool; health_ok: bool; health_60: str; health_tilt: str
class Node(BaseModel):              # GET /api/nodes → list[Node], RUNNING trước rồi theo node_id (như ops.nodes)
    node_id: str; run_id: int; run_status: Literal["REQUESTED", "RUNNING", "FINISHED", "STOPPED", "FAILED"]
    spatial_class: str | None; rain_provenance: str | None; qc: str | None; mode: Literal["replay", "now"]
    speed_h_per_s: float; state: NodeState | None; packets: int; lost: int; silent_min: int | None
    last_alert: dict | None          # {"level", "ts_utc"} của tin khác BACKFILL gần nhất
    site: dict | None                # {"lat", "lon"}: điểm MCC_S1 cùng lớp, lệch 0,02° Đ cho nút thứ k cùng lớp

class States(BaseModel):            # GET /api/nodes/{node_id}/states?days=3|7|14|60 (khác → 422; nút lạ → 404)
    node_id: str; run_id: int; rain_provenance: str | None; days: int
    ts_utc: list[datetime]; value_60: list[float | None]; rain_10min: list[float | None]
    rain_72h: list[float | None]; value_tilt: list[float | None]; wsr_alarm: list[bool]; level: list[Level]

class Alert(BaseModel):
    run_id: int; event_id: str; node_id: str | None; ts_utc: datetime; level: str | None; prev_level: str | None
    kind: Literal["RAISE", "ESCALATE", "DEGRADED"]; status: str; channel: str | None; text: str | None
    detected_wall: datetime             # FE đánh dấu "mới" khi server_now_utc − detected_wall < 60 s
class AlertPage(BaseModel):         # GET /api/alerts?node_id=&status=A,B&include_backfill=false&limit=50&cursor=
    items: list[Alert]; total: int; next_cursor: str | None; server_now_utc: datetime
    facets: dict | None                 # {"nodes": [...], "statuses": [...]} chỉ ở trang đầu (cursor rỗng)

class Meta(BaseModel):              # GET /api/meta (tĩnh, cache trong tiến trình)
    levels: list[dict]                  # [{"code", "name", "color", "level"}] theo thứ tự warning_config.yaml
    matrix: dict[str, str]; wsr: dict   # {"kappa", "r_mm"}
    notify: dict                        # {"min_level", "cooldown_h", "notify_degraded", "max_messages_per_run"}

class MapInfo(BaseModel):           # GET /api/map
    bounds: list[list[float]]; class_colors: dict; downscale_factor: float; base_png: str  # "/api/map/base.png"
    hi: dict | None                     # {"url": "/api/map/30m.png", "bounds", "zoom_min"}; None nếu thiếu m16_11
# GET /api/map/districts → GeoJSON FeatureCollection (m16_11, đã kiểm SHA256)
# GET /api/map/base.png, /api/map/30m.png → FileResponse (SHA256 theo manifest, kiểm một lần lúc khởi động)
```

Ví dụ `GET /api/nodes` (rút gọn):

```json
[{"node_id": "YB_DEMO_I6", "run_id": 12, "run_status": "RUNNING", "spatial_class": "High",
  "rain_provenance": "HISTORICAL_REMOTE_SENSING", "qc": "CALIBRATED_THIRD_PARTY_M12_30", "mode": "replay",
  "speed_h_per_s": 1.0,
  "state": {"ts_utc": "2017-08-03T04:50:00Z", "level": "WATCH", "value_60": 0.412, "rain_72h": 63.2,
            "value_tilt": 0.03, "wsr_alarm": false, "w3_alarm": false, "health_ok": true,
            "health_60": "VALID", "health_tilt": "VALID"},
  "packets": 4310, "lost": 12, "silent_min": 0,
  "last_alert": {"level": "WARNING", "ts_utc": "2017-08-02T22:10:00Z"},
  "site": {"lat": 21.86, "lon": 104.12}}]
```

Ví dụ `GET /api/alerts?limit=2`:

```json
{"items": [{"run_id": 12, "event_id": "12-WARNING-20170802T2210", "node_id": "YB_DEMO_I6",
            "ts_utc": "2017-08-02T22:10:00Z", "level": "WARNING", "prev_level": "WATCH", "kind": "RAISE",
            "status": "DRY_RUN", "channel": "sms", "text": "[THU NGHIEM - du lieu mo phong] ...",
            "detected_wall": "2026-12-18T09:31:02Z"}],
 "total": 37, "next_cursor": "MjAxNy0wOC0wMlQyMjoxMDowMFp8MTJ8MTItV0FSTklORy0yMDE3MDgwMlQyMjEw",
 "server_now_utc": "2026-12-18T09:31:05Z", "facets": {"nodes": ["YB_DEMO_I6", "YB_NOW"], "statuses": ["DRY_RUN"]}}
```

(Giá trị trong ví dụ là minh họa, không phải số đo.)

**Phân trang:**

- Thứ tự sắp xếp như `Store.all_alerts`: `ts_utc DESC, run_id DESC, event_id`.
- `cursor` = base64 của `(ts_utc, run_id, event_id)` của dòng cuối trang trước. Truy vấn dùng keyset: `WHERE (ts_utc, run_id) < … OR (… = … AND event_id > …)`.
- `total` là `COUNT(*)` với cùng bộ lọc.
- Lọc `node_id` bằng cách join sang `live_run.node_id`.
- Không trả `deliveries`, `mode` và `decision` (có thể chứa thông tin người nhận; trang 8501 cũng không hiện).

**Giữ nguyên ngữ nghĩa:** `views.py` chép đúng các hàm `ops.nodes`, `live_status`, `run_mode`, `lag_h` và `site_points` cộng phần lệch 0,02°. Hằng `FRESH_S`, `LIVE_S`, `LAG_WAIT_H` có một test so với `lews.live.now.LAG_WAIT_H`; chỉ test import `now.py`, vì module API không được import `live.core`.

## 6. FE

**Route:**

- `/` chuyển sang `/tong-quan`.
- `/theo-doi-nut/:nodeId?` (vẫn nhận `?node=` cũ).
- `/ban-do`, `/thong-bao`, `/gioi-thieu`.
- Tất cả nằm trong `Layout` = thanh điều hướng + `Banner` + `StatusBar` + `Toaster` (sonner).

**Cây component:**

- `Overview`: `ProvinceMap` (nhỏ), `Swatches`, `ServiceTiles`, 3 thẻ số (shadcn Card), `NodeTable`, `AlertTable` (5 dòng), `SourceLines(site)`.
- `Node`: Select nút, dòng thông tin, `LevelBadge`, 3 thẻ số, cảnh báo mất tín hiệu, ToggleGroup 3/7/14/60, `NodeChart`, `AlertTable(node)`.
  - `NodeChart` là 5 Recharts chung `syncId`, `isAnimationActive=false`, `dot={false}`: Line 60 cm cộng Scatter WSR; Bar mưa 10 phút; Line R72 cộng `ReferenceLine y=80`; Line nghiêng; dải mức dùng Bar màu theo `levels`. Tiêu đề mỗi tầng ghi nguồn dữ liệu (SIMULATED_SENSOR / `rain_provenance`) như `live_figure`.
- `Map`: `ProvinceMap` toàn trang và Select "Phóng tới huyện" (`fitBounds` theo bbox huyện trong GeoJSON).
  - `ProvinceMap`: `MapContainer` với `maxZoom` 15 và `zoomSnap` 0.25; `ImageOverlay` dùng base PNG, đổi sang PNG 30 m khi zoom ≥ `hi.zoom_min` (class `image-rendering: pixelated`); `GeoJSON` huyện có tooltip (port `district_tooltip`) và nhãn `DivIcon`; `CircleMarker` mỗi nút tô màu mức, có tooltip và popup như folium; `LayersControl`.
- `Alerts`: caption quy tắc, Checkbox "Hiện cả đoạn lịch sử", 2 multiselect (shadcn Command/Popover), số sự kiện, `AlertTable` với nút "Tải thêm" theo `next_cursor`.
- `About`: text tĩnh trong `labels.ts`; sơ đồ là hàng hộp flex, bỏ graphviz; bảng mức, ma trận, quy tắc và κ / r lấy từ `/api/meta`.

**Hook TanStack Query** (`api/hooks.ts`, axios `baseURL = import.meta.env.VITE_API_BASE_URL ?? "/api"`):

| Hook | Key | Chu kỳ |
|---|---|---|
| `useStatus()` | `["status"]` | `refetchInterval: 5000` |
| `useNodes()` | `["nodes"]` | 5000 |
| `useNodeStates(id, days)` | `["states", id, days]` | 5000, `placeholderData: keepPreviousData` |
| `useAlerts(filters)` | `["alerts", filters]` | 5000 cho trang đầu; các trang "tải thêm" không tự làm mới |
| `useMeta()`, `useMapInfo()`, `useDistricts()` | | `staleTime: Infinity` |

Cấu hình chung: `refetchIntervalInBackground: false` (tab ẩn thì ngừng gọi), `retry: 1`, `refetchOnWindowFocus: true`.

**Toast tin mới:** `useNewAlertToasts()` trong `Layout` dùng lại `useAlerts({limit: 20})`. Tập khóa `(run_id, event_id)` đã thấy lưu ở `sessionStorage`. Lần tải đầu chỉ ghi nhớ, không báo; sau đó báo tối đa 3 tin, bỏ qua BACKFILL (như `status_bar`). Cột "mới" tính theo `server_now_utc` của API, không theo đồng hồ trình duyệt.

**Khi API DOWN:**

- `StatusBar` có 4 trạng thái: LIVE / PAUSED / DOWN lấy từ API, cộng **API_DOWN** khi chính request lỗi. API_DOWN có màu đỏ và chữ "Không gọi được máy chủ API · dữ liệu hiển thị từ HH:MM:SS".
- Dữ liệu cũ vẫn hiện nhưng mờ (`opacity-60`) để người xem biết đó là dữ liệu cũ.
- Sau 3 lần lỗi liên tiếp, `refetchInterval` lùi lên 15 s; khi gọi lại được thì về 5 s.
- `/api/status` trả 503 DB_DOWN thì hiện DOWN với chữ "không đọc được cơ sở dữ liệu", như 8501.
- Lỗi một trang không làm sập Layout (ErrorBoundary theo route).

**Nhãn:** mọi text nằm trong `lib/labels.ts`; đây là file duy nhất có chữ "mô phỏng", như vai trò của `ops.py`. Danh sách text:

- BANNERS và SOURCE_LINES chép nguyên văn từ `ops.py`.
- Mưa Open-Meteo được ghi là "số liệu mô hình thời tiết (WEATHER_MODEL, không phải số đo)".
- Nút, độ ẩm và độ nghiêng được ghi "mô phỏng (SIMULATED_SENSOR)".
- Thanh trạng thái ghi "Đang cập nhật liên tục".
- Không có trang hay thành phần nào nói về AI hay R7.

**Build:** `npm run build` (tsc + vite). Image `frontend/Dockerfile.web` gồm 2 bước (bước 11 đổi tên thành `frontend/Dockerfile`):

1. `node:22.12-alpine` chạy `npm ci && npm run build`.
2. nginx (pin bản) phục vụ `dist/` với SPA fallback, cộng `location /api/ { proxy_pass http://api:8000; }`. Chạy local thì cùng origin nên không cần CORS. Trên Cloudflare Pages cũng là `/api` cùng origin, qua `functions/api/[[path]].ts`, nên build production không cần `VITE_API_BASE_URL`.

## 7. Phân công model

Dùng **phương án A (agy, qua plugin Antigravity)**; `agy` đã chạy được (mục 2). Phương án B (subagent Claude) chỉ dùng khi `agy` lỗi hoặc treo quá thời hạn của wrapper (5 phút cho đọc, 25 phút cho ghi), hoặc khi kết quả trượt test hai lần.

| Task | Ai làm (A) | Dự phòng (B) | Ghi được vào |
|---|---|---|---|
| Plan, hợp đồng API (`schemas.py`, `openapi.json`), lớp đọc CSDL chỉ đọc, port `views.py` từ `ops.py` (quyết định G1), `FORBIDDEN["api"]`, sửa golden test, CI/CD yaml (secret, phút), review mọi diff, chạy G1 đến G5 | Claude (Opus 5.5) tự làm | (không giao) | toàn repo |
| `queries.py` + endpoint `/alerts` (keyset), `/states`, `/map*`, `/meta`; `tests/api/test_endpoints.py`, `test_readonly.py`. Cả gói có test nên dùng `agy-handoff --tests backend/tests/api`; wrapper chạy test và cho sửa một lần. | `pro` (Gemini 4 Neon High), `--dir .` | `general-purpose`, model `sonnet`, worktree riêng | `backend/lews/api/`, `backend/tests/api/` |
| Khung Vite/TS/Tailwind/shadcn/Router/Query/ESLint/Vitest/msw; 5 trang theo `openapi.json` và mục 6; `Dockerfile.web`/`nginx.conf` của FE. Một lần giao cho khung, một lần cho mỗi cặp trang (bước 5, 6, 7). | `flash` (Gemini 4 Hydrogen High), `--dir .` | `general-purpose`, `sonnet`, worktree | `frontend/` (trừ `lews_ui/`, `tests/*.py`) |
| Việc cơ học: `.dockerignore`, `README.md`, `docs/kien_truc.md`, `CLAUDE.md`, dọn tham chiếu `lews_ui` ở bước 11 | `flash-lo` (Gemini 4 Hydrogen Low) | `general-purpose`, `haiku` | các file đó |
| Đọc dài cần tóm tắt (ví dụ quét `lews-system/src/dashboard/views/map.py` và các trang m16_11 để rút danh sách chức năng Bản đồ) | `flash-lo`, `--read-only` | Explore | (không ghi) |

Cách gọi: `agy-delegate --tier <tier> --mode accept-edits --dir . "<task>"` trong Git Bash, với `C:\Users\Admin\AppData\Local\agy\bin` đã có trong PATH. Nội dung task gồm:

- đường dẫn hợp đồng (`backend/tests/api/openapi.json`, mục 5–6 của plan này);
- danh sách thư mục được phép ghi;
- câu "chỉ sửa file, không chạy lệnh".

Quy tắc:

- Không dùng `--yolo`.
- Ở `accept-edits`, agent chỉ được sửa file, không chạy lệnh shell; Claude tự chạy test.
- Mỗi task chạy trên nhánh hoặc worktree riêng của bước đó.
- Nếu diff chạm ra ngoài thư mục được phép, `git restore` phần thừa rồi giao lại.
- Cài thêm gói npm/pip là việc của Claude (sửa `package.json` hoặc `pyproject` rồi chạy `npm install` để sinh `package-lock.json`), không giao cho agent, để file khóa đúng do Claude sinh ra.
- Theo ghi chú của plugin, agy từng tự sửa gói đã cài để test qua. Vì vậy sau mỗi lần ghi, Claude kiểm thêm `git status` của `.venv` và `node_modules` (hoặc cài lại sạch) trước khi tin kết quả test.
- Mỗi lần giao việc ghi rõ thư mục được phép ghi.
- Sau mỗi lần giao việc, Claude chạy `git status` và `git diff`, rồi tự chạy lại test trong môi trường sạch; không tin báo cáo "PASS" của agent.
- Không giao các việc nhỏ dưới khoảng 50 dòng, vì chi phí qua lại lớn hơn phần tiết kiệm.

## 8. Gate đăng ký trước

| Gate | Đo | PASS khi |
|---|---|---|
| **G1 FE = 8501** | (a) pytest `frontend/tests/test_g1_api_parity.py` trên các CSDL fixture `filled` và `mixed`: so JSON của `/api/nodes`, `/api/status`, `/api/alerts` với `lews_ui.ops.nodes` / `live_status` / `all_alerts` trên cùng CSDL; so NaN-aware (invariant 6). (b) `experiments/m17/run_m17_1_g1.py` (lews-system): stack Docker chạy DEMO_I6 + NOW_OPENMETEO ít nhất 2 giờ thật rồi `docker compose stop simulator worker` (CSDL đóng băng); Playwright đọc chữ của Tổng quan (bảng nút, 3 thẻ số), Thông báo (số sự kiện, include_backfill tắt và bật) và Theo dõi nút (mức, độ ẩm 60 cm, mưa 72 h, gói nhận/mất) trên 8501 và 8080, chuẩn hóa định dạng số rồi so. | (a) 0 khác biệt mọi trường của mọi nút: mức, `ts_utc`, `value_60`, `rain_72h`, cờ WSR/W3/health, packets, lost, silent_min, tin gần nhất; số tin khác BACKFILL bằng nhau tổng và theo nút; `state` bằng nhau. (b) 0 khác biệt trên các trường đó. |
| **G2 test** | `python -m pytest -q -p no:cacheprovider` trên Windows (venv khóa) và Linux CI với service PostgreSQL 16; chạy cả `backend/tests/api` và `backend/tests/architecture` | 0 FAIL. Riêng `tests/api`: mọi endpoint có test 200, test 422/404, test CSDL trống và test 503 (không có CSDL). `test_readonly`: INSERT qua engine của API bị từ chối (PostgreSQL: `ReadOnlySqlTransaction`; SQLite: `attempt to write a readonly database`). `lews/api` không import `lews.ai`, `lews.iot`, `lews.temporal`, `lews.fusion`, `lews.engine`, `lews.notify`, `live.core/worker/simulator/now` và không có chuỗi `ai_score`. `openapi.json` khớp snapshot. |
| **G3 compose** | `docker compose up -d --build` trên máy sạch (volume mới) | Trong 180 s: `db` healthy, `loader` exit 0, `api` `/api/health` 200, `web` trả `index.html` 200, `GET http://127.0.0.1:8080/api/nodes` (qua nginx) trả ≥ 1 nút trong 120 s, nhịp tim simulator và worker < 10 s, `ai` trả `/health` 200 (có model) hoặc 503 (không có model; như m16_14), `rainfeed` và `ai_shadow` đang chạy. |
| **G4 nhãn** | vitest `labels.test.ts` quét `frontend/src/**` và `dist/**`; Playwright trên stack chạy | 0 lần xuất hiện (không phân biệt hoa thường) của `realtime`, `real-time`, `real time`, `emergency`, `evacuat`, `báo động`, `sơ tán`, `khẩn cấp`, `ai_score`, `R7`. Mỗi route hiện banner chứa "mô phỏng" và "không phải cảnh báo chính thức". Ở chế độ `now`/`mixed` có "mô hình thời tiết". Thanh LIVE ghi "Đang cập nhật liên tục". |
| **G5 tốc độ** | `experiments/m17/run_m17_1_g5.py`: stack Docker trên máy Quynh, dữ liệu sau ít nhất 2 giờ chạy; mỗi endpoint gọi 200 lần tuần tự bằng httpx (warm). Playwright đo bản build production qua nginx, cache trống, 5 lần mỗi route. | p95: `/api/status`, `/api/nodes`, `/api/alerts?limit=50` ≤ 200 ms; `/states?days=14` ≤ 500 ms; `/states?days=60` ≤ 1 000 ms. Trang: `DOMContentLoaded` ≤ 1,5 s và dữ liệu đầu tiên hiện ≤ 3 s (trung vị của 5 lần). JS gzip ≤ 450 KB. |

Nếu G5 trượt vì truy vấn: thêm migration **008** (file mới, không sửa 005) với index `live_packet (received_wall)` và `live_alert (ts_utc DESC, run_id DESC, event_id)`, rồi đo lại và ghi lệch D. Nếu trượt vì đồ thị 60 ngày: rút gọn LTTB **chỉ để vẽ** ở FE và ghi "đồ thị rút gọn".

## 9. Các bước (mỗi bước một commit trên nhánh `m17_1`, PR vào `main`)

Thứ tự và mốc: bước 0–10 xong trước 03/01/2027. Bước 11 chỉ làm sau khi quay video demo (video vẫn quay trên stack có cả 8501 và 8080). Bước 12 làm sau cùng, sau bước 11.


0. lews-system: commit plan này (và bản ghi câu trả lời của Quynh) trước khi viết mã.
1. Khóa phiên bản:
   - `backend/Dockerfile`, `Dockerfile.ai`, `frontend/Dockerfile` (Streamlit, tạm) cài bằng `pip install -c requirements-lock.txt -e ".[db]"` / `".[ai]"`. Cách này sửa luôn chỗ lệch hiện có: image cài pyarrow 25.0.1, file khóa ghi 26.0.1.
   - Extra `api = ["fastapi==0.165.0", "uvicorn==0.55.0"]` (bằng extra `ai`).
   - `.gitignore` thêm `docker-compose.override.yml`.
2. Khung API: `lews/api/{app,schemas,views}.py`, `/api/health`, `/api/status`, `/api/nodes`, engine chỉ đọc, `FORBIDDEN["api"] = {iot, temporal, fusion, engine, notify, ai, ui}` (cho phép `live` (chỉ `store`), `db`, `packs`), `tests/api` phần đầu, `test_g1_api_parity.py` (G1a).
3. API phần còn lại: `/states`, `/alerts` (keyset), `/meta`, `/map*`. Ảnh 30 m đọc qua `LEWS_STATIC_DIR` (tạm thời vẫn ở `frontend/lews_ui/static/`). Thêm snapshot `openapi.json`.
4. Compose: service `api` (image `lews-backend`, `python -m lews.api`, `127.0.0.1:8000`, healthcheck, `depends_on: loader`). Thêm `LEWS_API_CORS_ORIGINS` vào `.env.example`.
5. Khung FE trong `frontend/`: Vite + TS + Tailwind + shadcn + Router + Query + axios + ESLint + Vitest + msw; `api/types.ts` sinh từ `openapi.json` bằng `openapi-typescript`; `Layout`, `Banner`, `StatusBar`, toast, `labels.ts`, `labels.test.ts`.
6. Trang Tổng quan và Theo dõi nút (`ProvinceMap`, `NodeTable`, `NodeChart`).
7. Trang Bản đồ, Thông báo và Giới thiệu.
8. Image `web` (node → nginx), service `web` (`127.0.0.1:8080`), `.dockerignore` cho các file FE. Chạy G3.
9. `.github/workflows/ci.yml`, `golden-windows.yml`, `model-gate.yml`, `.github/dependabot.yml`, kèm sửa golden test theo phương án A. Thêm `tests/ai/fixtures/r7_frozen` và test của nó.
10. Gate G1 (b), G2, G4, G5 trên máy Quynh. Ghi kết quả vào lews-system: `artifacts/gates/m17_1_gate_result.json` và `m17_1_report.md`, cộng `m17_1_deviations.md` nếu có lệch.
11. Gỡ Streamlit. Chỉ làm sau khi quay video demo, và G1 phải đã PASS; trước đó 8501 và 8080 chạy song song.
    - Xóa `frontend/lews_ui/`, `frontend/tests/*.py` (G1a đã ghi kết quả ở bước 10), `.streamlit/`, service `ops`, extra `dashboard`.
    - `pyproject` đổi thành `where = ["backend"]`.
    - Dời PNG 30 m về `backend/packs/m16_11/static/` và đổi mặc định `data.STATIC`. Manifest m16_11 giữ nguyên byte; ánh xạ tiền tố như sys_split2 D2.
    - `test_layers`: UI không còn file `.py`, nên tầng `ui` = `frontend/src`, kiểm bằng ESLint `no-restricted-imports` thay vì AST.
    - Port 3 kiểm tra còn giá trị của `ops_check` (danh sách chữ cấm, không ghi, không import lõi) sang `tests/api` và `labels.test.ts`.
    - Sửa `README`, `docs/kien_truc.md`, `CLAUDE.md`. Web chuyển từ 8080 sang 8501 để địa chỉ quen thuộc của app vận hành không đổi (quyết định câu 8).
12. `cd.yml`, làm sau cùng (sau bước 11).

## 9b. CI/CD

| Workflow | Trigger | Job | Ước tính |
|---|---|---|---|
| `ci.yml` | `pull_request`, `push: main` | **lint**: `ruff check` (`backend/lews/api`, `backend/tests/api`; toàn repo chỉ `E9,F63,F7,F82` để mã cũ không bị chặn), `npm run lint`. **backend-linux**: ubuntu, Python 3.12, `pip install -r requirements-lock.txt && pip install -e . --no-deps`, service `postgres:16.15` (`options: --shm-size 256mb`, theo m16_4 A1-D11), `LEWS_DB_URL` trỏ vào service, `LEWS_GOLDEN_EXACT=0`, `pytest` (gồm test kiến trúc). **frontend**: Node 22.12, `npm ci`, `npm run gen:api && git diff --exit-code` (type khớp hợp đồng), `npm test`, `npm run build`, kiểm kích thước bundle. **docker-build**: buildx dựng 3 image (backend, ai, web), không push, cache `type=gha`; chỉ chạy khi Dockerfile, `backend/**`, `frontend/**` hoặc file khóa đổi. | 1 + 8 + 2 + 7 ≈ 18 phút Linux mỗi PR (song song nên chờ khoảng 8 phút) |
| `golden-windows.yml` | PR đổi `backend/lews/iot/**`, `backend/tests/iot/**`, `backend/tests/fixtures/m13_1_golden/**`, `backend/config/simulator_v1.yaml`, `requirements-lock.txt`, `pyproject.toml`; `workflow_dispatch` | `windows-latest`, `setup-python` 3.12.7 (bằng venv sinh fixture), cài từ file khóa, `LEWS_GOLDEN_EXACT=1`, `pytest backend/tests/iot` | khoảng 5 phút (tính 10 phút vì hệ số 2×) |
| `model-gate.yml` | PR đổi `backend/lews/ai/**`, `backend/packs/m14_7/**`, `backend/Dockerfile.ai`, `backend/tests/ai/**`; `workflow_dispatch`; được `cd.yml` gọi (`workflow_call`) | Tải `R7_s17.joblib` từ Release asset private của lews-app: `gh release download model-r7-s17 -p R7_s17.joblib`, dùng `GITHUB_TOKEN` với quyền `contents: read`. Cache theo SHA256. Kiểm SHA256 so với manifest; `feature_names_in_` = 21 đặc trưng của manifest, đúng thứ tự (invariant 7); `tau` = `m14_7_selected.json`. Predict trên `r7_frozen`: \|Δp\| ≤ 1e−12 so với p đóng băng (như m16_14 G2 / m16_7 D10), alarm trùng hết. `/health` 200, `/predict` đúng schema và `domain` qua TestClient. **Không train lại.** | khoảng 4 phút |
| `cd.yml` | `push: main` (sau khi `ci.yml` xanh, `workflow_run`); `workflow_dispatch` cho deploy VPS | **images**: push `ghcr.io/tqanh23/lews-backend:<sha>` và `lews-web:<sha>` lên GHCR. Có bước dọn bản không tag (`actions/delete-package-versions`, giữ 3 bản mới nhất); bản có tag thì giữ hết. **ai-image**: `needs: model-gate` PASS, tag `lews-ai:r7-s17-<sha12 manifest>-<sha>`; không xóa tag cũ để rollback (đổi tag trong compose). **pages**: `npm ci && npm run build`, rồi `cloudflare/wrangler-action` `pages deploy dist` (kèm thư mục `functions/`). **deploy-vps**: chỉ `workflow_dispatch` (input: tag); ssh vào VPS chạy `docker compose pull && docker compose up -d`; chưa có VPS thì job này chưa chạy. | khoảng 8 phút |

**Secret và biến:**

- Có sẵn: `GITHUB_TOKEN` với `packages: write`.
- Cloudflare Pages: `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID` (secret GitHub).
- Biến của Pages Function (khai báo trong Cloudflare, không trong GitHub): `API_ORIGIN` (hostname Tunnel của API), `CF_ACCESS_CLIENT_ID`, `CF_ACCESS_CLIENT_SECRET` (service token).
- VPS (thêm sau): `VPS_HOST`, `VPS_USER`, `VPS_SSH_KEY`, và một service token Access cho ssh qua Tunnel (`cloudflared access ssh`).
- VPS cần một PAT fine-grained chỉ đọc (contents: read của lews-app) để tải model từ Release. PAT này nằm trong `.env` trên VPS.
- `POSTGRES_PASSWORD` và mật khẩu kênh gửi tin chỉ nằm trong `.env` trên VPS, không đưa vào GitHub.

**Deploy và Cloudflare Access (quyết định câu 4):** có 2 ứng dụng Access (Zero Trust gói Free, tối đa 50 người dùng).

1. **Hostname Pages:** policy theo email (Quynh và người hướng dẫn).
2. **Hostname API trên Tunnel:** policy **chỉ nhận service token**, không cho đăng nhập trình duyệt. Như vậy API không mở ra ngoài trừ khi đi qua proxy.

Luồng gọi: trình duyệt gọi `/api/*` cùng origin. Pages Function `functions/api/[[path]].ts` chỉ chuyển request GET, thêm 2 header `CF-Access-Client-Id` và `CF-Access-Client-Secret`, rồi gọi `API_ORIGIN`. Nhờ vậy không cần cookie Access chạy qua CORS.

Giới hạn Functions gói Free là 100 000 request/ngày. Trang Tổng quan gọi khoảng 4 request mỗi 5 s, tức khoảng 69 000/ngày cho một tab mở suốt 24 h. Tab ẩn thì ngừng gọi (`refetchIntervalInBackground: false`), nên dùng thực tế thấp hơn nhiều. Nếu chạm trần, chọn một trong hai: gói Workers Paid, hoặc gộp `status` + `nodes` + tin mới nhất thành một endpoint.

**Phút miễn phí:** repo private gói Free có 2 000 phút/tháng, Windows tính hệ số 2× (cần kiểm lại trang Billing trước khi bật vì giá có thể đã đổi). Một PR thường tốn khoảng 18 phút; PR chạm iot thêm khoảng 10. Như vậy được khoảng 80 PR/tháng, đủ cho giai đoạn này. Không đặt lịch chạy định kỳ.

**Khóa phiên bản:**

- Backend: `requirements-lock.txt` (đã có, `pip freeze` của venv PASS sys_split2, gồm numpy 2.4.4, pandas 3.0.2, scipy 1.17.1, pyarrow 26.0.1). Docker và CI đều cài từ file này (bước 1).
- Frontend: commit `package-lock.json`; CI và Docker dùng `npm ci`. Bản thư viện chọn là bản ổn định phát hành ≥ 2 tuần trước ngày cài (quy ước pin của m16_2 và m16_4).
- `dependabot.yml`:
  - pip hằng tuần, `ignore` numpy, pandas, scipy, pyarrow, scikit-learn, joblib (2 thư viện cuối là bản R7 được lưu).
  - npm hằng tuần, gộp một PR.
  - github-actions hằng tháng.
- Nâng numpy, pandas hoặc scipy là một PR riêng, chạy `golden-windows.yml` cộng G1 golden local, và ghi lệch D ở lews-system.

**Golden test (đã chốt phương án A, lệch D1 của m17_1):** không xóa và không skip. Trong `test_seed_equivalence_one_node_per_site`, `equal` luôn được kiểm. `exact` được kiểm nguyên vẹn khi `LEWS_GOLDEN_EXACT=1`, là mặc định nên trên máy Quynh không đổi gì. Khi `=0` (job Linux), test vẫn kiểm `exact` nhưng thu hẹp:

- Các trường `exact == False` phải nằm trong `KNOWN_PLATFORM_ULP = {"theta_20": 1e-14, "rain_input": 1e-16}`, mỗi trường có `max_abs_diff` ≤ ngưỡng của nó (3,6e−15 và 2,8e−17 đã đo).
- Mọi trường khác phải `exact`.
- Lý do ghi trong docstring và trong lệch D1 của m17_1.

Không dùng phương án B (marker cộng bỏ chọn trên Linux).

## 10. Rủi ro và giới hạn

- **Thời gian:** mốc 03/01/2027 cho bước 0–10, tức khoảng 16 ngày lịch cho khoảng 10 ngày công, còn dư cho G1 (b) và G5 vốn cần stack chạy ít nhất 2 giờ. Nếu trễ: bước 7 làm trang Bản đồ trước, rút Giới thiệu về text tĩnh; không cắt gate.
- **Windows runner không chắc ra cùng bit:** CPU Azure có thể khác máy sinh fixture (đã thấy AVX-512 làm lệch trên Linux). Lần chạy đầu của `golden-windows.yml` chính là phép thử. Nếu lệch: dùng self-hosted runner trên máy Quynh (không tốn phút; chỉ nhận job từ repo private này) hoặc giữ G1 golden là gate local trước khi merge, và ghi lệch D.
- **Windows/WSL và agy:** `agy` chạy trên Windows (Git Bash và PowerShell). WSL không có bash nhưng không cần đến. Các phiên mở trước khi cài phải khởi động lại để có PATH mới. Giao việc tốn thời gian và token (lần thử đọc nhỏ mất khoảng 30 s, khoảng 31k token input), nên không giao việc nhỏ. Nếu chạy `npm` và Docker qua Git Bash, đường dẫn `/tmp` khác `C:/tmp`, nên script gate dùng đường dẫn tương đối.
- **CORS và https:** khi deploy đều là cùng origin (nginx local, Pages Function trên Pages), và Tunnel cấp https cho API. CORS chỉ còn cho dev; origin lấy từ allowlist bằng env, không bao giờ dùng `*`.
- **Lộ dữ liệu khi deploy:** API chỉ đọc nhưng trả nội dung tin thử nghiệm. Đã có Access trước Pages (email) và API (chỉ service token); API không trả `deliveries`. Service token phải được xoay vòng (hạn mặc định 1 năm) và chỉ được lưu trong biến Cloudflare.
- **Pages Function:** đây là một mắt xích nữa có thể hỏng. Hai trường hợp phải được hiển thị là API_DOWN (mục 6), không được thành trang trắng: token hết hạn (Access trả 403), và hết quota 100 000 request/ngày.
- **Bản đồ raster:** PNG lsa2_8 đã chiếu WGS84 (m16_1 D7) được kéo vào Web Mercator bằng `ImageOverlay`, giống hệt folium hiện tại, nên sai số hình học bằng nhau, không tệ hơn. PNG 30 m nặng 1,4 MB, chỉ tải khi zoom ≥ `zoom_min`, có `ETag`. Không làm tile.
- **Recharts 60 ngày:** 8 640 điểm × 5 tầng SVG có thể giật. Xem cách xử lý ở G5.
- **SQLite chỉ đọc với WAL:** `mode=ro` cần file `-shm` đã có (worker tạo). Nếu lỗi thì mở kết nối thường; ràng buộc "không ghi" vẫn còn nhờ test tĩnh và thực tế không có câu ghi nào.
- **Tải CSDL:** polling 5 s × số tab. `max(received_wall)` và `ORDER BY ts_utc` trên `live_alert` hiện quét toàn bảng; đo ở G5, xử lý bằng migration 008 nếu cần.
- **ĐATN:** ảnh chụp chương 6 (app vận hành) phải chụp lại. Câu "FE/BE ở đây là tách thư mục…, không phải tách qua API" trong `docs/kien_truc.md` sẽ đổi.
- **Hạn mức GHCR và Packages của repo private** có thể không đủ cho 3 image Python, mỗi image vài trăm MB. Đã chọn GHCR, nên kiểm trang Billing sau lần push đầu và dọn bản không tag. Image `ai` không chứa model: model lấy từ Release và gắn vào lúc chạy, như hiện tại.

## 11. Câu hỏi và quyết định (Quynh trả lời 2026-12-18)

| # | Câu hỏi | Quyết định |
|---|---|---|
| 1 | Golden exact trên Linux | **A**: `LEWS_GOLDEN_EXACT=0` cộng danh sách 2 trường lệch ulp có ngưỡng; ghi lệch D1 của m17_1 |
| 2 | Ngày dừng code | mốc **03/01/2027** cho bước 0–10; bước 12 làm sau cùng |
| 3 | Giữ Streamlit 8501 song song tới khi nào | tới khi **quay xong video demo**; bước 11 chỉ làm sau đó, và G1 phải đã PASS |
| 4 | Cloudflare Access | **có**: Pages theo email, API chỉ nhận service token, đi qua Pages Function (mục 9b) |
| 5 | Model R7 cho CI | **Release asset private** của lews-app (`model-r7-s17`) |
| 6 | Image | **GHCR** |
| 7 | Cấm cả "thời gian thực" | **không**; giữ nguyên văn banner `now` của `ops.py` |
| 8 | Cổng | Claude chọn: API 8000; web 8080 khi chạy song song, chuyển sang 8501 khi bỏ Streamlit |
| 9 | `pyproject.toml`: `==` hay `>=` cho numpy/pandas/scipy | **giữ `==`** (sys_split2 D1); các thư viện khác `>=`. Docker và CI vẫn cài theo `requirements-lock.txt`. |
| 10 | Mức tier agy | giữ **High** (`pro` = Neon High, `flash` = Hydrogen High); Claude review và chạy test |
