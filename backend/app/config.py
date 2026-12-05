"""Configurazione applicativa.

Tutti i percorsi sono locali. La cartella dati predefinita è `<repo>/data` e può
essere cambiata con la variabile d'ambiente PLANNER_DATA_DIR.
"""
from __future__ import annotations

import sys
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]

# Versione portabile (eseguibile PyInstaller): i file del programma sono nella cartella del pacchetto
# (sys._MEIPASS), i dati nella cartella «data» accanto a Planner.exe, così viaggiano insieme.
FROZEN = bool(getattr(sys, "frozen", False))
if FROZEN:
    BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    DEFAULT_DATA_DIR = Path(sys.executable).resolve().parent / "data"
    DEFAULT_DIST = BUNDLE_DIR / "frontend_dist"
else:
    BUNDLE_DIR = REPO_ROOT / "backend"
    DEFAULT_DATA_DIR = REPO_ROOT / "data"
    DEFAULT_DIST = REPO_ROOT / "frontend" / "dist"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="PLANNER_", env_file=None)

    data_dir: Path = DEFAULT_DATA_DIR
    db_filename: str = "planner.db"
    host: str = "127.0.0.1"
    port: int = 8765
    # Cartella della build del frontend servita in produzione
    frontend_dist: Path = DEFAULT_DIST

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
