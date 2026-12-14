FROM apache/airflow:3.4.0-python3.11

USER root
# LightGBM cần thư viện OpenMP
RUN apt-get update \
    && apt-get install --yes --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# Môi trường Python riêng cho pipeline, đúng phiên bản trong uv.lock
COPY --from=ghcr.io/astral-sh/uv:python3.11-bookworm-slim /usr/local/bin/uv /usr/local/bin/uv
WORKDIR /tmp/build
COPY pyproject.toml uv.lock README.md ./
RUN uv venv /opt/pipeline --python "$(command -v python3.11)" \
    && uv export --frozen --no-default-groups --group pipeline --no-emit-project -o requirements.txt \
    && uv pip install --python /opt/pipeline/bin/python -r requirements.txt
COPY src ./src
RUN uv pip install --python /opt/pipeline/bin/python --no-deps . \
    && rm -rf /tmp/build

USER airflow
WORKDIR /opt/airflow
# Tạo sẵn để volume gắn vào đây thuộc về user airflow
RUN mkdir -p /opt/airflow/auth
COPY dags /opt/airflow/dags
ARG GIT_SHA=unknown
ENV GIT_SHA=$GIT_SHA
