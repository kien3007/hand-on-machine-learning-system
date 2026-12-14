"""Log và metric cho mỗi request."""

import logging
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from prometheus_client import Counter, Gauge, Histogram

logger = logging.getLogger("ride_demand.api")

REQUESTS = Counter("http_requests_total", "Số request", ["method", "route", "status"])
LATENCY = Histogram(
    "http_request_duration_seconds",
    "Thời gian xử lý request",
    ["route"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5),
)
APP_INFO = Gauge("app_info", "Phiên bản đang chạy", ["git_sha"])


def route_template(request: Request) -> str:
    """Lấy mẫu đường dẫn đã khai báo, không lấy URL thật.

    URL thật do người gọi quyết định: dùng nó làm label sẽ sinh vô số chuỗi metric.
    """
    # /metrics được gắn bằng app.mount nên không có "route"
    if request.url.path.startswith("/metrics"):
        return "/metrics"
    route = request.scope.get("route")
    return getattr(route, "path", "unmatched")


def add_request_middleware(app: FastAPI) -> None:
    @app.middleware("http")
    async def observe(request: Request, call_next):
        # Giữ request_id của người gọi nếu có, để lần theo một request qua nhiều hệ thống
        request_id = request.headers.get("X-Request-ID", uuid.uuid4().hex)[:64]
        started = time.perf_counter()
        try:
            # Cloudflare gắn header này cho request đi qua tunnel công khai.
            # Metric chỉ dành cho Prometheus trong mạng nội bộ.
            if request.url.path.startswith("/metrics") and "cf-connecting-ip" in request.headers:
                response = JSONResponse({"detail": "Not Found"}, status_code=404)
            else:
                response = await call_next(request)
        except Exception:
            logger.exception("request_id=%s lỗi không mong đợi", request_id)
            response = JSONResponse(
                {"detail": "Lỗi hệ thống", "request_id": request_id}, status_code=500
            )

        duration = time.perf_counter() - started
        route = route_template(request)
        REQUESTS.labels(request.method, route, str(response.status_code)).inc()
        LATENCY.labels(route).observe(duration)
        response.headers["X-Request-ID"] = request_id

        # Không log các endpoint được máy gọi liên tục, để log đỡ nhiễu
        if route not in ("/health", "/metrics"):
            logger.info(
                "request_id=%s method=%s path=%s status=%d duration_ms=%.1f",
                request_id,
                request.method,
                request.url.path,
                response.status_code,
                duration * 1000,
            )
        return response
