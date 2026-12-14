#!/usr/bin/env bash
# Phần dùng chung của các script vận hành: "source" file này, không chạy trực tiếp.
#
# Môi trường prod là một project Compose riêng (ride-demand-prod): container và volume
# tách hẳn khỏi môi trường dev, cấu hình nằm trong .env.prod.

cd "$(dirname "${BASH_SOURCE[0]}")/.." || exit 1

ENV_FILE=${ENV_FILE:-.env.prod}
PROJECT=${PROJECT:-ride-demand-prod}

if [[ ! -f $ENV_FILE ]]; then
    echo "Thiếu $ENV_FILE (tạo từ .env.example)" >&2
    exit 1
fi

# Compose ưu tiên biến có sẵn trong shell hơn file env (ví dụ VS Code nạp .env của dev
# vào terminal). Bỏ các biến trùng tên để chỉ file env của prod có hiệu lực.
while IFS='=' read -r name _; do
    if [[ $name =~ ^[A-Z_]+$ ]]; then
        unset "$name"
    fi
done <"$ENV_FILE"

# deploy.sh ghi tag image đang chạy vào đây. Nếu không đọc lại, một lệnh "up" bất kỳ
# sẽ đổi container prod về image mặc định (:local).
IMAGES_FILE=.deploy/images.env

compose() {
    local env_files=(--env-file "$ENV_FILE")
    if [[ -f $IMAGES_FILE ]]; then
        env_files+=(--env-file "$IMAGES_FILE")
    fi
    docker compose --project-name "$PROJECT" "${env_files[@]}" "$@"
}

# Đọc một biến trong file env, trả về giá trị mặc định nếu không có
env_value() {
    local value
    value=$(grep -E "^$1=" "$ENV_FILE" | tail -1 | cut -d= -f2-)
    echo "${value:-$2}"
}
