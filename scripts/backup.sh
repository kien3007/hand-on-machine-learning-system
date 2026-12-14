#!/usr/bin/env bash
# Backup database ứng dụng, database MLflow và file model: scripts/backup.sh
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/compose_prod.sh"

target="backups/$(date +%Y%m%d-%H%M%S)"
mkdir -p "$target"
user=$(env_value POSTGRES_USER ride_demand)

for database in "$(env_value POSTGRES_DB ride_demand)" mlflow; do
    compose exec -T postgres pg_dump --username "$user" --format custom "$database" \
        >"$target/$database.dump"
done
# MSYS_NO_PATHCONV: Git Bash trên Windows không được tự đổi đường dẫn trong container
MSYS_NO_PATHCONV=1 compose exec -T mlflow tar -C /mlartifacts -cf - . >"$target/mlartifacts.tar"

echo "Đã backup vào $target"
