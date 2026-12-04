"""Baseline: salvataggio di istantanee del piano e confronto con il piano corrente.

Scostamenti espressi in minuti lavorativi del calendario di progetto (positivo = in ritardo
rispetto alla baseline). Avanzamento atteso alla data di stato (oggi) = quota di durata
lavorativa della baseline già trascorsa.
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..errors import ConflictError, NotFoundError
from ..models import Baseline, BaselineAssignment, BaselineTask, Project, ResourceAssignment, Task
from ..schemas import BaselineComparison, BaselineOut, BaselineTaskCompare
from .calendars import CalendarCache
from .projects import stats_for


def _out(session: Session, b: Baseline) -> BaselineOut:
    out = BaselineOut.model_validate(b)
    out.task_count = session.scalar(select(func.count(BaselineTask.id)).where(BaselineTask.baseline_id == b.id)) or 0
    return out


def list_baselines(session: Session, project: Project) -> list[BaselineOut]:
    rows = session.scalars(select(Baseline).where(Baseline.project_id == project.id).order_by(Baseline.number))
    return [_out(session, b) for b in rows]


def get_by_number(session: Session, project: Project, number: int) -> Baseline:
    b = session.scalars(select(Baseline).where(Baseline.project_id == project.id, Baseline.number == number)).first()
    if b is None:
        raise NotFoundError(f"Baseline {number} non presente per questo progetto")
    return b


def save_baseline(session: Session, project: Project, number: int, name: str | None, overwrite: bool) -> BaselineOut:
    b = session.scalars(select(Baseline).where(Baseline.project_id == project.id, Baseline.number == number)).first()
    if b is not None and not overwrite:
        raise ConflictError(
            f"La baseline {number} («{b.name}») esiste già, salvata il {b.updated_at:%d/%m/%Y %H:%M}. "
            "Confermare per sovrascriverla.",
            extra={"exists": True},
        )
    tasks = list(session.scalars(select(Task).where(Task.project_id == project.id)))
    if b is None:
        b = Baseline(project_id=project.id, number=number, name=name or f"Baseline {number}")
        session.add(b)
    else:
        b.name = name or b.name
        b.updated_at = datetime.now().replace(microsecond=0)
        b.tasks.clear()
        session.query(BaselineAssignment).filter(BaselineAssignment.baseline_id == b.id).delete()
        session.flush()
    b.project_start = min((t.start for t in tasks), default=None)
    b.project_finish = max((t.finish for t in tasks), default=None)
    for t in tasks:
        b.tasks.append(
            BaselineTask(
                task_id=t.id, start=t.start, finish=t.finish, duration_minutes=t.duration_minutes,
                percent_complete=t.percent_complete, is_milestone=t.is_milestone, work_hours=t.work_hours,
            )
        )
    session.flush()
    # carico risorse previsto
    if tasks:
        for a in session.scalars(select(ResourceAssignment).where(ResourceAssignment.task_id.in_([t.id for t in tasks]))):
            session.add(BaselineAssignment(baseline_id=b.id, task_id=a.task_id, resource_id=a.resource_id,
                                           units=a.units, work_hours=a.work_hours))
        session.flush()
    return _out(session, b)


def delete_baseline(session: Session, baseline_id: int) -> None:
    b = session.get(Baseline, baseline_id)
    if b is None:
        raise NotFoundError("Baseline non trovata")
    session.delete(b)
    session.flush()


def _expected_percent(bt: BaselineTask, cal, status: datetime) -> float:
    if status <= bt.start:
        return 0.0
    if status >= bt.finish:
        return 100.0
    span = cal.work_between(bt.start, bt.finish)
    if span <= 0:
        return 0.0
    return round(100.0 * cal.work_between(bt.start, status) / span, 2)


def compare(session: Session, project: Project, number: int, status_date: datetime | None = None) -> BaselineComparison:
    b = get_by_number(session, project, number)
    status = (status_date or datetime.now()).replace(second=0, microsecond=0)
    cal = CalendarCache(session).get(project.calendar_id)
    tasks = {t.id: t for t in session.scalars(select(Task).where(Task.project_id == project.id))}
    rows: list[BaselineTaskCompare] = []
    late = 0
    w_exp = w_tot = 0.0
    for bt in b.tasks:
        t = tasks.get(bt.task_id)
        if t is None:
            continue
        exp = _expected_percent(bt, cal, status)
        fv = cal.work_between(bt.finish, t.finish)
        rows.append(
            BaselineTaskCompare(
                task_id=t.id, baseline_start=bt.start, baseline_finish=bt.finish,
                baseline_duration=bt.duration_minutes, baseline_percent=bt.percent_complete,
                start_variance=cal.work_between(bt.start, t.start), finish_variance=fv,
                duration_variance=t.duration_minutes - bt.duration_minutes,
                expected_percent=exp, progress_variance=round(t.percent_complete - exp, 2),
            )
        )
        if t.task_type != "summary":
            if fv > 0:
                late += 1
            if t.status != "cancelled":
                w_exp += bt.duration_minutes * exp
                w_tot += bt.duration_minutes
    in_baseline = {bt.task_id for bt in b.tasks}
    current_finish = max((t.finish for t in tasks.values()), default=None)
    slip = cal.work_between(b.project_finish, current_finish) if (b.project_finish and current_finish) else None
    actual = stats_for(session, [project.id]).get(project.id, {}).get("percent_complete", 0.0)
    return BaselineComparison(
        baseline=_out(session, b), status_date=status, project_finish=current_finish, baseline_finish=b.project_finish,
        finish_slip=slip, late_tasks=late, tasks_not_in_baseline=len(set(tasks) - in_baseline),
        expected_percent=round(w_exp / w_tot, 2) if w_tot else 0.0, actual_percent=actual, tasks=rows,
    )
