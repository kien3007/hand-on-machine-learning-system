from datetime import datetime

import pandas as pd
import pytest

from ride_demand.data.validate import DataQualityError, validate_hourly, validate_raw
from ride_demand.features.aggregate import aggregate_month


@pytest.fixture
def raw_file(tmp_path):
    trips = pd.DataFrame(
        {
            "pickup_datetime": [
                datetime(2025, 2, 1, 0, 5),
                datetime(2025, 2, 1, 0, 50),
                datetime(2025, 2, 1, 2, 0),
                datetime(2025, 2, 1, 3, 0),  # zone không xác định
                datetime(2025, 3, 1, 0, 0),  # thuộc tháng sau
            ],
            "PULocationID": [7, 7, 7, 264, 7],
        }
    )
    path = tmp_path / "trips.parquet"
    trips.to_parquet(path, index=False)
    return path


def test_counts_trips_and_fills_zero(raw_file):
    demand = aggregate_month(raw_file, "2025-02")
    zone7 = demand[demand["zone_id"] == 7].set_index("pickup_hour")["demand"]

    assert zone7[pd.Timestamp("2025-02-01 00:00")] == 2
    assert zone7[pd.Timestamp("2025-02-01 01:00")] == 0
    assert zone7[pd.Timestamp("2025-02-01 02:00")] == 1
    assert demand["demand"].sum() == 3
    assert demand["zone_id"].max() == 263


def test_aggregated_table_passes_validation(raw_file):
    validate_hourly(aggregate_month(raw_file, "2025-02"), "2025-02")


def test_missing_rows_fail_validation(raw_file):
    demand = aggregate_month(raw_file, "2025-02").iloc[1:]

    with pytest.raises(DataQualityError, match="row_count"):
        validate_hourly(demand, "2025-02")


def test_invalid_zone_fails_raw_validation(tmp_path):
    path = tmp_path / "bad.parquet"
    pd.DataFrame({"pickup_datetime": [datetime(2025, 2, 1)], "PULocationID": [999]}).to_parquet(
        path, index=False
    )

    with pytest.raises(DataQualityError, match="PULocationID"):
        validate_raw(path, "2025-02", min_rows=1)


def test_missing_column_fails_raw_validation(tmp_path):
    path = tmp_path / "bad.parquet"
    pd.DataFrame({"PULocationID": [1]}).to_parquet(path, index=False)

    with pytest.raises(DataQualityError, match="pickup_datetime"):
        validate_raw(path, "2025-02", min_rows=1)


def test_too_few_rows_fail_raw_validation(raw_file):
    with pytest.raises(DataQualityError, match="cần ít nhất"):
        validate_raw(raw_file, "2025-02", min_rows=1_000)


def test_wrong_column_type_fails_raw_validation(tmp_path):
    path = tmp_path / "bad.parquet"
    pd.DataFrame({"pickup_datetime": ["2025-02-01"], "PULocationID": [1]}).to_parquet(path)

    with pytest.raises(DataQualityError, match="kiểu thời gian"):
        validate_raw(path, "2025-02", min_rows=1)
