.PHONY: install lint format test test-integration build up up-orchestration up-monitoring down logs \
        data train predict loadtest dashboards check-dags demo

PIPELINE = uv run python -m ride_demand.pipeline
MONTHS ?= 2025-01 2025-02 2025-03
DATE ?= 2025-03-20

install:           ## Cài thư viện và git hook
	uv sync
	uv run pre-commit install

lint:              ## Kiểm tra code (giống bước CI)
	uv run ruff check .
	uv run ruff format --check .

format:            ## Tự sửa lỗi định dạng
	uv run ruff check --fix .
	uv run ruff format .

test:              ## Unit test, không cần Docker
	uv run pytest

test-integration:  ## Test với PostgreSQL đang chạy
test-integration: export RUN_INTEGRATION = 1
test-integration:
	uv run pytest tests/integration

build:
	docker compose --profile orchestration build

up:                ## Bật phần lõi: postgres, api, mlflow
	docker compose build api mlflow
	docker compose up -d --wait postgres api mlflow

up-orchestration:  ## Bật thêm Airflow (http://localhost:8080)
	docker compose --profile orchestration build
	docker compose --profile orchestration up -d

up-monitoring:     ## Bật thêm Prometheus, Grafana (http://localhost:3000), webhook
	docker compose build api
	docker compose --profile monitoring up -d

down:              ## Tắt mọi service, dữ liệu trong volume được giữ lại
	docker compose --profile "*" down

logs:
	docker compose --profile "*" logs -f

data:              ## Tải, kiểm tra, gộp, tạo feature: make data MONTHS="2025-01 2025-02"
	$(PIPELINE) prepare --months $(MONTHS)

train:             ## Train và qua cổng chất lượng: make train TRAIN_DATE=2025-03-18
	$(PIPELINE) train $(if $(TRAIN_DATE),--run-date $(TRAIN_DATE))

predict:           ## Nạp số thực tế hôm trước rồi dự báo: make predict DATE=2025-03-20
	$(PIPELINE) load-actuals --run-date $(DATE)
	$(PIPELINE) predict --run-date $(DATE)
	$(PIPELINE) monitor-features --run-date $(DATE)

loadtest:          ## 50 người dùng đồng thời trong 60 giây
	uv run --group loadtest locust -f loadtest/locustfile.py --host http://127.0.0.1:8000 \
		--headless --users 50 --spawn-rate 10 --run-time 60s --only-summary

dashboards:        ## Sinh lại file dashboard và alert của Grafana
	uv run python scripts/build_dashboards.py
	uv run python scripts/build_alerts.py

check-dags:        ## Kiểm tra DAG import được (cần đã build image Airflow)
check-dags: export MSYS_NO_PATHCONV = 1
check-dags:
	docker run --rm -e AIRFLOW__CORE__LOAD_EXAMPLES=false -v "$(CURDIR)/tests/dags:/checks:ro" ride-demand-airflow:local python /checks/check_dags.py

demo:              ## Mở link công khai tới API; xem link trong log
	docker compose --profile demo up -d tunnel
	docker compose --profile demo logs -f tunnel
