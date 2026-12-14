"""Làm việc với MLflow Model Registry.

Alias "champion" trỏ tới version đang dùng. Đổi alias là đổi model production,
rollback model cũng chỉ là trỏ alias về version cũ.
"""

import logging
import os

# Tắt việc gửi thống kê sử dụng ra ngoài. Phải đặt trước khi import mlflow.
os.environ.setdefault("MLFLOW_DISABLE_TELEMETRY", "true")

import lightgbm as lgb  # noqa: E402
import mlflow  # noqa: E402
import pandas as pd  # noqa: E402
from mlflow.exceptions import MlflowException  # noqa: E402

from ride_demand.config import Settings  # noqa: E402

logger = logging.getLogger(__name__)

CHAMPION_ALIAS = "champion"
# Mã lỗi MLflow trả về khi chưa có model hoặc chưa gắn alias
NOT_FOUND_CODES = {"RESOURCE_DOES_NOT_EXIST", "INVALID_PARAMETER_VALUE"}


def connect(settings: Settings) -> mlflow.MlflowClient:
    mlflow.set_tracking_uri(settings.mlflow_tracking_uri)
    return mlflow.MlflowClient()


def champion_version(settings: Settings) -> str | None:
    """Số version đang là champion, hoặc None nếu chưa có."""
    client = connect(settings)
    try:
        return client.get_model_version_by_alias(settings.model_name, CHAMPION_ALIAS).version
    except MlflowException as error:
        if error.error_code in NOT_FOUND_CODES:
            return None
        # Lỗi khác (mất kết nối, sai quyền) không được coi là "chưa có champion"
        raise


def load_champion(settings: Settings) -> tuple[lgb.Booster, str] | None:
    version = champion_version(settings)
    if version is None:
        return None
    # Nạp theo số version vừa đọc, để model và số version ghi vào database luôn khớp nhau
    model = mlflow.lightgbm.load_model(f"models:/{settings.model_name}/{version}")
    return model, version


def training_window(settings: Settings, version: str) -> tuple[pd.Timestamp, pd.Timestamp]:
    """Giờ đầu và giờ cuối của dữ liệu train, đọc từ params đã log của version đó."""
    client = connect(settings)
    run_id = client.get_model_version(settings.model_name, version).run_id
    params = client.get_run(run_id).data.params
    return pd.Timestamp(params["train_start"]), pd.Timestamp(params["train_end"])


def set_champion(settings: Settings, version: str) -> None:
    client = connect(settings)
    client.set_registered_model_alias(settings.model_name, CHAMPION_ALIAS, version)
    logger.info("Champion của %s giờ là version %s", settings.model_name, version)
