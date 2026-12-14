"""Tạo bảng và view: python -m ride_demand.db

Bước deploy chạy lệnh này trước khi bật API mới.
"""

from ride_demand.config import Settings
from ride_demand.db import init_schema

init_schema(Settings())
print("Đã cập nhật schema")
