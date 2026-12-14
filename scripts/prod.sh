#!/usr/bin/env bash
# Chạy lệnh docker compose trên môi trường prod, ví dụ:
#   bash scripts/prod.sh ps
#   bash scripts/prod.sh logs --tail 100 api
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/compose_prod.sh"
compose "$@"
