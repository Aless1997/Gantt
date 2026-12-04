from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db import get_session
from ..schemas import BaselineComparison, BaselineCreate, BaselineOut
from ..services import baselines as svc
from ..services.projects import get_project

router = APIRouter(prefix="/api", tags=["Baseline"])


@router.get("/projects/{project_id}/baselines", response_model=list[BaselineOut])
def list_baselines(project_id: int, session: Session = Depends(get_session)):
    return svc.list_baselines(session, get_project(session, project_id))


@router.post("/projects/{project_id}/baselines", response_model=BaselineOut, status_code=201,
             summary="Salva il piano corrente come baseline (sovrascrittura solo con overwrite=true)")
def save_baseline(project_id: int, data: BaselineCreate, session: Session = Depends(get_session)):
    out = svc.save_baseline(session, get_project(session, project_id), data.number, data.name, data.overwrite)
    session.commit()
    return out


@router.delete("/baselines/{baseline_id}", status_code=204)
def delete_baseline(baseline_id: int, session: Session = Depends(get_session)):
    svc.delete_baseline(session, baseline_id)
    session.commit()


@router.get("/projects/{project_id}/baselines/{number}/comparison", response_model=BaselineComparison,
            summary="Confronto piano corrente / baseline")
def comparison(project_id: int, number: int, status_date: datetime | None = None, session: Session = Depends(get_session)):
    return svc.compare(session, get_project(session, project_id), number, status_date)
