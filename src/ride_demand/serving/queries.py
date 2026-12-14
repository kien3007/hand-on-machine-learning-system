"""Câu truy vấn mà API dùng. Tách riêng để endpoint chỉ lo xử lý HTTP."""

from datetime import datetime

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool


def ping(pool: ConnectionPool) -> None:
    with pool.connection() as connection:
        connection.execute("SELECT 1")


def fetch_zones(pool: ConnectionPool) -> list[dict]:
    with pool.connection() as connection, connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute("SELECT zone_id, borough, zone_name FROM zones ORDER BY zone_id")
        return cursor.fetchall()


def fetch_predictions(
    pool: ConnectionPool, zone_id: int, start: datetime, end: datetime
) -> list[dict]:
    with pool.connection() as connection, connection.cursor(row_factory=dict_row) as cursor:
        # %s là tham số truy vấn: không ghép chuỗi nên không bị SQL injection
        cursor.execute(
            "SELECT target_hour, predicted_demand, model_version, created_at "
            "FROM predictions "
            "WHERE zone_id = %s AND target_hour >= %s AND target_hour < %s "
            "ORDER BY target_hour",
            (zone_id, start, end),
        )
        return cursor.fetchall()
