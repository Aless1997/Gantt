from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base, TimestampMixin
from .enums import ConstraintType, DependencyType, Priority, SchedulingMode, TaskStatus, TaskType, check_in


class Task(TimestampMixin, Base):
    """Attività della WBS.

    - Le date pianificate sono datetime locali (senza fuso orario).
    - `duration_minutes` è durata LAVORATIVA in minuti secondo il calendario applicato.
    - `task_type` è mantenuto dal servizio: 'summary' se ha figli, 'milestone' se
      `is_milestone`, altrimenti 'task'.
    - Per le attività riepilogative start/finish/duration/percent_complete sono calcolati.
    """

    __tablename__ = "task"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("project.id", ondelete="CASCADE"), nullable=False)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("task.id", ondelete="CASCADE"))
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    wbs: Mapped[str] = mapped_column(String(50), nullable=False, default="")

    name: Mapped[str] = mapped_column(String(250), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)

    task_type: Mapped[str] = mapped_column(String(10), nullable=False, default=TaskType.TASK.value)
    is_milestone: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    scheduling_mode: Mapped[str] = mapped_column(String(10), nullable=False, default=SchedulingMode.AUTO.value)

    start: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    finish: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=480)
    # Durata in tempo trascorso (24/7) invece che lavorativo
    duration_elapsed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")

    percent_complete: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    status: Mapped[str] = mapped_column(String(15), nullable=False, default=TaskStatus.NOT_STARTED.value)
    priority: Mapped[str] = mapped_column(String(10), nullable=False, default=Priority.NORMAL.value)

    constraint_type: Mapped[str] = mapped_column(String(10), nullable=False, default=ConstraintType.ASAP.value)
    constraint_date: Mapped[datetime | None] = mapped_column(DateTime)

    calendar_id: Mapped[int | None] = mapped_column(ForeignKey("calendar.id", ondelete="SET NULL"))
    # Responsabile in testo libero (le risorse strutturate arrivano in Fase 3)
    assignee: Mapped[str | None] = mapped_column(String(150))
    work_hours: Mapped[float | None] = mapped_column(Float)

    actual_start: Mapped[datetime | None] = mapped_column(DateTime)
    actual_finish: Mapped[datetime | None] = mapped_column(DateTime)

    # Risultati CPM (calcolati da replan, sola lettura per l'API)
    early_start: Mapped[datetime | None] = mapped_column(DateTime)
    early_finish: Mapped[datetime | None] = mapped_column(DateTime)
    late_start: Mapped[datetime | None] = mapped_column(DateTime)
    late_finish: Mapped[datetime | None] = mapped_column(DateTime)
    total_float: Mapped[int | None] = mapped_column(Integer)  # minuti lavorativi
    is_critical: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")

    project = relationship("Project", back_populates="tasks")
    parent: Mapped[Task | None] = relationship(remote_side="Task.id", back_populates="children")
    children: Mapped[list[Task]] = relationship(back_populates="parent", passive_deletes=True)

    __table_args__ = (
        CheckConstraint(check_in("task_type", TaskType), name="type_valid"),
        CheckConstraint(check_in("scheduling_mode", SchedulingMode), name="mode_valid"),
        CheckConstraint(check_in("status", TaskStatus), name="status_valid"),
        CheckConstraint(check_in("priority", Priority), name="priority_valid"),
        CheckConstraint(check_in("constraint_type", ConstraintType), name="constraint_valid"),
        CheckConstraint("percent_complete >= 0 AND percent_complete <= 100", name="percent_range"),
        CheckConstraint("duration_minutes >= 0", name="duration_positive"),
        CheckConstraint("finish >= start", name="dates_order"),
        CheckConstraint("work_hours IS NULL OR work_hours >= 0", name="work_positive"),
        Index("ix_task_project_parent_order", "project_id", "parent_id", "sort_order"),
    )


class TaskDependency(TimestampMixin, Base):
    """Collegamento predecessore -> successore (FS/SS/FF/SF) con lag in minuti lavorativi (negativo = anticipo)."""

    __tablename__ = "task_dependency"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("project.id", ondelete="CASCADE"), nullable=False, index=True)
    predecessor_id: Mapped[int] = mapped_column(ForeignKey("task.id", ondelete="CASCADE"), nullable=False, index=True)
    successor_id: Mapped[int] = mapped_column(ForeignKey("task.id", ondelete="CASCADE"), nullable=False, index=True)
    dep_type: Mapped[str] = mapped_column(String(2), nullable=False, default=DependencyType.FS.value)
    lag_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # Ritardo in tempo trascorso (24/7) invece che lavorativo
    lag_elapsed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")

    predecessor = relationship("Task", foreign_keys=[predecessor_id])
    successor = relationship("Task", foreign_keys=[successor_id])

    __table_args__ = (
        UniqueConstraint("predecessor_id", "successor_id", name="uq_dependency_pair"),
        CheckConstraint("predecessor_id <> successor_id", name="no_self_link"),
        CheckConstraint(check_in("dep_type", DependencyType), name="type_valid"),
    )
