# Image chính thức của MLflow không có driver PostgreSQL nên tự build
FROM python:3.11-slim

# Cùng phiên bản với thư viện mlflow trong uv.lock
RUN pip install --no-cache-dir mlflow==3.18.0 psycopg2-binary==2.9.11

RUN useradd --create-home --uid 1000 app && mkdir /mlartifacts && chown app /mlartifacts
USER app

ENV MLFLOW_DISABLE_TELEMETRY=true
EXPOSE 5000
