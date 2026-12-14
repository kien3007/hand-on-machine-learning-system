"""DAG hằng đêm: lấy dữ liệu, kiểm tra, nạp số thực tế hôm trước, dự báo hôm nay,
rồi đo độ lệch của feature.

Ngày giả lập: run_date là tham số khi trigger tay, hoặc logical date khi backfill.
"""

from datetime import datetime

from airflow.sdk import DAG, Param
from common import DEFAULT_ARGS, pipeline_task

RUN_DATE = "--run-date {{ params.run_date or ds }}"

with DAG(
    dag_id="nightly_forecast",
    description="Ingest, kiểm tra, nạp số thực tế, dự báo batch, theo dõi feature",
    schedule="0 1 * * *",
    start_date=datetime(2025, 1, 1),
    catchup=False,
    # Một lần chạy tại một thời điểm: các bước ghi cùng file dữ liệu
    max_active_runs=1,
    default_args=DEFAULT_ARGS,
    params={"run_date": Param(None, type=["null", "string"], format="date")},
) as dag:
    (
        pipeline_task("ingest", f"ingest {RUN_DATE}")
        >> pipeline_task("validate_raw", f"validate-raw {RUN_DATE}")
        # aggregate tự kiểm tra bảng đã gộp trước khi ghi file
        >> pipeline_task("aggregate", f"aggregate {RUN_DATE}")
        >> pipeline_task("load_actuals", f"load-actuals {RUN_DATE}")
        >> pipeline_task("predict", f"predict {RUN_DATE}")
        # Đặt sau predict: theo dõi lỗi thì dự báo vẫn đã được ghi
        >> pipeline_task("monitor_features", f"monitor-features {RUN_DATE}")
    )
