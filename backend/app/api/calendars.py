from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_session
from ..errors import ConflictError, DomainError, NotFoundError
from ..models import Calendar, CalendarException, CalendarWorkingTime
from ..schemas import (
    CalendarCreate,
    CalendarExceptionIn,
    CalendarExceptionOut,
    CalendarOut,
    CalendarSummary,
    CalendarUpdate,
    NonWorkingOut,
)
from ..services import calendars as svc
from ..services.planning import replan
from ..scheduling.calendar_engine import standard_week

router = APIRouter(prefix="/api/calendars", tags=["Calendari"])


def _replan_users(session: Session, calendar_id: int) -> None:
    for p in svc.projects_using_calendar(session, calendar_id):
        replan(session, p)


@router.get("", response_model=list[CalendarSummary])
def list_calendars(session: Session = Depends(get_session)):
    return list(session.scalars(select(Calendar).order_by(Calendar.name)))


@router.get("/{calendar_id}", response_model=CalendarOut)
def get_calendar(calendar_id: int, session: Session = Depends(get_session)):
    return svc.get_calendar(session, calendar_id)


@router.post("", response_model=CalendarOut, status_code=201)
def create_calendar(data: CalendarCreate, session: Session = Depends(get_session)):
    if session.scalars(select(Calendar).where(Calendar.name == data.name)).first():
        raise ConflictError("Esiste già un calendario con questo nome")
    cal = Calendar(name=data.name, description=data.description, hours_per_day=data.hours_per_day, is_default=False)
    if data.copy_from_id is not None:
        src = svc.get_calendar(session, data.copy_from_id)
        rows = [(w.weekday, w.start_minute, w.end_minute) for w in src.working_times]
        for e in src.exceptions:
            cal.exceptions.append(
                CalendarException(name=e.name, start_date=e.start_date, end_date=e.end_date,
                                  recurring_yearly=e.recurring_yearly, intervals=e.intervals)
            )
    elif data.working_times is not None:
        rows = svc.validate_week([w.model_dump() for w in data.working_times])
    else:
        rows = [(wd, a, b) for wd, ivs in standard_week().items() for a, b in ivs]
    for wd, a, b in rows:
        cal.working_times.append(CalendarWorkingTime(weekday=wd, start_minute=a, end_minute=b))
    session.add(cal)
    session.flush()
    svc.to_work_calendar(cal)  # validazione
    session.commit()
    return svc.get_calendar(session, cal.id)


@router.patch("/{calendar_id}", response_model=CalendarOut)
def update_calendar(calendar_id: int, data: CalendarUpdate, session: Session = Depends(get_session)):
    cal = svc.get_calendar(session, calendar_id)
    ch = data.model_dump(exclude_unset=True)
    if "name" in ch and ch["name"] and ch["name"] != cal.name:
        if session.scalars(select(Calendar).where(Calendar.name == ch["name"], Calendar.id != cal.id)).first():
            raise ConflictError("Esiste già un calendario con questo nome")
        cal.name = ch["name"]
    if "description" in ch:
        cal.description = ch["description"]
    if ch.get("hours_per_day") is not None:
        cal.hours_per_day = ch["hours_per_day"]
    if ch.get("is_default"):
        for other in session.scalars(select(Calendar).where(Calendar.is_default.is_(True))):
            other.is_default = False
        cal.is_default = True
    elif ch.get("is_default") is False and cal.is_default:
        raise DomainError("Impostare un altro calendario come predefinito")
    if data.working_times is not None:
        rows = svc.validate_week([w.model_dump() for w in data.working_times])
        cal.working_times.clear()
        session.flush()
        for wd, a, b in rows:
            cal.working_times.append(CalendarWorkingTime(weekday=wd, start_minute=a, end_minute=b))
    session.flush()
    svc.to_work_calendar(cal)
    _replan_users(session, cal.id)
    session.commit()
    return svc.get_calendar(session, cal.id)


@router.delete("/{calendar_id}", status_code=204)
def delete_calendar(calendar_id: int, session: Session = Depends(get_session)):
    cal = svc.get_calendar(session, calendar_id)
    affected = svc.projects_using_calendar(session, calendar_id)
    svc.delete_calendar(session, cal)
    for p in affected:
        replan(session, p)
    session.commit()


@router.post("/{calendar_id}/exceptions", response_model=CalendarExceptionOut, status_code=201)
def add_exception(calendar_id: int, data: CalendarExceptionIn, session: Session = Depends(get_session)):
    cal = svc.get_calendar(session, calendar_id)
    exc = CalendarException(
        name=data.name, start_date=data.start_date, end_date=data.end_date, recurring_yearly=data.recurring_yearly,
        intervals=[list(i) for i in data.intervals] if data.intervals else None,
    )
    cal.exceptions.append(exc)
    session.flush()
    svc.to_work_calendar(cal)
    _replan_users(session, cal.id)
    session.commit()
    return exc


@router.put("/{calendar_id}/exceptions/{exception_id}", response_model=CalendarExceptionOut)
def update_exception(calendar_id: int, exception_id: int, data: CalendarExceptionIn, session: Session = Depends(get_session)):
    exc = session.get(CalendarException, exception_id)
    if exc is None or exc.calendar_id != calendar_id:
        raise NotFoundError("Eccezione non trovata")
    exc.name, exc.start_date, exc.end_date = data.name, data.start_date, data.end_date
    exc.recurring_yearly = data.recurring_yearly
    exc.intervals = [list(i) for i in data.intervals] if data.intervals else None
    session.flush()
    svc.to_work_calendar(svc.get_calendar(session, calendar_id))
    _replan_users(session, calendar_id)
    session.commit()
    return exc


@router.delete("/{calendar_id}/exceptions/{exception_id}", status_code=204)
def delete_exception(calendar_id: int, exception_id: int, session: Session = Depends(get_session)):
    exc = session.get(CalendarException, exception_id)
    if exc is None or exc.calendar_id != calendar_id:
        raise NotFoundError("Eccezione non trovata")
    session.delete(exc)
    session.flush()
    _replan_users(session, calendar_id)
    session.commit()


@router.post("/{calendar_id}/italian-holidays", response_model=CalendarOut, summary="Aggiunge le festività nazionali italiane di un anno")
def add_holidays(calendar_id: int, year: int = Query(..., ge=1900, le=2200), session: Session = Depends(get_session)):
    cal = svc.get_calendar(session, calendar_id)
    svc.add_italian_holidays(session, cal, year)
    _replan_users(session, calendar_id)
    session.commit()
    return svc.get_calendar(session, calendar_id)


@router.get("/{calendar_id}/nonworking", response_model=NonWorkingOut, summary="Giorni non lavorativi in un intervallo")
def nonworking(calendar_id: int, start: date, end: date, session: Session = Depends(get_session)):
    if end < start:
        raise DomainError("Intervallo di date non valido")
    if (end - start) > timedelta(days=366 * 20):
        raise DomainError("Intervallo troppo ampio")
    cal = svc.get_calendar(session, calendar_id)
    wc = svc.to_work_calendar(cal)
    bounds = [b for wd in range(7) if (b := _week_bounds(wc, wd))]
    day_start = min((b[0] for b in bounds), default=480)
    day_end = max((b[1] for b in bounds), default=1020)
    return NonWorkingOut(
        calendar_id=calendar_id, start=start, end=end, days=wc.nonworking_days(start, end),
        day_start_minute=day_start, day_end_minute=day_end,
    )


def _week_bounds(wc, wd):
    iv = wc.week.get(wd)
    if not iv:
        return None
    return iv[0][0], iv[-1][1]
