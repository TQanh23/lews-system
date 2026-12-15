-- m16_12 (artifacts/decisions/m16_12_plan.md section 1; deviation D1: live_rain added): the live loop.
-- simulator writes live_packet / live_rain on an accelerated clock, worker writes live_state / live_alert, the
-- dashboard writes live_run requests (start, stop, speed). No key joins these tables to the m16_4 pack tables:
-- src.db.load (TRUNCATE + COPY of the m16_1 pack) never touches them. Simulated data; no operational claim.

CREATE TABLE live_run (
    run_id             bigserial PRIMARY KEY,
    created_wall       timestamptz NOT NULL DEFAULT now(),
    status             text NOT NULL DEFAULT 'REQUESTED'
                       CONSTRAINT ck_live_run_status CHECK (status IN ('REQUESTED', 'RUNNING', 'FINISHED', 'STOPPED', 'FAILED')),
    preset             text,
    params             jsonb NOT NULL,
    speed_h_per_s      double precision NOT NULL CHECK (speed_h_per_s >= 0),
    backfill_days      double precision NOT NULL CHECK (backfill_days >= 0),
    send_requested     boolean NOT NULL DEFAULT false,
    stop_requested     boolean NOT NULL DEFAULT false,
    node_id            text,
    spatial_class      text,
    rain_provenance    text,
    provenance         text NOT NULL DEFAULT 'SIMULATED_SENSOR' CONSTRAINT ck_live_run_prov CHECK (provenance = 'SIMULATED_SENSOR'),
    t0_utc             timestamptz,
    n_bins             integer CHECK (n_bins IS NULL OR n_bins > 0),
    backfill_bins      integer CHECK (backfill_bins IS NULL OR backfill_bins >= 0),
    anchor_wall        timestamptz,
    anchor_bin         double precision,
    last_bin_emitted   integer NOT NULL DEFAULT -1,
    last_bin_written   integer NOT NULL DEFAULT -1,
    worker_done        boolean NOT NULL DEFAULT false,
    started_wall       timestamptz,
    finished_wall      timestamptz,
    detail             text
);

CREATE TABLE live_packet (
    run_id         bigint NOT NULL REFERENCES live_run (run_id) ON DELETE CASCADE,
    bin            integer NOT NULL CHECK (bin >= 0),
    ts_utc         timestamptz NOT NULL,
    received_wall  timestamptz NOT NULL,
    gateway_id     text NOT NULL,
    payload_hex    text NOT NULL,
    PRIMARY KEY (run_id, bin)
);

CREATE TABLE live_rain (
    run_id          bigint NOT NULL REFERENCES live_run (run_id) ON DELETE CASCADE,
    bin             integer NOT NULL CHECK (bin >= 0),
    ts_utc          timestamptz NOT NULL,
    rain_mm         double precision,
    PRIMARY KEY (run_id, bin)
);

CREATE TABLE live_state (
    run_id             bigint NOT NULL REFERENCES live_run (run_id) ON DELETE CASCADE,
    bin                integer NOT NULL CHECK (bin >= 0),
    ts_utc             timestamptz NOT NULL,
    value_20           double precision,
    value_40           double precision,
    value_60           double precision,
    value_tilt         double precision,
    rain_10min         double precision,
    rain_72h           double precision,
    ws_score           double precision,
    wsr_score          double precision,
    w1_alarm           boolean NOT NULL,
    w3_alarm           boolean NOT NULL,
    wsr_alarm          boolean NOT NULL,
    quality_flag_60    text NOT NULL,
    quality_flag_tilt  text NOT NULL,
    health_60          text NOT NULL,
    health_tilt        text NOT NULL,
    health_ok          boolean NOT NULL,
    temporal_class     text NOT NULL CONSTRAINT ck_live_state_tc CHECK (temporal_class IN ('Low', 'Medium', 'High', 'UNKNOWN')),
    level              text NOT NULL CONSTRAINT ck_live_state_level CHECK (level IN
                       ('NORMAL', 'ADVISORY', 'WATCH', 'WARNING', 'DANGER', 'NODE_DEGRADED', 'SPATIAL_UNKNOWN')),
    written_wall       timestamptz NOT NULL,
    PRIMARY KEY (run_id, bin)
);

