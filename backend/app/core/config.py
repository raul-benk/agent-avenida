from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Agent ZOI Backend"
    environment: str = "local"
    debug: bool = False
    host: str = "0.0.0.0"
    port: int = 3232
    api_v1_prefix: str = "/api/v1"
    database_url: str = "postgresql+psycopg://agent_zoi:agent_zoi@localhost:5432/agent_zoi"
    cors_allowed_origins: str = "http://localhost:8080,http://127.0.0.1:8080,http://localhost:3000,http://127.0.0.1:3000"
    openai_api_key: str | None = None
    openai_model_maestro: str = "gpt-5-mini"
    openai_model_communicator: str = "gpt-5-mini"
    openai_timeout_seconds: float = 30.0
    langfuse_public_key: str | None = None
    langfuse_secret_key: str | None = None
    langfuse_host: str = "https://cloud.langfuse.com"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_allowed_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_allowed_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
