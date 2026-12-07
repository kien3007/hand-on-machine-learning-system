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

    postgres_host: str = "localhost"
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
