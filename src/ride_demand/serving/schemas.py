"""Kiểu dữ liệu trả về của API. FastAPI dùng các class này để kiểm tra và sinh Swagger."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class Status(BaseModel):
    status: str = Field(examples=["ok"])


class Zone(BaseModel):
    zone_id: int = Field(examples=[132])
    borough: str = Field(examples=["Queens"])
    zone_name: str = Field(examples=["JFK Airport"])


class Prediction(BaseModel):
    # "model_" là tiền tố Pydantic giữ riêng, tắt cảnh báo để dùng được tên model_version
    model_config = ConfigDict(protected_namespaces=())

    target_hour: datetime = Field(description="Giờ được dự báo (giờ New York)")
    predicted_demand: float = Field(description="Số cuốc dự báo", examples=[123.4])
    model_version: str = Field(examples=["3"])
    created_at: datetime = Field(description="Thời điểm tạo dự báo")


class PredictionList(BaseModel):
    zone_id: int
    count: int
    predictions: list[Prediction]
