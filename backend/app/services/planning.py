"""Ricalcolo del piano di un progetto: struttura WBS + pianificazione + scrittura dei risultati.

`replan()` è l'unico punto in cui le date calcolate vengono scritte nel DB. Viene chiamato
all'interno della stessa transazione di ogni modifica, quindi o tutto va a buon fine o
nulla viene salvato (es. se la modifica crea un ciclo).
"""
from __future__ import annotations

import logging
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, time

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..errors import ConflictError
from ..models import Project, Task, TaskDependency
from ..scheduling import SchedLink, SchedTask, ScheduleWarning, SchedulingCycleError, schedule
from .calendars import CalendarCache

log = logging.getLogger(__name__)


@dataclass
class ReplanOutcome:
    changed_task_ids: list[int] = field(default_factory=list)
    warnings: list[ScheduleWarning] = field(default_factory=list)
    start: datetime | None = None
    finish: datetime | None = None


def load_tasks(session: Session, project_id: int) -> list[Task]:
    return list(session.scalars(select(Task).where(Task.project_id == project_id)))


def load_links(session: Session, project_id: int) -> list[TaskDependency]:
    return list(session.scalars(select(TaskDependency).where(TaskDependency.project_id == project_id)))


def children_map(tasks: list[Task]) -> dict[int | None, list[Task]]:
    cm: dict[int | None, list[Task]] = defaultdict(list)
    for t in tasks:
        cm[t.parent_id].append(t)
    for lst in cm.values():
        lst.sort(key=lambda x: (x.sort_order, x.id))
    return cm


def ordered_tasks(tasks: list[Task]) -> list[tuple[Task, int]]:
    """Visita in profondità secondo l'ordine WBS. Ritorna (task, livello)."""
    cm = children_map(tasks)
    out: list[tuple[Task, int]] = []
    stack: list[tuple[Task, int]] = [(t, 0) for t in reversed(cm.get(None, []))]
    while stack:
        t, lvl = stack.pop()
        out.append((t, lvl))
        for c in reversed(cm.get(t.id, [])):
            stack.append((c, lvl + 1))
    return out


def renumber(tasks: list[Task]) -> None:
    """Normalizza sort_order (0..n-1 per fratelli), ricalcola codici WBS e task_type."""
    cm = children_map(tasks)

    def visit(parent_id: int | None, prefix: str) -> None:
        for i, t in enumerate(cm.get(parent_id, []), start=1):
            if t.sort_order != i - 1:
                t.sort_order = i - 1
            code = f"{prefix}{i}"
            if t.wbs != code:
                t.wbs = code
            has_children = bool(cm.get(t.id))
            ttype = "summary" if has_children else ("milestone" if t.is_milestone else "task")
            if t.task_type != ttype:
                t.task_type = ttype
            visit(t.id, code + ".")

    visit(None, "")


def project_start_dt(project: Project) -> datetime:
    return datetime.combine(project.planned_start, time())


def replan(session: Session, project: Project) -> ReplanOutcome:
    session.flush()
    tasks = load_tasks(session, project.id)
    links = load_links(session, project.id)
    renumber(tasks)
    outcome = ReplanOutcome()
    if not tasks:
        session.flush()
        return outcome

    try:
        result = _run(session, project, tasks, links)
    except SchedulingCycleError as exc:
        raise ConflictError(str(exc), extra={"task_ids": exc.task_ids}) from exc

    for t in tasks:
        r = result.tasks[t.id]
        changed = False
        if t.start != r.start or t.finish != r.finish:
            changed = True
            t.start, t.finish = r.start, r.finish
        if t.duration_minutes != r.duration:
            changed = True
            t.duration_minutes = r.duration
        if r.task_type == "summary":
            if abs(t.percent_complete - r.percent) > 1e-9:
                t.percent_complete = r.percent
                changed = True
            if t.status != r.status:
                t.status = r.status
                changed = True
        if changed:
            outcome.changed_task_ids.append(t.id)
        # risultati CPM (non contano come «ricalcolo» delle date)
        t.early_start, t.early_finish = r.early_start, r.early_finish
        t.late_start, t.late_finish = r.late_start, r.late_finish
        t.total_float = r.total_float
        t.is_critical = bool(r.critical)
    outcome.warnings = result.warnings
    outcome.start, outcome.finish = result.start, result.finish
    from .assignments import recompute_work  # import locale: evita dipendenze circolari

    recompute_work(session, project, tasks)
    session.flush()
    if outcome.changed_task_ids:
        log.info("Progetto %s: ricalcolate %d attività", project.code, len(outcome.changed_task_ids))
    return outcome


def _build_inputs(session: Session, project: Project, tasks: list[Task], links: list[TaskDependency]):
    cals = CalendarCache(session)
    pcal = cals.get(project.calendar_id)
    sched_tasks = [
        SchedTask(
            id=t.id,
            name=t.name,
            parent_id=t.parent_id,
            start=t.start,
            finish=t.finish,
            duration=t.duration_minutes,
            calendar=cals.get(t.calendar_id) if t.calendar_id else pcal,
            is_milestone=t.is_milestone,
            mode=t.scheduling_mode,
            percent=t.percent_complete,
            status=t.status,
            constraint_type=t.constraint_type,
            constraint_date=t.constraint_date,
            actual_start=t.actual_start,
            actual_finish=t.actual_finish,
            duration_elapsed=t.duration_elapsed,
        )
        for t in tasks
    ]
    sched_links = [
        SchedLink(id=lk.id, pred=lk.predecessor_id, succ=lk.successor_id, type=lk.dep_type, lag=lk.lag_minutes,
                  lag_elapsed=lk.lag_elapsed)
        for lk in links
    ]
    deadline = datetime.combine(project.planned_finish, time(23, 59)) if project.planned_finish else None
    return sched_tasks, sched_links, pcal, deadline


def _run(session: Session, project: Project, tasks: list[Task], links: list[TaskDependency]):
    st, sl, pcal, deadline = _build_inputs(session, project, tasks, links)
    backward = project.schedule_from == "finish"
    return schedule(
        st, sl, project_start_dt(project), pcal, deadline,
        direction="backward" if backward else "forward",
        project_finish=deadline if backward else None,
    )


def dry_run_warnings(session: Session, project: Project) -> list[ScheduleWarning]:
    """Calcola gli avvisi senza scrivere nulla (usato nelle letture)."""
    tasks = load_tasks(session, project.id)
    if not tasks:
        return []
    links = load_links(session, project.id)
    try:
        return _run(session, project, tasks, links).warnings
    except SchedulingCycleError as exc:
        return [ScheduleWarning("CYCLE", str(exc))]


def simulate(session: Session, project: Project, snet_overrides: dict[int, datetime]):
    """Calcolo «what-if» senza scrivere nulla: imposta un vincolo SNET sulle attività indicate."""
    tasks = load_tasks(session, project.id)
    links = load_links(session, project.id)
    st, sl, pcal, deadline = _build_inputs(session, project, tasks, links)
    for t in st:
        if t.id in snet_overrides:
            t.constraint_type = "SNET"
            t.constraint_date = snet_overrides[t.id]
    backward = project.schedule_from == "finish"
    return schedule(
        st, sl, project_start_dt(project), pcal, deadline,
        direction="backward" if backward else "forward",
        project_finish=deadline if backward else None,
    )
