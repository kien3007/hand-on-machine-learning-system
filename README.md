# hand-on-machine-learning-system

ML system dự báo nhu cầu gọi xe theo khu vực và giờ, dùng dữ liệu NYC TLC High Volume FHV.
Trọng tâm là serving, deployment và monitoring.

![Kiến trúc](docs/architecture/ml-system.png)

Giai đoạn 1 (batch) đã có code. Giai đoạn 2 (realtime) chưa làm.
Tiến độ chi tiết: [docs/PLAN.md](docs/PLAN.md).

## Chạy trên máy

Cần có: [uv](https://docs.astral.sh/uv/), Docker, make. Chạy lệnh trong Git Bash.

```bash
cp .env.example .env                 # rồi đổi mọi mật khẩu
make install                         # cài thư viện và git hook
make test                            # unit test, không cần Docker

make up                              # postgres, api, mlflow
make data                            # tải khoảng 1,4 GB dữ liệu, kiểm tra, tạo feature
make train TRAIN_DATE=2025-03-18     # train, qua cổng chất lượng
make predict DATE=2025-03-18         # dự báo batch cho một ngày
```

Gọi thử: http://localhost:8000/docs, ví dụ
`/predictions?zone_id=132&start=2025-03-18T00:00:00&end=2025-03-19T00:00:00`

| Thành phần | Địa chỉ | Bật bằng |
|------------|---------|----------|
| API | http://localhost:8000/docs | `make up` |
| MLflow | http://localhost:5000 | `make up` |
| Airflow | http://localhost:8080 | `make up-orchestration` |
| Grafana | http://localhost:3000 | `make up-monitoring` |
| Prometheus | http://localhost:9090 | `make up-monitoring` |

## Luồng dữ liệu

```
TLC parquet → kiểm tra → gộp zone × giờ (DuckDB) → kiểm tra → feature
  → train → cổng chất lượng → MLflow (champion) → dự báo batch → PostgreSQL → FastAPI
  → Prometheus / Grafana → cảnh báo → webhook → Airflow train lại
```

## Monitoring

| Dashboard Grafana | Trả lời câu hỏi |
|---|---|
| [Service](docs/images/dashboard-service.png) | API có sống, nhanh, ít lỗi không? |
| [Pipeline](docs/images/dashboard-pipeline.png) | Job có chạy đúng, đủ, kịp không? |
| [Data & Feature](docs/images/dashboard-features.png) | Đầu vào của model có khác lúc train không? |
| [Model](docs/images/dashboard-model.png) | Dự báo sai bao nhiêu, ở đâu, so với baseline thế nào? |

![Dashboard Data & Feature](docs/images/dashboard-features.png)

## Cấu trúc

| Đường dẫn | Nội dung |
|-----------|----------|
| `src/ride_demand/data/` | Tải dữ liệu, kiểm tra chất lượng |
| `src/ride_demand/features/` | SQL gộp và tạo feature |
| `src/ride_demand/training/` | Train, metric, cổng chất lượng, registry |
| `src/ride_demand/batch/` | Dự báo batch, nạp số thực tế |
| `src/ride_demand/serving/` | FastAPI |
| `src/ride_demand/monitoring/` | Đo drift của feature, webhook train lại |
| `src/ride_demand/pipeline.py` | Dòng lệnh cho từng bước, Airflow gọi vào đây |
| `dags/` | DAG của Airflow |
| `docker/`, `docker-compose.yml` | Image và các service |
| `monitoring/` | Cấu hình Prometheus, Grafana |
| `scripts/` | Deploy, rollback, backup, sinh dashboard |
| `tests/`, `loadtest/` | Test |

## Tài liệu

- [Quyết định thiết kế và hạn chế](docs/decisions.md)
- [Chạy kiểm tra lần đầu](docs/verify.md)
- [Runbook xử lý sự cố](docs/runbook.md)
- [Kịch bản demo](docs/demo.md)
- [Khám phá dữ liệu](docs/eda.md)
- [Chạy API trên Kubernetes (học thêm)](k8s/README.md)
