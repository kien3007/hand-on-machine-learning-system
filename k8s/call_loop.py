"""Gọi API liên tục trong 60 giây từ bên trong cluster, đếm số lần lỗi.

Dùng để xem lúc cập nhật phiên bản có request nào bị rớt không. Cách chạy: xem README.md.
"""

import time
import urllib.request

URL = "http://api/predictions?zone_id=132&start=2025-03-20T00:00:00&end=2025-03-21T00:00:00"

ok = failed = 0
end = time.time() + 60
while time.time() < end:
    try:
        urllib.request.urlopen(URL, timeout=5).read()
        ok += 1
    except Exception as error:
        failed += 1
        print("lỗi:", error)
    time.sleep(0.05)
print(f"thành công={ok} lỗi={failed}")
