"""Toàn bộ cấu hình của dự án nằm ở đây.

Giá trị được đọc từ biến môi trường, nếu không có thì đọc từ file .env.
Cùng một code chạy được trên máy, trong container và trên CI chỉ bằng cách đổi biến.
"""

from pathlib import Path
from urllib.parse import quote

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # extra="ignore": file .env còn chứa biến của service khác, không phải của code Python
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    data_dir: Path = Path("data")
    # File thô một tháng có khoảng 20 triệu dòng; ít hơn mức này là tải thiếu hoặc lỗi
    min_raw_rows: int = 1_000_000

    mlflow_tracking_uri: str = "http://127.0.0.1:5000"
    model_name: str = "ride_demand"
    # Số ngày cuối dùng để dừng sớm (valid) và để chấm điểm (test)
    valid_days: int = 14
    test_days: int = 14
    # Ghi kèm mỗi lần train để biết model sinh ra từ code nào
    git_sha: str = "unknown"

    # 127.0.0.1 chứ không phải "localhost": trên Windows "localhost" thử IPv6 (::1) trước,
    # trong khi Docker chỉ mở cổng trên IPv4, làm mỗi lần kết nối chậm thêm vài giây hoặc treo
    postgres_host: str = "127.0.0.1"
    postgres_port: int = 5432
    postgres_db: str = "ride_demand"
    postgres_user: str = "ride_demand"
    # Không có giá trị mặc định: thiếu mật khẩu thì báo lỗi ngay khi khởi động.
    # SecretStr giúp mật khẩu không bị in ra log.
    postgres_password: SecretStr

    @property
    def database_url(self) -> str:
        # quote: mật khẩu có ký tự như @ hoặc / sẽ làm hỏng URL nếu không mã hóa
        password = quote(self.postgres_password.get_secret_value(), safe="")
        return (
            f"postgresql://{self.postgres_user}:{password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


class WebhookSettings(BaseSettings):
    """Cấu hình riêng của webhook: nó không cần database, chỉ cần Airflow."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    airflow_url: str = "http://127.0.0.1:8080"
    airflow_username: str = "admin"
    airflow_password: SecretStr
    webhook_secret: SecretStr
    retrain_cooldown_hours: int = 24
