from __future__ import annotations

from sqlalchemy import Boolean, CheckConstraint, Float, ForeignKey, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base, TimestampMixin
from .enums import ResourceType, check_in


class Resource(TimestampMixin, Base):
    """Risorsa: persona, macchina, reparto, centro di lavoro, fornitore...

    Disponibilità giornaliera (ore) = ore lavorative del calendario della risorsa
    × unità massime × efficienza. Es. reparto di 3 persone: max_units = 3.
    """

    __tablename__ = "resource"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(20), nullable=False, default=ResourceType.PERSON.value)
    description: Mapped[str | None] = mapped_column(Text)
    max_units: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    calendar_id: Mapped[int | None] = mapped_column(ForeignKey("calendar.id", ondelete="SET NULL"))
    hourly_cost: Mapped[float | None] = mapped_column(Numeric(12, 2, asdecimal=False))
    efficiency: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    notes: Mapped[str | None] = mapped_column(Text)

    calendar = relationship("Calendar")

    __table_args__ = (
        CheckConstraint(check_in("resource_type", ResourceType), name="type_valid"),
        CheckConstraint("max_units > 0 AND max_units <= 1000", name="max_units_range"),
        CheckConstraint("efficiency > 0 AND efficiency <= 2", name="efficiency_range"),
        CheckConstraint("hourly_cost IS NULL OR hourly_cost >= 0", name="cost_positive"),
    )


class ResourceAssignment(TimestampMixin, Base):
    """Assegnazione di una risorsa a un'attività foglia.

    Unità fisse (come MS Project): `units` = quota di allocazione (1 = 100% di una unità);
    `work_hours` = ore di lavoro previste = durata lavorativa dell'attività (ore) × units,
    ricalcolate a ogni ripianificazione. Le date dell'assegnazione coincidono con quelle dell'attività.
    """

    __tablename__ = "resource_assignment"

    id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("task.id", ondelete="CASCADE"), nullable=False, index=True)
    resource_id: Mapped[int] = mapped_column(ForeignKey("resource.id", ondelete="RESTRICT"), nullable=False, index=True)
    units: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    work_hours: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    role: Mapped[str | None] = mapped_column(String(100))

    resource = relationship("Resource")
    task = relationship("Task")

    __table_args__ = (
        UniqueConstraint("task_id", "resource_id", name="uq_assignment_pair"),
        CheckConstraint("units > 0 AND units <= 1000", name="units_range"),
        CheckConstraint("work_hours >= 0", name="work_positive"),
    )
