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
    ghl_pit_token: str = ""
    ghl_location_id: str = ""
    ghl_timezone: str = "America/Sao_Paulo"
    ghl_calendar_video_id: str = "xGS10kYiecPS0nOqoTvR"
    ghl_calendar_visit_id: str = "1o6YCIVY1SopSv4oOK8K"
    ghl_workflow_escalation_id: str = "5cb2749c-cfcc-4ef0-88d6-c39db34bfd51"
    ghl_workflow_close_id: str = "aa3fb8d4-f8d4-4340-9279-a4782b820ae4"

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
