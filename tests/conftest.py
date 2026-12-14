"""Dữ liệu giả dùng chung cho các test."""

import pandas as pd
import pytest


def make_demand(days: int = 15, zones: tuple[int, ...] = (1, 2)) -> pd.DataFrame:
    """Bảng nhu cầu giả: demand = số thứ tự giờ, nên dễ tính tay giá trị lag."""
    hours = pd.date_range("2025-01-01", periods=days * 24, freq="h")
    frames = [
        pd.DataFrame({"zone_id": zone, "pickup_hour": hours, "demand": range(len(hours))})
        for zone in zones
    ]
    return pd.concat(frames, ignore_index=True)


@pytest.fixture
def demand() -> pd.DataFrame:
    return make_demand()
