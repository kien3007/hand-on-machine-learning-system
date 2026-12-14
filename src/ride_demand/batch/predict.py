"""Dự báo 24 giờ của một ngày cho mọi khu vực bằng model champion."""

import logging
from datetime import date

import pandas as pd

from ride_demand.config import Settings
from ride_demand.db import execute_many
from ride_demand.features.build import BASELINE_COLUMN, build_forecast_features, load_demand
from ride_demand.training import registry
from ride_demand.training.train import predict

logger = logging.getLogger(__name__)

# Chỉ cần 8 ngày cho lag; lấy dư để rolling 7 ngày kết thúc ở t-24 có đủ dữ liệu
HISTORY_DAYS = 14

UPSERT = """
    INSERT INTO predictions
        (zone_id, target_hour, predicted_demand, baseline_demand, model_version)
    VALUES (%s, %s, %s, %s, %s)
    ON CONFLICT (zone_id, target_hour) DO UPDATE SET
        predicted_demand = EXCLUDED.predicted_demand,
        baseline_demand = EXCLUDED.baseline_demand,
        model_version = EXCLUDED.model_version,
        created_at = now()
"""


def forecast_features(settings: Settings, run_date: date) -> pd.DataFrame:
    """Feature đưa vào model cho ngày run_date. Dự báo và theo dõi feature dùng chung."""
    # before=run_date: không được nhìn dữ liệu của ngày đang dự báo
    history = load_demand(settings.data_dir, before=run_date)
    history = history[
        history["pickup_hour"] >= pd.Timestamp(run_date) - pd.Timedelta(days=HISTORY_DAYS)
    ]
    return build_forecast_features(history, run_date)


def run_batch_prediction(settings: Settings, run_date: date) -> int:
    champion = registry.load_champion(settings)
    if champion is None:
        raise RuntimeError("Chưa có model champion, hãy train trước")
    model, version = champion
    features = forecast_features(settings, run_date)

    rows = [
        (int(zone), hour.to_pydatetime(), float(predicted), float(baseline), version)
        for zone, hour, predicted, baseline in zip(
            features["zone_id"],
            features["pickup_hour"],
            predict(model, features),
            features[BASELINE_COLUMN],
            strict=True,
        )
    ]
    logger.info("Dự báo %d dòng cho %s bằng model version %s", len(rows), run_date, version)
    return execute_many(settings, UPSERT, rows)
