from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    scraper_api_token: str = ""
    host: str = "0.0.0.0"
    port: int = 8000
    log_level: str = "info"

    respect_robots_txt: bool = True
    enable_js_render: bool = False
    default_timeout_ms: int = 15_000
    max_markdown_chars: int = 120_000
    per_domain_min_interval_sec: float = 1.0
    cache_ttl_seconds: int = 600
    max_concurrent_fetches: int = 8

    user_agent: str = "AuthenticProfileLeadBot/1.0 (+https://authenticprofile.com)"


@lru_cache
def get_settings() -> Settings:
    return Settings()
