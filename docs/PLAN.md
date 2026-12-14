# Kế hoạch thực hiện: ML pipeline dự báo nhu cầu gọi xe

Kiến trúc: [ml-system.png](architecture/ml-system.png)

Trọng tâm: **serving, deployment, monitoring**. Phần dữ liệu và model làm đủ dùng, đơn giản.

## 0. Quy tắc viết code

- [ ] Mỗi file làm một việc, mỗi hàm ngắn và có tên nói rõ nó làm gì.
- [ ] Ưu tiên hàm thuần. Chỉ dùng class khi thư viện bắt buộc (ví dụ Pydantic).
- [ ] Có type hint. Docstring ngắn giải thích **vì sao**, không lặp lại code.
- [ ] Cấu hình nằm một chỗ (`config.py` đọc từ biến môi trường). Không hard-code đường dẫn, mật khẩu.
- [ ] File DAG của Airflow chỉ gọi hàm trong `src/`, không chứa logic.
- [ ] Câu SQL dài để trong file `.sql`.
- [ ] Dùng `logging`, không dùng `print`.
- [ ] Mỗi mốc xong thì tự giải thích lại được từng file mà không cần mở code.

### Cấu trúc thư mục đề xuất

```
├── src/ride_demand/
│   ├── config.py
│   ├── data/          # tải dữ liệu, kiểm tra chất lượng
│   ├── features/      # SQL gộp và tạo feature
│   ├── training/      # train, đánh giá, cổng chất lượng
│   ├── batch/         # dự báo batch, nạp số thực tế
│   ├── serving/       # FastAPI
│   └── monitoring/    # tính WAPE, webhook train lại
├── dags/
├── tests/
├── docker/            # Dockerfile của từng service
├── monitoring/        # cấu hình Prometheus, Grafana
├── scripts/           # deploy.sh, rollback.sh, smoke_test.sh
├── docs/              # kiến trúc, quyết định, runbook
├── .github/workflows/
├── docker-compose.yml
├── Makefile
└── pyproject.toml
```

### Trạng thái

