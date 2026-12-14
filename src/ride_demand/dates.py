"""Hàm nhỏ về ngày tháng, dùng chung cho cả pipeline.

Một "tháng" luôn được viết dạng YYYY-MM, giống tên file của TLC.
"""

from datetime import date, datetime, timedelta


def month_bounds(month: str) -> tuple[datetime, datetime]:
    """Trả về (đầu tháng, đầu tháng sau). Mốc sau không thuộc tháng."""
    start = datetime.strptime(month, "%Y-%m")
    # Cộng 32 ngày chắc chắn rơi vào tháng sau, rồi đưa về ngày 1
    end = (start + timedelta(days=32)).replace(day=1)
    return start, end


def month_of(day: date) -> str:
    return day.strftime("%Y-%m")
