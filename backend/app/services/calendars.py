"""Servizi calendario: caricamento nel motore, calendario standard, festività italiane."""
from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..errors import ConflictError, DomainError, NotFoundError
from ..models import Calendar, CalendarException, CalendarWorkingTime, Project, Task
from ..scheduling.calendar_engine import (
    ITALIAN_FIXED_HOLIDAYS,
    CalendarError,
    CalendarExceptionDef,
    WorkCalendar,
    easter_sunday,
)

STANDARD_NAME = "Standard"


def get_calendar(session: Session, calendar_id: int) -> Calendar:
    cal = session.scalars(
        select(Calendar)
        .where(Calendar.id == calendar_id)
        .options(selectinload(Calendar.working_times), selectinload(Calendar.exceptions))
    ).first()
    if cal is None:
        raise NotFoundError(f"Calendario {calendar_id} non trovato")
    return cal


def to_work_calendar(cal: Calendar) -> WorkCalendar:
    week: dict[int, list[tuple[int, int]]] = {i: [] for i in range(7)}
    for wt in cal.working_times:
        week[wt.weekday].append((wt.start_minute, wt.end_minute))
    excs = [
        CalendarExceptionDef(
            start_date=e.start_date,
            end_date=e.end_date,
            intervals=tuple((int(a), int(b)) for a, b in (e.intervals or [])),
            recurring_yearly=e.recurring_yearly,
        )
        for e in sorted(cal.exceptions, key=lambda x: (x.start_date, x.id or 0))
    ]
    try:
        return WorkCalendar({k: tuple(v) for k, v in week.items()}, excs, hours_per_day=cal.hours_per_day)
    except CalendarError as exc:
        raise DomainError(f"Calendario «{cal.name}» non valido: {exc}") from exc


class CalendarCache:
    """Cache per richiesta dei calendari convertiti nel motore."""

    def __init__(self, session: Session) -> None:
        self.session = session
        self._cache: dict[int, WorkCalendar] = {}

    def get(self, calendar_id: int) -> WorkCalendar:
        if calendar_id not in self._cache:
            self._cache[calendar_id] = to_work_calendar(get_calendar(self.session, calendar_id))
        return self._cache[calendar_id]


def default_calendar(session: Session) -> Calendar:
    cal = session.scalars(select(Calendar).where(Calendar.is_default.is_(True))).first()
    if cal is None:
        cal = ensure_standard_calendar(session)
    return cal


def italian_holidays(year: int) -> list[tuple[date, str]]:
    out = [(date(year, m, d), name) for d, m, name in ITALIAN_FIXED_HOLIDAYS]
    out.append((easter_sunday(year) + timedelta(days=1), "Lunedì dell'Angelo (Pasquetta)"))
    return sorted(out)


def add_italian_holidays(session: Session, cal: Calendar, year: int) -> int:
    """Aggiunge le festività nazionali dell'anno indicato (non ricorrenti). Ritorna quante ne ha aggiunte.
    Le date già presenti come eccezione non vengono duplicate."""
    if not (1900 <= year <= 2200):
        raise DomainError("Anno non valido")
    existing = {(e.start_date, e.end_date) for e in cal.exceptions if not e.recurring_yearly}
    added = 0
    for d, name in italian_holidays(year):
        if (d, d) in existing:
            continue
        cal.exceptions.append(CalendarException(name=name, start_date=d, end_date=d, recurring_yearly=False))
        added += 1
    session.flush()
    return added


def ensure_standard_calendar(session: Session) -> Calendar:
    """Crea il calendario standard se non esiste ancora alcun calendario.

    Lun-ven 08:00-12:00 / 13:00-17:00, 8 ore/giorno, festività nazionali italiane
    dall'anno corrente -1 all'anno corrente +3 (modificabili dall'utente)."""
    existing = session.scalars(select(Calendar).order_by(Calendar.id)).first()
    if existing is not None:
        if not session.scalars(select(Calendar).where(Calendar.is_default.is_(True))).first():
            existing.is_default = True
            session.flush()
        return existing
    cal = Calendar(name=STANDARD_NAME, description="Calendario aziendale standard", is_default=True, hours_per_day=8.0)
    for wd in range(5):
        cal.working_times.append(CalendarWorkingTime(weekday=wd, start_minute=8 * 60, end_minute=12 * 60))
        cal.working_times.append(CalendarWorkingTime(weekday=wd, start_minute=13 * 60, end_minute=17 * 60))
    session.add(cal)
    session.flush()
    this_year = date.today().year
    for y in range(this_year - 1, this_year + 4):
        add_italian_holidays(session, cal, y)
    return cal


def validate_week(week: list[dict]) -> list[tuple[int, int, int]]:
    """week: lista di {weekday, start_minute, end_minute}. Verifica sovrapposizioni."""
    rows: list[tuple[int, int, int]] = []
    for item in week:
        wd, a, b = int(item["weekday"]), int(item["start_minute"]), int(item["end_minute"])
        if not (0 <= wd <= 6):
            raise DomainError("Giorno della settimana non valido")
        if not (0 <= a < b <= 1440):
            raise DomainError("Intervallo orario non valido: l'inizio deve precedere la fine")
        rows.append((wd, a, b))
    rows.sort()
    for i in range(1, len(rows)):
        if rows[i][0] == rows[i - 1][0] and rows[i][1] < rows[i - 1][2]:
            raise DomainError("Gli intervalli orari dello stesso giorno non possono sovrapporsi")
    if not rows:
        raise DomainError("Il calendario deve avere almeno un intervallo lavorativo")
    return rows


def projects_using_calendar(session: Session, calendar_id: int) -> list[Project]:
    direct = set(session.scalars(select(Project.id).where(Project.calendar_id == calendar_id)))
    via_tasks = set(session.scalars(select(Task.project_id).where(Task.calendar_id == calendar_id).distinct()))
    ids = direct | via_tasks
    if not ids:
        return []
    return list(session.scalars(select(Project).where(Project.id.in_(ids))))


def delete_calendar(session: Session, cal: Calendar) -> None:
    if cal.is_default:
        raise ConflictError("Il calendario predefinito non può essere eliminato")
    if session.scalars(select(Project.id).where(Project.calendar_id == cal.id)).first() is not None:
        raise ConflictError("Il calendario è utilizzato da uno o più progetti")
    session.delete(cal)
    session.flush()
