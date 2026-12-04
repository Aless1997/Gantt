from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from .. import __version__
from ..config import get_settings
from ..db import get_session

router = APIRouter(prefix="/api", tags=["Sistema"])


@router.get("/health", summary="Stato applicazione e database")
def health(session: Session = Depends(get_session)):
    rev = session.execute(text("SELECT version_num FROM alembic_version")).scalar()
    return {"status": "ok", "version": __version__, "db_revision": rev, "db_path": str(get_settings().db_path)}
