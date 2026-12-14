"""DAG train: tạo feature, train, qua cổng chất lượng thì gắn champion.

Không có lịch. Được trigger bằng tay hoặc bởi webhook khi Grafana báo sai số tăng.
"""

from datetime import datetime

from airflow.sdk import DAG, Param
from common import DEFAULT_ARGS, pipeline_task

with DAG(
    dag_id="train_model",
    description="Tạo feature, train LightGBM, cổng chất lượng",
    schedule=None,
    start_date=datetime(2025, 1, 1),
    max_active_runs=1,
    default_args=DEFAULT_ARGS,
    # Bật sẵn: nếu để paused thì lần trigger từ webhook sẽ nằm chờ mãi
    is_paused_upon_creation=False,
    params={"run_date": Param(None, type=["null", "string"], format="date")},
) as dag:
    (
        pipeline_task("features", "features")
        >> pipeline_task(
            "train",
            "train {% if params.run_date %}--run-date {{ params.run_date }}{% endif %}",
        )
    )
