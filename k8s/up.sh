#!/usr/bin/env bash
# Đưa API lên cluster đã có sẵn: bash k8s/up.sh [tên-context]
# Mặc định dùng Kubernetes của Docker Desktop. Chạy lại nhiều lần được.
set -euo pipefail
cd "$(dirname "$0")/.."

CONTEXT="${1:-docker-desktop}"
# Luôn ghi rõ context, để không lỡ tay deploy vào cluster khác
kube() { kubectl --context "$CONTEXT" "$@"; }

echo ">>> Postgres (Compose) và image API"
docker compose build api
docker compose up -d --wait postgres

echo ">>> Secret: lấy mật khẩu từ .env"
password="$(grep '^POSTGRES_PASSWORD=' .env | cut -d= -f2- | tr -d '\r')"
# "dry-run rồi apply": tạo mới hoặc cập nhật, không báo lỗi nếu đã có
kube create secret generic api-secret --from-literal=POSTGRES_PASSWORD="$password" \
    --dry-run=client -o yaml | kube apply -f -

echo ">>> Cấu hình và tạo bảng"
kube apply -f k8s/configmap.yaml
# Job đã chạy thì không sửa được, nên xóa bản cũ trước
kube delete job migrate --ignore-not-found
kube apply -f k8s/migrate-job.yaml
kube wait --for=condition=complete job/migrate --timeout=120s

echo ">>> API"
kube apply -f k8s/deployment.yaml -f k8s/service.yaml
kube rollout status deployment/api --timeout=120s
kube get pods,services
