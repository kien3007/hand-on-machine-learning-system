"""Cổng chất lượng: quyết định model mới có được lên production hay không."""

from dataclasses import dataclass


@dataclass(frozen=True)
class GateResult:
    passed: bool
    reason: str


def quality_gate(
    candidate_wape: float, baseline_wape: float, champion_wape: float | None
) -> GateResult:
    """Model mới phải tốt hơn baseline VÀ tốt hơn champion (nếu đã có champion).

    Ba con số phải được tính trên cùng một tập test thì so sánh mới công bằng.
    """
    if candidate_wape >= baseline_wape:
        return GateResult(
            False, f"không thắng baseline ({candidate_wape:.4f} >= {baseline_wape:.4f})"
        )
    if champion_wape is not None and candidate_wape >= champion_wape:
        return GateResult(
            False, f"không thắng champion ({candidate_wape:.4f} >= {champion_wape:.4f})"
        )
    return GateResult(True, "thắng baseline" + ("" if champion_wape is None else " và champion"))
