"""Kiểm tra chất lượng dữ liệu bằng Great Expectations.

Có hai cửa kiểm tra: dữ liệu thô (trước khi gộp) và bảng đã gộp (trước khi tạo feature).
Không đạt thì ném DataQualityError để pipeline dừng lại.
"""

import logging
import os
from pathlib import Path

# Tắt việc gửi thống kê sử dụng ra ngoài. Phải đặt trước khi import great_expectations.
os.environ.setdefault("GX_ANALYTICS_ENABLED", "false")

import great_expectations as gx  # noqa: E402
import pandas as pd  # noqa: E402
import pyarrow as pa  # noqa: E402
import pyarrow.parquet as pq  # noqa: E402
from great_expectations import expectations as gxe  # noqa: E402

from ride_demand.dates import month_bounds  # noqa: E402

logger = logging.getLogger(__name__)

# Chỉ đọc cột cần dùng: đọc cả file thô sẽ tốn nhiều GB RAM
RAW_COLUMNS = ["pickup_datetime", "PULocationID"]
RAW_BATCH_ROWS = 2_000_000

# Zone 1-263 là khu vực thật, 264 và 265 là "không xác định"
LAST_ZONE_ID = 263


class DataQualityError(Exception):
    """Dữ liệu không đạt kiểm tra."""


def check(df: pd.DataFrame, name: str, expectations: list) -> None:
    """Chạy danh sách expectation trên DataFrame, ném lỗi nếu có cái nào không đạt."""
    context = gx.get_context(mode="ephemeral")
    asset = context.data_sources.add_pandas(name).add_dataframe_asset(name)
    batch = asset.add_batch_definition_whole_dataframe(name).get_batch(
        batch_parameters={"dataframe": df}
    )
    suite = gx.ExpectationSuite(name=name)
    for expectation in expectations:
        suite.add_expectation(expectation)

    result = batch.validate(suite)
    failed = [
        f"{item.expectation_config.type} {item.expectation_config.kwargs.get('column', '')}".strip()
        for item in result.results
        if not item.success
    ]
    if failed:
        raise DataQualityError(f"{name}: không đạt {failed}")
    logger.info("%s: đạt %d kiểm tra", name, len(expectations))


def validate_raw(path: Path, month: str, min_rows: int) -> None:
    """Kiểm tra file thô theo từng khối để không tốn nhiều RAM.

    Đưa cả tháng (khoảng 20 triệu dòng) vào một lần làm tốn gần 4 GB.
    """
    parquet = pq.ParquetFile(path)
    missing = set(RAW_COLUMNS) - set(parquet.schema_arrow.names)
    if missing:
        raise DataQualityError(f"{path.name}: thiếu cột {sorted(missing)}")
    schema = parquet.schema_arrow
    if not pa.types.is_timestamp(schema.field("pickup_datetime").type):
        raise DataQualityError(f"{path.name}: cột pickup_datetime không phải kiểu thời gian")
    if not pa.types.is_integer(schema.field("PULocationID").type):
        raise DataQualityError(f"{path.name}: cột PULocationID không phải kiểu số nguyên")
    # Số dòng đọc được ngay từ metadata của Parquet, không cần nạp dữ liệu
    if parquet.metadata.num_rows < min_rows:
        raise DataQualityError(
            f"{path.name}: chỉ có {parquet.metadata.num_rows} dòng, cần ít nhất {min_rows}"
        )

    start, end = month_bounds(month)
    expectations = [
        gxe.ExpectColumnValuesToNotBeNull(column="pickup_datetime"),
        gxe.ExpectColumnValuesToNotBeNull(column="PULocationID"),
        # mostly: cho phép 0.1% dòng lệch tháng, các dòng này bị bỏ khi gộp
        gxe.ExpectColumnValuesToBeBetween(
            column="pickup_datetime", min_value=start, max_value=end, mostly=0.999
        ),
        gxe.ExpectColumnValuesToBeBetween(column="PULocationID", min_value=1, max_value=265),
    ]
    for batch in parquet.iter_batches(batch_size=RAW_BATCH_ROWS, columns=RAW_COLUMNS):
        check(batch.to_pandas(), "raw_trips", expectations)


def validate_hourly(df: pd.DataFrame, month: str) -> None:
    """Bảng gộp phải là lưới đầy đủ zone x giờ. Feature lag dựa vào điều này."""
    start, end = month_bounds(month)
    hours = int((end - start).total_seconds() // 3600)
    expected_rows = hours * LAST_ZONE_ID
    check(
        df,
        "hourly_demand",
        [
            gxe.ExpectTableRowCountToEqual(value=expected_rows),
            gxe.ExpectCompoundColumnsToBeUnique(column_list=["zone_id", "pickup_hour"]),
            gxe.ExpectColumnValuesToBeBetween(
                column="zone_id", min_value=1, max_value=LAST_ZONE_ID
            ),
            gxe.ExpectColumnValuesToNotBeNull(column="demand"),
            gxe.ExpectColumnValuesToBeBetween(column="demand", min_value=0),
            # Cả tháng không có cuốc nào ở mọi nơi nghĩa là dữ liệu hỏng
            gxe.ExpectColumnSumToBeBetween(column="demand", min_value=1),
        ],
    )
