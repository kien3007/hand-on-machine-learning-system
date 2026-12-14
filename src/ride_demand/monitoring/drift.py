"""Đo feature hôm nay lệch bao nhiêu so với dữ liệu model đã học (data drift).

PSI (Population Stability Index): chia giá trị thành các khoảng theo dữ liệu train,
rồi so tỉ lệ dòng rơi vào mỗi khoảng giữa lúc train và hiện tại.
Quy ước thường dùng: dưới 0.1 ổn định, 0.1-0.25 cần để ý, trên 0.25 lệch nhiều.
"""

import numpy as np
import pandas as pd

# Chỉ đo các cột số liên tục. Không đo giờ, thứ, tháng: một ngày dự báo chỉ có
# một thứ và một tháng, nên so với cả tập train thì lúc nào cũng "lệch".
MONITORED_COLUMNS = ["lag_24h", "lag_48h", "lag_168h", "mean_24h", "mean_168h", "prediction"]
BINS = 10
# Tỉ lệ nhỏ nhất của một khoảng, để khoảng trống không gây log(0)
MIN_SHARE = 1e-4


def psi(reference: np.ndarray, current: np.ndarray) -> float:
    # Mốc chia lấy theo phân vị của dữ liệu train, mỗi khoảng chứa khoảng 10% số dòng.
    # np.unique vì nhiều khu vực vắng khách nên nhiều mốc trùng nhau ở giá trị nhỏ.
    edges = np.unique(np.quantile(reference, np.linspace(0, 1, BINS + 1)[1:-1]))

    def shares(values: np.ndarray) -> np.ndarray:
        counts = np.bincount(np.searchsorted(edges, values), minlength=len(edges) + 1)
        return np.clip(counts / len(values), MIN_SHARE, None)

    expected, actual = shares(reference), shares(current)
    return float(np.sum((actual - expected) * np.log(actual / expected)))


def column_stats(reference: pd.Series, current: pd.Series) -> dict:
    """Các số cần theo dõi của một cột. Cột trống hoàn toàn thì mean và psi là None."""
    values = current.dropna().to_numpy(dtype=float)
    expected = reference.dropna().to_numpy(dtype=float)
    return {
        "mean": float(values.mean()) if len(values) else None,
        "reference_mean": float(expected.mean()),
        "missing_ratio": float(current.isna().mean()),
        "zero_ratio": float((current == 0).mean()),
        "psi": psi(expected, values) if len(values) else None,
    }
