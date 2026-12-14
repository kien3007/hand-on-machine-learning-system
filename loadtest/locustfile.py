"""Load test cho API. Chạy: make loadtest (API phải đang chạy và đã có dự báo).

Đổi ngày được dự báo bằng biến LOADTEST_DATE.
"""

import os
import random
from datetime import date, timedelta

from locust import HttpUser, between, task

DAY = date.fromisoformat(os.environ.get("LOADTEST_DATE", "2025-03-20"))


class ForecastUser(HttpUser):
    wait_time = between(0.1, 0.5)

    @task(10)
    def predictions(self):
        self.client.get(
            "/predictions",
            params={
                "zone_id": random.randint(1, 263),
                "start": f"{DAY}T00:00:00",
                "end": f"{DAY + timedelta(days=1)}T00:00:00",
            },
            # Gộp mọi zone vào một dòng thống kê
            name="/predictions",
        )

    @task(1)
    def zones(self):
        self.client.get("/zones")
