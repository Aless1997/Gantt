"""Esecuzione programmatica delle migrazioni Alembic (all'avvio e nei test).

Su SQLite alcune migrazioni ricostruiscono le tabelle (copia → elimina → rinomina). Con le chiavi
esterne attive l'eliminazione della tabella originale propagherebbe le cancellazioni (ON DELETE
CASCADE) alle tabelle collegate: per questo le migrazioni girano con `foreign_keys=OFF` e al termine
viene eseguito `PRAGMA foreign_key_check`; se trova violazioni la migrazione è annullata.
"""
from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.engine import Engine

from .config import BUNDLE_DIR

# Cartella con alembic.ini e alembic/ (nel pacchetto portabile sono copiati nella cartella del pacchetto)
BACKEND_DIR = BUNDLE_DIR


class MigrationError(RuntimeError):
    pass


def alembic_config() -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    return cfg


def upgrade_to_head(engine: Engine) -> None:
    cfg = alembic_config()
    with engine.connect() as conn:
        # PRAGMA foreign_keys non ha effetto dentro una transazione: va impostato prima di iniziarla.
        conn.exec_driver_sql("PRAGMA foreign_keys=OFF")
        conn.commit()
        try:
            with conn.begin():
                cfg.attributes["connection"] = conn
                command.upgrade(cfg, "head")
                problems = conn.execute(text("PRAGMA foreign_key_check")).fetchall()
                if problems:
                    raise MigrationError(f"Migrazione annullata: violazioni di chiavi esterne {problems[:5]}")
        finally:
            conn.exec_driver_sql("PRAGMA foreign_keys=ON")
            conn.commit()
