# Kịch bản demo khoảng 10 phút

## Chuẩn bị trước buổi demo

```bash
make up && make up-monitoring
make data
# Train dừng trước ngày 18: các ngày dự báo bên dưới là dữ liệu model chưa từng thấy
make train TRAIN_DATE=2025-03-18
for day in 2025-03-18 2025-03-19 2025-03-20; do make predict DATE=$day; done
make predict DATE=2025-03-21   # để nạp số thực tế của ngày 20
```

Mật khẩu Grafana và Airflow nằm trong `.env`.

## Trình bày

1. **Bài toán và kiến trúc** (2 phút): sơ đồ trong README.
2. **Serving** (2 phút): Swagger http://localhost:8000/docs, gọi `/predictions`, gọi sai tham số.
3. **Pipeline và model** (2 phút): MLflow (alias champion, metric, git SHA); DAG trong Airflow.
4. **Monitoring** (2 phút): bốn dashboard Grafana.
5. **Sự cố** (2 phút): chọn một trong hai.
   - Tắt API: `docker compose stop api`, xem cảnh báo `api-down` sau khoảng 2 phút.
   - Model kém đi: chạy SQL dưới đây, xem cảnh báo `model-degraded` và DAG `train_model` được trigger.

## Giả lập model kém đi

Lệnh này làm sai 3 ngày dự báo gần nhất **đã có số thực tế**:

```bash
docker compose exec -T postgres psql -U ride_demand -d ride_demand -c \
"UPDATE predictions SET predicted_demand = predicted_demand * 3
 WHERE date_trunc('day', target_hour) IN (SELECT day FROM daily_accuracy ORDER BY day DESC LIMIT 3);"
```

Khôi phục: chạy lại `make predict` cho 3 ngày đó.

## Mở link công khai

`make demo`, lấy link `https://....trycloudflare.com` trong log. Xong thì tắt:
`docker compose --profile demo stop tunnel`.

Nên quay sẵn video phòng khi mạng hoặc máy trục trặc.
