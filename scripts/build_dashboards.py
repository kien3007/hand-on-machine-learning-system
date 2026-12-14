"""Sinh 4 file dashboard Grafana: python scripts/build_dashboards.py

JSON dashboard rất dài và lặp lại; sửa danh sách panel ở đây rồi chạy lại dễ hơn sửa JSON.
"""

import json
from pathlib import Path

OUTPUT = Path(__file__).resolve().parents[1] / "monitoring" / "grafana" / "dashboards"

PROMETHEUS = {"type": "prometheus", "uid": "prometheus"}
POSTGRES = {"type": "grafana-postgresql-datasource", "uid": "postgres"}

# Bỏ các request do máy gọi để số liệu phản ánh người dùng thật
USER_ROUTES = 'route!~"/health|/metrics|unmatched"'

# Kích thước (rộng, cao) theo loại panel. Grafana chia chiều ngang thành 24 phần.
SIZES = {"stat": (6, 4), "table": (24, 9)}
DEFAULT_SIZE = (12, 8)


def prom(title: str, queries: dict[str, str], unit: str, kind: str = "timeseries") -> dict:
    return {
        "title": title,
        "type": kind,
        "datasource": PROMETHEUS,
        "fieldConfig": {"defaults": {"unit": unit}},
        "targets": [
            {"refId": chr(65 + index), "expr": expr, "legendFormat": legend}
            for index, (legend, expr) in enumerate(queries.items())
        ],
    }


def sql(title: str, query: str, unit: str = "none", kind: str = "timeseries") -> dict:
    return {
        "title": title,
        "type": kind,
        "datasource": POSTGRES,
        "fieldConfig": {"defaults": {"unit": unit}},
        "targets": [
            {
                "refId": "A",
                "rawQuery": True,
                "rawSql": query,
                "format": "time_series" if kind == "timeseries" else "table",
            }
        ],
    }


def colored(panel: dict, base: str, *steps: tuple[float, str]) -> dict:
    """Tô màu theo ngưỡng: màu gốc, rồi đổi màu từ mỗi giá trị trở lên."""
    defaults = panel["fieldConfig"]["defaults"]
    defaults["color"] = {"mode": "thresholds"}
    defaults["thresholds"] = {
        "mode": "absolute",
        "steps": [{"color": base, "value": None}]
        + [{"color": color, "value": value} for value, color in steps],
    }
    # Với biểu đồ đường thì vẽ thêm đường kẻ ở ngưỡng
    if panel["type"] == "timeseries":
        defaults["color"] = {"mode": "palette-classic"}
        defaults["custom"] = {"thresholdsStyle": {"mode": "line"}}
    return panel


def ratio_axis(panel: dict) -> dict:
    """Tỉ lệ toàn là 0 thì giữ trục ở 0-5%, nếu không Grafana tự phóng trục lên 10000%."""
    defaults = panel["fieldConfig"]["defaults"]
    defaults["min"] = 0
    defaults.setdefault("custom", {})["axisSoftMax"] = 0.05
    return panel


def up_stat() -> dict:
    panel = prom("API đang chạy", {"up": 'up{job="api"}'}, "none", "stat")
    names = {"0": {"text": "DOWN"}, "1": {"text": "UP"}}
    panel["fieldConfig"]["defaults"]["mappings"] = [{"type": "value", "options": names}]
    return colored(panel, "red", (1, "green"))


def text_stat(panel: dict) -> dict:
    """Ô số hiển thị được cả giá trị là chữ (mặc định Grafana chỉ lấy cột số)."""
    panel["options"] = {"reduceOptions": {"calcs": ["lastNotNull"], "fields": "/.*/"}}
    return colored(panel, "blue")


def version_stat() -> dict:
    panel = prom("Phiên bản đang chạy", {"{{git_sha}}": "app_info"}, "none", "stat")
    # Giá trị của app_info luôn là 1; thứ cần xem là nhãn git_sha
    panel["options"] = {"textMode": "name"}
    return colored(panel, "blue")


ERROR_RATIO = (
    # "or vector(0)": chưa từng có lỗi 5xx thì hiện 0 thay vì để trống
    '(sum(rate(http_requests_total{status=~"5.."}[5m])) or vector(0))'
    " / sum(rate(http_requests_total[5m]))"
)


