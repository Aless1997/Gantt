from __future__ import annotations

import re
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

from ..models.enums import (
    ConstraintType,
    DependencyType,
    Priority,
    ProjectStatus,
    ProjectType,
    ScheduleFrom,
    SchedulingMode,
    TaskStatus,
)

Str200 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Code = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


def _strip_or_none(v):
    if isinstance(v, str):
        v = v.strip()
        return v or None
    return v


# ============================================================ calendari
class WorkingTimeIn(BaseModel):
    weekday: int = Field(ge=0, le=6)
    start_minute: int = Field(ge=0, le=1440)
    end_minute: int = Field(ge=0, le=1440)


class WorkingTimeOut(ORM, WorkingTimeIn):
    id: int


class CalendarExceptionIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]
    start_date: date
    end_date: date
    recurring_yearly: bool = False
    intervals: list[tuple[int, int]] | None = None

    @model_validator(mode="after")
    def _check(self):
        if self.end_date < self.start_date:
            raise ValueError("La data di fine deve essere uguale o successiva alla data di inizio")
        for a, b in self.intervals or []:
            if not (0 <= a < b <= 1440):
                raise ValueError("Intervallo orario dell'eccezione non valido")
        return self


class CalendarExceptionOut(ORM):
    id: int
    calendar_id: int
    name: str
    start_date: date
    end_date: date
    recurring_yearly: bool
    intervals: list[tuple[int, int]] | None


class CalendarCreate(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    description: str | None = None
    hours_per_day: float = Field(default=8.0, gt=0, le=24)
    working_times: list[WorkingTimeIn] | None = None  # se None copia la settimana standard
    copy_from_id: int | None = None


class CalendarUpdate(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)] | None = None
    description: str | None = None
    hours_per_day: float | None = Field(default=None, gt=0, le=24)
    is_default: bool | None = None
    working_times: list[WorkingTimeIn] | None = None


class CalendarOut(ORM):
    id: int
    name: str
    description: str | None
    is_default: bool
    hours_per_day: float
    working_times: list[WorkingTimeOut]
    exceptions: list[CalendarExceptionOut]


class CalendarSummary(ORM):
    id: int
    name: str
    is_default: bool
    hours_per_day: float


class NonWorkingOut(BaseModel):
    calendar_id: int
    start: date
    end: date
    days: list[date]
    day_start_minute: int
    day_end_minute: int


# ============================================================ progetti
class ProjectBase(BaseModel):
    name: Str200
    client: str | None = Field(default=None, max_length=200)
    description: str | None = None
    manager: str | None = Field(default=None, max_length=150)
    project_type: ProjectType = ProjectType.PROJECT
    status: ProjectStatus = ProjectStatus.DRAFT
    priority: Priority = Priority.NORMAL
    planned_start: date
    planned_finish: date | None = None
    actual_start: date | None = None
    actual_finish: date | None = None
    budget: float | None = Field(default=None, ge=0)
    notes: str | None = None
    color: str = "#2563eb"
    calendar_id: int | None = None
    parent_project_id: int | None = None
    is_template: bool = False
    schedule_from: ScheduleFrom = ScheduleFrom.START

    _strip = field_validator("client", "description", "manager", "notes", mode="before")(_strip_or_none)

    @field_validator("color")
    @classmethod
    def _color(cls, v: str) -> str:
        if not HEX.match(v):
            raise ValueError("Colore non valido (formato #RRGGBB)")
        return v.lower()

    @model_validator(mode="after")
    def _dates(self):
        if self.planned_finish and self.planned_finish < self.planned_start:
            raise ValueError("La data di fine prevista non può precedere la data di inizio prevista")
        if self.actual_finish and self.actual_start and self.actual_finish < self.actual_start:
            raise ValueError("La data di fine effettiva non può precedere la data di inizio effettiva")
        if self.schedule_from == ScheduleFrom.FINISH and not self.planned_finish:
            raise ValueError("La pianificazione a ritroso richiede la data di fine prevista (consegna)")
        return self


class ProjectCreate(ProjectBase):
    code: Code
    template_id: int | None = None  # crea da modello


