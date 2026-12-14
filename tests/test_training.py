import pandas as pd
import pytest
from conftest import make_demand

from ride_demand.features.build import build_features
from ride_demand.training.gate import quality_gate
from ride_demand.training.metrics import wape
from ride_demand.training.train import time_split


def test_wape():
    assert wape([10, 30], [12, 24]) == pytest.approx((2 + 6) / 40)


def test_wape_without_demand_is_an_error():
    with pytest.raises(ValueError):
        wape([0, 0], [1, 1])


@pytest.mark.parametrize(
    ("candidate", "baseline", "champion", "passed"),
    [
        (0.10, 0.20, None, True),  # lần đầu, chưa có champion
        (0.10, 0.20, 0.15, True),
        (0.18, 0.20, 0.15, False),  # thua champion
        (0.25, 0.20, None, False),  # thua baseline
        (0.15, 0.20, 0.15, False),  # bằng champion thì không đổi
    ],
)
def test_quality_gate(candidate, baseline, champion, passed):
    assert quality_gate(candidate, baseline, champion).passed is passed


def test_split_is_ordered_by_time():
    split = time_split(build_features(make_demand(days=30)), valid_days=5, test_days=5)

    assert split.train["pickup_hour"].max() < split.valid["pickup_hour"].min()
    assert split.valid["pickup_hour"].max() < split.test["pickup_hour"].min()
    assert split.test["pickup_hour"].dt.date.nunique() == 5


def test_split_needs_enough_history():
    short: pd.DataFrame = build_features(make_demand(days=10))

    with pytest.raises(ValueError, match="Không đủ dữ liệu"):
        time_split(short, valid_days=5, test_days=5)
