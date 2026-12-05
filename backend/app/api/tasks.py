"""API attività e dipendenze. Ogni modifica: valida -> applica -> ripianifica -> commit,
e restituisce il piano aggiornato con l'elenco delle attività ricalcolate e gli avvisi."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db import get_session
from ..errors import DomainError, NotFoundError
from ..models import TaskDependency
from ..schemas import (
    DependencyCreate,
    DependencyUpdate,
    PredecessorsSet,
    ScheduleOut,
    TaskBulkUpdate,
    TaskCreate,
    TaskIds,
    TaskMove,
    TaskPaste,
    TaskUpdate,
)
from ..services import tasks as svc
from ..services.calendars import CalendarCache
from ..services.planning import replan
from ..services.projects import get_project
from .schedule_view import build_schedule

router = APIRouter(prefix="/api", tags=["Attività e dipendenze"])


def _finish(session: Session, project, created: list[int] | None = None) -> ScheduleOut:
    outcome = replan(session, project)
    session.commit()
    return build_schedule(session, project, outcome, created)


@router.post("/projects/{project_id}/tasks", response_model=ScheduleOut, status_code=201)
def create_task(project_id: int, data: TaskCreate, session: Session = Depends(get_session)):
    p = get_project(session, project_id)
    t = svc.create_task(session, p, data)
    return _finish(session, p, [t.id])


@router.patch("/tasks/{task_id}", response_model=ScheduleOut)
def update_task(task_id: int, data: TaskUpdate, session: Session = Depends(get_session)):
    t = svc.get_task(session, task_id)
    p = get_project(session, t.project_id)
    svc.update_task(session, p, t, data)
    return _finish(session, p)


@router.post("/projects/{project_id}/tasks/bulk-update", response_model=ScheduleOut, summary="Modifica multipla")
def bulk_update(project_id: int, data: TaskBulkUpdate, session: Session = Depends(get_session)):
    p = get_project(session, project_id)
    allowed = {"status", "priority", "percent_complete", "scheduling_mode", "assignee", "calendar_id",
               "constraint_type", "duration_minutes"}
    changes = data.changes.model_dump(exclude_unset=True)
    not_allowed = set(changes) - allowed
    if not_allowed:
        raise DomainError("Campi non modificabili in modo multiplo: " + ", ".join(sorted(not_allowed)))
    cache = CalendarCache(session)
    for tid in data.task_ids:
        t = svc.get_task(session, tid)
        if t.project_id != p.id:
            raise DomainError("Tutte le attività devono appartenere al progetto")
        # Le attività riepilogative ricevono solo i campi descrittivi
        if t.task_type == "summary":
            sub = {k: v for k, v in changes.items() if k not in svc.SUMMARY_LOCKED}
            if not sub:
                continue
            svc.update_task(session, p, t, TaskUpdate(**sub), cache=cache)
        else:
            svc.update_task(session, p, t, data.changes, cache=cache)
    return _finish(session, p)


@router.post("/tasks/{task_id}/move", response_model=ScheduleOut, summary="Sposta nella gerarchia WBS")
def move_task(task_id: int, data: TaskMove, session: Session = Depends(get_session)):
    t = svc.get_task(session, task_id)
    p = get_project(session, t.project_id)
    svc.move_task(session, p, t, data.parent_id, data.index)
    return _finish(session, p)


@router.post("/tasks/{task_id}/indent", response_model=ScheduleOut, summary="Aumenta rientro")
def indent(task_id: int, session: Session = Depends(get_session)):
    t = svc.get_task(session, task_id)
    p = get_project(session, t.project_id)
    svc.indent_task(session, p, t)
    return _finish(session, p)


@router.post("/tasks/{task_id}/outdent", response_model=ScheduleOut, summary="Riduci rientro")
def outdent(task_id: int, session: Session = Depends(get_session)):
    t = svc.get_task(session, task_id)
    p = get_project(session, t.project_id)
    svc.outdent_task(session, p, t)
    return _finish(session, p)


@router.post("/projects/{project_id}/tasks/indent", response_model=ScheduleOut, summary="Aumenta rientro (più attività)")
def indent_many(project_id: int, data: TaskIds, session: Session = Depends(get_session)):
    p = get_project(session, project_id)
    for tid in data.task_ids:
        svc.indent_task(session, p, svc.get_task(session, tid))
    return _finish(session, p)


@router.post("/projects/{project_id}/tasks/outdent", response_model=ScheduleOut, summary="Riduci rientro (più attività)")
def outdent_many(project_id: int, data: TaskIds, session: Session = Depends(get_session)):
    p = get_project(session, project_id)
    moved = 0
    for tid in reversed(data.task_ids):
        t = svc.get_task(session, tid)
        if t.project_id != p.id:
            raise DomainError("Le attività devono appartenere al progetto")
        if t.parent_id is None:
            continue  # già al primo livello: si salta, le altre vengono comunque spostate
        svc.outdent_task(session, p, t)
        moved += 1
    if moved == 0:
        raise DomainError("Le attività selezionate sono già al primo livello")
    return _finish(session, p)


@router.post("/projects/{project_id}/tasks/delete", response_model=ScheduleOut, summary="Elimina attività (con sottoattività)")
def delete_tasks(project_id: int, data: TaskIds, session: Session = Depends(get_session)):
    p = get_project(session, project_id)
    svc.delete_tasks(session, p, data.task_ids)
    return _finish(session, p)


@router.post("/projects/{project_id}/tasks/paste", response_model=ScheduleOut, summary="Copia/incolla o duplica attività")
def paste_tasks(project_id: int, data: TaskPaste, session: Session = Depends(get_session)):
    p = get_project(session, project_id)
    new_ids = svc.copy_tasks(session, p, data.source_task_ids, data.parent_id, data.after_task_id)
    return _finish(session, p, new_ids)


# ------------------------------------------------------------------ dipendenze
@router.post("/projects/{project_id}/dependencies", response_model=ScheduleOut, status_code=201)
def create_dependency(project_id: int, data: DependencyCreate, session: Session = Depends(get_session)):
    p = get_project(session, project_id)
    for tid in (data.predecessor_id, data.successor_id):
        t = svc.get_task(session, tid)
        if t.project_id != p.id:
            raise DomainError("Le attività collegate devono appartenere al progetto")
    dep = svc.create_dependency(session, p, data)
    return _finish(session, p, [dep.id])


def _get_dep(session: Session, dep_id: int) -> TaskDependency:
    d = session.get(TaskDependency, dep_id)
    if d is None:
        raise NotFoundError(f"Collegamento {dep_id} non trovato")
    return d


@router.patch("/dependencies/{dep_id}", response_model=ScheduleOut)
def update_dependency(dep_id: int, data: DependencyUpdate, session: Session = Depends(get_session)):
    d = _get_dep(session, dep_id)
    p = get_project(session, d.project_id)
    svc.update_dependency(session, p, d, data)
    return _finish(session, p)


@router.delete("/dependencies/{dep_id}", response_model=ScheduleOut)
def delete_dependency(dep_id: int, session: Session = Depends(get_session)):
    d = _get_dep(session, dep_id)
    p = get_project(session, d.project_id)
    session.delete(d)
    session.flush()
    return _finish(session, p)


@router.put("/tasks/{task_id}/predecessors", response_model=ScheduleOut, summary="Sostituisce i predecessori di un'attività")
def set_predecessors(task_id: int, data: PredecessorsSet, session: Session = Depends(get_session)):
    t = svc.get_task(session, task_id)
    p = get_project(session, t.project_id)
    items = [
        DependencyCreate(
            predecessor_id=i.predecessor_id, successor_id=t.id, dep_type=i.dep_type, lag_minutes=i.lag_minutes,
            lag_elapsed=i.lag_elapsed,
        )
        for i in data.items
    ]
    for i in items:
        if svc.get_task(session, i.predecessor_id).project_id != p.id:
            raise DomainError("I predecessori devono appartenere al progetto")
    svc.set_predecessors(session, p, t, items)
    return _finish(session, p)


@router.post("/projects/{project_id}/dependencies/chain", response_model=ScheduleOut, summary="Collega in sequenza (FS) le attività")
def link_chain(project_id: int, data: TaskIds, session: Session = Depends(get_session)):
    p = get_project(session, project_id)
    for tid in data.task_ids:
        if svc.get_task(session, tid).project_id != p.id:
            raise DomainError("Le attività devono appartenere al progetto")
    created = svc.link_chain(session, p, data.task_ids)
    return _finish(session, p, created)
