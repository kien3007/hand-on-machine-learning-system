# Chạy API trên Kubernetes (phần học thêm)

Chỉ API chạy trong cluster. Postgres vẫn chạy bằng Docker Compose, và Compose vẫn là cách chạy
chính của dự án.

```
máy bạn
├── Docker Compose:  postgres  ◄──────────┐
└── cluster kind:    Service "api" → 2 pod API
```

| File | Là gì | Nói ngắn gọn |
|---|---|---|
| `configmap.yaml` | ConfigMap | Cấu hình không bí mật |
| `deployment.yaml` | Deployment | Giữ 2 pod API chạy, thay từng pod khi đổi phiên bản |
| `service.yaml` | Service | Một địa chỉ cố định trong cluster, chia kết nối cho các pod |
| `service-loadbalancer.yaml` | Service (tùy chọn) | Mở API ra `localhost:18000` và mạng Wi-Fi |
| `migrate-job.yaml` | Job | Tạo bảng một lần trước khi API lên |
| (tạo bằng lệnh) | Secret | Mật khẩu database, không ghi vào file vì repo public |

## Chuẩn bị

Cần Docker Desktop đang chạy. Mọi lệnh chạy trong **Git Bash**, tại thư mục gốc của dự án.

```bash
winget install Kubernetes.kind     # cài một lần, rồi mở lại terminal
make up                            # Postgres chạy, đồng thời build image API
```

Cluster tốn khoảng 800 MB RAM. Nên tắt Airflow trong lúc thực hành.

## Cách nhanh: Kubernetes của Docker Desktop

Cách này xem được pod, service, deployment ngay trong Docker Desktop.

1. Docker Desktop → **Kubernetes** → **Create cluster** → chọn **Kubeadm** → **Create**.
2. `bash k8s/up.sh`
3. Gọi thử: `kubectl --context docker-desktop port-forward service/api 18000:80`

Khi dùng cách này thì bỏ qua các lệnh `kind` bên dưới (không cần `kind load`). Học xong thì tắt
cluster trong phần cài đặt Kubernetes của Docker Desktop để đỡ tốn RAM.

## Dựng lên bằng kind (làm từng bước)

```bash
# 1. Tạo cluster (lần đầu phải tải image, hơi lâu)
kind create cluster --name ride-demand

# 2. Đưa image trên máy vào cluster
kind load docker-image ride-demand-api:local --name ride-demand

# 3. Tạo Secret, lấy mật khẩu từ .env
kubectl create secret generic api-secret \
  --from-literal=POSTGRES_PASSWORD="$(grep '^POSTGRES_PASSWORD=' .env | cut -d= -f2- | tr -d '\r')"

# 4. Cấu hình và tạo bảng
kubectl apply -f k8s/configmap.yaml -f k8s/migrate-job.yaml
kubectl wait --for=condition=complete job/migrate --timeout=90s

# 5. Chạy API
kubectl apply -f k8s/deployment.yaml -f k8s/service.yaml
kubectl rollout status deployment/api
```

## Gọi thử

```bash
kubectl port-forward service/api 18000:80     # giữ terminal này mở
```

Mở http://localhost:18000/docs. Dùng cổng 18000 vì 8000 là API của Compose.

Lưu ý: `port-forward` chỉ nối vào **một** pod, nên không dùng nó để thử chia tải hay rolling update.

## Gọi qua LoadBalancer (chỉ Docker Desktop)

```bash
kubectl apply -f k8s/service-loadbalancer.yaml     # bật
curl "http://localhost:18000/ready"
kubectl delete -f k8s/service-loadbalancer.yaml    # tắt
```

Khác `port-forward`: request được chia cho cả các pod (thử 60 request: 29 và 31). Nhưng Docker
Desktop mở cổng trên **mọi card mạng**, nên máy cùng Wi-Fi có thể gọi được và API không có xác
thực. `NodePort` cũng vậy. Vì thế nó không nằm trong `up.sh`.

## Ba lệnh để xem chuyện gì đang xảy ra

```bash
kubectl get pods                       # pod nào đang chạy, đã READY chưa
kubectl describe pod <tên-pod>         # vì sao pod không lên (đọc phần Events ở cuối)
kubectl logs -f deployment/api         # log của API
```

## Bài tập

### 1. Xóa một pod

```bash
kubectl delete pod <tên-pod> && kubectl get pods
```

Pod mới được tạo ngay: Deployment luôn giữ đủ 2 bản sao.

### 2. Đổi số bản sao

```bash
kubectl scale deployment/api --replicas=4
```

### 3. Cập nhật phiên bản mà không rớt request

```bash
docker build -f docker/api/Dockerfile --build-arg GIT_SHA=v2 -t ride-demand-api:v2 .
kind load docker-image ride-demand-api:v2 --name ride-demand

# Terminal A: gọi API liên tục trong 60 giây
kubectl run caller --image=ride-demand-api:local --restart=Never --command -- \
  python -c "$(cat k8s/call_loop.py)"
kubectl logs -f caller

# Terminal B: đổi phiên bản trong lúc A đang chạy
kubectl set image deployment/api api=ride-demand-api:v2
kubectl rollout status deployment/api

# Xong thì dọn
kubectl delete pod caller
```

Kết quả khi thử ngày 2026-12-08: 956 request thành công, 0 lỗi.

### 4. Deploy bản lỗi rồi quay lại

```bash
kubectl set image deployment/api api=ride-demand-api:khong-ton-tai
kubectl get pods                 # pod mới báo ErrImagePull, 2 pod cũ vẫn chạy
kubectl rollout undo deployment/api
```

Pod cũ chỉ bị tắt khi pod mới đã sẵn sàng (`maxUnavailable: 0`).

`rollout undo` sẽ in cảnh báo về `kubectl apply`: cluster lúc này khác với file YAML. Khi làm thật,
nên sửa file rồi `apply` lại, để file luôn là nguồn đúng.

### 5. Tắt database

```bash
docker compose stop postgres
kubectl get pods                 # sau khoảng 30 giây: READY 0/1, RESTARTS vẫn 0
docker compose start postgres
```

Readiness lỗi thì pod ngừng nhận request. Liveness vẫn ổn nên pod không bị khởi động lại.

## Dọn dẹp

```bash
kind delete cluster --name ride-demand
```

Lệnh này xóa cluster. Dữ liệu Postgres nằm ở Compose nên không mất.

## Câu hỏi nên tự trả lời được

- Liveness và readiness khác nhau thế nào? Vì sao liveness không kiểm tra database?
- `requests` và `limits` khác nhau thế nào?
- Vì sao cần Service, sao không gọi thẳng pod?
- Rolling update ở đây khác gì `scripts/deploy.sh`? Cái nào tự quay về khi lỗi? (Gợi ý: Kubernetes
  giữ pod cũ nhưng **không** tự `rollout undo`.)
- Dự án này có thật sự cần Kubernetes không?

## Chưa làm

- Tự tăng giảm số pod theo tải (HPA, cần cài metrics-server).
- Prometheus trong cluster, hoặc cho Prometheus của Compose tìm từng pod.
- Ingress, Helm, đưa image từ GHCR về thay vì `kind load`.
