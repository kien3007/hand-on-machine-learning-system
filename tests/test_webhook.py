from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient

from ride_demand.config import WebhookSettings
from ride_demand.monitoring import webhook

NOW = datetime(2026, 1, 10, 12, 0, tzinfo=UTC)
DAY = timedelta(hours=24)
AUTH = {"Authorization": "Bearer s3cret"}


def run(state: str, hours_ago: int) -> dict:
    return {"state": state, "run_after": (NOW - timedelta(hours=hours_ago)).isoformat()}


@pytest.mark.parametrize(
    ("runs", "allowed"),
    [
        ([], True),
        ([run("success", 48)], True),
        ([run("running", 48)], False),
        ([run("queued", 0)], False),
        ([run("success", 2)], False),  # còn trong thời gian chờ
        ([run("failed", 2)], False),  # vừa lỗi cũng chờ, tránh lặp liên tục
    ],
)
def test_skip_reason(runs, allowed):
    assert (webhook.skip_reason(runs, NOW, DAY) is None) is allowed


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(webhook, "trigger_training", lambda settings: "triggered: test")
    settings = WebhookSettings(_env_file=None, airflow_password="x", webhook_secret="s3cret")
    return TestClient(webhook.create_app(settings))


def test_rejects_wrong_secret(client):
    response = client.post(
        "/retrain", json={"status": "firing"}, headers={"Authorization": "Bearer sai"}
    )

    assert response.status_code == 401


def test_firing_alert_triggers_training(client):
    response = client.post("/retrain", json={"status": "firing"}, headers=AUTH)

    assert response.json() == {"result": "triggered: test"}


def test_resolved_alert_is_ignored(client):
    response = client.post("/retrain", json={"status": "resolved"}, headers=AUTH)

    assert response.json() == {"result": "ignored"}


def test_notify_logs_each_alert(client, caplog):
    body = {
        "status": "firing",
        "alerts": [{"status": "firing", "labels": {"alertname": "API down"}}],
    }

    response = client.post("/notify", json=body, headers=AUTH)

    assert response.status_code == 200
    assert "API down" in caplog.text


def test_notify_requires_secret(client):
    assert client.post("/notify", json={"status": "firing"}).status_code == 401


def fake_airflow(monkeypatch, existing_runs: list[dict]) -> list[str]:
    """Thay tầng HTTP bằng Airflow giả, còn code gọi Airflow chạy thật. Trả về các lệnh đã gọi."""
    calls: list[str] = []

    def handle(request: httpx.Request) -> httpx.Response:
        calls.append(f"{request.method} {request.url.path}")
        if request.url.path == "/auth/token":
            return httpx.Response(201, json={"access_token": "token-1"})
        assert request.headers["Authorization"] == "Bearer token-1"
        if request.method == "GET":
            return httpx.Response(200, json={"dag_runs": existing_runs})
        return httpx.Response(200, json={"dag_run_id": "manual_1"})

    real_client = httpx.Client
    monkeypatch.setattr(
        webhook.httpx,
        "Client",
        lambda **kwargs: real_client(transport=httpx.MockTransport(handle), **kwargs),
    )
    return calls


def webhook_settings() -> WebhookSettings:
    return WebhookSettings(_env_file=None, airflow_password="x", webhook_secret="s3cret")


def test_trigger_logs_in_then_creates_a_run(monkeypatch):
    calls = fake_airflow(monkeypatch, existing_runs=[])

    assert webhook.trigger_training(webhook_settings()) == "triggered: manual_1"
    assert calls == [
        "POST /auth/token",
        "GET /api/v2/dags/train_model/dagRuns",
        "POST /api/v2/dags/train_model/dagRuns",
    ]


def test_trigger_does_nothing_while_training_is_running(monkeypatch):
    calls = fake_airflow(monkeypatch, existing_runs=[{"state": "running", "run_after": "x"}])

    assert webhook.trigger_training(webhook_settings()).startswith("skipped")
    assert "POST /api/v2/dags/train_model/dagRuns" not in calls
