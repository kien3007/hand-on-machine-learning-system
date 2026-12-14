#!/usr/bin/env bash
# Quay code về phiên bản cũ: scripts/rollback.sh [git-sha]
# Không truyền sha thì quay về phiên bản ngay trước.
# Rollback MODEL là việc khác, xem docs/runbook.md.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

target=${1:-$(cat .deploy/previous 2>/dev/null || true)}
if [[ -z $target ]]; then
    echo "Không biết phiên bản trước, hãy truyền git sha" >&2
    exit 1
fi
exec bash scripts/deploy.sh "$target"
