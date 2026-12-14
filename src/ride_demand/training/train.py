"""Train LightGBM, log vào MLflow, qua cổng chất lượng thì gắn champion."""

import logging
from dataclasses import dataclass
from datetime import date

import lightgbm as lgb
import numpy as np
import pandas as pd

from ride_demand.config import Settings
from ride_demand.features.build import (
    BASELINE_COLUMN,
    FEATURE_COLUMNS,
    TARGET_COLUMN,
    features_path,
)
from ride_demand.training import registry
from ride_demand.training.gate import quality_gate
from ride_demand.training.metrics import wape

mlflow = registry.mlflow
logger = logging.getLogger(__name__)

# Tham số cố định, đủ tốt để thắng baseline. Không tuning vì trọng tâm là serving.
PARAMS = {
    # L1 (sai số tuyệt đối) khớp với metric WAPE
    "objective": "regression_l1",
    "learning_rate": 0.05,
    "num_leaves": 63,
    "min_data_in_leaf": 100,
    "feature_fraction": 0.9,
    "seed": 42,
    "verbosity": -1,
}
MAX_ROUNDS = 2000
EARLY_STOPPING_ROUNDS = 50


@dataclass(frozen=True)
class Split:
    train: pd.DataFrame
    valid: pd.DataFrame
    test: pd.DataFrame


def time_split(features: pd.DataFrame, valid_days: int, test_days: int) -> Split:
    """Chia theo thời gian: test là những ngày mới nhất, valid ngay trước đó.

    Không xáo trộn ngẫu nhiên, vì như vậy model sẽ được học từ tương lai.
    """
    end = features["pickup_hour"].max().normalize() + pd.Timedelta(days=1)
    test_start = end - pd.Timedelta(days=test_days)
    valid_start = test_start - pd.Timedelta(days=valid_days)
    hour = features["pickup_hour"]
    split = Split(
        train=features[hour < valid_start],
        valid=features[(hour >= valid_start) & (hour < test_start)],
        test=features[hour >= test_start],
    )
    if split.train.empty:
        raise ValueError("Không đủ dữ liệu để train, hãy tải thêm tháng")
    return split


def fit(split: Split, params: dict = PARAMS) -> lgb.Booster:
    def dataset(frame: pd.DataFrame, reference: lgb.Dataset | None = None) -> lgb.Dataset:
        return lgb.Dataset(
            frame[FEATURE_COLUMNS],
            label=frame[TARGET_COLUMN],
            categorical_feature=["zone_id"],
            reference=reference,
        )

    train_set = dataset(split.train)
    return lgb.train(
        params,
        train_set,
        num_boost_round=MAX_ROUNDS,
        valid_sets=[dataset(split.valid, reference=train_set)],
        callbacks=[lgb.early_stopping(EARLY_STOPPING_ROUNDS, verbose=False)],
    )


def predict(model: lgb.Booster, features: pd.DataFrame) -> np.ndarray:
    # Số cuốc không thể âm
    return np.clip(model.predict(features[FEATURE_COLUMNS]), 0, None)


def run_training(settings: Settings, run_date: date | None = None) -> bool:
    """Trả về True nếu model mới được lên champion."""
    features = pd.read_parquet(features_path(settings.data_dir))
    if run_date is not None:
        features = features[features["pickup_hour"] < pd.Timestamp(run_date)]
    split = time_split(features, settings.valid_days, settings.test_days)

    client = registry.connect(settings)
    mlflow.set_experiment(settings.model_name)
    # Lấy champion trước khi train: nếu registry lỗi thì dừng sớm
    champion = registry.load_champion(settings)

    with mlflow.start_run(tags={"git_sha": settings.git_sha}):
        model = fit(split)

        actual = split.test[TARGET_COLUMN]
        candidate_wape = wape(actual, predict(model, split.test))
        baseline_wape = wape(actual, split.test[BASELINE_COLUMN])
        champion_wape = wape(actual, predict(champion[0], split.test)) if champion else None
        result = quality_gate(candidate_wape, baseline_wape, champion_wape)

        mlflow.log_params(PARAMS | {"best_iteration": model.best_iteration})
        mlflow.log_params(
            {
                "train_start": split.train["pickup_hour"].min(),
                "train_end": split.train["pickup_hour"].max(),
                "test_start": split.test["pickup_hour"].min(),
                "test_end": split.test["pickup_hour"].max(),
            }
        )
        metrics = {"test_wape": candidate_wape, "baseline_wape": baseline_wape}
        if champion_wape is not None:
            metrics["champion_wape"] = champion_wape
        mlflow.log_metrics(metrics)
        mlflow.set_tags({"gate_passed": result.passed, "gate_reason": result.reason})
        model_info = mlflow.lightgbm.log_model(
            model, name="model", input_example=split.test[FEATURE_COLUMNS].head(5)
        )

    logger.info(
        "WAPE model=%.4f baseline=%.4f champion=%s", candidate_wape, baseline_wape, champion_wape
    )
    if not result.passed:
        logger.warning("Không qua cổng chất lượng: %s. Giữ nguyên champion.", result.reason)
        return False

    version = mlflow.register_model(model_info.model_uri, settings.model_name).version
    client.set_model_version_tag(settings.model_name, version, "test_wape", f"{candidate_wape:.4f}")
    registry.set_champion(settings, version)
    return True
