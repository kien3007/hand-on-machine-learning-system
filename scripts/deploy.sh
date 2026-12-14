#!/usr/bin/env bash
# Deploy một phiên bản đã build sẵn: scripts/deploy.sh <git-sha>
#
# Các bước: kéo image -> chạy migrate -> bật service -> smoke test.
# Bước nào lỗi thì tự quay về phiên bản đang chạy trước đó.
#
# Biến tùy chọn:
#   REGISTRY   nơi chứa image (mặc định GHCR của repo)
#   SKIP_PULL  =1 để dùng image đã có trên máy (thử deploy khi chưa push)
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/compose_prod.sh"

TAG=${1:?Cách dùng: scripts/deploy.sh <git-sha>}
REGISTRY=${REGISTRY:-ghcr.io/kien3007/hand-on-machine-learning-system}
STATE_DIR=.deploy

release() {
    local tag=$1
    export API_IMAGE="$REGISTRY-api:$tag"
    export AIRFLOW_IMAGE="$REGISTRY-airflow:$tag"
    export MLFLOW_IMAGE="$REGISTRY-mlflow:$tag"

    # Mỗi bước tự trả lỗi: "set -e" không có tác dụng bên trong hàm được gọi sau "if"
    if [[ ${SKIP_PULL:-0} != 1 ]]; then
        compose pull || return 1
    fi
    compose up --detach --no-build --wait --wait-timeout 300 || return 1
    bash scripts/smoke_test.sh "$tag" "http://127.0.0.1:$(env_value API_PORT 8000)"
}

mkdir -p "$STATE_DIR"
current=$(cat "$STATE_DIR/current" 2>/dev/null || true)

echo ">>> Deploy $TAG (đang chạy: ${current:-chưa có})"
if release "$TAG"; then
    if [[ -n $current && $current != "$TAG" ]]; then
        echo "$current" >"$STATE_DIR/previous"
    fi
    echo "$TAG" >"$STATE_DIR/current"
    printf '%s\n' "API_IMAGE=$API_IMAGE" "AIRFLOW_IMAGE=$AIRFLOW_IMAGE" \
        "MLFLOW_IMAGE=$MLFLOW_IMAGE" >"$IMAGES_FILE"
    echo ">>> Deploy $TAG thành công"
    exit 0
fi

echo ">>> Deploy $TAG LỖI" >&2
if [[ -n $current && $current != "$TAG" ]]; then
    echo ">>> Quay về $current" >&2
    if release "$current"; then
        echo ">>> Đã quay về $current" >&2
    else
        echo ">>> KHÔNG quay về được, cần xử lý tay (xem docs/runbook.md)" >&2
    fi
fi
exit 1
