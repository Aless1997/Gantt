from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..db import get_session
from ..errors import DomainError
from ..models import Project, Resource, ResourceAssignment, Task
from ..schemas import (
    AssignmentsSet,
    LevelingApply,
    LevelingEpisode,
    LevelingRequest,
    LoadCell,
    LoadDetailItem,
    LoadPeriod,
    ResourceCreate,
    ResourceLoadOut,
    ResourceLoadRow,
    ResourceOut,
    ResourceUpdate,
    ScheduleOut,
)
from ..services import assignments as svc
from ..services import leveling
from ..services.calendars import CalendarCache, default_calendar
from ..services.planning import replan
from ..services.projects import get_project
from ..services.resource_load import LoadCalculator
from ..services.tasks import get_task
from .schedule_view import build_schedule

router = APIRouter(prefix="/api", tags=["Risorse e capacità"])

MAX_LOAD_DAYS = 3 * 366


def _out(session: Session, r: Resource, counts: dict[int, int] | None = None) -> ResourceOut:
    o = ResourceOut.model_validate(r)
    if counts is not None:
        o.assignment_count = counts.get(r.id, 0)
    cal = CalendarCache(session).get(r.calendar_id or default_calendar(session).id)
    o.hours_per_day = round(cal.hours_per_day * r.max_units * r.efficiency, 2)
    return o


def _counts(session: Session) -> dict[int, int]:
    return dict(
        session.execute(
            select(ResourceAssignment.resource_id, func.count(ResourceAssignment.id)).group_by(ResourceAssignment.resource_id)
        ).all()
    )


@router.get("/resources", response_model=list[ResourceOut], summary="Elenco risorse")
def list_resources(
    q: str | None = None,
    resource_type: list[str] | None = Query(None),
    include_inactive: bool = True,
    session: Session = Depends(get_session),
):
    stmt = select(Resource)
    if q:
        like = f"%{q.strip().lower()}%"
        stmt = stmt.where(or_(func.lower(Resource.code).like(like), func.lower(Resource.name).like(like)))
    if resource_type:
        stmt = stmt.where(Resource.resource_type.in_(resource_type))
    if not include_inactive:
        stmt = stmt.where(Resource.active.is_(True))
    counts = _counts(session)
    return [_out(session, r, counts) for r in session.scalars(stmt.order_by(Resource.code))]


@router.post("/resources", response_model=ResourceOut, status_code=201)
def create_resource(data: ResourceCreate, session: Session = Depends(get_session)):
    r = svc.create_resource(session, data)
    session.commit()
    return _out(session, r, {})


@router.get("/resources/{resource_id}", response_model=ResourceOut)
def get_resource(resource_id: int, session: Session = Depends(get_session)):
    return _out(session, svc.get_resource(session, resource_id), _counts(session))


@router.patch("/resources/{resource_id}", response_model=ResourceOut)
def update_resource(resource_id: int, data: ResourceUpdate, session: Session = Depends(get_session)):
    r = svc.get_resource(session, resource_id)
    if svc.update_resource(session, r, data):
        for p in svc.projects_using_resource(session, r.id):
            replan(session, p)  # ore delle attività in tempo trascorso dipendono dal calendario della risorsa
    session.commit()
    return _out(session, r, _counts(session))


@router.delete("/resources/{resource_id}", status_code=204)
def delete_resource(resource_id: int, session: Session = Depends(get_session)):
    svc.delete_resource(session, svc.get_resource(session, resource_id))
    session.commit()


# ------------------------------------------------------------------ assegnazioni
@router.put("/tasks/{task_id}/assignments", response_model=ScheduleOut, summary="Sostituisce le risorse assegnate")
def set_assignments(task_id: int, data: AssignmentsSet, session: Session = Depends(get_session)):
    t = get_task(session, task_id)
    p = get_project(session, t.project_id)
    svc.set_assignments(session, p, t, data.items)
    outcome = replan(session, p)
    session.commit()
    return build_schedule(session, p, outcome)


