"""Servizi progetti/commesse: CRUD, duplicazione, modelli, archiviazione, campi calcolati."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta

from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from ..errors import ConflictError, DomainError, NotFoundError
from ..models import Calendar, Project, Task, TaskDependency
from ..schemas import ProjectCreate, ProjectOut, ProjectUpdate
from .calendars import default_calendar
from .planning import ordered_tasks, replan


def get_project(session: Session, project_id: int) -> Project:
    p = session.get(Project, project_id)
    if p is None:
        raise NotFoundError(f"Progetto {project_id} non trovato")
    return p


def _check_code_unique(session: Session, code: str, exclude_id: int | None = None) -> None:
    q = select(Project.id).where(func.lower(Project.code) == code.lower())
    if exclude_id is not None:
        q = q.where(Project.id != exclude_id)
    if session.scalars(q).first() is not None:
        raise ConflictError(f"Esiste già un progetto con codice «{code}»")


def _check_calendar(session: Session, calendar_id: int) -> None:
    if session.get(Calendar, calendar_id) is None:
        raise DomainError("Calendario non trovato")


def _check_parent(session: Session, project: Project | None, parent_id: int | None) -> None:
    if parent_id is None:
        return
    parent = session.get(Project, parent_id)
    if parent is None:
        raise DomainError("Progetto principale non trovato")
    if project is not None:
        # evita cicli nella gerarchia dei progetti
        p: Project | None = parent
        seen = set()
        while p is not None:
            if p.id == project.id:
                raise DomainError("Un progetto non può essere collegato a se stesso o a un proprio sotto-progetto")
            if p.id in seen:
                break
            seen.add(p.id)
            p = p.parent_project


def stats_for(session: Session, project_ids: list[int]) -> dict[int, dict]:
    """Inizio/fine calcolati, numero attività e avanzamento ponderato per durata (foglie non annullate)."""
    if not project_ids:
        return {}
    leaf = (Task.task_type != "summary") & (Task.status != "cancelled")
    rows = session.execute(
        select(
            Task.project_id,
            func.min(Task.start),
            func.max(Task.finish),
            func.count(Task.id),
            func.sum(case((leaf, Task.duration_minutes * Task.percent_complete), else_=0)),
            func.sum(case((leaf, Task.duration_minutes), else_=0)),
            func.sum(case((leaf, Task.percent_complete), else_=0)),
            func.sum(case((leaf, 1), else_=0)),
        )
        .where(Task.project_id.in_(project_ids))
        .group_by(Task.project_id)
    ).all()
    out: dict[int, dict] = {}
    for pid, s, f, n, wp, w, sp, nl in rows:
        pct = (wp / w) if w else ((sp / nl) if nl else 0.0)
        out[pid] = {"scheduled_start": s, "scheduled_finish": f, "task_count": n, "percent_complete": round(pct or 0.0, 2)}
    return out


def to_out(project: Project, stats: dict | None) -> ProjectOut:
    out = ProjectOut.model_validate(project)
    if stats:
        out.scheduled_start = stats["scheduled_start"]
        out.scheduled_finish = stats["scheduled_finish"]
        out.task_count = stats["task_count"]
        out.percent_complete = stats["percent_complete"]
        if project.planned_finish and out.scheduled_finish:
            out.late = out.scheduled_finish > datetime.combine(project.planned_finish, time(23, 59))
    return out


def project_out(session: Session, project: Project) -> ProjectOut:
    return to_out(project, stats_for(session, [project.id]).get(project.id))


def list_projects(
    session: Session,
    *,
    q: str | None = None,
    status: list[str] | None = None,
    priority: list[str] | None = None,
    client: str | None = None,
    project_type: list[str] | None = None,
    period_from: date | None = None,
    period_to: date | None = None,
    archived: bool = False,
    templates: bool = False,
) -> list[ProjectOut]:
    stmt = select(Project).where(Project.is_template.is_(templates))
    stmt = stmt.where(Project.archived_at.is_not(None) if archived else Project.archived_at.is_(None))
    if q:
        like = f"%{q.strip().lower()}%"
        stmt = stmt.where(or_(func.lower(Project.code).like(like), func.lower(Project.name).like(like)))
    if status:
        stmt = stmt.where(Project.status.in_(status))
    if priority:
        stmt = stmt.where(Project.priority.in_(priority))
    if project_type:
        stmt = stmt.where(Project.project_type.in_(project_type))
    if client:
        stmt = stmt.where(func.lower(Project.client).like(f"%{client.strip().lower()}%"))
    projects = list(session.scalars(stmt.order_by(Project.code)))
    stats = stats_for(session, [p.id for p in projects])
    result = [to_out(p, stats.get(p.id)) for p in projects]
    # Filtro periodo: progetti il cui intervallo (pianificato o calcolato) interseca [from, to]
    if period_from or period_to:
        def overlaps(p: ProjectOut) -> bool:
            s = p.scheduled_start.date() if p.scheduled_start else p.planned_start
            f = p.scheduled_finish.date() if p.scheduled_finish else (p.planned_finish or p.planned_start)
            if period_from and f < period_from:
                return False
            if period_to and s > period_to:
                return False
            return True

        result = [p for p in result if overlaps(p)]
    return result


def create_project(session: Session, data: ProjectCreate) -> Project:
    _check_code_unique(session, data.code)
    calendar_id = data.calendar_id or default_calendar(session).id
    _check_calendar(session, calendar_id)
    _check_parent(session, None, data.parent_project_id)
    fields = data.model_dump(exclude={"template_id", "calendar_id"})
    project = Project(**{k: (v.value if hasattr(v, "value") else v) for k, v in fields.items()}, calendar_id=calendar_id)
    session.add(project)
    session.flush()
    if data.template_id is not None:
        template = get_project(session, data.template_id)
        copy_project_content(session, template, project)
    replan(session, project)
    return project


def update_project(session: Session, project: Project, data: ProjectUpdate) -> bool:
    """Ritorna True se serve ripianificare."""
    changes = data.model_dump(exclude_unset=True)
    if "code" in changes and changes["code"] != project.code:
        _check_code_unique(session, changes["code"], project.id)
    if "name" in changes and changes["name"] is None:
        raise DomainError("Il nome è obbligatorio")
    if "planned_start" in changes and changes["planned_start"] is None:
        raise DomainError("La data di inizio prevista è obbligatoria")
    if "calendar_id" in changes:
        if changes["calendar_id"] is None:
            raise DomainError("Il calendario è obbligatorio")
        _check_calendar(session, changes["calendar_id"])
    if "parent_project_id" in changes:
        _check_parent(session, project, changes["parent_project_id"])
    for nn in ("project_type", "status", "priority", "color", "is_template", "code", "schedule_from"):
        if nn in changes and changes[nn] is None:
            raise DomainError(f"Il campo {nn} non può essere vuoto")
    needs_replan = any(k in changes for k in ("planned_start", "planned_finish", "calendar_id", "schedule_from"))
    for k, v in changes.items():
        setattr(project, k, v.value if hasattr(v, "value") else v)
    ps, pf = project.planned_start, project.planned_finish
    if pf and pf < ps:
        raise DomainError("La data di fine prevista non può precedere la data di inizio prevista")
    if project.actual_start and project.actual_finish and project.actual_finish < project.actual_start:
        raise DomainError("La data di fine effettiva non può precedere la data di inizio effettiva")
    if project.schedule_from == "finish" and project.planned_finish is None:
        raise DomainError("La pianificazione a ritroso richiede la data di fine prevista (consegna)")
    session.flush()
    return needs_replan


def copy_project_content(session: Session, src: Project, dst: Project) -> None:
    """Copia attività e collegamenti da src a dst. Le date assolute (vincoli SNET, attività manuali)
    vengono traslate della differenza in giorni di calendario tra le date di inizio dei progetti."""
    delta = timedelta(days=(dst.planned_start - src.planned_start).days)
    src_tasks = list(session.scalars(select(Task).where(Task.project_id == src.id)))
    mapping: dict[int, Task] = {}
    for t, _lvl in ordered_tasks(src_tasks):
        c = Task(
            project_id=dst.id,
            parent_id=mapping[t.parent_id].id if t.parent_id else None,
            sort_order=t.sort_order, wbs=t.wbs, name=t.name, description=t.description, notes=t.notes,
            task_type=t.task_type, is_milestone=t.is_milestone, scheduling_mode=t.scheduling_mode,
            start=t.start + delta, finish=t.finish + delta, duration_minutes=t.duration_minutes,
            duration_elapsed=t.duration_elapsed,
            percent_complete=0.0, status="not_started", priority=t.priority,
            constraint_type=t.constraint_type,
            constraint_date=(t.constraint_date + delta) if t.constraint_date else None,
            calendar_id=t.calendar_id, assignee=t.assignee, work_hours=t.work_hours,
        )
        session.add(c)
        session.flush()
        mapping[t.id] = c
    from ..models import ResourceAssignment

    for a in session.scalars(select(ResourceAssignment).where(ResourceAssignment.task_id.in_(mapping.keys()))):
        session.add(ResourceAssignment(task_id=mapping[a.task_id].id, resource_id=a.resource_id, units=a.units,
                                       work_hours=a.work_hours, role=a.role))
    for lk in session.scalars(select(TaskDependency).where(TaskDependency.project_id == src.id)):
        session.add(
            TaskDependency(
                project_id=dst.id, predecessor_id=mapping[lk.predecessor_id].id,
                successor_id=mapping[lk.successor_id].id, dep_type=lk.dep_type, lag_minutes=lk.lag_minutes,
                lag_elapsed=lk.lag_elapsed,
            )
        )
    session.flush()


def duplicate_project(
    session: Session, src: Project, code: str, name: str | None, planned_start: date | None, as_template: bool
) -> Project:
    _check_code_unique(session, code)
    dst = Project(
        code=code, name=name or f"{src.name} (copia)", client=src.client, description=src.description,
        manager=src.manager, project_type=src.project_type, status="draft", priority=src.priority,
        planned_start=planned_start or src.planned_start, planned_finish=None, budget=src.budget, notes=src.notes,
        color=src.color, calendar_id=src.calendar_id, schedule_from=src.schedule_from, parent_project_id=None if as_template else src.parent_project_id,
        is_template=as_template,
    )
    if src.planned_finish:
        dst.planned_finish = dst.planned_start + (src.planned_finish - src.planned_start)
    session.add(dst)
    session.flush()
    copy_project_content(session, src, dst)
    replan(session, dst)
    return dst


def archive_project(session: Session, project: Project) -> None:
    if project.archived_at is None:
        project.archived_at = datetime.now().replace(microsecond=0)
        session.flush()


def restore_project(session: Session, project: Project) -> None:
    project.archived_at = None
    session.flush()


def delete_project(session: Session, project: Project, confirm_code: str) -> None:
    if confirm_code.strip() != project.code:
        raise DomainError("Per eliminare definitivamente il progetto digitare esattamente il suo codice")
    if project.archived_at is None and not project.is_template:
        raise DomainError("Archiviare il progetto prima di eliminarlo definitivamente")
    for child in project.child_projects:
        child.parent_project_id = None
    session.delete(project)
    session.flush()
