"""Theo dõi feature của một ngày dự báo, ghi kết quả vào bảng feature_stats.

Chạy ngay sau khi dự báo, không cần chờ số thực tế: nhờ vậy biết dữ liệu đầu vào
bất thường sớm hơn một ngày so với khi nhìn sai số của model.
"""

import logging
from datetime import date

import pandas as pd

from ride_demand.batch.predict import forecast_features
from ride_demand.config import Settings
from ride_demand.db import execute_many
from ride_demand.features.build import features_path
from ride_demand.monitoring.drift import MONITORED_COLUMNS, column_stats
from ride_demand.training import registry
from ride_demand.training.train import predict

logger = logging.getLogger(__name__)

UPSERT = """
    INSERT INTO feature_stats
        (day, feature, mean, reference_mean, missing_ratio, zero_ratio, psi, model_version)
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
    ON CONFLICT (day, feature) DO UPDATE SET
        mean = EXCLUDED.mean,
        reference_mean = EXCLUDED.reference_mean,
        missing_ratio = EXCLUDED.missing_ratio,
        zero_ratio = EXCLUDED.zero_ratio,
        psi = EXCLUDED.psi,
        model_version = EXCLUDED.model_version,
        created_at = now()
"""


def training_features(settings: Settings, version: str) -> pd.DataFrame:
    """Đúng những dòng feature mà version này đã học: đây là mốc so sánh."""
    start, end = registry.training_window(settings, version)
    features = pd.read_parquet(features_path(settings.data_dir))
    reference = features[features["pickup_hour"].between(start, end)]
    if reference.empty:
        raise ValueError(f"Bảng feature không còn dữ liệu train của version {version}")
    return reference


def run_feature_monitoring(settings: Settings, run_date: date) -> int:
    champion = registry.load_champion(settings)
    if champion is None:
        raise RuntimeError("Chưa có model champion, hãy train trước")
    model, version = champion

    reference = training_features(settings, version)
    current = forecast_features(settings, run_date)
    reference = reference.assign(prediction=predict(model, reference))
    current = current.assign(prediction=predict(model, current))

    rows = []
    for column in MONITORED_COLUMNS:
        stats = column_stats(reference[column], current[column])
        logger.info("%s %s: psi=%s", run_date, column, stats["psi"])
        rows.append(
            (
                run_date,
                column,
                stats["mean"],
                stats["reference_mean"],
                stats["missing_ratio"],
                stats["zero_ratio"],
                stats["psi"],
                version,
            )
        )
    return execute_many(settings, UPSERT, rows)
