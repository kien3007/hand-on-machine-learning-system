"""Tải dữ liệu từ NYC TLC. File đã có thì bỏ qua, nên chạy lại bao nhiêu lần cũng được."""

import logging
from pathlib import Path

import httpx

logger = logging.getLogger(__name__)

# Link lấy từ https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page
BASE_URL = "https://d37ci6vzurychx.cloudfront.net"


def raw_trips_path(data_dir: Path, month: str) -> Path:
    return data_dir / "raw" / f"fhvhv_tripdata_{month}.parquet"


def zone_lookup_path(data_dir: Path) -> Path:
    return data_dir / "raw" / "taxi_zone_lookup.csv"


def download_file(url: str, destination: Path) -> Path:
    if destination.exists():
        logger.info("Đã có %s, bỏ qua", destination.name)
        return destination

    destination.parent.mkdir(parents=True, exist_ok=True)
    # Ghi vào file tạm rồi mới đổi tên: tải dở dang sẽ không bị nhầm là file hoàn chỉnh
    partial = destination.with_name(destination.name + ".part")
    logger.info("Đang tải %s", url)
    with httpx.stream("GET", url, timeout=60, follow_redirects=True) as response:
        response.raise_for_status()
        with partial.open("wb") as file:
            for chunk in response.iter_bytes(chunk_size=1024 * 1024):
                file.write(chunk)
    partial.replace(destination)
    return destination


def download_trips(month: str, data_dir: Path) -> Path:
    url = f"{BASE_URL}/trip-data/fhvhv_tripdata_{month}.parquet"
    return download_file(url, raw_trips_path(data_dir, month))


def download_zone_lookup(data_dir: Path) -> Path:
    return download_file(f"{BASE_URL}/misc/taxi_zone_lookup.csv", zone_lookup_path(data_dir))
