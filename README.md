# hand-on-machine-learning-system

ML system dự báo nhu cầu gọi xe theo khu vực và giờ, dùng dữ liệu NYC TLC High Volume FHV.
Trọng tâm là serving, deployment và monitoring.

![Kiến trúc dự kiến](docs/architecture/ml-system.png)

Sơ đồ trên là đích đến. Tiến độ hiện tại và checklist nằm ở [docs/PLAN.md](docs/PLAN.md).

## Chạy trên máy

Cần có: [uv](https://docs.astral.sh/uv/), Docker, make.

```bash
cp .env.example .env   # rồi đổi mật khẩu
make install           # cài thư viện và git hook
make test
make lint
make up                # bật PostgreSQL
make down
```

## Cấu trúc

| Đường dẫn | Nội dung |
|-----------|----------|
| `src/ride_demand/` | Code Python của dự án |
| `tests/` | Unit test |
| `docker-compose.yml` | Các service chạy bằng Docker |
| `.github/workflows/` | CI |
| `docs/` | Kiến trúc và kế hoạch |
