-- Chạy lại nhiều lần được: mọi lệnh đều có IF NOT EXISTS.
-- Cột thời gian của cuốc xe là giờ địa phương New York (không kèm múi giờ).

CREATE TABLE IF NOT EXISTS zones (
    zone_id   INTEGER PRIMARY KEY,
    borough   TEXT NOT NULL,
    zone_name TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS predictions (
    zone_id          INTEGER NOT NULL,
    target_hour      TIMESTAMP NOT NULL,
    predicted_demand DOUBLE PRECISION NOT NULL,
    baseline_demand  DOUBLE PRECISION NOT NULL,
    model_version    TEXT NOT NULL,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (zone_id, target_hour)
);

CREATE TABLE IF NOT EXISTS actuals (
    zone_id     INTEGER NOT NULL,
    target_hour TIMESTAMP NOT NULL,
    demand      INTEGER NOT NULL,
    PRIMARY KEY (zone_id, target_hour)
);

CREATE TABLE IF NOT EXISTS pipeline_runs (
    id          BIGSERIAL PRIMARY KEY,
    job         TEXT NOT NULL,
    target      TEXT,
    status      TEXT NOT NULL DEFAULT 'running',
    row_count   INTEGER,
    error       TEXT,
    started_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at TIMESTAMPTZ
);

-- Mỗi ngày dự báo, mỗi feature một dòng: dùng để theo dõi data drift
CREATE TABLE IF NOT EXISTS feature_stats (
    day            DATE NOT NULL,
    feature        TEXT NOT NULL,
    mean           DOUBLE PRECISION,
    reference_mean DOUBLE PRECISION NOT NULL,
    missing_ratio  DOUBLE PRECISION NOT NULL,
    zero_ratio     DOUBLE PRECISION NOT NULL,
    psi            DOUBLE PRECISION,
    model_version  TEXT NOT NULL,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (day, feature)
);

CREATE INDEX IF NOT EXISTS predictions_hour_idx ON predictions (target_hour);
CREATE INDEX IF NOT EXISTS actuals_hour_idx ON actuals (target_hour);
CREATE INDEX IF NOT EXISTS pipeline_runs_started_idx ON pipeline_runs (started_at);

-- Sai số theo ngày của model và baseline, Grafana đọc thẳng từ view này
CREATE OR REPLACE VIEW daily_accuracy AS
SELECT
    date_trunc('day', p.target_hour) AS day,
    sum(abs(a.demand - p.predicted_demand)) / nullif(sum(a.demand), 0) AS model_wape,
    sum(abs(a.demand - p.baseline_demand)) / nullif(sum(a.demand), 0) AS baseline_wape,
    -- Dương là dự báo cao hơn thực tế, âm là thấp hơn
    sum(p.predicted_demand - a.demand) / nullif(sum(a.demand), 0) AS model_bias,
    max(p.model_version) AS model_version
FROM predictions AS p
JOIN actuals AS a USING (zone_id, target_hour)
GROUP BY 1;