def latency(quantile: float, group: str = "le") -> str:
    return (
        f"histogram_quantile({quantile}, sum by ({group}) "
        f"(rate(http_request_duration_seconds_bucket{{{USER_ROUTES}}}[5m])))"
    )


SERVICE = [
    up_stat(),
    version_stat(),
    colored(
        prom("Tỉ lệ lỗi 5xx (5 phút)", {"5xx": ERROR_RATIO}, "percentunit", "stat"),
        "green",
        (0.05, "red"),
    ),
    colored(
        prom("Latency p95 (5 phút)", {"p95": latency(0.95)}, "s", "stat"),
        "green",
        (0.2, "yellow"),
        (0.5, "red"),
    ),
    prom(
        "Request mỗi giây theo route và status",
        {"{{route}} {{status}}": "sum by (route, status) (rate(http_requests_total[1m]))"},
        "reqps",
    ),
    ratio_axis(
        prom(
            "Tỉ lệ lỗi theo thời gian",
            {
                "5xx": ERROR_RATIO,
                "4xx": '(sum(rate(http_requests_total{status=~"4.."}[5m])) or vector(0))'
                " / sum(rate(http_requests_total[5m]))",
            },
            "percentunit",
        )
    ),
    prom("Latency", {f"p{int(q * 100)}": latency(q) for q in (0.5, 0.95, 0.99)}, "s"),
    prom("Latency p95 theo route", {"{{route}}": latency(0.95, "le, route")}, "s"),
    prom(
        "CPU của API (1 = một nhân)",
        {"CPU": 'rate(process_cpu_seconds_total{job="api"}[1m])'},
        "none",
    ),
    prom(
        "RAM của API (giới hạn 512 MB)",
        {"RSS": 'process_resident_memory_bytes{job="api"}'},
        "bytes",
    ),
]

LAST_7_DAYS = "FROM pipeline_runs WHERE started_at > now() - interval '7 days'"

PIPELINE = [
    colored(
        sql(
            "Số giờ từ lần dự báo gần nhất",
            "SELECT extract(epoch FROM now() - max(created_at)) / 3600 AS hours FROM predictions",
            "h",
            "stat",
        ),
        "green",
        (26, "red"),
    ),
    colored(
        sql(
            "Lần chạy lỗi trong 7 ngày",
            f"SELECT count(*) FILTER (WHERE status = 'failed') AS failed {LAST_7_DAYS}",
            kind="stat",
        ),
        "green",
        (1, "red"),
    ),
    colored(
        sql(
            "Tỉ lệ chạy thành công trong 7 ngày",
            "SELECT count(*) FILTER (WHERE status = 'success')::float "
            f"/ nullif(count(*), 0) AS ratio {LAST_7_DAYS}",
            "percentunit",
            "stat",
        ),
        "red",
        (0.9, "yellow"),
        (0.99, "green"),
    ),
    text_stat(
        sql(
            "Ngày mới nhất có số thực tế",
            "SELECT to_char(max(target_hour), 'YYYY-MM-DD') AS day FROM actuals",
            kind="stat",
        )
    ),
    sql(
        "Thời gian chạy của mỗi job",
        "SELECT started_at AS time, job AS metric, "
        "extract(epoch FROM finished_at - started_at)::float AS value FROM pipeline_runs "
        "WHERE finished_at IS NOT NULL AND $__timeFilter(started_at) ORDER BY 1",
        "s",
    ),
    sql(
        "Số dòng ghi được mỗi lần chạy",
        "SELECT started_at AS time, job AS metric, row_count AS value FROM pipeline_runs "
        "WHERE status = 'success' AND row_count > 0 AND $__timeFilter(started_at) ORDER BY 1",
    ),
    sql(
        "Trạng thái lần chạy gần nhất của mỗi job",
        "SELECT DISTINCT ON (job) job, status, target, row_count, started_at, error "
        "FROM pipeline_runs ORDER BY job, started_at DESC",
        kind="table",
    ),
    sql(
        "Lịch sử chạy",
        "SELECT started_at, job, target, status, row_count, "
        "round(extract(epoch FROM finished_at - started_at)::numeric, 1) AS seconds, error "
        "FROM pipeline_runs ORDER BY started_at DESC LIMIT 100",
        kind="table",
    ),
]

