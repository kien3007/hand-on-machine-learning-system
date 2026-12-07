import pytest
from pydantic import ValidationError

from ride_demand.config import Settings


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch):
    """Xóa biến POSTGRES_* của máy đang chạy để kết quả test không phụ thuộc vào máy."""
    for name in ("HOST", "PORT", "DB", "USER", "PASSWORD"):
        monkeypatch.delenv(f"POSTGRES_{name}", raising=False)


def load_settings() -> Settings:
    # _env_file=None: test không đọc file .env thật
    return Settings(_env_file=None)


def test_reads_values_from_environment(monkeypatch):
    monkeypatch.setenv("POSTGRES_HOST", "db")
    monkeypatch.setenv("POSTGRES_PASSWORD", "secret")

    settings = load_settings()

    assert settings.database_url == "postgresql://ride_demand:secret@db:5432/ride_demand"


def test_encodes_special_characters_in_password(monkeypatch):
    monkeypatch.setenv("POSTGRES_PASSWORD", "p@ss/word")

    assert "p%40ss%2Fword@localhost" in load_settings().database_url


def test_password_is_hidden_when_printed(monkeypatch):
    monkeypatch.setenv("POSTGRES_PASSWORD", "do-not-log-me")

    assert "do-not-log-me" not in repr(load_settings())


def test_fails_fast_without_password():
    with pytest.raises(ValidationError):
        load_settings()
