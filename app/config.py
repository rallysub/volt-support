from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = ROOT / ".env"


class DatabaseSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ENV_FILE, env_file_encoding="utf-8", extra="ignore", hide_input_in_errors=True
    )

    database_url: str = f"sqlite+aiosqlite:///{(ROOT / 'volt.db').as_posix()}"


class Settings(DatabaseSettings):
    jwt_secret: SecretStr
    access_token_minutes: int = Field(default=60, ge=1, le=1440)

    @field_validator("jwt_secret")
    @classmethod
    def validate_jwt_secret(cls, secret: SecretStr) -> SecretStr:
        value = secret.get_secret_value()
        if len(value.encode()) < 32 or value.startswith("replace_with_"):
            raise ValueError("Укажите случайный JWT_SECRET длиной не менее 32 байт.")
        return secret