LATEST_ACCURACY = "FROM daily_accuracy ORDER BY day DESC LIMIT 1"
MATCHED = "FROM predictions p JOIN actuals a USING (zone_id, target_hour)"
WAPE_COLUMNS = (
    "sum(abs(a.demand - p.predicted_demand)) / nullif(sum(a.demand), 0) AS model, "
    "sum(abs(a.demand - p.baseline_demand)) / nullif(sum(a.demand), 0) AS baseline"
)

MODEL = [
    colored(
        sql(
            "WAPE của model, ngày mới nhất",
            f"SELECT model_wape {LATEST_ACCURACY}",
            "percentunit",
            "stat",
        ),
        "blue",
    ),
    colored(
        sql(
            "WAPE của baseline, ngày mới nhất",
            f"SELECT baseline_wape {LATEST_ACCURACY}",
            "percentunit",
            "stat",
        ),
        "blue",
    ),
    colored(
        sql(
            "Model tốt hơn baseline bao nhiêu",
            f"SELECT 1 - model_wape / baseline_wape AS improvement {LATEST_ACCURACY}",
            "percentunit",
            "stat",
        ),
        "red",
        (0, "green"),
    ),
    text_stat(
        sql(
            "Model version, ngày mới nhất",
            f"SELECT 'v' || model_version AS version {LATEST_ACCURACY}",
            kind="stat",
        )
    ),
    sql(
        "WAPE theo ngày: model và baseline (thấp hơn là tốt hơn)",
        "SELECT day AS time, model_wape, baseline_wape FROM daily_accuracy ORDER BY day",
        "percentunit",
    ),
    sql(
        "Bias theo ngày (dương: dự báo cao hơn thực tế)",
        "SELECT day AS time, model_bias FROM daily_accuracy ORDER BY day",
        "percentunit",
    ),
    sql(
        "WAPE theo giờ trong ngày",
        # Thêm chữ "h" để Grafana coi là nhãn, không đổi số giờ thành phần trăm
        "SELECT to_char(p.target_hour, 'HH24') || 'h' AS hour, "
        f"{WAPE_COLUMNS} {MATCHED} WHERE $__timeFilter(a.target_hour) GROUP BY 1 ORDER BY 1",
        "percentunit",
        "barchart",
    )
    | {"width": 24},
    sql(
        "WAPE theo quận",
        f"SELECT z.borough, {WAPE_COLUMNS} {MATCHED} JOIN zones z USING (zone_id) "
        "WHERE $__timeFilter(a.target_hour) GROUP BY 1 HAVING sum(a.demand) > 0 ORDER BY 1",
        "percentunit",
        "barchart",
    ),
    sql(
        "Tổng số cuốc: thực tế và dự báo",
        "SELECT a.target_hour AS time, sum(a.demand) AS actual, "
        f"sum(p.predicted_demand) AS predicted {MATCHED} "
        "WHERE $__timeFilter(a.target_hour) GROUP BY 1 ORDER BY 1",
    ),
    sql(
        "Model version đã tạo dự báo",
        "SELECT model_version, count(*) AS rows, min(target_hour) AS from_hour, "
        "max(target_hour) AS to_hour FROM predictions GROUP BY 1 ORDER BY 3",
        kind="table",
    ),
    sql(
        "20 khu vực sai nhiều nhất trong khoảng đang xem",
        "SELECT z.zone_name, z.borough, sum(a.demand) AS actual, "
        "round((sum(abs(a.demand - p.predicted_demand)) / nullif(sum(a.demand), 0))::numeric, 3) "
        "AS wape, sum(abs(a.demand - p.predicted_demand))::int AS abs_error "
        f"{MATCHED} JOIN zones z USING (zone_id) WHERE $__timeFilter(a.target_hour) "
        "GROUP BY 1, 2 ORDER BY abs_error DESC LIMIT 20",
        kind="table",
    ),
]

LATEST_STATS = "FROM feature_stats WHERE day = (SELECT max(day) FROM feature_stats)"
PSI_STEPS = ((0.1, "yellow"), (0.25, "red"))


def per_feature(title: str, column: str, unit: str = "none") -> dict:
    """Một đường cho mỗi feature, theo ngày."""
    return sql(
        title,
        f"SELECT day::timestamp AS time, feature AS metric, {column} AS value "
        "FROM feature_stats WHERE $__timeFilter(day::timestamp) ORDER BY 1, 2",
        unit,
    )


