"""Applicazione FastAPI: API + (in produzione) frontend statico."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from logging.handlers import RotatingFileHandler
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import IntegrityError

from . import __version__
from .api import baselines, calendars, exports, projects, resources, system, tasks
from .config import get_settings
from .db import dispose_engine, init_engine, session_scope
from .errors import DomainError
from .migrations import upgrade_to_head
from .services.calendars import ensure_standard_calendar

log = logging.getLogger("planner")

FIELD_LABELS = {
    "code": "Codice", "name": "Nome", "planned_start": "Data inizio prevista", "planned_finish": "Data fine prevista",
    "color": "Colore", "duration_minutes": "Durata", "percent_complete": "% completamento", "start": "Inizio",
    "finish": "Fine", "lag_minutes": "Ritardo/anticipo", "budget": "Budget", "hours_per_day": "Ore al giorno",
}


def setup_logging() -> None:
    settings = get_settings()
    settings.log_dir.mkdir(parents=True, exist_ok=True)
    root = logging.getLogger()
    if any(isinstance(h, RotatingFileHandler) for h in root.handlers):
        return
    fh = RotatingFileHandler(settings.log_dir / "app.log", maxBytes=2_000_000, backupCount=5, encoding="utf-8")
    fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s"))
    root.addHandler(fh)
    root.setLevel(logging.INFO)


def init_database(url: str | None = None) -> None:
    engine = init_engine(url)
    upgrade_to_head(engine)
    with session_scope() as s:
        ensure_standard_calendar(s)
    refresh_missing_cpm()


def refresh_missing_cpm() -> None:
    """Dopo l'aggiornamento alla revisione 0002 le attività esistenti non hanno ancora i valori CPM
    (date al più tardi, margine, criticità): ricalcola una volta i progetti interessati.
    Ogni progetto è ricalcolato in una transazione separata; un errore non blocca l'avvio."""
    from sqlalchemy import select

    from .models import Project, Task
    from .services.planning import replan

    with session_scope() as s:
        ids = list(s.scalars(select(Task.project_id).where(Task.late_start.is_(None)).distinct()))
    for pid in ids:
        try:
            with session_scope() as s:
                p = s.get(Project, pid)
                if p is not None:
                    replan(s, p)
                    log.info("Valori CPM calcolati per il progetto %s", p.code)
        except Exception:  # pragma: no cover - solo log
            log.exception("Ricalcolo CPM non riuscito per il progetto %s", pid)


def create_app(database_url: str | None = None, serve_frontend: bool = True, configure_logging: bool = True) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if configure_logging:
            setup_logging()
        init_database(database_url)
        log.info("Avvio Project & Production Planner %s", __version__)
        yield
        dispose_engine()

    app = FastAPI(
        title="Project & Production Planner",
        version=__version__,
        description="API locali per pianificazione progetti, commesse e produzione.",
        lifespan=lifespan,
    )

    @app.exception_handler(DomainError)
    async def _domain(_req: Request, exc: DomainError):
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.message, **exc.extra})

    @app.exception_handler(IntegrityError)
    async def _integrity(_req: Request, exc: IntegrityError):
        log.warning("Violazione di integrità: %s", exc.orig)
        return JSONResponse(status_code=409, content={"detail": "Operazione non consentita: violazione di un vincolo dei dati."})

    @app.exception_handler(RequestValidationError)
    async def _validation(_req: Request, exc: RequestValidationError):
        msgs = []
        for err in exc.errors():
            loc = [str(x) for x in err.get("loc", []) if x not in ("body", "query", "path")]
            field = FIELD_LABELS.get(loc[-1], loc[-1]) if loc else ""
            msg = err.get("msg", "valore non valido")
            msg = msg.removeprefix("Value error, ")
            msgs.append(f"{field}: {msg}" if field else msg)
        return JSONResponse(
            status_code=422,
            content={
                "detail": "; ".join(msgs) or "Dati non validi",
                "errors": [{"loc": [str(x) for x in e.get("loc", [])], "msg": str(e.get("msg", ""))} for e in exc.errors()],
            },
        )

    @app.exception_handler(Exception)
    async def _unhandled(_req: Request, exc: Exception):
        log.exception("Errore non gestito")
        return JSONResponse(status_code=500, content={"detail": "Errore interno. Dettagli nel file di log."})

    app.include_router(system.router)
    app.include_router(projects.router)
    app.include_router(tasks.router)
    app.include_router(calendars.router)
    app.include_router(baselines.router)
    app.include_router(resources.router)
    app.include_router(exports.router)

    @app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
    async def api_not_found(path: str):
        # Senza questa rotta una POST verso un indirizzo API inesistente cadrebbe sulla pagina dell'app (405).
        return JSONResponse(
            status_code=404,
            content={"detail": "Funzione non disponibile su questo server. Se Planner è stato aggiornato, "
                               "chiudere la finestra di Planner e riavviarlo."},
        )

    if serve_frontend:
        _mount_frontend(app, get_settings().frontend_dist)
    return app


def _mount_frontend(app: FastAPI, dist: Path) -> None:
    index = dist / "index.html"
    if not index.exists():
        return
    if (dist / "assets").exists():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa(full_path: str):
        if full_path.startswith("api/"):
            return JSONResponse(status_code=404, content={"detail": "Risorsa non trovata"})
        candidate = (dist / full_path).resolve()
        if full_path and candidate.is_file() and dist.resolve() in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(index)


app = create_app()
