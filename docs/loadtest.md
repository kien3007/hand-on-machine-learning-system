# Kết quả load test API

Lệnh: `make loadtest` (Locust, 50 người dùng đồng thời, 60 giây, đo ngày 2026-12-07).
Chạy trên máy cá nhân (16 luồng CPU, 14,8 GB RAM), API trong container, 1 tiến trình uvicorn,
bảng `predictions` có 25.248 dòng. Gọi thẳng `127.0.0.1`, không qua tunnel.

| Endpoint | Số request | Lỗi | p50 | p95 | p99 | Lớn nhất |
|----------|-----------:|----:|----:|----:|----:|---------:|
| `/predictions` | 7.968 | 0 | 12 ms | 38 ms | 63 ms | 110 ms |
| `/zones` | 791 | 0 | 13 ms | 39 ms | 61 ms | 91 ms |

Tổng 151 request/giây. Container API dùng khoảng 57 MB RAM (giới hạn 512 MB).

**Cách đọc:** 151 request/giây là do kịch bản đặt (mỗi người dùng nghỉ 0,1–0,5 giây giữa hai lần
gọi), không phải công suất tối đa của API. Muốn tìm giới hạn thì tăng số người dùng đến khi p95
vượt 500 ms (ngưỡng của cảnh báo `api-latency`).
