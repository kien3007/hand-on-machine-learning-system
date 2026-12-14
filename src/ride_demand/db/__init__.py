"""Kết nối PostgreSQL và các câu lệnh ghi dữ liệu.

Mọi lệnh ghi đều là upsert (ON CONFLICT ... DO UPDATE), nên chạy lại một job
cho cùng một ngày không tạo ra dòng trùng.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import psycopg

from ride_demand.config import Settings

SCHEMA = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")


def connect(settings: Settings) -> psycopg.Connection:
    # Dùng với "with": tự commit khi xong, tự rollback khi lỗi
    return psycopg.connect(settings.database_url, connect_timeout=5)


def init_schema(settings: Settings) -> None:
    with connect(settings) as connection:
        connection.execute(SCHEMA)


def execute_many(settings: Settings, query: str, rows: list[tuple]) -> int:
    with connect(settings) as connection, connection.cursor() as cursor:
        cursor.executemany(query, rows)
    return len(rows)


def simulated_today(settings: Settings) -> date | None:
    """Ngày sau ngày cuối cùng có số thực tế, hoặc None nếu chưa nạp gì."""
    with connect(settings) as connection:
        latest = connection.execute("SELECT max(target_hour) FROM actuals").fetchone()[0]
    return None if latest is None else latest.date() + timedelta(days=1)


@dataclass
class RunResult:
    row_count: int = 0


@contextmanager
def track_run(settings: Settings, job: str, target: str | None) -> Iterator[RunResult]:
    """Ghi lại một lần chạy job vào bảng pipeline_runs để Grafana theo dõi.

    Mỗi lần ghi trạng thái dùng kết nối riêng, nên job lỗi vẫn lưu được trạng thái "failed".
    """
    with connect(settings) as connection:
        run_id = connection.execute(
            "INSERT INTO pipeline_runs (job, target) VALUES (%s, %s) RETURNING id", (job, target)
        ).fetchone()[0]

    def finish(status: str, row_count: int, error: str | None) -> None:
        with connect(settings) as connection:
            connection.execute(
                "UPDATE pipeline_runs SET status = %s, row_count = %s, error = %s, "
                "finished_at = now() WHERE id = %s",
                (status, row_count, error, run_id),
            )

    result = RunResult()
    try:
        yield result
    except Exception as error:
        finish("failed", 0, str(error)[:1000])
        raise
    finish("success", result.row_count, None)
