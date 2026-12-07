from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL


class Settings(BaseSettings):
    model_config = SettingsConfigDict(hide_input_in_errors=True)

    postgres_host: str = "postgres"
    postgres_port: int = 5432
    postgres_db: str = "weconnect"
    postgres_user: str = "weconnect"
    postgres_password: SecretStr
    redis_host: str = "redis"
    redis_port: int = 6379
    redis_password: SecretStr
    service_token: SecretStr | None = Field(default=None, min_length=32)

    smtp_host: str = ""
    smtp_port: int = Field(default=1025, ge=1, le=65535)
    smtp_from: str = "weconnect@weconnect.local"
    smtp_starttls: bool = False
    smtp_user: str = ""
    smtp_password: SecretStr | None = None

    @property
    def database_url(self) -> URL:
        return URL.create(
            "postgresql+asyncpg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )
