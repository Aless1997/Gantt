"""Carico delle risorse su tutte le commesse attive.

Regole (docs/RESOURCES.md):
- Disponibile (ore/giorno) = minuti lavorativi del calendario della risorsa / 60 × unità massime × efficienza.
- Assegnato (ore/giorno) = unità dell'assegnazione × minuti lavorativi dell'attività in quel giorno / 60.
  I minuti dell'attività sono quelli del suo calendario (attività o progetto); per le attività in tempo
  trascorso si usa il calendario della risorsa.
- Contano le attività foglia non annullate di progetti non archiviati e non modelli.
- Sovraccarico in un giorno = assegnato > disponibile (+0,01 h di tolleranza).
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from ..models import Project, Resource, ResourceAssignment, Task
from ..scheduling.calendar_engine import WorkCalendar
from .calendars import CalendarCache, default_calendar

EPS = 0.01


@dataclass
class AssignmentLoad:
    assignment_id: int
    task_id: int
    project_id: int
    resource_id: int
    units: float
    start: datetime
    finish: datetime
    cal: WorkCalendar
    # ore per giorno (solo giorni con lavoro)
    days: dict[date, float] = field(default_factory=dict)


def day_hours(cal: WorkCalendar, start: datetime, finish: datetime, d: date) -> float:
    lo = max(start, datetime.combine(d, time()))
    hi = min(finish, datetime.combine(d + timedelta(days=1), time()))
    if hi <= lo:
        return 0.0
    return cal.work_between(lo, hi) / 60.0


def distribute(cal: WorkCalendar, start: datetime, finish: datetime, units: float, d0: date, d1: date) -> dict[date, float]:
    """Ore assegnate per giorno nell'intervallo [d0, d1]."""
    out: dict[date, float] = {}
    d = max(start.date(), d0)
    last = min(finish.date(), d1)
    while d <= last:
        h = day_hours(cal, start, finish, d) * units
        if h > 0:
            out[d] = h
        d += timedelta(days=1)
    return out


class LoadCalculator:
    """Carico giornaliero per risorsa nell'intervallo [start, end] (date incluse)."""

    def __init__(
        self,
        session: Session,
        start: date,
        end: date,
        resource_ids: set[int] | None = None,
        include_inactive: bool = False,
    ) -> None:
        self.session = session
        self.start, self.end = start, end
        self.cals = CalendarCache(session)
        self.default_cal_id = default_calendar(session).id
        q = select(Resource)
        if resource_ids is not None:
            q = q.where(Resource.id.in_(resource_ids or {-1}))
        if not include_inactive:
            q = q.where(Resource.active.is_(True))
        self.resources: dict[int, Resource] = {r.id: r for r in session.scalars(q.order_by(Resource.code))}
        self._avail: dict[tuple[int, date], float] = {}
        self.assigned: dict[int, dict[date, float]] = defaultdict(lambda: defaultdict(float))
        self.contrib: dict[tuple[int, date], list[tuple[int, float]]] = defaultdict(list)
        self.loads: list[AssignmentLoad] = []
        self._load()

    # ------------------------------------------------------------------ calendari
    def resource_cal(self, rid: int) -> WorkCalendar:
        r = self.resources.get(rid) or self.session.get(Resource, rid)
        return self.cals.get(r.calendar_id or self.default_cal_id)

    def task_cal(self, task: Task, project: Project, rid: int) -> WorkCalendar:
        if task.duration_elapsed:
            return self.resource_cal(rid)
        return self.cals.get(task.calendar_id or project.calendar_id)

    def available(self, rid: int, d: date) -> float:
        key = (rid, d)
        if key not in self._avail:
            r = self.resources[rid]
            cal = self.resource_cal(rid)
            minutes = sum(b - a for a, b in cal.intervals_for(d))
            self._avail[key] = minutes / 60.0 * r.max_units * r.efficiency
        return self._avail[key]

    # ------------------------------------------------------------------ caricamento
    def _load(self) -> None:
        if not self.resources:
            return
        d0 = datetime.combine(self.start, time())
        d1 = datetime.combine(self.end + timedelta(days=1), time())
        rows = self.session.execute(
            select(ResourceAssignment, Task, Project)
            .join(Task, ResourceAssignment.task_id == Task.id)
            .join(Project, Task.project_id == Project.id)
            .where(
                ResourceAssignment.resource_id.in_(self.resources.keys()),
                Project.archived_at.is_(None),
                Project.is_template.is_(False),
                Task.task_type != "summary",
                Task.status != "cancelled",
                and_(Task.start < d1, Task.finish >= d0),
            )
        ).all()
        for a, t, p in rows:
            cal = self.task_cal(t, p, a.resource_id)
            days = distribute(cal, t.start, t.finish, a.units, self.start, self.end)
            al = AssignmentLoad(a.id, t.id, p.id, a.resource_id, a.units, t.start, t.finish, cal, days)
            self.loads.append(al)
            for d, h in days.items():
                self.assigned[a.resource_id][d] += h
                self.contrib[(a.resource_id, d)].append((t.id, h))

    # ------------------------------------------------------------------ interrogazioni
    def overloaded_days(self, rid: int, start: date | None = None, end: date | None = None) -> list[date]:
        s, e = start or self.start, end or self.end
        return sorted(d for d, h in self.assigned.get(rid, {}).items() if s <= d <= e and h > self.available(rid, d) + EPS)

    def episodes(self, rid: int, start: date | None = None, end: date | None = None) -> list[list[date]]:
        """Giorni di sovraccarico raggruppati in episodi: due giorni appartengono allo stesso episodio se
        tra loro ci sono solo giorni non lavorativi per la risorsa (weekend, festività)."""
        out: list[list[date]] = []
        for d in self.overloaded_days(rid, start, end):
            if out and self._only_nonworking_between(rid, out[-1][-1], d):
                out[-1].append(d)
            else:
                out.append([d])
        return out

    def _only_nonworking_between(self, rid: int, a: date, b: date) -> bool:
        d = a + timedelta(days=1)
        while d < b:
            if self.available(rid, d) > 0:
                return False
            d += timedelta(days=1)
        return True

    def periods(self, granularity: str) -> list[tuple[date, date, str]]:
        out: list[tuple[date, date, str]] = []
        d = self.start
        if granularity == "week":
            d = d - timedelta(days=d.weekday())
        elif granularity == "month":
            d = d.replace(day=1)
        while d <= self.end:
            if granularity == "day":
                nxt = d + timedelta(days=1)
                label = d.strftime("%d/%m")
            elif granularity == "week":
                nxt = d + timedelta(days=7)
                label = f"S{d.isocalendar()[1]} {d.strftime('%d/%m')}"
            else:
                nxt = (d.replace(day=28) + timedelta(days=4)).replace(day=1)
                label = d.strftime("%m/%Y")
            out.append((max(d, self.start), min(nxt - timedelta(days=1), self.end), label))
            d = nxt
        return out

    def summary(self, rid: int, a: date, b: date) -> dict:
        avail = assigned = over = 0.0
        over_days = 0
        d = a
        while d <= b:
            av = self.available(rid, d)
            asg = self.assigned.get(rid, {}).get(d, 0.0)
            avail += av
            assigned += asg
            if asg > av + EPS:
                over += asg - av
                over_days += 1
            d += timedelta(days=1)
        return {
            "available": round(avail, 2),
            "assigned": round(assigned, 2),
            "saturation": round(100.0 * assigned / avail, 1) if avail > 0 else (None if assigned == 0 else 999.0),
            "overload_hours": round(over, 2),
            "overloaded_days": over_days,
        }
