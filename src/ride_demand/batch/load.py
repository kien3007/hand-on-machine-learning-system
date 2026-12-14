"""Nạp số thực tế và danh sách khu vực vào PostgreSQL."""

import logging
from datetime import date, timedelta

import pandas as pd

from ride_demand.config import Settings
from ride_demand.data.download import zone_lookup_path
from ride_demand.data.validate import LAST_ZONE_ID
from ride_demand.db import execute_many
from ride_demand.features.build import load_demand

logger = logging.getLogger(__name__)

UPSERT_ACTUALS = """
    INSERT INTO actuals (zone_id, target_hour, demand) VALUES (%s, %s, %s)
    ON CONFLICT (zone_id, target_hour) DO UPDATE SET demand = EXCLUDED.demand
"""

UPSERT_ZONES = """
    INSERT INTO zones (zone_id, borough, zone_name) VALUES (%s, %s, %s)
    ON CONFLICT (zone_id) DO UPDATE SET
        borough = EXCLUDED.borough, zone_name = EXCLUDED.zone_name
"""


def load_actuals(settings: Settings, day: date) -> int:
    """Nạp số cuốc thật của một ngày đã qua."""
    demand = load_demand(settings.data_dir, before=day + timedelta(days=1))
    demand = demand[demand["pickup_hour"] >= pd.Timestamp(day)]
    if demand.empty:
        raise ValueError(f"Không có dữ liệu thực tế cho ngày {day}")

    rows = [
        (int(row.zone_id), row.pickup_hour.to_pydatetime(), int(row.demand))
        for row in demand.itertuples()
    ]
    return execute_many(settings, UPSERT_ACTUALS, rows)


def load_zones(settings: Settings) -> int:
    zones = pd.read_csv(zone_lookup_path(settings.data_dir))
    zones = zones[zones["LocationID"] <= LAST_ZONE_ID].fillna("Unknown")
    rows = [(int(row.LocationID), str(row.Borough), str(row.Zone)) for row in zones.itertuples()]
    return execute_many(settings, UPSERT_ZONES, rows)
