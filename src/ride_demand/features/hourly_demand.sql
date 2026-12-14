-- Đếm số cuốc theo khu vực và giờ trong một tháng.
-- Giờ không có cuốc nào được điền 0 để chuỗi thời gian không bị đứt đoạn.
-- Thời gian là giờ địa phương New York, giữ nguyên như file gốc.
WITH counts AS (
    SELECT
        PULocationID AS zone_id,
        date_trunc('hour', pickup_datetime) AS pickup_hour,
        count(*) AS demand
    FROM read_parquet($raw_path)
    WHERE pickup_datetime >= $month_start
      AND pickup_datetime < $month_end
    GROUP BY ALL
),

-- Zone 264, 265 (không xác định) không có trong danh sách nên tự bị loại
zones AS (
    SELECT unnest(range(1, $last_zone_id + 1)) AS zone_id
),

hours AS (
    SELECT unnest(
        range($month_start::TIMESTAMP, $month_end::TIMESTAMP, INTERVAL 1 HOUR)
    ) AS pickup_hour
)

SELECT
    zones.zone_id::INTEGER AS zone_id,
    hours.pickup_hour,
    coalesce(counts.demand, 0)::BIGINT AS demand
FROM zones
CROSS JOIN hours
LEFT JOIN counts USING (zone_id, pickup_hour)
ORDER BY zone_id, pickup_hour
