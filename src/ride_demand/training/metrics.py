"""Chỉ số đánh giá."""

import numpy as np


def wape(actual, predicted) -> float:
    """Weighted Absolute Percentage Error: tổng sai số chia tổng thực tế.

    Không dùng MAPE vì nhiều khu vực có 0 cuốc, MAPE sẽ chia cho 0.
    """
    actual = np.asarray(actual, dtype=float)
    predicted = np.asarray(predicted, dtype=float)
    total = actual.sum()
    if total == 0:
        raise ValueError("Không tính được WAPE khi tổng số thực tế bằng 0")
    return float(np.abs(actual - predicted).sum() / total)
