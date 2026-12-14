#!/usr/bin/env bash
# Kiểm tra nhanh API sau deploy: scripts/smoke_test.sh <phiên-bản-mong-đợi> [url]
set -uo pipefail

expected_version=${1:?Thiếu phiên bản mong đợi}
url=${2:-http://127.0.0.1:8000}
failed=0

expect_status() {
    local expected=$1 path=$2 actual
    actual=$(curl --silent --output /dev/null --max-time 10 --write-out '%{http_code}' "$url$path")
    if [[ $actual == "$expected" ]]; then
        echo "OK   $path -> $actual"
    else
        echo "LỖI  $path -> $actual (mong đợi $expected)"
        failed=1
    fi
}

expect_status 200 /health
expect_status 200 /ready
expect_status 200 /zones
expect_status 422 "/predictions?zone_id=0"

# Đúng là phiên bản vừa deploy chứ không phải container cũ còn chạy
if curl --silent --max-time 10 "$url/openapi.json" | grep -q "\"version\":\"$expected_version\""; then
    echo "OK   phiên bản $expected_version"
else
    echo "LỖI  API không báo phiên bản $expected_version"
    failed=1
fi

exit $failed
