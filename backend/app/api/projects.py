from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from ..db import get_session
from ..schemas import ProjectCreate, ProjectDelete, ProjectDuplicate, ProjectOut, ProjectUpdate, ScheduleOut
from ..services import projects as svc
from ..services.planning import replan
from .schedule_view import build_schedule

router = APIRouter(prefix="/api/projects", tags=["Progetti"])


@router.get("", response_model=list[ProjectOut], summary="Elenco progetti/commesse con filtri")
def list_projects(
    q: str | None = Query(None, description="Ricerca su codice e nome"),
    status_: list[str] | None = Query(None, alias="status"),
    priority: list[str] | None = Query(None),
    project_type: list[str] | None = Query(None),
    client: str | None = None,
    period_from: date | None = None,
    period_to: date | None = None,
    archived: bool = False,
    templates: bool = False,
    session: Session = Depends(get_session),
):
    return svc.list_projects(
        session, q=q, status=status_, priority=priority, project_type=project_type, client=client,
        period_from=period_from, period_to=period_to, archived=archived, templates=templates,
    )


@router.get("/clients", response_model=list[str], summary="Clienti distinti (per filtri)")
def list_clients(session: Session = Depends(get_session)):
    from sqlalchemy import select

    from ..models import Project

    rows = session.scalars(select(Project.client).where(Project.client.is_not(None)).distinct().order_by(Project.client))
    return [r for r in rows if r]


@router.post("", response_model=ProjectOut, status_code=status.HTTP_201_CREATED, summary="Crea progetto (anche da modello)")
def create_project(data: ProjectCreate, session: Session = Depends(get_session)):
    p = svc.create_project(session, data)
    session.commit()
    return svc.project_out(session, p)


@router.get("/{project_id}", response_model=ProjectOut)
def get_project(project_id: int, session: Session = Depends(get_session)):
    return svc.project_out(session, svc.get_project(session, project_id))


@router.patch("/{project_id}", response_model=ProjectOut)
def update_project(project_id: int, data: ProjectUpdate, session: Session = Depends(get_session)):
    p = svc.get_project(session, project_id)
    if svc.update_project(session, p, data):
        replan(session, p)
    session.commit()
    return svc.project_out(session, p)


@router.post("/{project_id}/duplicate", response_model=ProjectOut, status_code=201, summary="Duplica progetto o salva come modello")
def duplicate_project(project_id: int, data: ProjectDuplicate, session: Session = Depends(get_session)):
    src = svc.get_project(session, project_id)
    p = svc.duplicate_project(session, src, data.code, data.name, data.planned_start, data.as_template)
    session.commit()
    return svc.project_out(session, p)


@router.post("/{project_id}/archive", response_model=ProjectOut)
def archive_project(project_id: int, session: Session = Depends(get_session)):
    p = svc.get_project(session, project_id)
    svc.archive_project(session, p)
    session.commit()
    return svc.project_out(session, p)


@router.post("/{project_id}/restore", response_model=ProjectOut)
def restore_project(project_id: int, session: Session = Depends(get_session)):
    p = svc.get_project(session, project_id)
    svc.restore_project(session, p)
    session.commit()
    return svc.project_out(session, p)


@router.post("/{project_id}/delete", status_code=204, summary="Eliminazione definitiva (richiede codice di conferma)")
def delete_project(project_id: int, data: ProjectDelete, session: Session = Depends(get_session)):
    p = svc.get_project(session, project_id)
    svc.delete_project(session, p, data.confirm_code)
    session.commit()


@router.get("/{project_id}/schedule", response_model=ScheduleOut, summary="Piano completo del progetto")
def get_schedule(project_id: int, session: Session = Depends(get_session)):
    return build_schedule(session, svc.get_project(session, project_id))


@router.post("/{project_id}/reschedule", response_model=ScheduleOut, summary="Ricalcola il piano")
def reschedule(project_id: int, session: Session = Depends(get_session)):
    p = svc.get_project(session, project_id)
    outcome = replan(session, p)
    session.commit()
    return build_schedule(session, p, outcome)
