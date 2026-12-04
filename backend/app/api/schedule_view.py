"""Costruzione della risposta «piano di progetto» (progetto + attività + collegamenti + avvisi)."""
from __future__ import annotations

from datetime import timedelta

from sqlalchemy.orm import Session

from ..models import Project
from ..schemas import AssignmentOut, DependencyOut, OverallocationOut, ScheduleOut, TaskOut, WarningOut
from ..services.assignments import project_assignments
from ..services.calendars import CalendarCache
from ..services.resource_load import LoadCalculator
from ..services.planning import ReplanOutcome, dry_run_warnings, load_links, load_tasks, ordered_tasks
from ..services.projects import project_out


def build_schedule(
    session: Session, project: Project, outcome: ReplanOutcome | None = None, created_ids: list[int] | None = None
) -> ScheduleOut:
    tasks = load_tasks(session, project.id)
    out_tasks: list[TaskOut] = []
    for t, lvl in ordered_tasks(tasks):
        to = TaskOut.model_validate(t)
        to.level = lvl
        to.remaining_minutes = int(round(t.duration_minutes * (1 - t.percent_complete / 100.0)))
        out_tasks.append(to)
    warnings = list(outcome.warnings if outcome is not None else dry_run_warnings(session, project))
    cal = CalendarCache(session).get(project.calendar_id)
    rows = project_assignments(session, project.id)
    assignments = [
        AssignmentOut(
            id=a.id, task_id=a.task_id, resource_id=r.id, resource_code=r.code, resource_name=r.name,
            resource_type=r.resource_type, units=a.units, work_hours=a.work_hours, role=a.role,
            cost=round(a.work_hours * r.hourly_cost, 2) if r.hourly_cost is not None else None,
        )
        for a, r in rows
    ]
    overallocations = _overallocations(session, tasks, rows)
    return ScheduleOut(
        project=project_out(session, project),
        tasks=out_tasks,
        dependencies=[DependencyOut.model_validate(d) for d in load_links(session, project.id)],
        warnings=[WarningOut(code=w.code, message=w.message, task_id=w.task_id, link_id=w.link_id) for w in warnings],
        changed_task_ids=outcome.changed_task_ids if outcome else [],
        hours_per_day=cal.hours_per_day,
        created_ids=created_ids or [],
        assignments=assignments,
        overallocations=overallocations,
    )


def _overallocations(session: Session, tasks, rows) -> list[OverallocationOut]:
    """Attività del progetto che lavorano in giorni in cui una loro risorsa è sovraccarica
    (carico calcolato su tutte le commesse attive)."""
    if not rows:
        return []
    by_id = {t.id: t for t in tasks}
    used = [(a, r) for a, r in rows if a.task_id in by_id and by_id[a.task_id].task_type != "summary"
            and by_id[a.task_id].status != "cancelled"]
    if not used:
        return []
    start = min(by_id[a.task_id].start for a, _ in used).date()
    end = max(by_id[a.task_id].finish for a, _ in used).date()
    if (end - start).days > 366 * 5:
        end = start + timedelta(days=366 * 5)
    calc = LoadCalculator(session, start, end, {r.id for _, r in used}, include_inactive=True)
    over = {rid: set(calc.overloaded_days(rid)) for rid in calc.resources}
    out: list[OverallocationOut] = []
    for al in calc.loads:
        if al.task_id not in by_id:
            continue
        days = sorted(d for d in al.days if d in over.get(al.resource_id, ()))
        if days:
            out.append(OverallocationOut(task_id=al.task_id, resource_id=al.resource_id,
                                         first_day=days[0], last_day=days[-1], days=len(days)))
    return out