class ProjectUpdate(BaseModel):
    """Aggiornamento parziale: solo i campi presenti vengono modificati."""

    code: Code | None = None
    name: Str200 | None = None
    client: str | None = Field(default=None, max_length=200)
    description: str | None = None
    manager: str | None = Field(default=None, max_length=150)
    project_type: ProjectType | None = None
    status: ProjectStatus | None = None
    priority: Priority | None = None
    planned_start: date | None = None
    planned_finish: date | None = None
    actual_start: date | None = None
    actual_finish: date | None = None
    budget: float | None = Field(default=None, ge=0)
    notes: str | None = None
    color: str | None = None
    calendar_id: int | None = None
    parent_project_id: int | None = None
    is_template: bool | None = None
    schedule_from: ScheduleFrom | None = None

    _strip = field_validator("client", "description", "manager", "notes", mode="before")(_strip_or_none)

    @field_validator("color")
    @classmethod
    def _color(cls, v: str | None) -> str | None:
        if v is not None and not HEX.match(v):
            raise ValueError("Colore non valido (formato #RRGGBB)")
        return v.lower() if v else v


class ProjectOut(ORM):
    id: int
    code: str
    name: str
    client: str | None
    description: str | None
    manager: str | None
    project_type: str
    status: str
    priority: str
    planned_start: date
    planned_finish: date | None
    actual_start: date | None
    actual_finish: date | None
    budget: float | None
    notes: str | None
    color: str
    calendar_id: int
    parent_project_id: int | None
    is_template: bool
    schedule_from: str
    archived_at: datetime | None
    created_at: datetime
    updated_at: datetime
    # campi calcolati
    scheduled_start: datetime | None = None
    scheduled_finish: datetime | None = None
    percent_complete: float = 0.0
    task_count: int = 0
    late: bool = False  # fine calcolata oltre la fine prevista


class ProjectDuplicate(BaseModel):
    code: Code
    name: Str200 | None = None
    planned_start: date | None = None
    as_template: bool = False


class ProjectDelete(BaseModel):
    confirm_code: str


# ============================================================ attività
class TaskCreate(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=250)]
    parent_id: int | None = None
    after_task_id: int | None = None  # inserisci dopo questo fratello; None = in coda
    duration_minutes: int | None = Field(default=None, ge=0, le=60 * 24 * 366 * 5)
    is_milestone: bool = False
    scheduling_mode: SchedulingMode = SchedulingMode.AUTO
    start: datetime | None = None  # per attività manuali o come vincolo SNET
    priority: Priority = Priority.NORMAL
    assignee: str | None = Field(default=None, max_length=150)
    notes: str | None = None


class TaskUpdate(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=250)] | None = None
    description: str | None = None
    notes: str | None = None
    duration_minutes: int | None = Field(default=None, ge=0, le=60 * 24 * 366 * 5)
    duration_elapsed: bool | None = None
    start: datetime | None = None
    finish: datetime | None = None
    is_milestone: bool | None = None
    scheduling_mode: SchedulingMode | None = None
    percent_complete: float | None = Field(default=None, ge=0, le=100)
    status: TaskStatus | None = None
    priority: Priority | None = None
    constraint_type: ConstraintType | None = None
    constraint_date: datetime | None = None
    calendar_id: int | None = None
    assignee: str | None = Field(default=None, max_length=150)
    work_hours: float | None = Field(default=None, ge=0)
    actual_start: datetime | None = None
    actual_finish: datetime | None = None

    _strip = field_validator("description", "notes", "assignee", mode="before")(_strip_or_none)


class TaskBulkUpdate(BaseModel):
    task_ids: list[int] = Field(min_length=1, max_length=5000)
    changes: TaskUpdate


class TaskIds(BaseModel):
    task_ids: list[int] = Field(min_length=1, max_length=5000)


class TaskMove(BaseModel):
    parent_id: int | None = None
    index: int = Field(ge=0)


class TaskPaste(BaseModel):
    source_task_ids: list[int] = Field(min_length=1, max_length=5000)
    parent_id: int | None = None
    after_task_id: int | None = None


