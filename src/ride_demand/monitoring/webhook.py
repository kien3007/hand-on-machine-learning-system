"""Nhận cảnh báo từ Grafana.

- /notify: ghi mọi cảnh báo thường vào log.
- /retrain: cảnh báo "model kém đi" thì trigger DAG train_model.

Cần service này vì API của Airflow 3 đòi token ngắn hạn lấy từ /auth/token,
còn Grafana chỉ gửi được một header cố định.

Hai chốt chặn để cảnh báo lặp lại không làm train liên tục:
đang có lần train thì bỏ qua, và hai lần train phải cách nhau một khoảng chờ.

Chạy: uvicorn --factory ride_demand.monitoring.webhook:create_app
"""

import logging
import secrets
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import Annotated

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel

from ride_demand.config import WebhookSettings

logger = logging.getLogger("ride_demand.webhook")

DAG_ID = "train_model"
ACTIVE_STATES = {"queued", "running"}


class AlertItem(BaseModel):
    status: str = ""
    labels: dict[str, str] = {}


class Alert(BaseModel):
    """Chỉ khai báo phần cần dùng trong nội dung Grafana gửi sang."""

    status: str
    alerts: list[AlertItem] = []


@contextmanager
def airflow_client(settings: WebhookSettings) -> Iterator[httpx.Client]:
    """Đăng nhập lấy token, cho dùng client đã gắn token, rồi tự đóng."""
    with httpx.Client(base_url=settings.airflow_url, timeout=15) as client:
        response = client.post(
            "/auth/token",
            json={
                "username": settings.airflow_username,
                "password": settings.airflow_password.get_secret_value(),
            },
        )
        response.raise_for_status()
        client.headers["Authorization"] = f"Bearer {response.json()['access_token']}"
        yield client


def skip_reason(runs: list[dict], now: datetime, cooldown: timedelta) -> str | None:
    """Trả về lý do không nên train lúc này, hoặc None nếu được train."""
    if any(run["state"] in ACTIVE_STATES for run in runs):
        return "đang có lần train chưa xong"
    for run in runs:
        if now - datetime.fromisoformat(run["run_after"]) < cooldown:
            return "vừa train gần đây, chưa hết thời gian chờ"
    return None


def trigger_training(settings: WebhookSettings) -> str:
    with airflow_client(settings) as client:
        response = client.get(
            f"/api/v2/dags/{DAG_ID}/dagRuns", params={"order_by": "-run_after", "limit": 10}
        )
        response.raise_for_status()
        reason = skip_reason(
            response.json()["dag_runs"],
            datetime.now(UTC),
            timedelta(hours=settings.retrain_cooldown_hours),
        )
        if reason:
            logger.info("Bỏ qua: %s", reason)
            return f"skipped: {reason}"

        response = client.post(
            f"/api/v2/dags/{DAG_ID}/dagRuns",
            json={"logical_date": None, "note": "Trigger bởi cảnh báo Grafana"},
        )
        response.raise_for_status()
        run_id = response.json()["dag_run_id"]
        logger.info("Đã trigger %s: %s", DAG_ID, run_id)
        return f"triggered: {run_id}"


def create_app(settings: WebhookSettings | None = None) -> FastAPI:
    settings = settings or WebhookSettings()
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    app = FastAPI(title="Retrain webhook")
    expected = f"Bearer {settings.webhook_secret.get_secret_value()}"

    def check_secret(authorization: Annotated[str, Header()] = "") -> None:
        # compare_digest: so sánh không lộ thông tin qua thời gian xử lý
        if not secrets.compare_digest(authorization.encode(), expected.encode()):
            raise HTTPException(401, "Sai secret")

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.post("/notify", dependencies=[Depends(check_secret)])
    def notify(alert: Alert):
        for item in alert.alerts:
            logger.warning("Cảnh báo [%s] %s", item.status, item.labels.get("alertname", "?"))
        return {"result": "logged"}

    @app.post("/retrain", dependencies=[Depends(check_secret)])
    def retrain(alert: Alert):
        # Grafana cũng gửi thông báo khi cảnh báo đã hết ("resolved")
        if alert.status != "firing":
            return {"result": "ignored"}
        try:
            return {"result": trigger_training(settings)}
        except httpx.HTTPError as error:
            logger.error("Không gọi được Airflow: %s", error)
            # Trả lỗi để Grafana gửi lại sau
            raise HTTPException(502, "Không gọi được Airflow") from error

    return app
