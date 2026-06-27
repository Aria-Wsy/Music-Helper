from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file="../.env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "development"
    database_url: str = "sqlite:///./musclass.db"
    storage_dir: Path = Path("./storage")
    backend_cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    backend_cors_origin_regex: str | None = (
        r"http://(localhost|127\.0\.0\.1|0\.0\.0\.0|\[::1\])(:\d+)?"
    )
    max_video_seconds: int = 600
    render_sample_rate: int = 48_000

    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/1"

    deepseek_api_key: str | None = None
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_router_model: str = "deepseek-v4-flash"
    deepseek_planner_model: str = "deepseek-v4-pro"

    elevenlabs_api_key: str | None = None
    aimi_api_token: str | None = None
    audioshake_api_key: str | None = None
    mureka_api_key: str | None = None
    mureka_base_url: str = "https://api.mureka.cn"
    mureka_model: str = "auto"
    mubert_customer_id: str | None = None
    mubert_access_token: str | None = None
    stability_api_key: str | None = None
    cyanite_api_key: str | None = None

    request_timeout_seconds: float = Field(default=60.0, ge=5.0)

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.backend_cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.storage_dir.mkdir(parents=True, exist_ok=True)
    return settings
