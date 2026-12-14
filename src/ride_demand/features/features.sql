-- Tạo feature từ bảng "demand" (zone_id, pickup_hour, demand).
--
-- Dự báo trước 24 giờ, nên mọi feature chỉ được nhìn dữ liệu cũ hơn giờ cần dự báo
-- ít nhất 24 giờ. Nếu không sẽ bị data leakage: train rất đẹp nhưng chạy thật thì sai.
--
-- lag() và ROWS đếm theo dòng, đúng bằng đếm theo giờ vì bảng đầu vào là lưới đầy đủ.
WITH windowed AS (
    SELECT
        zone_id,
        pickup_hour,
        demand,
        lag(demand, 24) OVER by_zone AS lag_24h,
        lag(demand, 48) OVER by_zone AS lag_48h,
        lag(demand, 168) OVER by_zone AS lag_168h,
        -- Trung bình 24 giờ, kết thúc ở thời điểm t-24
        avg(demand) OVER (by_zone ROWS BETWEEN 47 PRECEDING AND 24 PRECEDING) AS mean_24h,
        -- Trung bình 7 ngày, kết thúc ở thời điểm t-24
        avg(demand) OVER (by_zone ROWS BETWEEN 191 PRECEDING AND 24 PRECEDING) AS mean_168h
    FROM demand
    WINDOW by_zone AS (PARTITION BY zone_id ORDER BY pickup_hour)
)

SELECT
    zone_id,
    pickup_hour,
    demand,
    hour(pickup_hour) AS hour_of_day,
    isodow(pickup_hour) AS day_of_week,
    month(pickup_hour) AS month,
    (isodow(pickup_hour) >= 6)::INTEGER AS is_weekend,
    lag_24h,
    lag_48h,
    lag_168h,
    mean_24h,
    mean_168h
FROM windowed
-- Tuần đầu tiên chưa đủ lịch sử nên bỏ
WHERE lag_168h IS NOT NULL
ORDER BY zone_id, pickup_hour
