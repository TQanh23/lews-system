# m16_12: hệ thống chạy trực tiếp đầu-cuối · `M16_12_FAIL`

Plan: `artifacts/decisions/m16_12_plan.md`. Prototype thử nghiệm trên dữ liệu nút mô phỏng (SIMULATED_SENSOR), mưa GPM 2017 (HISTORICAL_REMOTE_SENSING) hoặc Markov (SIMULATED); thông báo là tin thử nghiệm cho người vận hành, không phải cảnh báo.

| Gate | Kết quả |
|---|---|
| G1_CAUSAL_EQUAL | `PASS` |
| G2_ALERTS_EQUAL | `PASS` |
| G3_RESTART_SAFE | `PASS` |
| G4_ONE_COMMAND | `MANUAL_PENDING` |
| G5_LATENCY | `PASS` |
| G6_REAL_SMS | `MANUAL_PENDING` |
| G7_NO_REGRESSION | `NOT_RUN` |

## G1 và G2: vòng trực tiếp bằng xử lý theo lô

Cơ sở dữ liệu: `postgresql`. Mỗi lần chạy, simulator và worker chạy trên đồng hồ thử với bước tua ngẫu nhiên 20–400 bin (seed 17), nên worker thấy tiền tố bị cắt ở bin bất kỳ. So từng bin với `sim_runner.run_simulation` cùng tham số, cột level, temporal_class, health_ok, w3_alarm, wsr_alarm, value_60, value_tilt, rain_72h (NaN = NaN, không dung sai).

| Kịch bản | Bin trực tiếp / lô | Bin lệch | Sự kiện trực tiếp / lô | Tin sau backfill |
|---|---|---|---|---|
| DEMO_I6 | 8640 / 8640 | 0 | 17 / 17 | 5 |
| FAULTS_I20 | 8640 / 8640 | 0 | 64 / 64 | 15 |
| MARKOV_I3 | 8640 / 8640 | 0 | 1 / 1 | 0 |

## G3: khởi động lại worker

- restart at bin 3469: bin bằng lô `True`, sự kiện bằng lô `True`, gửi trùng 0.
- crash after the 5th state write, before its alerts: bin bằng lô `True`, sự kiện bằng lô `True`, gửi trùng 0.

## G5: độ trễ (đồng hồ thật, 1 giờ mô phỏng mỗi giây)

Cơ sở dữ liệu `postgresql`, máy `Linux-6.18.44-fc-v1782-x86_64-with-glibc2.39`, 75 s sau backfill, chỉ tính bin sau backfill. Ngưỡng p95 ≤ 5 s.

| Đoạn | n | trung vị (s) | p95 (s) | max (s) |
|---|---|---|---|---|
| gói nhận → bin ghi | 438 | 0.90 | 1.35 | 1.54 |
| bin ghi → tin xử lý xong | 1 | 0.03 | 0.03 | 0.03 |

Độ trễ đo trên một máy, không phải độ trễ của mạng LoRa hay nhà mạng SMS.

## G7

Test: `--skip-tests`. Diff các file không được sửa so với `a9231bf`: rỗng.

## Thủ công

G4 (một lệnh Docker Compose) và G6 (SMS thật) chạy trên máy Quynh theo prompt `/mnt/project-files/prompts/m16_12_live_prompt.md`.
