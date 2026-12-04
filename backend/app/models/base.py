from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, MetaData, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# Convenzione di naming esplicita: necessaria per migrazioni Alembic affidabili su SQLite.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


def local_now() -> datetime:
    """Ora locale al secondo. Tutte le date dell'applicazione sono locali (SQLite CURRENT_TIMESTAMP è UTC)."""
    return datetime.now().replace(microsecond=0)


class TimestampMixin:
    # server_default resta solo come rete di sicurezza per inserimenti SQL diretti
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=local_now, server_default=func.current_timestamp(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=local_now, onupdate=local_now, server_default=func.current_timestamp(), nullable=False
    )
