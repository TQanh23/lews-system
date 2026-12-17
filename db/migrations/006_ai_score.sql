-- m16_14 (artifacts/decisions/m16_14_plan.md section 1): R7 scores of the live node, written by ai_shadow through the
-- AI service. Shadow only: no key or view joins ai_score to live_state or live_alert, the worker never reads it, and
-- p never enters a level or a notification (WSR is the rule). The live node is outside R7's training domain.

CREATE TABLE ai_score (
    run_id        bigint NOT NULL REFERENCES live_run (run_id) ON DELETE CASCADE,
    hour_k        integer NOT NULL CHECK (hour_k >= 0),
    bin           integer NOT NULL,
    ts_utc        timestamptz NOT NULL,
    p             double precision NOT NULL CHECK (p >= 0 AND p <= 1),
    alarm         boolean NOT NULL,
    tau           double precision NOT NULL,
    model         text NOT NULL,
    model_sha256  text NOT NULL,
    domain        text NOT NULL CONSTRAINT ck_ai_score_domain CHECK (domain IN ('OUT_OF_DOMAIN', 'IN_DOMAIN_M14_7')),
    role          text NOT NULL CONSTRAINT ck_ai_score_role CHECK (role = 'SHADOW'),
    output_type   text NOT NULL CONSTRAINT ck_ai_score_output CHECK (output_type = 'MODEL_OUTPUT'),
    scored_wall   timestamptz NOT NULL,
    PRIMARY KEY (run_id, hour_k),
    CONSTRAINT ck_ai_score_bin CHECK (bin = 6 * hour_k + 5)
);

COMMENT ON TABLE ai_score IS 'Xác suất R7 (m14_7) theo giờ của nút trực tiếp, chấm song song qua service AI (m16_14); ngoài miền huấn luyện, không dùng cho mức hay thông báo.';
COMMENT ON COLUMN ai_score.hour_k IS 'Giờ k của lần chạy: bin 6k…6k+5 tính từ t0; chấm khi bin 6k+5 đã phát.';
COMMENT ON COLUMN ai_score.p IS 'Xác suất R7 (MODEL_OUTPUT), trung bình predict_proba của các file trong manifest.';
COMMENT ON COLUMN ai_score.alarm IS 'p ≥ tau (tau R7 của m14_7_selected.json, chọn trên SELECT); không phải cảnh báo.';
COMMENT ON COLUMN ai_score.domain IS 'OUT_OF_DOMAIN: nút bể chứa m13_1 với mưa GPM/Markov, không phải nút HYDRUS/IMERG mà R7 học.';
COMMENT ON COLUMN ai_score.scored_wall IS 'Giờ thật ai_shadow ghi dòng (service tắt thì giờ đó được chấm sau).';
