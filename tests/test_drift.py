from datetime import date

import numpy as np
import pandas as pd
import pytest
from conftest import make_demand

from ride_demand.batch import monitor_features
from ride_demand.config import Settings
from ride_demand.features.build import build_features, save_features
from ride_demand.monitoring.drift import MONITORED_COLUMNS, column_stats, psi

RANDOM = np.random.default_rng(0)
REFERENCE = RANDOM.normal(100, 10, 20_000)


def test_same_distribution_has_almost_no_drift():
    assert psi(REFERENCE, RANDOM.normal(100, 10, 5_000)) < 0.1


def test_shifted_distribution_is_detected():
    assert psi(REFERENCE, RANDOM.normal(120, 10, 5_000)) > 0.25


def test_upstream_data_turned_into_zeros_is_detected():
    broken = np.where(RANDOM.random(5_000) < 0.5, 0.0, RANDOM.normal(100, 10, 5_000))

    assert psi(REFERENCE, broken) > 0.25


def test_many_repeated_values_do_not_break_the_bins():
    # Nhiều khu vực gần như không có khách: hầu hết giá trị là 0
    mostly_zero = np.array([0.0] * 900 + [5.0] * 100)

    assert psi(mostly_zero, mostly_zero) == pytest.approx(0)


def test_column_stats():
    stats = column_stats(pd.Series([2.0, 4.0]), pd.Series([0.0, 6.0, None, None]))

    assert stats["mean"] == 3
    assert stats["reference_mean"] == 3
    assert stats["missing_ratio"] == 0.5
    assert stats["zero_ratio"] == 0.25


def test_column_that_is_completely_missing():
    stats = column_stats(pd.Series([2.0, 4.0]), pd.Series([None, None], dtype=float))

    assert (stats["mean"], stats["psi"], stats["missing_ratio"]) == (None, None, 1)


class LastWeekModel:
    """Model giả: dự báo bằng số của tuần trước."""

    def predict(self, features):
        return features["lag_168h"].to_numpy(dtype=float)


def test_feature_monitoring_writes_one_row_per_column(tmp_path, monkeypatch):
    demand = make_demand(days=30)
    processed = tmp_path / "processed" / "hourly_demand"
    processed.mkdir(parents=True)
    demand.to_parquet(processed / "2025-01.parquet", index=False)
    save_features(build_features(demand), tmp_path)

    # Chỉ giả phần cần server (MLflow, PostgreSQL), còn lại chạy thật
    registry = monitor_features.registry
    monkeypatch.setattr(registry, "load_champion", lambda settings: (LastWeekModel(), "7"))
    window = (pd.Timestamp("2025-01-08"), pd.Timestamp("2025-01-15 23:00"))
    monkeypatch.setattr(registry, "training_window", lambda settings, version: window)
    written = []

    def fake_execute_many(settings, query, rows):
        written.extend(rows)
        return len(rows)

    monkeypatch.setattr(monitor_features, "execute_many", fake_execute_many)
    settings = Settings(data_dir=tmp_path, postgres_password="unused")

    count = monitor_features.run_feature_monitoring(settings, date(2025, 1, 31))

    assert count == len(MONITORED_COLUMNS)
    assert [row[1] for row in written] == MONITORED_COLUMNS
    # Nhu cầu giả tăng đều theo giờ, nên cuối tháng lệch hẳn so với tuần train đầu
    assert all(row[6] > 0.25 and row[7] == "7" for row in written)
