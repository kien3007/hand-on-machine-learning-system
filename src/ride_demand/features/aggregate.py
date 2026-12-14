"""Gộp file cuốc xe thô thành bảng nhu cầu theo giờ, mỗi tháng một file Parquet."""

import logging
from pathlib import Path

import duckdb
import pandas as pd

from ride_demand.data.validate import LAST_ZONE_ID
from ride_demand.dates import month_bounds

logger = logging.getLogger(__name__)

QUERY = Path(__file__).with_name("hourly_demand.sql").read_text(encoding="utf-8")


def hourly_demand_path(data_dir: Path, month: str) -> Path:
    return data_dir / "processed" / "hourly_demand" / f"{month}.parquet"


def aggregate_month(raw_path: Path, month: str) -> pd.DataFrame:
    month_start, month_end = month_bounds(month)
    params = {
        "raw_path": str(raw_path),
        "month_start": month_start,
        "month_end": month_end,
        "last_zone_id": LAST_ZONE_ID,
    }
    with duckdb.connect() as connection:
        return connection.execute(QUERY, params).df()


def save_hourly_demand(df: pd.DataFrame, data_dir: Path, month: str) -> Path:
    path = hourly_demand_path(data_dir, month)
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(path, index=False)
    logger.info("Ghi %d dòng vào %s", len(df), path)
    return path