- Giai đoạn 1 đã chạy thật trên máy bằng Docker ngày 2026-12-07, theo [verify.md](verify.md).
- `[x]`: xong và đã kiểm tra. `[ ]`: chưa làm hoặc chưa kiểm tra được (có ghi chú).
- Trên GitHub (ngày 2026-12-14, PR #2): `check`, `integration`, `dags` xanh ngay lần đầu. Job
  `publish` đẩy được 3 image lên GHCR nhưng phải chạy lại 3 lần: hai lần đầu registry báo
  `denied`, chưa rõ nguyên nhân.
- Chưa kiểm tra: kéo image từ GHCR khi deploy (chưa biết package đang riêng tư hay công khai),
  link công khai qua Cloudflare, khôi phục file model thật từ backup.
- Theo dõi feature được thêm ngày 2026-12-08, chạy thật trên máy và trong DAG (`airflow dags test`).
- Cảnh báo đã thấy nổ thật: `api-down`, `model-degraded`, `feature-drift`, `pipeline-failed`. Còn
  lại (`api-latency`, `api-errors`, `forecast-stale`) mới xác nhận là Grafana đánh giá được.
- Bốn dashboard đã xem bằng mắt qua ảnh chụp.

### Quản lý phiên bản

- Mỗi mốc một nhánh `phase/...`, mở pull request, CI xanh rồi mới gộp vào `main`.
- Gộp xong thì gắn tag (`m0`, `m1`, ...) để quay lại được từng mốc.

## 1. Quyết định cần chốt trước khi code

Cột "Đề xuất" là mặc định, sửa nếu bạn muốn khác.

| # | Vấn đề | Đề xuất | Lý do |
|---|--------|---------|-------|
| D1 | Dữ liệu TLC công bố trễ khoảng 2 tháng, không có "hôm nay" | Dùng **ngày giả lập**: mọi job nhận tham số `run_date` | Chạy lại được, demo được, test được |
| D2 | Khoảng dữ liệu | 2025-01 đến 2025-12 để train, 2026-01 đến 2026-03 để phát lại | Đủ một chu kỳ năm. Bắt đầu thử với 2 tháng cho nhẹ |
| D3 | Định nghĩa nhu cầu | Số cuốc theo `pickup_datetime` × `PULocationID` × giờ | Đơn giản. Hạn chế: không đếm được yêu cầu không có xe nhận |
| D4 | Dự báo 24 giờ tới | Chỉ dùng lag từ 24 giờ trở lên (24, 48, 168) và rolling tính đến t-24 | Tránh data leakage |
| D5 | Baseline | Cùng giờ tuần trước (lag 168) | Dễ giải thích, khó thắng vừa đủ |
| D6 | Metric chính | WAPE = Σ\|thực − dự báo\| / Σ thực | Không bị lỗi chia cho 0 ở khu vực vắng |
| D7 | Múi giờ | Giữ giờ New York, ghi rõ cách xử lý ngày đổi giờ (DST) | Có ngày thiếu 1 giờ, có ngày lặp 1 giờ |
| D8 | Grafana gọi Airflow | Thêm một **webhook nhỏ** ở giữa: nhận alert, lấy token, gọi Airflow | API Airflow 3 cần JWT lấy từ `/auth/token`, Grafana không tự làm bước này |
| D9 | Airflow | Airflow 3, LocalExecutor | Không cần Celery, Redis, worker riêng |
| D10 | Python | 3.11, quản lý bằng `uv` | Máy đang có 3.10, `uv` cài thêm bản khác được |
| D11 | Nơi deploy | Máy cá nhân, mở link demo bằng Cloudflare Quick Tunnel | Không tốn phí. Hạn chế: chỉ chạy khi máy bật, link đổi mỗi lần khởi động tunnel |

## Giai đoạn 1: Batch

### M0. Nền móng

- [x] `git init`, tạo repo GitHub, thêm `.gitignore` (bỏ `data/`, `.env`, artifact)
- [x] `pyproject.toml`, khóa phiên bản thư viện bằng `uv.lock`
- [x] Cài `ruff` và `pytest`, thêm `pre-commit`
- [x] `Makefile`: `make lint`, `make test`, `make up`, `make down`
- [x] `.env.example`
- [x] `docker-compose.yml` ban đầu chỉ có PostgreSQL
- [x] CI đầu tiên: mỗi lần push chạy lint và test
- [ ] Xem lại `.wslconfig`: máy đang cho WSL2 gần 12 GB, cân nhắc giảm còn khoảng 8 GB

**Xong khi:** push lên GitHub thấy CI xanh.

### M1. Dữ liệu và feature

- [x] Script tải Parquet theo tháng (đã có file thì bỏ qua)
- [x] Tải bảng tra cứu taxi zone
- [x] EDA ngắn: [eda.md](eda.md)
- [x] Great Expectations cho dữ liệu thô: đủ cột, đúng kiểu, thời gian nằm trong tháng, zone hợp lệ, số dòng tối thiểu
- [x] Thử trước trên một tháng: chỉ đọc các cột cần thiết để không tràn RAM
- [x] DuckDB: gộp zone × giờ, bỏ zone 264 và 265 (không xác định), điền 0 cho giờ không có cuốc
- [x] Tạo feature: giờ, thứ, tháng, cuối tuần, ngày lễ, zone, lag, rolling
- [x] Great Expectations cho bảng đã gộp: không trùng khóa, đủ lưới zone × giờ, số cuốc ≥ 0
- [x] Kiểm tra lỗi thì pipeline dừng (exit code khác 0)
- [x] Unit test feature với dữ liệu giả nhỏ, có test chống leakage

**Xong khi:** một lệnh sinh ra bảng feature Parquet từ file thô.

### M2. Train và registry

- [x] Chia train, validation, test **theo thời gian**, không xáo trộn
- [x] Tính WAPE của baseline
- [x] Train LightGBM, tham số để trong config, chưa cần tuning phức tạp
- [x] Thêm MLflow server vào Compose (metadata ở Postgres, artifact ở volume)
- [x] Log tham số, metric, model, khoảng dữ liệu, git SHA
- [x] Cổng chất lượng: thắng baseline **và** champion trên cùng tập test
- [x] Xử lý lần đầu chưa có champion
- [x] Đạt cổng thì đăng ký version mới và gắn alias `champion`
- [x] Unit test cho hàm WAPE và hàm cổng chất lượng

**Xong khi:** MLflow UI có model gắn `champion`, model kém hơn bị từ chối.

### M3. Dự báo batch và PostgreSQL

- [x] Thiết kế bảng: `predictions`, `actuals`, `pipeline_runs`
- [x] Job nạp model champion, dự báo 24 giờ tiếp theo cho mọi zone
- [x] Mỗi dòng dự báo lưu `model_version` và `created_at`
- [x] Job nạp số thực tế của ngày đã qua
- [x] Ghi kiểu upsert: chạy lại cùng `run_date` không bị trùng
- [x] Ghi trạng thái, thời gian chạy, số dòng vào `pipeline_runs`

**Xong khi:** chạy hai lần cùng một ngày, số dòng không đổi.

### M4. Serving (trọng tâm)

- [x] `GET /health` (tiến trình còn sống)
- [x] `GET /ready` (kết nối được database)
- [x] `GET /predictions?zone_id=&start=&end=`
- [x] `GET /zones`
- [x] `GET /metrics` cho Prometheus
- [x] Pydantic cho request và response, có ví dụ trong Swagger
- [x] Mã lỗi rõ ràng: 422 sai tham số, 404 không có dự báo, 503 mất database
- [x] Connection pool và timeout cho database
- [x] Log có `request_id`, thời gian xử lý, status code
- [x] Response kèm `model_version` và thời điểm tạo dự báo
- [x] Test API bằng `TestClient`, cả trường hợp lỗi
- [x] Dockerfile multi-stage, chạy bằng user không phải root, có HEALTHCHECK
- [x] Load test bằng Locust: [loadtest.md](loadtest.md)

**Xong khi:** API chạy trong container, có số đo hiệu năng.

### M5. Điều phối bằng Airflow

- [x] Thêm Airflow vào Compose
- [x] DAG hằng đêm: ingest → kiểm tra thô → gộp và feature → kiểm tra → nạp số thực tế → dự báo batch
- [x] DAG train: train → cổng chất lượng → đăng ký
- [x] Retry, timeout, giới hạn một lần chạy đồng thời
- [x] Báo khi task lỗi: bảng `pipeline_runs` và alert `pipeline-failed` thay cho callback
- [x] Backfill được nhiều ngày giả lập
- [x] Test DAG import không lỗi trong CI

**Xong khi:** backfill 14 ngày chạy trọn, cố tình làm hỏng dữ liệu thì DAG dừng đúng chỗ.

### M6. Monitoring (trọng tâm)

Bốn lớp cần theo dõi:

| Lớp | Đo gì | Nguồn |
|-----|-------|-------|
| Service | request/giây, tỉ lệ lỗi, p95 latency, up/down | Prometheus |
| Pipeline | lần chạy cuối, trạng thái, thời gian chạy, độ mới của dự báo | PostgreSQL |
| Model | WAPE theo ngày so với baseline, bias, WAPE theo zone, giờ, quận, model version | PostgreSQL |
| Data và feature | drift (PSI), trung bình, tỉ lệ 0 và thiếu, khối lượng dữ liệu | PostgreSQL |

- [x] Gắn metric vào FastAPI bằng `prometheus-client`
- [x] Cấu hình Prometheus scrape API
- [x] SQL view ghép `predictions` với `actuals`
- [x] Grafana provisioning bằng file (datasource, dashboard, alert), không bấm tay
- [x] Dashboard "Service", "Pipeline", "Model", "Data & Feature"
- [x] Theo dõi feature sau mỗi lần dự báo: PSI so với dữ liệu train, ghi vào `feature_stats`
- [x] Alert `feature-drift`, đã diễn tập bằng bản sao dữ liệu cố tình làm hỏng
- [x] Alert: API down, p95 cao, tỉ lệ lỗi cao, thiếu dự báo cho ngày chạy
- [x] Alert: WAPE model kém hơn baseline nhiều ngày liên tiếp
- [x] Webhook train lại (D8): có secret, bỏ qua nếu đang train, có thời gian chờ giữa hai lần
- [x] Runbook `docs/runbook.md`: mỗi alert ghi cách kiểm tra và cách xử lý
- [x] Kịch bản diễn tập: tắt API, bơm dữ liệu lệch, xem alert nổ và train lại

**Xong khi:** diễn tập được vòng "sai số tăng → alert → train lại → cổng chất lượng".

### M7. CI/CD, deploy và rollback (trọng tâm)

- [x] CI cho pull request: lint, unit test, test DAG, build image
- [x] Integration test trong CI: dựng Compose tối thiểu rồi gọi API
- [x] Merge vào `main` thì push image lên GHCR, tag bằng git SHA _(lần đầu phải chạy lại 3 lần vì `denied`)_
- [x] Prod chạy từ image đã build: dùng chung `docker-compose.yml`, tách bằng project `ride-demand-prod` và `.env.prod` (không cần file prod riêng)
- [x] Tách môi trường "prod" khỏi "dev" (không bật cả hai cùng lúc vì thiếu RAM)
- [x] Chọn cách deploy: kéo image về bằng `scripts/deploy.sh`, không cài self-hosted runner vì repo public
- [ ] Thêm `cloudflared` vào Compose (profile `demo`), chỉ trỏ tới API _(đã viết, chưa mở thử link công khai)_
- [x] Airflow, MLflow, Grafana, database chỉ nghe trên `127.0.0.1`
- [x] Secret để trong `.env` trên máy và GitHub Secrets
- [x] Healthcheck, `restart: unless-stopped`, volume bền, giới hạn tài nguyên
- [x] `scripts/deploy.sh`: pull → migrate database → up → smoke test
- [x] Smoke test lỗi thì tự quay về image trước
- [x] `scripts/rollback.sh <sha>` cho **code**
- [x] Script chuyển alias `champion` về version cũ cho **model**
- [x] Viết rõ: rollback model xong thì phải chạy lại dự báo batch
- [x] Backup và thử restore PostgreSQL

**Xong khi:** deploy một bản cố tình lỗi, hệ thống tự quay về bản trước.

### M8. Tài liệu và demo

- [x] README: bài toán, kiến trúc, cách chạy trong vài lệnh
- [x] `docs/decisions.md`: các quyết định ở mục 1 và lý do
- [x] Ảnh chụp dashboard trong `docs/images/`, kết quả load test trong [loadtest.md](loadtest.md)
- [x] Kịch bản demo 10 phút
- [x] Mục "Hạn chế và hướng phát triển"

## Giai đoạn 2: Realtime

Chỉ bắt đầu khi giai đoạn 1 đã deploy ổn định.

### M9. Streaming

- [ ] Thêm Redpanda và Redis vào Compose
- [ ] Replayer: phát lại cuốc theo thứ tự thời gian, chỉnh được tốc độ
- [ ] Schema message rõ ràng, kiểm tra khi nhận
- [ ] Consumer đếm cửa sổ 15 phút theo **thời gian sự kiện**
- [ ] Xử lý message đến trễ, message trùng, restart giữa chừng
- [ ] Ghi Redis có TTL

### M10. Online serving

- [ ] Feature và model 15 phút (batch và online dùng chung định nghĩa feature)
- [ ] `POST /predict/online`: lấy feature từ Redis, dự báo bằng champion
- [ ] Nạp model khi khởi động, có cách nạp lại khi champion đổi
- [ ] Fallback khi thiếu feature hoặc Redis lỗi, ghi rõ trong response
- [ ] Test so sánh feature online và offline (training-serving skew)
- [ ] Metric: consumer lag, độ trễ inference, tỉ lệ fallback, tuổi của feature
- [ ] Alert và runbook cho các metric trên
- [ ] Load test endpoint online

## Mở rộng để học: Kubernetes

Chỉ phần serving, chạy bằng `kind` trên máy. Hướng dẫn: [k8s/README.md](../k8s/README.md).

- [x] Deployment, Service, ConfigMap, Secret cho API
- [x] Liveness, readiness, requests/limits
- [x] Job migrate
- [x] Rolling update không rớt request, rollback khi bản mới lỗi
- [ ] HPA (cần metrics-server)

## Rủi ro chính

| Rủi ro | Cách giảm |
|--------|-----------|
| RAM không đủ khi chạy toàn bộ stack | Dùng Compose profiles: `core`, `orchestration`, `monitoring`, `streaming` |
| Dữ liệu mỗi tháng rất lớn | DuckDB đọc trực tiếp Parquet, chỉ lấy cột cần dùng |
| Cài đặt Airflow tốn thời gian | Viết logic thành hàm chạy được từ dòng lệnh trước, gắn Airflow sau |
| Train lại không làm sai số giảm | Cổng chất lượng giữ champion cũ, runbook ghi bước điều tra |
| Sa đà vào tuning model | Thắng baseline là đủ, chuyển sang serving |

## Câu hỏi phỏng vấn nên trả lời được

- Vì sao chia dữ liệu theo thời gian? Chống leakage thế nào?
- Vì sao dùng batch trước, khi nào mới cần online?
- Pipeline chạy lại hai lần thì sao (idempotency)?
- Model mới được đưa vào production thế nào? Rollback ra sao?
- API còn sống nhưng dự báo sai thì phát hiện bằng cách nào?
- Data drift khác model degradation chỗ nào?
- Training-serving skew là gì, dự án phòng tránh ra sao?
- Nếu traffic tăng 100 lần thì đổi gì?
