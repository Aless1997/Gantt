from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, ForeignKey, Index, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base, TimestampMixin
from .enums import Priority, ProjectStatus, ProjectType, ScheduleFrom, check_in


class Project(TimestampMixin, Base):
    """Progetto o commessa. Un progetto può avere commesse/ordini figli (parent_project_id)."""

    __tablename__ = "project"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    client: Mapped[str | None] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    manager: Mapped[str | None] = mapped_column(String(150))
    project_type: Mapped[str] = mapped_column(String(30), default=ProjectType.PROJECT.value, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default=ProjectStatus.DRAFT.value, nullable=False)
    priority: Mapped[str] = mapped_column(String(10), default=Priority.NORMAL.value, nullable=False)

    # Data di inizio della pianificazione (le attività automatiche non iniziano prima)
    planned_start: Mapped[date] = mapped_column(Date, nullable=False)
    # Data fine prevista/obiettivo (consegna). La fine calcolata viene confrontata con questa.
    planned_finish: Mapped[date | None] = mapped_column(Date)
    actual_start: Mapped[date | None] = mapped_column(Date)
    actual_finish: Mapped[date | None] = mapped_column(Date)

    budget: Mapped[float | None] = mapped_column(Numeric(14, 2, asdecimal=False))
    notes: Mapped[str | None] = mapped_column(Text)
    color: Mapped[str] = mapped_column(String(7), default="#2563eb", nullable=False)

    # Direzione di pianificazione: in avanti da planned_start o a ritroso da planned_finish
    schedule_from: Mapped[str] = mapped_column(String(10), default=ScheduleFrom.START.value, server_default="start", nullable=False)

    calendar_id: Mapped[int] = mapped_column(ForeignKey("calendar.id", ondelete="RESTRICT"), nullable=False)
    parent_project_id: Mapped[int | None] = mapped_column(ForeignKey("project.id", ondelete="SET NULL"))

    is_template: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime)

    calendar = relationship("Calendar")
    parent_project: Mapped[Project | None] = relationship(remote_side="Project.id", back_populates="child_projects")
    child_projects: Mapped[list[Project]] = relationship(back_populates="parent_project")
    tasks = relationship("Task", back_populates="project", cascade="all, delete-orphan", passive_deletes=True)

    __table_args__ = (
        CheckConstraint(check_in("status", ProjectStatus), name="status_valid"),
        CheckConstraint(check_in("priority", Priority), name="priority_valid"),
        CheckConstraint(check_in("project_type", ProjectType), name="type_valid"),
        CheckConstraint("planned_finish IS NULL OR planned_finish >= planned_start", name="planned_dates_order"),
        CheckConstraint(check_in("schedule_from", ScheduleFrom), name="schedule_from_valid"),
        CheckConstraint("actual_finish IS NULL OR actual_start IS NULL OR actual_finish >= actual_start", name="actual_dates_order"),
        Index("ix_project_status", "status"),
        Index("ix_project_archived", "archived_at"),
    )
