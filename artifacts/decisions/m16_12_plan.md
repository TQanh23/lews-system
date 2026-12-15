# m16_12 plan: hệ thống chạy trực tiếp đầu-cuối (nút mô phỏng → PostgreSQL → QC → WSR → mức → dashboard → tin nhắn)

Ngày 2026-12-15. Plan được commit trước khi viết code và không sửa sau khi commit; deviation ghi vào `artifacts/decisions/m16_12_deviations.md`. Base: `main` tại `a9231bf` (sau tách repo). Quynh yêu cầu ngày 15/12: "Mình muốn làm thành 1 hệ thống hoàn chỉnh có thể gửi cảnh báo", "kiểu có thể chạy e2e như 1 phần mềm". Prototype thử nghiệm trên dữ liệu mô phỏng, không tuyên bố vận hành (invariant 5). Tin nhắn chỉ gửi người vận hành; phát tin cho cộng đồng là việc của cơ quan có thẩm quyền (QĐ 18/2021/QĐ-TTg), như m16_10.

## 0. Vì sao và giới hạn

Dashboard hiện chỉ đọc kết quả tính sẵn (gói m16_1, m16_7) hoặc chạy một lần cả 60 ngày (trang Mô phỏng, m16_6). Không có tiến trình nào chạy liên tục, nhận dữ liệu mới và phản ứng. m16_12 nối các khối đã có thành **ba dịch vụ chạy liên tục** quanh một cơ sở dữ liệu, khởi động bằng **một lệnh**:

| Dịch vụ | Vai trò | Code dùng lại |
|---|---|---|
| `simulator` (giả lập nút + gateway) | Nhận yêu cầu chạy từ dashboard, sinh nút (m13_1), phát gói tin payload v2 theo **đồng hồ tua nhanh** vào bảng `live_packet` | `simulate_node`, `inject_faults`, `to_envelopes` |
| `worker` (xử lý) | Mỗi giây đọc gói mới, chạy `run_pipeline` (ingest, QC, health) → `node_temporal_states` (WSR) → `fuse` → ghi mức từng bin; sinh sự kiện → gửi tin | `run_pipeline`, `node_temporal_states`, `fuse`, `alert_events`, `Notifier` |
| `dashboard` | Trang mới **"Trực tiếp"**: nút Bắt đầu/Dừng/đổi tốc độ, tự làm mới 2 s: đồng hồ mô phỏng, mức hiện tại, đồ thị, tin đã gửi, trạng thái dịch vụ | `charts`, `ui` |

