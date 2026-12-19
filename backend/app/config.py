"""App configuration — everything comes from env vars / .env (see .env.example)."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    app_port: int = 8088
    app_base_url: str = ""
    cups_host: str = "localhost:631"
    print_queue_bw: str = "G3010_BW"
    print_queue_color: str = "G3010_COLOR"
    escl_base_url: str = "http://localhost:8090/eSCL"
    data_dir: Path = Path("./data")
    max_upload_mb: int = 50
    upload_retention_hours: int = 24
    app_auth_mode: str = "none"
    app_password: str = ""
    session_days: int = 30
    agent_max_sheets: int = 20  # most sheets one AI/token print job may use
    tz: str = "Asia/Kolkata"

    @property
    def data_path(self) -> Path:
        p = self.data_dir
        return p if p.is_absolute() else (ROOT / p).resolve()


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    for sub in ("uploads", "scans", "trash", "db", "sessions", "ai", "history"):
        (s.data_path / sub).mkdir(parents=True, exist_ok=True)
    return s