class TaskOut(ORM):
    id: int
    project_id: int
    parent_id: int | None
    sort_order: int
    wbs: str
    level: int = 0
    name: str
    description: str | None
    notes: str | None
    task_type: str
    is_milestone: bool
    scheduling_mode: str
    start: datetime
    finish: datetime
    duration_minutes: int
    duration_elapsed: bool
    remaining_minutes: int = 0
    percent_complete: float
    status: str
    priority: str
    constraint_type: str
    constraint_date: datetime | None
    calendar_id: int | None
    assignee: str | None
    work_hours: float | None
    actual_start: datetime | None
    actual_finish: datetime | None
    early_start: datetime | None
    early_finish: datetime | None
    late_start: datetime | None
    late_finish: datetime | None
    total_float: int | None
    is_critical: bool
    updated_at: datetime


# ============================================================ dipendenze
class DependencyCreate(BaseModel):
    predecessor_id: int
    successor_id: int
    dep_type: DependencyType = DependencyType.FS
    lag_minutes: int = Field(default=0, ge=-60 * 24 * 366 * 2, le=60 * 24 * 366 * 2)
    lag_elapsed: bool = False


class DependencyUpdate(BaseModel):
    dep_type: DependencyType | None = None
    lag_minutes: int | None = Field(default=None, ge=-60 * 24 * 366 * 2, le=60 * 24 * 366 * 2)
    lag_elapsed: bool | None = None


class PredecessorItem(BaseModel):
    predecessor_id: int
    dep_type: DependencyType = DependencyType.FS
    lag_minutes: int = Field(default=0, ge=-60 * 24 * 366 * 2, le=60 * 24 * 366 * 2)
    lag_elapsed: bool = False


class PredecessorsSet(BaseModel):
    items: list[PredecessorItem] = Field(default_factory=list, max_length=500)


class DependencyOut(ORM):
    id: int
    project_id: int
    predecessor_id: int
    successor_id: int
    dep_type: str
    lag_minutes: int
    lag_elapsed: bool


# ============================================================ piano
class WarningOut(BaseModel):
    code: str
    message: str
    task_id: int | None = None
    link_id: int | None = None


class ScheduleOut(BaseModel):
    project: "ProjectOut"
    tasks: list[TaskOut]
    dependencies: list[DependencyOut]
    warnings: list[WarningOut]
    changed_task_ids: list[int] = []
    hours_per_day: float
    created_ids: list[int] = []
    assignments: list["AssignmentOut"] = []
    overallocations: list["OverallocationOut"] = []


# ============================================================ baseline
class BaselineCreate(BaseModel):
    number: int = Field(ge=0, le=10)
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)] | None = None
    overwrite: bool = False  # necessario per sostituire una baseline esistente


class BaselineOut(ORM):
    id: int
    project_id: int
    number: int
    name: str
    project_start: datetime | None
    project_finish: datetime | None
    created_at: datetime
    updated_at: datetime
    task_count: int = 0


class BaselineTaskCompare(BaseModel):
    task_id: int
    baseline_start: datetime
    baseline_finish: datetime
    baseline_duration: int
    baseline_percent: float
    start_variance: int  # minuti lavorativi, positivo = in ritardo rispetto alla baseline
    finish_variance: int
    duration_variance: int
    expected_percent: float  # avanzamento atteso oggi secondo la baseline
    progress_variance: float  # avanzamento reale - atteso (negativo = indietro)


class BaselineComparison(BaseModel):
    baseline: BaselineOut
    status_date: datetime
    project_finish: datetime | None
    baseline_finish: datetime | None
    finish_slip: int | None  # minuti lavorativi di slittamento della consegna
    late_tasks: int  # attività che finiscono dopo la baseline
    tasks_not_in_baseline: int
    expected_percent: float
    actual_percent: float
    tasks: list[BaselineTaskCompare]


# ============================================================ risorse (Fase 3)
from ..models.enums import ResourceType  # noqa: E402


class ResourceBase(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]
    resource_type: ResourceType = ResourceType.PERSON
    description: str | None = None
    max_units: float = Field(default=1.0, gt=0, le=1000)
    calendar_id: int | None = None
    hourly_cost: float | None = Field(default=None, ge=0)
    efficiency: float = Field(default=1.0, gt=0, le=2)
    active: bool = True
    notes: str | None = None

    _strip = field_validator("description", "notes", mode="before")(_strip_or_none)


class ResourceCreate(ResourceBase):
    code: Code