**Không làm:** R7 không chạy trong vòng trực tiếp. R7 học trên chuỗi nút HYDRUS với mưa IMERG (m14_7); nút hồ chứa m13_1 có phân phối khác, cho R7 chấm điểm nó là dùng mô hình ngoài miền huấn luyện (invariant 7) và con số không có nghĩa. R7 vẫn ở trang Nút (m16_7). Không sửa QC, health, detector, ngưỡng, `fuse()`, `node_temporal_states`, `src/notify/events.py`, `message.py`, `channels.py`, gói m16_1/m16_5/m16_7, migration 001–004, các trang hiện có (ngoài thêm 1 dòng vào `PAGES` của `app.py`). Không đụng `map.py`, `data.py` (PR #3 m16_11 đang mở).

## 1. Thay đổi

- `db/migrations/005_live.sql`: bảng `live_run` (yêu cầu và trạng thái lần chạy: `REQUESTED | RUNNING | FINISHED | STOPPED | FAILED`, tham số JSON, tốc độ, bin đã phát, cờ gửi thật), `live_packet` (gói nhận: `run_id`, bin, giờ mô phỏng, giờ thật nhận, `payload_hex`), `live_state` (mỗi bin: giá trị 60 cm và tilt, mưa, R72, WSR, W3, health, lớp thời gian, mức, giờ thật ghi), `live_alert` (sự kiện và kết quả gửi), `live_service` (nhịp tim từng dịch vụ). Không khoá ngoại sang bảng m16_4; `load.py` không đổi (TRUNCATE 15 bảng cũ không đụng bảng live).
- `src/live/` (mới): `store.py` (SQLAlchemy Core; PostgreSQL qua `LEWS_DB_URL`, hoặc SQLite `results/m16_12/live.sqlite` khi không có Docker), `clock.py` (đồng hồ mô phỏng: `backfill_days` phát ngay, sau đó `speed` giờ mô phỏng mỗi giây thật, đổi được khi đang chạy), `simulator.py`, `worker.py`, `__main__.py` (CLI `python -m src.live {simulator,worker,up,status}`; `up` chạy cả ba tiến trình trên một máy không Docker).
- Worker tính lại **toàn bộ tiền tố** (từ bin 0 tới gói mới nhất) mỗi lượt (chạy đủ 60 ngày mất ~0,9 s), chỉ ghi các bin mới, mỗi bin ghi một lần. Bin sau gói cuối chưa ghi cho tới khi có gói sau hoặc lần chạy kết thúc; dashboard hiện "mất tín hiệu x phút" theo tuổi gói cuối.
- Sự kiện: `alert_events` (m16_10, `config/notify_config.yaml`: WARNING, cooldown 6 h giờ mô phỏng) trên mọi mức đã ghi của lần chạy; sự kiện mới ghi vào `live_alert`; sự kiện có thời điểm trong đoạn backfill được ghi `BACKFILL`, không gửi. Tin có câu "dữ liệu mô phỏng, không phải cảnh báo chính thức" như m16_10.
- **Gửi thật cần cả ba**: `LEWS_NOTIFY_SEND=1` trong `.env`, worker chạy với `--send` (dòng lệnh của Docker Compose có sẵn), và ô "Gửi tin thật cho lần chạy này" trên trang (mặc định tắt). Thiếu một: dry-run. Kênh: `LEWS_LIVE_CHANNEL` (`dry_run` mặc định, `sms`, `zalo`). Trần `max_messages_per_run` = 20 mỗi lần chạy. Nhật ký JSONL `results/m16_12/m16_12_send_log.jsonl` (không dùng log của m16_10).
- `docker-compose.yml`: thêm dịch vụ `simulator`, `worker` (cùng image, chờ `loader` xong), mount `satelite_data/data/gpm_imerg_csv` chỉ đọc và `results/m16_12` ghi được. **Một lệnh:** `docker compose up -d --build`, mở `http://127.0.0.1:8501` → trang Trực tiếp.
- `src/dashboard/views/live.py` + 1 dòng trong `app.py`: trang "Trực tiếp" (`url_path` `truc-tiep`), dùng `st.fragment(run_every=2)`. Trang này ghi vào `live_run` (yêu cầu chạy/dừng/tốc độ) qua kết nối ghi riêng; các trang khác vẫn chỉ đọc.
- Kịch bản demo đặt sẵn `DEMO_I6`: nút i = 6, mưa GPM YenBai_001 từ 2017-06-15, 60 ngày, QC `CALIBRATED_THIRD_PARTY_M12_30` (mặc định dashboard), rule `wsr`, lớp không gian High, backfill 17 ngày, tốc độ 1 giờ/giây. Chọn sau khi xem 48 nút (lô 15/12): mô hình hỏng 2017-08-04 21:20; mức lên WARNING 2017-07-03 08:10 (WSR), DANGER 2017-08-03 18:40; 5 tin trong cả lần chạy (≤ trần). Chỉ để minh hoạ, không phải kết quả đánh giá. Trang vẫn cho chọn nút 0–47, lớp không gian, QC, lỗi cảm biến (mất gói, kẹt) như trang Mô phỏng.
- `tests/live/`, `experiments/live/m16_12/run_m16_12_live.py` (gate, ghi `results/m16_12/` và mirror `artifacts/results/m16_12/`), README/CLAUDE.md phần mô tả, `.env.example` (`LEWS_LIVE_CHANNEL`).

Provenance: gói và trạng thái `SIMULATED_SENSOR`; mưa GPM `HISTORICAL_REMOTE_SENSING`, Markov `SIMULATED`; ghi trong `live_run` và mọi tin nhắn.

## 2. Gate

| Gate | Điều kiện PASS | Ai chạy |
|---|---|---|
| G1 CAUSAL_EQUAL | Ba lần chạy (DEMO_I6; i = 20 có mất gói 10 % + kẹt 60 cm 36 bin; mưa Markov i = 3) qua vòng trực tiếp với đồng hồ thử (bước tua ngẫu nhiên, seed 17): mọi bin của `live_state` bằng `run_simulation` cùng tham số (mức, lớp thời gian, health_ok, w3_alarm, wsr_alarm, value_60, value_tilt, rain_72h; so NaN-aware), và không bin nào bị ghi hai lần | script, cloud + máy Quynh |
| G2 ALERTS_EQUAL | Tập sự kiện `live_alert` (event_id, kind, decision) = `alert_events` trên mức batch của cùng lần chạy; chỉ sự kiện NOTIFY sau backfill được gửi (dry-run) | script |
| G3 RESTART_SAFE | Dừng worker ở một bin ngẫu nhiên giữa lần chạy rồi khởi động lại: G1, G2 vẫn đạt; không (event_id, người nhận) nào có hai bản ghi gửi | script |
| G4 ONE_COMMAND | `docker compose up -d --build` trên máy Quynh: 5 dịch vụ lên (db, loader xong, simulator, worker, dashboard), bấm Bắt đầu DEMO_I6 trên trang, lần chạy tới `FINISHED`, nhịp tim hai dịch vụ < 10 s trong khi chạy | Quynh, thủ công |
| G5 LATENCY | PostgreSQL, tốc độ 1 giờ/giây: p95 (giờ ghi `live_state` − giờ nhận gói) ≤ 5 s và p95 (giờ ghi sự kiện − giờ ghi bin gây ra nó) ≤ 5 s. Đo trên PostgreSQL cloud để tham khảo; số chính thức từ máy Quynh | script |
| G6 REAL_SMS | Trong một lần chạy DEMO_I6 có bật gửi thật (kênh `sms`, local mode như m16_10 G4): điện thoại nhận ≥ 1 tin WARNING, log `SENT` | Quynh, thủ công |
| G7 NO_REGRESSION | Toàn bộ test hiện có đạt (parquet; PostgreSQL trên máy Quynh); `git diff` trên các file trong "Không sửa" rỗng | script + CI cục bộ |

Kết luận: `M16_12_PASS` nếu G1–G7 PASS; `M16_12_PARTIAL` nếu G1–G3, G7 PASS và G4–G6 chưa chạy hoặc FAIL (ghi lý do); `M16_12_FAIL` nếu G1, G2, G3 hoặc G7 FAIL.

## 3. Sau khi merge

m16_8 (bằng chứng freeze) phải chạy lại trên `main` mới; quay lại cảnh dashboard và thêm cảnh Trực tiếp + điện thoại nhận tin vào video demo. Câu được viết trong ĐATN: "Hệ thống thử nghiệm chạy liên tục trên dữ liệu nút mô phỏng, phát theo đồng hồ tua nhanh; kết quả từng bin bằng kết quả xử lý theo lô (G1); thông báo thử nghiệm gửi tới người vận hành." Không viết "hệ thống cảnh báo vận hành", "thời gian thực ngoài hiện trường".
