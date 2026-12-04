from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base, TimestampMixin


class Baseline(TimestampMixin, Base):
    """Istantanea del piano di un progetto (fino a 11 baseline: numeri 0-10, come MS Project)."""

    __tablename__ = "baseline"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("project.id", ondelete="CASCADE"), nullable=False, index=True)
    number: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    project_start: Mapped[datetime | None] = mapped_column(DateTime)
    project_finish: Mapped[datetime | None] = mapped_column(DateTime)

    tasks: Mapped[list[BaselineTask]] = relationship(back_populates="baseline", cascade="all, delete-orphan", passive_deletes=True)

    __table_args__ = (
        UniqueConstraint("project_id", "number", name="uq_baseline_project_number"),
        CheckConstraint("number BETWEEN 0 AND 10", name="number_range"),
    )


class BaselineTask(Base):
    """Valori di un'attività al momento del salvataggio della baseline."""

    __tablename__ = "baseline_task"

    id: Mapped[int] = mapped_column(primary_key=True)
    baseline_id: Mapped[int] = mapped_column(ForeignKey("baseline.id", ondelete="CASCADE"), nullable=False, index=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("task.id", ondelete="CASCADE"), nullable=False, index=True)
    start: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    finish: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    percent_complete: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    is_milestone: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    work_hours: Mapped[float | None] = mapped_column(Float)

    baseline: Mapped[Baseline] = relationship(back_populates="tasks")

    __table_args__ = (UniqueConstraint("baseline_id", "task_id", name="uq_baseline_task_pair"),)


class BaselineAssignment(Base):
    """Carico risorse previsto al momento della baseline."""

    __tablename__ = "baseline_assignment"

    id: Mapped[int] = mapped_column(primary_key=True)
    baseline_id: Mapped[int] = mapped_column(ForeignKey("baseline.id", ondelete="CASCADE"), nullable=False, index=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("task.id", ondelete="CASCADE"), nullable=False)
    resource_id: Mapped[int] = mapped_column(ForeignKey("resource.id", ondelete="CASCADE"), nullable=False)
    units: Mapped[float] = mapped_column(Float, nullable=False)
    work_hours: Mapped[float] = mapped_column(Float, nullable=False)
