"""Valori ammessi (memorizzati come stringhe nel DB, con CHECK constraint)."""
from __future__ import annotations

from enum import StrEnum


class ProjectStatus(StrEnum):
    DRAFT = "draft"  # bozza
    PLANNED = "planned"  # pianificato
    IN_PROGRESS = "in_progress"  # in corso
    ON_HOLD = "on_hold"  # sospeso
    COMPLETED = "completed"  # completato
    CANCELLED = "cancelled"  # annullato


class Priority(StrEnum):
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    URGENT = "urgent"


class ProjectType(StrEnum):
    PROJECT = "project"  # progetto
    PRODUCTION_ORDER = "production_order"  # commessa produttiva
    MAINTENANCE = "maintenance"  # manutenzione
    OTHER = "other"  # altro


class TaskStatus(StrEnum):
    NOT_STARTED = "not_started"
    IN_PROGRESS = "in_progress"
    BLOCKED = "blocked"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class TaskType(StrEnum):
    TASK = "task"
    SUMMARY = "summary"
    MILESTONE = "milestone"


class SchedulingMode(StrEnum):
    AUTO = "auto"
    MANUAL = "manual"


class DependencyType(StrEnum):
    FS = "FS"
    SS = "SS"
    FF = "FF"
    SF = "SF"


class ConstraintType(StrEnum):
    """Vincoli di data (come MS Project)."""

    ASAP = "ASAP"  # il prima possibile
    ALAP = "ALAP"  # il più tardi possibile
    SNET = "SNET"  # non iniziare prima di
    SNLT = "SNLT"  # non iniziare dopo
    FNET = "FNET"  # non finire prima di
    FNLT = "FNLT"  # non finire dopo
    MSO = "MSO"  # deve iniziare il
    MFO = "MFO"  # deve finire il


DATED_CONSTRAINTS = {"SNET", "SNLT", "FNET", "FNLT", "MSO", "MFO"}


class ScheduleFrom(StrEnum):
    START = "start"  # pianificazione in avanti dalla data di inizio
    FINISH = "finish"  # pianificazione a ritroso dalla data di fine


def check_in(column: str, enum_cls: type[StrEnum]) -> str:
    values = ", ".join(f"'{v.value}'" for v in enum_cls)
    return f"{column} IN ({values})"


class ResourceType(StrEnum):
    PERSON = "person"  # persona
    MACHINE = "machine"  # macchina
    DEPARTMENT = "department"  # reparto
    WORK_CENTER = "work_center"  # centro di lavoro
    SUPPLIER = "supplier"  # fornitore
    OTHER = "other"  # altro
