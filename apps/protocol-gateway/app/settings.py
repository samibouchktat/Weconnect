from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(hide_input_in_errors=True)

    redis_host: str = "redis"
    redis_port: int = 6379
    redis_password: SecretStr
    service_token: SecretStr | None = Field(default=None, min_length=32)
