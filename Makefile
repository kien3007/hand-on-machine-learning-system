.PHONY: install lint format test up down logs

install:        ## Cài thư viện và git hook
	uv sync
	uv run pre-commit install

lint:           ## Kiểm tra code (giống bước CI)
	uv run ruff check .
	uv run ruff format --check .

format:         ## Tự sửa lỗi định dạng
	uv run ruff check --fix .
	uv run ruff format .

test:
	uv run pytest

up:             ## Bật service và đợi đến khi healthy
	docker compose up -d --wait

down:           ## Tắt service, dữ liệu trong volume được giữ lại
	docker compose down

logs:
	docker compose logs -f