FEATURES = [
    colored(
        sql("PSI lớn nhất, ngày mới nhất", f"SELECT max(psi) AS psi {LATEST_STATS}", kind="stat"),
        "green",
        *PSI_STEPS,
    ),
    colored(
        sql(
            "Số feature lệch nhiều (PSI > 0.25)",
            f"SELECT count(*) FILTER (WHERE psi > 0.25) AS features {LATEST_STATS}",
            kind="stat",
        ),
        "green",
        (1, "red"),
    ),
    colored(
        sql(
            "Tỉ lệ thiếu giá trị cao nhất",
            f"SELECT max(missing_ratio) AS ratio {LATEST_STATS}",
            "percentunit",
            "stat",
        ),
        "green",
        (0.01, "red"),
    ),
    text_stat(
        sql(
            "Ngày theo dõi mới nhất",
            "SELECT to_char(max(day), 'YYYY-MM-DD') AS day FROM feature_stats",
            kind="stat",
        )
    ),
    colored(per_feature("Drift (PSI) theo ngày: vàng 0.1, đỏ 0.25", "psi"), "green", *PSI_STEPS)
    | {"width": 24},
    per_feature("Giá trị trung bình của feature", "mean"),
    per_feature(
        "Trung bình so với lúc train (0% là không đổi)",
        "mean / nullif(reference_mean, 0) - 1",
        "percentunit",
    ),
    per_feature("Tỉ lệ giá trị bằng 0", "zero_ratio", "percentunit"),
    ratio_axis(per_feature("Tỉ lệ thiếu giá trị", "missing_ratio", "percentunit")),
    sql(
        "Số cuốc thực tế mỗi ngày (khối lượng dữ liệu vào)",
        "SELECT date_trunc('day', target_hour) AS time, sum(demand) AS trips FROM actuals "
        "WHERE $__timeFilter(target_hour) GROUP BY 1 ORDER BY 1",
    ),
    sql(
        "Số dòng dự báo mỗi ngày (thiếu là có khu vực không được dự báo)",
        "SELECT date_trunc('day', target_hour) AS time, count(*) AS rows FROM predictions "
        "WHERE $__timeFilter(target_hour) GROUP BY 1 ORDER BY 1",
    ),
    sql(
        "Chi tiết ngày mới nhất",
        "SELECT feature, round(mean::numeric, 2) AS mean, "
        "round(reference_mean::numeric, 2) AS train_mean, round(psi::numeric, 4) AS psi, "
        "round(zero_ratio::numeric, 4) AS zero_ratio, "
        f"round(missing_ratio::numeric, 4) AS missing_ratio, model_version {LATEST_STATS} "
        "ORDER BY feature",
        kind="table",
    ),
]


def place(panels: list[dict]) -> None:
    """Xếp panel từ trái sang phải, hết 24 cột thì xuống hàng."""
    x = y = row_height = 0
    for index, panel in enumerate(panels):
        width, height = SIZES.get(panel["type"], DEFAULT_SIZE)
        width = panel.pop("width", width)
        if x + width > 24:
            x, y, row_height = 0, y + row_height, 0
        panel["id"] = index + 1
        panel["gridPos"] = {"x": x, "y": y, "w": width, "h": height}
        x += width
        row_height = max(row_height, height)


def dashboard(uid: str, title: str, panels: list[dict], time_range: dict) -> dict:
    place(panels)
    return {
        "uid": uid,
        "title": title,
        "panels": panels,
        "time": time_range,
        # Giờ trong database là giờ New York không kèm múi giờ: hiển thị nguyên, không đổi
        "timezone": "utc",
        "refresh": "30s",
        "schemaVersion": 39,
    }


def main() -> None:
    # Dữ liệu giả lập nằm trong năm 2025, không phải "bây giờ"
    simulated = {"from": "2025-03-01T00:00:00Z", "to": "2025-04-01T00:00:00Z"}
    OUTPUT.mkdir(parents=True, exist_ok=True)
    for item in (
        dashboard("service", "Service", SERVICE, {"from": "now-1h", "to": "now"}),
        dashboard("pipeline", "Pipeline", PIPELINE, {"from": "now-7d", "to": "now"}),
        dashboard("features", "Data & Feature", FEATURES, simulated),
        dashboard("model", "Model", MODEL, simulated),
    ):
        path = OUTPUT / f"{item['uid']}.json"
        text = json.dumps(item, indent=2, ensure_ascii=False) + "\n"
        path.write_text(text, encoding="utf-8", newline="\n")
        print("Ghi", path.name)


if __name__ == "__main__":
    main()