CREATE TABLE live_alert (
    run_id              bigint NOT NULL REFERENCES live_run (run_id) ON DELETE CASCADE,
    event_id            text NOT NULL,
    ts_utc              timestamptz NOT NULL,
    level               text,
    prev_level          text,
    kind                text NOT NULL CONSTRAINT ck_live_alert_kind CHECK (kind IN ('RAISE', 'ESCALATE', 'DEGRADED')),
    decision            text NOT NULL CONSTRAINT ck_live_alert_decision CHECK (decision IN ('NOTIFY', 'COOLDOWN')),
    status              text NOT NULL CONSTRAINT ck_live_alert_status CHECK (status IN
                        ('PENDING', 'BACKFILL', 'COOLDOWN', 'DRY_RUN', 'SENT', 'FAILED', 'PARTIAL', 'SKIPPED_CAP',
                         'SKIPPED_DUPLICATE', 'INTERRUPTED')),
    channel             text,
    mode                text,
    text                text,
    deliveries          jsonb,
    state_written_wall  timestamptz,
    detected_wall       timestamptz NOT NULL,
    done_wall           timestamptz,
    PRIMARY KEY (run_id, event_id)
);

CREATE TABLE live_service (
    service       text PRIMARY KEY,
    updated_wall  timestamptz NOT NULL,
    detail        text
);

COMMENT ON TABLE live_run IS 'Lần chạy trực tiếp (m16_12): yêu cầu từ trang Trực tiếp, trạng thái do simulator và worker cập nhật.';
COMMENT ON COLUMN live_run.params IS 'Tham số nút như trang Mô phỏng (sim_runner.check_params).';
COMMENT ON COLUMN live_run.speed_h_per_s IS 'Tốc độ đồng hồ mô phỏng: số giờ mô phỏng mỗi giây thật (0 = tạm dừng).';
COMMENT ON COLUMN live_run.backfill_days IS 'Số ngày đầu phát ngay khi bắt đầu (lịch sử cho WSR 30 ngày và mưa 72 h).';
COMMENT ON COLUMN live_run.send_requested IS 'Ô "Gửi tin thật cho lần chạy này"; gửi thật còn cần LEWS_NOTIFY_SEND=1 và worker --send.';
COMMENT ON COLUMN live_run.anchor_wall IS 'Giờ thật của mốc đồng hồ; bin hiện tại = anchor_bin + (giờ thật − anchor_wall) × tốc độ × 6.';
COMMENT ON COLUMN live_run.last_bin_emitted IS 'Bin cuối simulator đã phát (gói hoặc mất gói).';
COMMENT ON COLUMN live_run.last_bin_written IS 'Bin cuối worker đã ghi vào live_state.';
COMMENT ON TABLE live_packet IS 'Gói tin payload v2 nhận từ gateway mô phỏng (SIMULATED_SENSOR); bin mất gói không có dòng.';
COMMENT ON COLUMN live_packet.received_wall IS 'Giờ thật simulator ghi gói (để đo độ trễ G5).';
COMMENT ON TABLE live_rain IS 'Mưa 10 phút phát song song với gói (GPM: HISTORICAL_REMOTE_SENSING; Markov: SIMULATED), đầu vào WSR.';
COMMENT ON TABLE live_state IS 'Kết quả worker từng bin: giá trị sau QC, health, W1/W3/WSR, lớp thời gian, mức ghép; ghi một lần.';
COMMENT ON COLUMN live_state.written_wall IS 'Giờ thật worker ghi bin.';
COMMENT ON TABLE live_alert IS 'Sự kiện thông báo (alert_events của m16_10) và kết quả gửi; thông báo thử nghiệm cho người vận hành.';
COMMENT ON COLUMN live_alert.status IS 'BACKFILL/COOLDOWN: không gửi; DRY_RUN; SENT; FAILED; PARTIAL; SKIPPED_*; INTERRUPTED: worker dừng giữa lúc gửi.';
COMMENT ON TABLE live_service IS 'Nhịp tim của dịch vụ simulator và worker.';