# ------------------------------------------------------------------ carico
def _range(start: date | None, end: date | None) -> tuple[date, date]:
    start = start or date.today()
    end = end or (start + timedelta(days=90))
    if end < start:
        raise DomainError("Intervallo di date non valido")
    if (end - start).days > MAX_LOAD_DAYS:
        raise DomainError("Intervallo troppo ampio (massimo 3 anni)")
    return start, end


@router.get("/resources-load", response_model=ResourceLoadOut, summary="Carico risorse per periodo")
def resources_load(
    start: date | None = None,
    end: date | None = None,
    granularity: str = Query("week", pattern="^(day|week|month)$"),
    resource_type: list[str] | None = Query(None),
    project_id: int | None = None,
    include_inactive: bool = False,
    session: Session = Depends(get_session),
):
    start, end = _range(start, end)
    ids: set[int] | None = None
    if project_id is not None:
        ids = set(
            session.scalars(
                select(ResourceAssignment.resource_id).join(Task, ResourceAssignment.task_id == Task.id)
                .where(Task.project_id == project_id).distinct()
            )
        )
    calc = LoadCalculator(session, start, end, ids, include_inactive=include_inactive)
    periods = calc.periods(granularity)
    counts = _counts(session)
    rows = []
    for rid, r in calc.resources.items():
        if resource_type and r.resource_type not in resource_type:
            continue
        cells = [LoadCell(**calc.summary(rid, a, b)) for a, b, _ in periods]
        rows.append(ResourceLoadRow(resource=_out(session, r, counts), cells=cells, total=LoadCell(**calc.summary(rid, start, end))))
    return ResourceLoadOut(
        start=start, end=end, granularity=granularity,
        periods=[LoadPeriod(start=a, end=b, label=lbl) for a, b, lbl in periods], rows=rows,
    )


@router.get("/resources/{resource_id}/load-detail", response_model=list[LoadDetailItem],
            summary="Carico giornaliero di una risorsa con le attività che lo generano")
def load_detail(resource_id: int, start: date, end: date, session: Session = Depends(get_session)):
    start, end = _range(start, end)
    if (end - start).days > 186:
        raise DomainError("Per il dettaglio giornaliero selezionare al massimo 6 mesi")
    svc.get_resource(session, resource_id)
    calc = LoadCalculator(session, start, end, {resource_id}, include_inactive=True)
    tasks = {
        t.id: (t, p)
        for t, p in session.execute(
            select(Task, Project).join(Project, Task.project_id == Project.id)
            .where(Task.id.in_({al.task_id for al in calc.loads} or {-1}))
        ).all()
    }
    out = []
    d = start
    while d <= end:
        contrib = calc.contrib.get((resource_id, d), [])
        out.append(
            LoadDetailItem(
                day=d, available=round(calc.available(resource_id, d), 2) if resource_id in calc.resources else 0.0,
                assigned=round(calc.assigned.get(resource_id, {}).get(d, 0.0), 2),
                tasks=[
                    {"task_id": tid, "hours": round(h, 2), "task_name": tasks[tid][0].name, "wbs": tasks[tid][0].wbs,
                     "project_id": tasks[tid][1].id, "project_code": tasks[tid][1].code,
                     "critical": tasks[tid][0].is_critical}
                    for tid, h in contrib
                ],
            )
        )
        d += timedelta(days=1)
    return out


# ------------------------------------------------------------------ livellamento
@router.post("/leveling/proposals", response_model=list[LevelingEpisode], summary="Proposte di livellamento (nessuna modifica)")
def leveling_proposals(data: LevelingRequest, session: Session = Depends(get_session)):
    if data.project_id is not None:
        get_project(session, data.project_id)
    if data.resource_id is not None:
        svc.get_resource(session, data.resource_id)
    return leveling.proposals(session, data.project_id, data.resource_id, data.horizon_days, data.status_date)


@router.post("/leveling/apply", response_model=ScheduleOut, summary="Applica una proposta approvata")
def leveling_apply(data: LevelingApply, session: Session = Depends(get_session)):
    t = get_task(session, data.task_id)
    p, outcome = leveling.apply(session, t, data.start)
    session.commit()
    return build_schedule(session, p, outcome)