class ResourceUpdate(BaseModel):
    code: Code | None = None
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)] | None = None
    resource_type: ResourceType | None = None
    description: str | None = None
    max_units: float | None = Field(default=None, gt=0, le=1000)
    calendar_id: int | None = None
    hourly_cost: float | None = Field(default=None, ge=0)
    efficiency: float | None = Field(default=None, gt=0, le=2)
    active: bool | None = None
    notes: str | None = None

    _strip = field_validator("description", "notes", mode="before")(_strip_or_none)


class ResourceOut(ORM):
    id: int
    code: str
    name: str
    resource_type: str
    description: str | None
    max_units: float
    calendar_id: int | None
    hourly_cost: float | None
    efficiency: float
    active: bool
    notes: str | None
    created_at: datetime
    updated_at: datetime
    assignment_count: int = 0
    hours_per_day: float = 0.0  # disponibilità di un giorno lavorativo tipo


class AssignmentItem(BaseModel):
    resource_id: int
    units: float | None = Field(default=1.0, gt=0, le=1000)  # 1 = 100%
    work_hours: float | None = Field(default=None, ge=0)  # se indicato determina le unità
    role: str | None = Field(default=None, max_length=100)

    _strip = field_validator("role", mode="before")(_strip_or_none)


class AssignmentsSet(BaseModel):
    items: list[AssignmentItem] = Field(default_factory=list, max_length=200)


class AssignmentOut(BaseModel):
    id: int
    task_id: int
    resource_id: int
    resource_code: str
    resource_name: str
    resource_type: str
    units: float
    work_hours: float
    role: str | None
    cost: float | None


class OverallocationOut(BaseModel):
    task_id: int
    resource_id: int
    first_day: date
    last_day: date
    days: int


class LoadPeriod(BaseModel):
    start: date
    end: date
    label: str


class LoadCell(BaseModel):
    available: float
    assigned: float
    saturation: float | None
    overload_hours: float
    overloaded_days: int


class ResourceLoadRow(BaseModel):
    resource: ResourceOut
    cells: list[LoadCell]
    total: LoadCell


class ResourceLoadOut(BaseModel):
    start: date
    end: date
    granularity: str
    periods: list[LoadPeriod]
    rows: list[ResourceLoadRow]


class LoadDetailItem(BaseModel):
    day: date
    available: float
    assigned: float
    tasks: list[dict]


class LevelingRequest(BaseModel):
    project_id: int | None = None
    resource_id: int | None = None
    horizon_days: int = Field(default=120, ge=7, le=730)
    status_date: date | None = None  # da quando cercare i sovraccarichi (default: oggi)


class LevelingCandidate(BaseModel):
    task_id: int
    task_name: str
    wbs: str
    project_id: int
    project_code: str
    resource_ids: list[int]
    current_start: datetime
    current_finish: datetime
    proposed_start: datetime | None
    proposed_finish: datetime | None
    delay_minutes: int | None
    total_float: int | None
    critical: bool
    constrained: bool
    priority: str
    project_finish: datetime | None
    new_project_finish: datetime | None
    finish_delta_minutes: int | None  # slittamento della fine del progetto (minuti lavorativi)
    exceeds_deadline: bool
    hours_per_day: float = 8.0  # ore/giorno del calendario del progetto (per mostrare i giorni)
    note: str | None = None


class LevelingEpisode(BaseModel):
    resource_id: int
    resource_code: str
    resource_name: str
    first_day: date
    last_day: date
    days: int
    overload_hours: float
    peak_saturation: float
    candidates: list[LevelingCandidate]
    reason: str | None = None  # se nessuna proposta è possibile


class LevelingApply(BaseModel):
    task_id: int
    start: datetime


class ExportRequest(BaseModel):
    format: Literal["pdf", "xlsx"]
    scale: Literal["auto", "day", "week", "month"] = "auto"  # solo Excel: una colonna per periodo
    paper: Literal["A4", "A3"] = "A4"  # solo PDF
    critical: bool = True
    links: bool = True  # solo PDF
    baseline: int | None = Field(default=None, ge=0, le=10)
    task_ids: list[int] | None = Field(default=None, max_length=20000)  # righe visibili (filtri/compressione)


ScheduleOut.model_rebuild()
