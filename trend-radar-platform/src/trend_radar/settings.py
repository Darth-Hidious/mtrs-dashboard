from __future__ import annotations

from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="TREND_RADAR_", env_file=".env", extra="ignore")

    profile: Path = Path("config/profiles/demo.yaml")
    data_dir: Path = Path(".data")
    plugin_path: str = ""
    contact_email: str = "research@example.org"
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_model: str = "deepseek/deepseek-chat-v3.1"

    @property
    def database_path(self) -> Path:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        return self.data_dir / "trend-radar.sqlite3"

    @property
    def provenance_path(self) -> Path:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        return self.data_dir / "provenance.trig"

    def user_plugin_dir(self, user_id: str = "local") -> Path:
        safe = "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in user_id)[:80] or "local"
        path = self.data_dir / "users" / safe / "plugins"
        path.mkdir(parents=True, exist_ok=True)
        return path
