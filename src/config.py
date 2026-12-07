from __future__ import annotations

from pathlib import Path
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Centralized configuration supporting Phase 1 (Local DuckDB) and Phase 2 (Docker/S3/Postgres)."""

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Infrastructure Backends (Phase 1 defaults: local + duckdb)
    storage_backend: str = Field(default="local", alias="STORAGE_BACKEND")
    warehouse_backend: str = Field(default="duckdb", alias="WAREHOUSE_BACKEND")
    user_timezone: str = Field(default="Asia/Ho_Chi_Minh", alias="USER_TIMEZONE")

    # Local Paths
    data_rel_dir: str = Field(default="data", alias="DATA_DIR")
    duckdb_rel_path: str = Field(
        default="data/warehouse/youtube_music.duckdb", alias="DUCKDB_PATH"
    )
    ytmusic_auth_rel_path: str = Field(
        default="browser.json", alias="YTMUSIC_AUTH_PATH"
    )

    # External API Keys
    youtube_api_key: str = Field(default="", alias="YOUTUBE_API_KEY")
    lastfm_api_key: str = Field(default="", alias="LASTFM_API_KEY")
    gemini_api_key: str = Field(default="", alias="GEMINI_API_KEY")
    gemini_model: str = Field(default="gemini-2.5-flash", alias="GEMINI_MODEL")

    @property
    def data_dir(self) -> Path:
        p = Path(self.data_rel_dir)
        return p if p.is_absolute() else PROJECT_ROOT / p

    @property
    def landing_takeout_dir(self) -> Path:
        return self.data_dir / "landing_takeout"

    @property
    def bronze_dir(self) -> Path:
        return self.data_dir / "bronze"

    @property
    def cache_dir(self) -> Path:
        return self.data_dir / "cache"

    @property
    def state_dir(self) -> Path:
        return self.data_dir / "state"

    @property
    def warehouse_dir(self) -> Path:
        return self.data_dir / "warehouse"

    @property
    def duckdb_path(self) -> Path:
        p = Path(self.duckdb_rel_path)
        return p if p.is_absolute() else PROJECT_ROOT / p

    @property
    def ytmusic_auth_path(self) -> Path:
        p = Path(self.ytmusic_auth_rel_path)
        return p if p.is_absolute() else PROJECT_ROOT / p

    @property
    def dbt_project_dir(self) -> Path:
        return PROJECT_ROOT / "dbt_youtube_music"

    def ensure_directories(self) -> None:
        for directory in (
            self.landing_takeout_dir,
            self.bronze_dir,
            self.cache_dir,
            self.state_dir,
            self.warehouse_dir,
        ):
            directory.mkdir(parents=True, exist_ok=True)


def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_directories()
    return settings
