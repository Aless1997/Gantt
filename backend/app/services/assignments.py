"""Anagrafica risorse e assegnazioni alle attività."""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..errors import ConflictError, DomainError, NotFoundError
from ..models import Project, Resource, ResourceAssignment, Task
from ..schemas import AssignmentItem, ResourceCreate, ResourceUpdate
from .calendars import CalendarCache, default_calendar


# ------------------------------------------------------------------ risorse
def get_resource(session: Session, rid: int) -> Resource:
    r = session.get(Resource, rid)
    if r is None:
        raise NotFoundError(f"Risorsa {rid} non trovata")
    return r


def _check_code(session: Session, code: str, exclude: int | None = None) -> None:
    q = select(Resource.id).where(func.lower(Resource.code) == code.lower())
    if exclude is not None:
        q = q.where(Resource.id != exclude)
    if session.scalars(q).first() is not None:
        raise ConflictError(f"Esiste già una risorsa con codice «{code}»")


def create_resource(session: Session, data: ResourceCreate) -> Resource:
    _check_code(session, data.code)
    if data.calendar_id is not None:
        CalendarCache(session).get(data.calendar_id)
    r = Resource(**{k: (v.value if hasattr(v, "value") else v) for k, v in data.model_dump().items()})
    session.add(r)
    session.flush()
    return r


def update_resource(session: Session, r: Resource, data: ResourceUpdate) -> bool:
    """Ritorna True se cambia la disponibilità o il calcolo delle ore (serve ricalcolare i progetti)."""
    ch = data.model_dump(exclude_unset=True)
    if "code" in ch:
        if not ch["code"]:
            raise DomainError("Il codice è obbligatorio")
        _check_code(session, ch["code"], r.id)
    for nn in ("name", "resource_type", "max_units", "efficiency", "active"):
        if nn in ch and ch[nn] is None:
            raise DomainError(f"Il campo {nn} non può essere vuoto")
    if ch.get("calendar_id") is not None:
        CalendarCache(session).get(ch["calendar_id"])
    for k, v in ch.items():
        setattr(r, k, v.value if hasattr(v, "value") else v)
    session.flush()
    return "calendar_id" in ch


def delete_resource(session: Session, r: Resource) -> None:
    n = session.scalar(select(func.count(ResourceAssignment.id)).where(ResourceAssignment.resource_id == r.id)) or 0
    if n:
        raise ConflictError(
            f"La risorsa è assegnata a {n} attività: rimuovere le assegnazioni oppure disattivarla."
        )
    session.delete(r)
    session.flush()


def projects_using_resource(session: Session, rid: int) -> list[Project]:
    ids = set(
        session.scalars(
            select(Task.project_id).join(ResourceAssignment, ResourceAssignment.task_id == Task.id)
            .where(ResourceAssignment.resource_id == rid).distinct()
        )
    )
    return list(session.scalars(select(Project).where(Project.id.in_(ids)))) if ids else []


# ------------------------------------------------------------------ ore di lavoro
def task_hours(task: Task, resource_cal) -> float:
    """Ore lavorative dell'attività su cui si applicano le unità dell'assegnazione."""
    if task.is_milestone or task.duration_minutes == 0:
        return 0.0
    if task.duration_elapsed:
        return resource_cal.work_between(task.start, task.finish) / 60.0
    return task.duration_minutes / 60.0


def recompute_work(session: Session, project: Project, tasks: list[Task]) -> None:
    """Unità fisse: ore = ore dell'attività × unità. Chiamata da replan()."""
    by_id = {t.id: t for t in tasks}
    if not by_id:
        return
    rows = list(session.scalars(select(ResourceAssignment).where(ResourceAssignment.task_id.in_(by_id.keys()))))
    if not rows:
        return
    cache = CalendarCache(session)
    default_id = default_calendar(session).id
    for a in rows:
        t = by_id[a.task_id]
        rcal = cache.get(a.resource.calendar_id or default_id) if t.duration_elapsed else None
        w = round(task_hours(t, rcal) * a.units, 4)
        if abs(a.work_hours - w) > 1e-6:
            a.work_hours = w


def set_assignments(session: Session, project: Project, task: Task, items: list[AssignmentItem]) -> None:
    """Sostituisce in modo atomico le assegnazioni di un'attività."""
    has_children = session.scalars(select(Task.id).where(Task.parent_id == task.id).limit(1)).first() is not None
    if items and (task.task_type == "summary" or has_children):
        raise DomainError("Le risorse si assegnano alle attività di dettaglio, non ai riepiloghi.")
    seen: set[int] = set()
    current = {a.resource_id: a for a in session.scalars(select(ResourceAssignment).where(ResourceAssignment.task_id == task.id))}
    cache = CalendarCache(session)
    default_id = default_calendar(session).id
    for it in items:
        if it.resource_id in seen:
            raise DomainError("La stessa risorsa è indicata più volte")
        seen.add(it.resource_id)
        r = get_resource(session, it.resource_id)
        if not r.active and it.resource_id not in current:
            raise DomainError(f"La risorsa «{r.name}» non è attiva")
    for rid, a in current.items():
        if rid not in seen:
            session.delete(a)
    session.flush()
    for it in items:
        r = get_resource(session, it.resource_id)
        rcal = cache.get(r.calendar_id or default_id)
        hours = task_hours(task, rcal)
        units = it.units
        if it.work_hours is not None:
            if hours <= 0:
                if it.work_hours > 0:
                    raise DomainError("Un'attività di durata zero non può avere ore di lavoro")
            else:
                units = it.work_hours / hours
        if units is None or units <= 0:
            raise DomainError("Indicare unità (percentuale di allocazione) o ore di lavoro maggiori di zero")
        if units > 1000:
            raise DomainError("Unità di allocazione non valide")
        a = current.get(it.resource_id)
        if a is None:
            a = ResourceAssignment(task_id=task.id, resource_id=it.resource_id)
            session.add(a)
        a.units = round(units, 6)
        a.role = it.role
        a.work_hours = round(hours * a.units, 4)
    session.flush()


def project_assignments(session: Session, project_id: int) -> list[tuple[ResourceAssignment, Resource]]:
    return list(
        session.execute(
            select(ResourceAssignment, Resource)
            .join(Task, ResourceAssignment.task_id == Task.id)
            .join(Resource, ResourceAssignment.resource_id == Resource.id)
            .where(Task.project_id == project_id)
            .order_by(Task.id, Resource.code)
        ).all()
    )
