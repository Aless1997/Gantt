from __future__ import annotations

from datetime import date

from sqlalchemy import JSON, Boolean, CheckConstraint, Date, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base, TimestampMixin


class Calendar(TimestampMixin, Base):
    """Calendario di lavoro: settimana tipo + eccezioni (festività, chiusure, turni speciali)."""

    __tablename__ = "calendar"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # Ore che compongono "1 giorno" di durata (come l'opzione "ore al giorno" di MS Project)
    hours_per_day: Mapped[float] = mapped_column(Float, default=8.0, nullable=False)

    working_times: Mapped[list[CalendarWorkingTime]] = relationship(
        back_populates="calendar", cascade="all, delete-orphan", order_by="(CalendarWorkingTime.weekday, CalendarWorkingTime.start_minute)"
    )
    exceptions: Mapped[list[CalendarException]] = relationship(
        back_populates="calendar", cascade="all, delete-orphan", order_by="CalendarException.start_date"
    )

    __table_args__ = (CheckConstraint("hours_per_day > 0 AND hours_per_day <= 24", name="hours_per_day_range"),)


class CalendarWorkingTime(Base):
    """Intervallo lavorativo della settimana tipo. weekday: 0=lunedì ... 6=domenica. Minuti dalla mezzanotte."""

    __tablename__ = "calendar_working_time"

    id: Mapped[int] = mapped_column(primary_key=True)
    calendar_id: Mapped[int] = mapped_column(ForeignKey("calendar.id", ondelete="CASCADE"), nullable=False, index=True)
    weekday: Mapped[int] = mapped_column(Integer, nullable=False)
    start_minute: Mapped[int] = mapped_column(Integer, nullable=False)
    end_minute: Mapped[int] = mapped_column(Integer, nullable=False)

    calendar: Mapped[Calendar] = relationship(back_populates="working_times")

    __table_args__ = (
        CheckConstraint("weekday BETWEEN 0 AND 6", name="weekday_range"),
        CheckConstraint("start_minute >= 0 AND end_minute <= 1440 AND start_minute < end_minute", name="interval_valid"),
    )


class CalendarException(TimestampMixin, Base):
    """Eccezione al calendario per un intervallo di date.

    - `intervals` vuoto/null  -> giorni non lavorativi (festività, chiusura).
    - `intervals` valorizzato -> orario speciale che sostituisce la settimana tipo
      (es. turno straordinario del sabato), lista di [inizio_min, fine_min].
    - `recurring_yearly` -> si ripete ogni anno nello stesso giorno/mese (festività fisse).
    """

    __tablename__ = "calendar_exception"

    id: Mapped[int] = mapped_column(primary_key=True)
    calendar_id: Mapped[int] = mapped_column(ForeignKey("calendar.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    recurring_yearly: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    intervals: Mapped[list[list[int]] | None] = mapped_column(JSON)

    calendar: Mapped[Calendar] = relationship(back_populates="exceptions")

    __table_args__ = (CheckConstraint("start_date <= end_date", name="date_order"),)
