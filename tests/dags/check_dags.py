"""Chạy bên trong image Airflow: mọi DAG phải import được.

make check-dags
"""

import sys

from airflow.dag_processing.dagbag import DagBag

EXPECTED = {"nightly_forecast", "train_model"}
DAGS_FOLDER = "/opt/airflow/dags"

# Airflow tự thêm thư mục DAG vào đường dẫn import khi chạy thật; ở đây phải tự làm,
# nếu không "from common import ..." sẽ lỗi
sys.path.append(DAGS_FOLDER)

# DAG mẫu được tắt bằng biến môi trường trong lệnh docker run / Compose
bag = DagBag(DAGS_FOLDER)
if bag.import_errors:
    sys.exit(f"DAG lỗi import: {bag.import_errors}")
if set(bag.dag_ids) != EXPECTED:
    sys.exit(f"Danh sách DAG sai: {sorted(bag.dag_ids)}")
print("OK:", sorted(bag.dag_ids))
