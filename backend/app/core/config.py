from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
ROOT_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env file."""

    model_config = SettingsConfigDict(
        env_file=(str(ROOT_DIR / ".env"), str(BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    groq_api_key: str = ""
    groq_supervisor_model: str = "llama-3.3-70b-versatile"
    groq_agent_model: str = "llama-3.3-70b-versatile"
    app_env: str = "development"
    database_path: str = str(BACKEND_DIR / "data" / "ecommerce.db")
    checkpoint_db_path: str = str(BACKEND_DIR / "data" / "checkpoints.db")
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    max_graph_steps: int = 10

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def resolved_database_path(self) -> Path:
        p = Path(self.database_path)
        if not p.is_absolute():
            p = BACKEND_DIR / p
        p.parent.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def resolved_checkpoint_path(self) -> Path:
        p = Path(self.checkpoint_db_path)
        if not p.is_absolute():
            p = BACKEND_DIR / p
        p.parent.mkdir(parents=True, exist_ok=True)
        return p


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
