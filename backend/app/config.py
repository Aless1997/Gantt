"""Configurazione applicativa.

Tutti i percorsi sono locali. La cartella dati predefinita è `<repo>/data` e può
essere cambiata con la variabile d'ambiente PLANNER_DATA_DIR.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="PLANNER_", env_file=None)

    data_dir: Path = REPO_ROOT / "data"
    db_filename: str = "planner.db"
    host: str = "127.0.0.1"
    port: int = 8765
    # Cartella della build del frontend servita in produzione
    frontend_dist: Path = REPO_ROOT / "frontend" / "dist"

    @property
    def db_path(self) -> Path:
        return self.data_dir / self.db_filename

    @property
    def backup_dir(self) -> Path:
        return self.data_dir / "backups"

    @property
    def log_dir(self) -> Path:
        return self.data_dir / "logs"

    @property
    def database_url(self) -> str:
        return f"sqlite:///{self.db_path.as_posix()}"


@lru_cache
def get_settings() -> Settings:
    return Settings()
