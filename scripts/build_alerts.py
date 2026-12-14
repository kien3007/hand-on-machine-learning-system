"""Sinh file khai báo cảnh báo của Grafana: python scripts/build_alerts.py

Mỗi cảnh báo gồm: một câu truy vấn trả về một con số, một ngưỡng, và thời gian chờ.
"""

from pathlib import Path

import yaml

OUTPUT = (
    Path(__file__).resolve().parents[1]
    / "monitoring"
    / "grafana"
    / "provisioning"
    / "alerting"
    / "rules.yml"
)

USER_ROUTES = 'route!~"/health|/metrics|unmatched"'


def rule(
    uid: str,
    title: str,
    datasource: str,
    query: str,
    operator: str,
    threshold: float,
    wait: str,
    summary: str,
    no_data: str = "OK",
    action: str = "none",
) -> dict:
    if datasource == "prometheus":
        model = {"refId": "A", "expr": query, "instant": True}
    else:
        model = {"refId": "A", "rawQuery": True, "rawSql": query, "format": "table"}
    return {
        "uid": uid,
        "title": title,
        "condition": "B",
        "for": wait,
        "noDataState": no_data,
        "execErrState": "Error",
        "labels": {"action": action},
        "annotations": {"summary": summary, "runbook": f"docs/runbook.md#{uid}"},
        "data": [
            {
                "refId": "A",
                "datasourceUid": datasource,
                "relativeTimeRange": {"from": 600, "to": 0},
                "model": model,
            },
            {
                "refId": "B",
                "datasourceUid": "__expr__",
                "model": {
                    "refId": "B",
                    "type": "threshold",
                    "expression": "A",
                    "conditions": [{"evaluator": {"type": operator, "params": [threshold]}}],
                },
            },
        ],
    }


SERVICE_RULES = [
    rule(
        "api-down",
        "API down",
        "prometheus",
        'up{job="api"}',
        "lt",
        1,
        "1m",
        "Prometheus không scrape được API",
        no_data="Alerting",
    ),
    rule(
        "api-latency",
        "API latency cao",
        "prometheus",
        "histogram_quantile(0.95, sum by (le) "
        f"(rate(http_request_duration_seconds_bucket{{{USER_ROUTES}}}[5m])))",
        "gt",
        0.5,
        "5m",
        "p95 latency trên 500 ms",
    ),
    rule(
        "api-errors",
        "API tỉ lệ lỗi cao",
        "prometheus",
        'sum(rate(http_requests_total{status=~"5.."}[5m])) / sum(rate(http_requests_total[5m]))',
        "gt",
        0.05,
        "5m",
        "Hơn 5% request bị lỗi 5xx",
    ),
]

DATA_RULES = [
    rule(
        "pipeline-failed",
        "Pipeline lỗi",
        "postgres",
        "SELECT count(*) AS value FROM "
        "(SELECT DISTINCT ON (job) status, started_at FROM pipeline_runs "
        "ORDER BY job, started_at DESC) AS latest WHERE status = 'failed' "
        "OR (status = 'running' AND started_at < now() - interval '1 hour')",
        "gt",
        0,
        "0s",
        "Có job lỗi, hoặc chạy quá 1 giờ chưa xong",
    ),
    rule(
        "forecast-stale",
        "Thiếu dự báo mới",
        "postgres",
        "SELECT coalesce(extract(epoch FROM now() - max(created_at)) / 3600, 999)::float "
        "AS value FROM predictions",
        "gt",
        26,
        "5m",
        "Hơn 26 giờ chưa có dự báo mới",
    ),
    rule(
        "feature-drift",
        "Feature lệch so với lúc train",
        "postgres",
        "SELECT coalesce(max(psi), 0)::float AS value FROM feature_stats "
        "WHERE day = (SELECT max(day) FROM feature_stats)",
        "gt",
        0.25,
        "0s",
        "Ngày dự báo mới nhất có feature với PSI trên 0.25",
    ),
    rule(
        "model-degraded",
        "Model kém hơn baseline",
        "postgres",
        "SELECT count(*) FILTER (WHERE model_wape > baseline_wape) AS value FROM "
        "(SELECT model_wape, baseline_wape FROM daily_accuracy ORDER BY day DESC LIMIT 3) AS d",
        "gt",
        2,
        "0s",
        "3 ngày gần nhất model đều thua baseline, sẽ trigger train lại",
        action="retrain",
    ),
]


def main() -> None:
    document = {
        "apiVersion": 1,
        "groups": [
            {
                "orgId": 1,
                "name": name,
                "folder": "Ride demand",
                "interval": "1m",
                "rules": rules,
            }
            for name, rules in (("service", SERVICE_RULES), ("data-and-model", DATA_RULES))
        ],
    }
    header = "# File được sinh bởi scripts/build_alerts.py, đừng sửa tay.\n"
    body = yaml.safe_dump(document, sort_keys=False, allow_unicode=True, width=100)
    OUTPUT.write_text(header + body, encoding="utf-8", newline="\n")
    print("Ghi", OUTPUT.name)


if __name__ == "__main__":
    main()
