# Build nhiều tầng: tầng build có uv, image cuối chỉ có Python và thư viện của API.

FROM ghcr.io/astral-sh/uv:python3.11-bookworm-slim AS build
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=0
# Copy file khai báo thư viện trước: sửa code không làm cài lại toàn bộ thư viện
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-default-groups --group api --no-install-project
COPY src ./src
RUN uv sync --frozen --no-default-groups --group api --no-editable

FROM python:3.11-slim-bookworm
# Không chạy bằng root
RUN useradd --create-home --uid 1000 app
COPY --from=build /app/.venv /app/.venv
ARG GIT_SHA=unknown
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1 GIT_SHA=$GIT_SHA
USER app
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8000/health', timeout=2)"]
# --no-access-log: đã có log riêng kèm request_id
CMD ["uvicorn", "--factory", "ride_demand.serving.app:create_app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
