"""Ứng dụng FastAPI.

Chạy: uvicorn --factory ride_demand.serving.app:create_app
"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from typing import Annotated

import psycopg
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from prometheus_client import make_asgi_app
from psycopg_pool import ConnectionPool, PoolTimeout

from ride_demand.config import Settings
from ride_demand.serving import queries
from ride_demand.serving.observability import APP_INFO, add_request_middleware
from ride_demand.serving.schemas import PredictionList, Status, Zone

logger = logging.getLogger("ride_demand.api")

MAX_RANGE = timedelta(days=31)


def create_pool(settings: Settings) -> ConnectionPool:
    return ConnectionPool(
        settings.database_url,
        min_size=1,
        max_size=10,
        # Chờ tối đa 3 giây để lấy kết nối: thà báo lỗi sớm còn hơn để request treo
        timeout=3,
        kwargs={"connect_timeout": 3, "options": "-c statement_timeout=5000"},
        # Kiểm tra kết nối trước khi dùng, để tự hồi phục sau khi database khởi động lại
        check=ConnectionPool.check_connection,
        open=False,
    )


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    APP_INFO.labels(settings.git_sha).set(1)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.pool = create_pool(settings)
        # wait=False: database chưa sẵn sàng thì API vẫn khởi động, /ready sẽ báo 503
        app.state.pool.open(wait=False)
        yield
        app.state.pool.close()

    app = FastAPI(title="Ride demand forecast API", version=settings.git_sha, lifespan=lifespan)
    add_request_middleware(app)
    app.mount("/metrics", make_asgi_app())

    @app.exception_handler(psycopg.OperationalError)
    @app.exception_handler(PoolTimeout)
    def database_unavailable(request: Request, error: Exception) -> JSONResponse:
        logger.error("Không dùng được database: %s", error)
        return JSONResponse({"detail": "Database không sẵn sàng"}, status_code=503)

    # Các endpoint dùng "def" (không async) vì psycopg ở đây là đồng bộ;
    # FastAPI sẽ chạy chúng trong thread pool.

    @app.get("/health", response_model=Status)
    def health():
        """Tiến trình còn sống. Không kiểm tra database."""
        return {"status": "ok"}

    @app.get("/ready", response_model=Status, responses={503: {}})
    def ready(request: Request):
        """Sẵn sàng phục vụ: truy vấn được database."""
        queries.ping(request.app.state.pool)
        return {"status": "ok"}

    @app.get("/zones", response_model=list[Zone])
    def zones(request: Request):
        return queries.fetch_zones(request.app.state.pool)

    @app.get("/predictions", response_model=PredictionList, responses={404: {}, 503: {}})
    def predictions(
        request: Request,
        zone_id: Annotated[int, Query(ge=1, le=263, examples=[132])],
        start: Annotated[datetime, Query(examples=["2025-03-20T00:00:00"])],
        end: Annotated[datetime, Query(examples=["2025-03-21T00:00:00"])],
    ):
        """Dự báo của một khu vực trong khoảng [start, end)."""
        if start.tzinfo or end.tzinfo:
            raise HTTPException(422, "Thời gian là giờ New York, không kèm múi giờ")
        if not start < end <= start + MAX_RANGE:
            raise HTTPException(422, f"Cần start < end và cách nhau tối đa {MAX_RANGE.days} ngày")

        rows = queries.fetch_predictions(request.app.state.pool, zone_id, start, end)
        if not rows:
            raise HTTPException(404, "Chưa có dự báo cho khu vực và khoảng thời gian này")
        return {"zone_id": zone_id, "count": len(rows), "predictions": rows}

    return app
