# Chạy kiểm tra lần đầu (sau khi Docker hoạt động)

Làm theo thứ tự. Mỗi bước có kết quả mong đợi; sai ở đâu thì dừng ở đó.

Bước 1–6 đã chạy qua ngày 2026-12-07 (riêng backup file model chưa thử với model thật).
Bước 7 và 8 chưa làm.

**Lưu ý trên Windows:** nếu terminal đã nạp sẵn biến từ `.env` cũ (VS Code có thể làm việc này),
biến đó đè lên file `.env`. Mở terminal mới, hoặc `unset POSTGRES_HOST MLFLOW_TRACKING_URI`.

## 0. Chuẩn bị

Khởi động lại máy, đóng bớt Chrome và các cửa sổ VS Code không cần, mở Docker Desktop.

```bash
docker info          # phải chạy được, không báo lỗi
```

Script tạo database `mlflow` và `airflow` chỉ chạy khi volume PostgreSQL còn trống. Nếu bạn có
volume cũ từ trước khi có script này thì phải xóa nó (mất dữ liệu trong đó).

## 1. Phần lõi

```bash
make up                                         # postgres, api, mlflow đều healthy
bash scripts/smoke_test.sh local                # mọi dòng đều OK
make test-integration                           # 5 test qua
make train TRAIN_DATE=2025-03-18                # có model version 1, gắn champion
```

## 2. Dự báo batch

```bash
for day in 2025-03-18 2025-03-19 2025-03-20 2025-03-21; do make predict DATE=$day; done
make predict DATE=2025-03-20                    # chạy lại: số dòng không đổi
docker compose exec -T postgres psql -U ride_demand -d ride_demand \
  -c "select count(*) from predictions" -c "select * from daily_accuracy order by day"
make loadtest                                   # ghi p50, p95, req/s vào docs/loadtest.md
```

## 3. Monitoring

```bash
make up-monitoring
```

- Prometheus http://localhost:9090/targets: target `api` ở trạng thái UP.
- Grafana http://localhost:3000 (user `admin`): 4 dashboard có số liệu, 7 alert rule không báo lỗi.
- `docker compose stop api`, đợi khoảng 2 phút: `api-down` chuyển Firing. Bật lại bằng
  `docker compose up -d api`.

## 4. Airflow

Cần khá nhiều RAM; tắt Prometheus và Grafana nếu máy chậm.

```bash
make up-orchestration
make check-dags
```

- Mở http://localhost:8080 (user `admin`), bật DAG `nightly_forecast`. Airflow có thể tạo ngay một
  lần chạy cho ngày thật hôm nay; lần đó lỗi vì chưa có dữ liệu là bình thường.
- Backfill 14 ngày giả lập, mỗi lần một ngày:

```bash
docker compose exec airflow-scheduler airflow backfill create \
  --dag-id nightly_forecast --from-date 2025-03-02 --to-date 2025-03-15 --max-active-runs 1
```

- Trigger tay DAG `train_model`, xem log cổng chất lượng.

## 5. Vòng train lại tự động

Bật cả monitoring và orchestration, làm theo mục "Giả lập model kém đi" trong
[demo.md](demo.md). Mong đợi: alert `model-degraded` nổ, `docker compose logs webhook` có dòng
đã trigger, DAG `train_model` chạy.

## 6. Deploy và rollback trên máy

Thử không cần GitHub: build image với tag tự đặt.

```bash
cp .env .env.prod                               # rồi thêm COMPOSE_PROFILES=monitoring
docker compose --profile "*" down               # tắt dev vì dùng chung cổng
for tag in v1 v2; do
  docker build -f docker/api/Dockerfile --build-arg GIT_SHA=$tag -t local-api:$tag .
  docker build -t local-mlflow:$tag docker/mlflow
done
SKIP_PULL=1 REGISTRY=local bash scripts/deploy.sh v1
SKIP_PULL=1 REGISTRY=local bash scripts/deploy.sh v2
# bản cố tình lỗi: tag v3 nhưng bên trong báo phiên bản khác nên smoke test trượt
docker tag local-api:v1 local-api:v3 && docker tag local-mlflow:v1 local-mlflow:v3
SKIP_PULL=1 REGISTRY=local bash scripts/deploy.sh v3     # phải tự quay về v2
bash scripts/backup.sh
```

## 7. Link công khai

`make demo`, mở link trong log, thử `/docs`. `/metrics/` qua link này phải trả 404.

## 8. Trên GitHub

Đã làm ngày 2026-12-14 (PR #2): `check`, `integration`, `dags` xanh; sau khi merge, job `publish`
đẩy 3 image lên GHCR sau 3 lần chạy (hai lần đầu registry báo `denied`, chưa rõ nguyên nhân).

Chưa làm: vào trang Packages của repo xem 3 image là riêng tư hay công khai, rồi thử
`scripts/deploy.sh <git-sha>` kéo image thật về. Nếu package riêng tư thì phải
`docker login ghcr.io` bằng token có quyền `read:packages` trước.
