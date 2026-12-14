#!/usr/bin/env bash
# Khôi phục từ một bản backup, GHI ĐÈ dữ liệu hiện tại: scripts/restore.sh backups/<thư-mục>
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/compose_prod.sh"

source_dir=${1:?Cách dùng: scripts/restore.sh backups/<thư-mục>}
user=$(env_value POSTGRES_USER ride_demand)
app_db=$(env_value POSTGRES_DB ride_demand)

read -r -p "Ghi đè dữ liệu của project $PROJECT bằng $source_dir? Gõ 'yes': " answer
[[ $answer == yes ]] || exit 1

for database in "$app_db" mlflow; do
    compose exec -T postgres pg_restore --username "$user" --dbname "$database" \
        --clean --if-exists --no-owner <"$source_dir/$database.dump"
done
MSYS_NO_PATHCONV=1 compose exec -T mlflow tar -C /mlartifacts -xf - <"$source_dir/mlartifacts.tar"

echo "Đã khôi phục"
