"""Test với PostgreSQL thật. Chỉ chạy khi đặt RUN_INTEGRATION=1 (make test-integration).

Test tạo database riêng tên ride_demand_test, không đụng vào dữ liệu đang dùng.
"""

import os
from datetime import datetime

import psycopg
import pytest
from fastapi.testclient import TestClient

from ride_demand import db
from ride_demand.batch.monitor_features import UPSERT as UPSERT_FEATURE_STATS
from ride_demand.batch.predict import UPSERT as UPSERT_PREDICTIONS
from ride_demand.config import Settings
from ride_demand.serving.app import create_app

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_INTEGRATION") != "1", reason="Cần PostgreSQL, đặt RUN_INTEGRATION=1"
)

TEST_DATABASE = "ride_demand_test"
HOUR = datetime(2025, 3, 20, 8)


@pytest.fixture
def settings():
    admin = Settings()
    drop = f"DROP DATABASE IF EXISTS {TEST_DATABASE} WITH (FORCE)"
    with psycopg.connect(admin.database_url, autocommit=True, connect_timeout=5) as connection:
        connection.execute(drop)
        connection.execute(f"CREATE DATABASE {TEST_DATABASE}")
    test_settings = admin.model_copy(update={"postgres_db": TEST_DATABASE})
    db.init_schema(test_settings)
    yield test_settings
    with psycopg.connect(admin.database_url, autocommit=True, connect_timeout=5) as connection:
        connection.execute(drop)


def fetch_one(settings, query):
    with db.connect(settings) as connection:
        return connection.execute(query).fetchone()


def test_schema_can_be_applied_twice(settings):
    db.init_schema(settings)


def test_writing_the_same_prediction_twice_keeps_one_row(settings):
    db.execute_many(settings, UPSERT_PREDICTIONS, [(1, HOUR, 10.0, 8.0, "1")])
    db.execute_many(settings, UPSERT_PREDICTIONS, [(1, HOUR, 12.0, 8.0, "2")])

    assert fetch_one(settings, "SELECT count(*), max(predicted_demand) FROM predictions") == (1, 12)


def test_daily_accuracy_view(settings):
    db.execute_many(settings, UPSERT_PREDICTIONS, [(1, HOUR, 12.0, 5.0, "1")])
    db.execute_many(
        settings,
        "INSERT INTO actuals (zone_id, target_hour, demand) VALUES (%s, %s, %s)",
        [(1, HOUR, 10)],
    )

    row = fetch_one(settings, "SELECT model_wape, baseline_wape, model_bias FROM daily_accuracy")

    assert row == pytest.approx((0.2, 0.5, 0.2))


def test_writing_the_same_feature_stats_twice_keeps_one_row(settings):
    row = (HOUR.date(), "lag_24h", 10.0, 9.0, 0.0, 0.1, 0.05, "1")
    db.execute_many(settings, UPSERT_FEATURE_STATS, [row])
    db.execute_many(settings, UPSERT_FEATURE_STATS, [(*row[:6], 0.4, "2")])

    assert fetch_one(settings, "SELECT count(*), max(psi) FROM feature_stats") == (1, 0.4)


def test_failed_job_is_recorded(settings):
    with pytest.raises(RuntimeError), db.track_run(settings, "predict", "2025-03-20"):
        raise RuntimeError("hỏng rồi")

    assert fetch_one(settings, "SELECT status, error FROM pipeline_runs") == ("failed", "hỏng rồi")


def test_api_reads_from_database(settings):
    db.execute_many(settings, UPSERT_PREDICTIONS, [(1, HOUR, 10.0, 8.0, "3")])

    with TestClient(create_app(settings)) as client:
        response = client.get(
            "/predictions?zone_id=1&start=2025-03-20T00:00:00&end=2025-03-21T00:00:00"
        )
        ready = client.get("/ready")

    assert ready.status_code == 200
    assert response.json()["predictions"][0]["model_version"] == "3"
