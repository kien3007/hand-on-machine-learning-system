"""Test API mà không cần database: thay các hàm truy vấn bằng hàm giả."""

from datetime import datetime

import psycopg
import pytest
from fastapi.testclient import TestClient

from ride_demand.config import Settings
from ride_demand.serving import queries
from ride_demand.serving.app import create_app

QUERY = "/predictions?zone_id=132&start=2025-03-20T00:00:00&end=2025-03-21T00:00:00"
ROW = {
    "target_hour": datetime(2025, 3, 20, 8),
    "predicted_demand": 41.5,
    "model_version": "2",
    "created_at": datetime(2025, 3, 19, 1),
}


@pytest.fixture
def client():
    settings = Settings(_env_file=None, postgres_password="x", postgres_port=1)
    with TestClient(create_app(settings)) as test_client:
        yield test_client


def fake_predictions(rows):
    return lambda pool, zone_id, start, end: rows


def test_health_does_not_need_database(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_returns_predictions(client, monkeypatch):
    monkeypatch.setattr(queries, "fetch_predictions", fake_predictions([ROW]))

    body = client.get(QUERY).json()

    assert body["count"] == 1
    assert body["predictions"][0]["predicted_demand"] == 41.5
    assert body["predictions"][0]["model_version"] == "2"


def test_no_data_is_404(client, monkeypatch):
    monkeypatch.setattr(queries, "fetch_predictions", fake_predictions([]))

    assert client.get(QUERY).status_code == 404


@pytest.mark.parametrize(
    "query",
    [
        "zone_id=999&start=2025-03-20T00:00:00&end=2025-03-21T00:00:00",
        "zone_id=1&start=2025-03-21T00:00:00&end=2025-03-20T00:00:00",
        "zone_id=1&start=2025-01-01T00:00:00&end=2025-03-20T00:00:00",
        "zone_id=1&start=2025-03-20T00:00:00Z&end=2025-03-21T00:00:00Z",
        "zone_id=1&start=hom-qua&end=2025-03-21T00:00:00",
        "zone_id=1",
    ],
)
def test_bad_parameters_are_422(client, query):
    assert client.get(f"/predictions?{query}").status_code == 422


def test_database_down_is_503(client, monkeypatch):
    def broken(*args):
        raise psycopg.OperationalError("mất kết nối")

    monkeypatch.setattr(queries, "ping", broken)

    assert client.get("/ready").status_code == 503


def test_unexpected_error_is_500_with_request_id(client, monkeypatch):
    def broken(*args):
        raise RuntimeError("bug")

    monkeypatch.setattr(queries, "fetch_zones", broken)

    response = client.get("/zones", headers={"X-Request-ID": "abc-123"})

    assert response.status_code == 500
    assert response.json()["request_id"] == "abc-123"


def test_metrics_use_route_template(client):
    client.get("/health")
    client.get("/khong-ton-tai-12345")

    text = client.get("/metrics/").text

    client.get("/metrics/")
    text = client.get("/metrics/").text

    assert 'route="/health"' in text
    assert 'route="/metrics"' in text
    assert 'route="unmatched"' in text
    assert "khong-ton-tai" not in text


def test_metrics_are_hidden_from_the_public_tunnel(client):
    response = client.get("/metrics/", headers={"Cf-Connecting-Ip": "203.0.113.5"})

    assert response.status_code == 404
