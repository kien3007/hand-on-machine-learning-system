"""Tạo feature. Train và dự báo cùng đi qua build_features nên không bị lệch nhau."""

import logging
from datetime import date, datetime, timedelta
from pathlib import Path

import duckdb
import holidays
import pandas as pd

logger = logging.getLogger(__name__)

QUERY = Path(__file__).with_name("features.sql").read_text(encoding="utf-8")

# Danh sách feature đưa vào model, đúng thứ tự này
FEATURE_COLUMNS = [
    "zone_id",
    "hour_of_day",
    "day_of_week",
    "month",
    "is_weekend",
    "is_holiday",
    "lag_24h",
    "lag_48h",
    "lag_168h",
    "mean_24h",
    "mean_168h",
]
TARGET_COLUMN = "demand"
# Baseline: lấy đúng số cuốc của giờ này tuần trước
BASELINE_COLUMN = "lag_168h"
FORECAST_HOURS = 24


def features_path(data_dir: Path) -> Path:
    return data_dir / "features" / "features.parquet"


def load_demand(data_dir: Path, before: date | None = None) -> pd.DataFrame:
    """Đọc mọi tháng đã gộp. `before` chặn dữ liệu "tương lai" khi giả lập ngày."""
    files = sorted((data_dir / "processed" / "hourly_demand").glob("*.parquet"))
    if not files:
        raise FileNotFoundError("Chưa có dữ liệu đã gộp, hãy chạy bước aggregate trước")
    df = pd.concat([pd.read_parquet(file) for file in files], ignore_index=True)
    if before is not None:
        df = df[df["pickup_hour"] < pd.Timestamp(before)]
    return df.sort_values(["zone_id", "pickup_hour"], ignore_index=True)


def check_no_gaps(demand: pd.DataFrame) -> None:
    """Thiếu một tháng ở giữa sẽ làm lag trỏ sai giờ mà không báo lỗi, nên phải chặn."""
    steps = demand.groupby("zone_id")["pickup_hour"].diff().dropna()
    if (steps != pd.Timedelta(hours=1)).any():
        raise ValueError("Chuỗi giờ bị đứt đoạn hoặc trùng, kiểm tra các tháng đã tải")


def build_features(demand: pd.DataFrame) -> pd.DataFrame:
    check_no_gaps(demand)
    with duckdb.connect() as connection:
        connection.register("demand", demand)
        features = connection.execute(QUERY).df()

    years = features["pickup_hour"].dt.year.unique().tolist()
    ny_holidays = list(holidays.US(subdiv="NY", years=years))
    features["is_holiday"] = features["pickup_hour"].dt.date.isin(ny_holidays).astype("int32")
    return features


def build_forecast_features(history: pd.DataFrame, run_date: date) -> pd.DataFrame:
    """Feature cho 24 giờ của ngày run_date, chỉ dùng dữ liệu trước ngày đó."""
    start = datetime.combine(run_date, datetime.min.time())
    if history["pickup_hour"].max() != start - timedelta(hours=1):
        raise ValueError(
            f"Dự báo ngày {run_date} cần dữ liệu đến hết ngày trước đó, "
            f"nhưng dữ liệu kết thúc ở {history['pickup_hour'].max()}"
        )

    # Thêm các giờ cần dự báo (demand để trống) để SQL tính lag cho chúng
    future = pd.MultiIndex.from_product(
        [history["zone_id"].unique(), pd.date_range(start, periods=FORECAST_HOURS, freq="h")],
        names=["zone_id", "pickup_hour"],
    ).to_frame(index=False)
    full = pd.concat([history.astype({"demand": "Int64"}), future], ignore_index=True)
    full = full.sort_values(["zone_id", "pickup_hour"], ignore_index=True)

    features = build_features(full)
    return features[features["pickup_hour"] >= start].reset_index(drop=True)


def save_features(features: pd.DataFrame, data_dir: Path) -> Path:
    path = features_path(data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    features.to_parquet(path, index=False)
    logger.info("Ghi %d dòng feature vào %s", len(features), path)
    return path
