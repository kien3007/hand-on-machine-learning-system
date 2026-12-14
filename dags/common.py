"""Phần dùng chung của các DAG.

DAG không chứa logic: mỗi task chỉ gọi một lệnh của ride_demand.pipeline.
Thư viện của pipeline nằm ở môi trường Python riêng (/opt/pipeline) trong image,
nên phiên bản thư viện của Airflow và của pipeline không đụng nhau.
"""

from datetime import timedelta

from airflow.providers.standard.operators.bash import BashOperator

PIPELINE = "/opt/pipeline/bin/python -m ride_demand.pipeline"

DEFAULT_ARGS = {
    "retries": 1,
    "retry_delay": timedelta(minutes=2),
    # Task treo quá lâu bị dừng, để không chặn các lần chạy sau
    "execution_timeout": timedelta(minutes=30),
}


def pipeline_task(task_id: str, arguments: str) -> BashOperator:
    return BashOperator(task_id=task_id, bash_command=f"{PIPELINE} {arguments}")
