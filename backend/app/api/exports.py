"""Esportazione del Gantt in PDF ed Excel."""
from __future__ import annotations

import re
from datetime import datetime
from urllib.parse import quote

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from sqlalchemy.orm import Session

from ..db import get_session
from ..schemas import ExportRequest
from ..services import export_data
from ..services.export_excel import build_xlsx
from ..services.export_pdf import build_pdf
from ..services.projects import get_project

router = APIRouter(prefix="/api", tags=["Esportazioni"])

MEDIA = {
    "pdf": "application/pdf",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


def _filename(code: str, ext: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", code).strip("_") or "progetto"
    return f"{safe}_Gantt_{datetime.now():%Y%m%d}.{ext}"


@router.post("/projects/{project_id}/export", summary="Esporta il Gantt in PDF o Excel", response_class=Response)
def export_gantt(project_id: int, req: ExportRequest, session: Session = Depends(get_session)):
    project = get_project(session, project_id)
    data = export_data.build(session, project, task_ids=req.task_ids, baseline=req.baseline)
    if req.format == "pdf":
        content = build_pdf(data, paper=req.paper, critical=req.critical, links=req.links)
    else:
        content = build_xlsx(data, scale=req.scale, critical=req.critical)
    name = _filename(project.code, req.format)
    return Response(
        content=content,
        media_type=MEDIA[req.format],
        headers={"Content-Disposition": f"attachment; filename=\"{name}\"; filename*=UTF-8''{quote(name)}"},
    )
