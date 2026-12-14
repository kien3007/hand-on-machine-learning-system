from datetime import date

import pandas as pd
import pytest
from conftest import make_demand

from ride_demand.features.build import (
    FEATURE_COLUMNS,
    build_features,
    build_forecast_features,
)


def row_at(features: pd.DataFrame, hour: str, zone: int = 1) -> pd.Series:
    match = features[(features["zone_id"] == zone) & (features["pickup_hour"] == hour)]
    return match.iloc[0]


def test_lags_point_to_the_right_hour(demand):
    row = row_at(build_features(demand), "2025-01-10 00:00")
    index = 9 * 24  # demand của giờ này bằng số thứ tự giờ

    assert row["demand"] == index
    assert row["lag_24h"] == index - 24
    assert row["lag_48h"] == index - 48
    assert row["lag_168h"] == index - 168
    # Trung bình 24 giá trị, từ t-47 đến t-24
    assert row["mean_24h"] == pytest.approx(index - 35.5)


def test_features_ignore_the_last_24_hours(demand):
    """Chống leakage: đổi dữ liệu mới hơn t-24 thì feature tại t phải giữ nguyên."""
    target = pd.Timestamp("2025-01-10 12:00")
    changed = demand.copy()
    changed.loc[changed["pickup_hour"] > target - pd.Timedelta(hours=24), "demand"] = 10_000

    before = row_at(build_features(demand), target)
    after = row_at(build_features(changed), target)

    pd.testing.assert_series_equal(before[FEATURE_COLUMNS], after[FEATURE_COLUMNS])


def test_marks_holidays():
    features = build_features(make_demand(days=22, zones=(1,)))

    # 2025-01-20 là ngày lễ Martin Luther King, 2025-01-21 là ngày thường
    assert row_at(features, "2025-01-20 00:00")["is_holiday"] == 1
    assert row_at(features, "2025-01-21 00:00")["is_holiday"] == 0


def test_rejects_gaps_in_the_series(demand):
    with pytest.raises(ValueError, match="đứt đoạn"):
        build_features(demand.drop(index=100))


def test_forecast_features_match_training_features(demand):
    """Cùng một ngày, feature lúc dự báo phải giống hệt feature lúc train."""
    history = demand[demand["pickup_hour"] < "2025-01-12"]

    forecast = build_forecast_features(history, date(2025, 1, 12))
    training = build_features(demand)
    training = training[training["pickup_hour"].dt.date == date(2025, 1, 12)]

    assert len(forecast) == 24 * 2
    pd.testing.assert_frame_equal(
        forecast[FEATURE_COLUMNS].reset_index(drop=True),
        training[FEATURE_COLUMNS].reset_index(drop=True),
        check_dtype=False,
    )


def test_forecast_requires_history_up_to_run_date(demand):
    with pytest.raises(ValueError, match="cần dữ liệu"):
        build_forecast_features(demand, date(2025, 3, 1))
