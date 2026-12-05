"""Dati comuni alle esportazioni PDF ed Excel del Gantt (stessi valori del piano a video)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from sqlalchemy.orm import Session

from ..models import Project
from ..scheduling.calendar_engine import WorkCalendar
from .assignments import project_assignments
from .baselines import compare, get_by_number
from .calendars import CalendarCache
from .planning import load_links, load_tasks, ordered_tasks
from .projects import project_out

MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre",
        "novembre", "dicembre"]
MESI_BREVI = ["gen", "feb", "mar", "apr", "mag", "giu", "lug", "ago", "set", "ott", "nov", "dic"]
GIORNI = ["L", "M", "M", "G", "V", "S", "D"]


def fmt_num(x: float, decimals: int = 2) -> str:
    s = f"{x:,.{decimals}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    if "," in s:
        s = s.rstrip("0").rstrip(",")
    return s


def fmt_date(d: datetime | date | None) -> str:
    return d.strftime("%d/%m/%Y") if d else ""


def fmt_duration(minutes: int, hours_per_day: float, elapsed: bool) -> str:
    unit = 1440 if elapsed else hours_per_day * 60
    return f"{fmt_num(minutes / unit)} {'gt' if elapsed else 'g'}"


def fmt_lag(minutes: int, hours_per_day: float, elapsed: bool) -> str:
    if not minutes:
        return ""
    sign = "+" if minutes > 0 else "-"
    a = abs(minutes)
    mpd = 1440 if elapsed else hours_per_day * 60
    t = "t" if elapsed else ""
    if a % mpd == 0:
        return f"{sign}{int(a // mpd)}g{t}"
    if a % 60 == 0:
        return f"{sign}{a // 60}h{t}"
    return f"{sign}{fmt_num(a / mpd)}g{t}"


@dataclass
class Row:
    id: int
    wbs: str
    name: str
    level: int
    kind: str  # task | summary | milestone
    start: datetime
    finish: datetime
    duration: str
    percent: float
    status: str
    critical: bool
    resources: str
    predecessors: str
    total_float: str
    baseline_start: datetime | None = None
    baseline_finish: datetime | None = None
    finish_variance: str = ""
    progress_at: datetime | None = None  # fin dove arriva la parte completata (tempo lavorativo)


@dataclass
class Period:
    start: date
    end: date  # incluso
    label: str
    top: str  # gruppo superiore (mese/anno)


@dataclass
class ExportData:
    project: object
    rows: list[Row]
    links: list[tuple[int, int, str]]  # (pred, succ, tipo) tra righe esportate
    hours_per_day: float
    cal: WorkCalendar
    day_start: int  # minuti, inizio finestra lavorativa per la posizione nel giorno
    day_end: int
    start: date
    end: date
    baseline_label: str | None = None
    generated: datetime = field(default_factory=lambda: datetime.now().replace(microsecond=0))

    def nonworking(self, d: date) -> bool:
        return not self.cal.is_working_day(d)

    def day_pos(self, t: datetime) -> float:
        """Posizione in giorni (con frazione nella finestra lavorativa) dall'inizio del periodo."""
        m = t.hour * 60 + t.minute
        frac = min(1.0, max(0.0, (m - self.day_start) / max(1, self.day_end - self.day_start)))
        return (t.date() - self.start).days + frac


def build(session: Session, project: Project, *, task_ids: list[int] | None = None,
          baseline: int | None = None) -> ExportData:
    tasks = load_tasks(session, project.id)
    ordered = ordered_tasks(tasks)
    if task_ids:
        keep = set(task_ids)
        ordered = [(t, lvl) for t, lvl in ordered if t.id in keep]
    cache = CalendarCache(session)
    cal = cache.get(project.calendar_id)
    hpd = cal.hours_per_day
    by_id = {t.id: t for t in tasks}

    res: dict[int, list[str]] = {}
    for a, r in project_assignments(session, project.id):
        pct = round(a.units * 100)
        res.setdefault(a.task_id, []).append(r.name if pct == 100 else f"{r.name} [{pct}%]")
    preds: dict[int, list[str]] = {}
    links = load_links(session, project.id)
    for lk in sorted(links, key=lambda x: by_id[x.predecessor_id].wbs if x.predecessor_id in by_id else ""):
        p = by_id.get(lk.predecessor_id)
        if p is None:
            continue
        lag = fmt_lag(lk.lag_minutes, hpd, lk.lag_elapsed)
        preds.setdefault(lk.successor_id, []).append(p.wbs if lk.dep_type == "FS" and not lag else f"{p.wbs}{lk.dep_type}{lag}")

    base_map = {}
    base_label = None
    if baseline is not None:
        get_by_number(session, project, baseline)
        cmp = compare(session, project, baseline)
        base_map = {c.task_id: c for c in cmp.tasks}
        base_label = f"Baseline {cmp.baseline.number} – {cmp.baseline.name}"

    rows: list[Row] = []
    for t, lvl in ordered:
        b = base_map.get(t.id)
        pct = max(0.0, min(100.0, t.percent_complete)) / 100.0
        if pct <= 0 or t.finish <= t.start:
            progress_at = None
        elif pct >= 1:
            progress_at = t.finish
        elif t.duration_elapsed:
            progress_at = t.start + (t.finish - t.start) * pct
        else:
            tcal = cache.get(t.calendar_id) if t.calendar_id else cal
            work = tcal.work_between(t.start, t.finish)
            progress_at = tcal.add_work(t.start, int(round(work * pct))) if work > 0 else t.start
        rows.append(
            Row(
                id=t.id, wbs=t.wbs, name=t.name, level=lvl, kind=t.task_type, start=t.start, finish=t.finish,
                duration=fmt_duration(t.duration_minutes, hpd, t.duration_elapsed), percent=t.percent_complete,
                status=t.status, critical=bool(t.is_critical), resources="; ".join(res.get(t.id, [])) or (t.assignee or ""),
                predecessors="; ".join(preds.get(t.id, [])),
                total_float="" if t.total_float is None else f"{fmt_num(t.total_float / (hpd * 60))} g",
                baseline_start=b.baseline_start if b else None, baseline_finish=b.baseline_finish if b else None,
                finish_variance=(f"{'+' if b.finish_variance > 0 else ''}{fmt_num(b.finish_variance / (hpd * 60))} g" if b else ""),
                progress_at=progress_at,
            )
        )
    ids = {r.id for r in rows}
    out_links = [(lk.predecessor_id, lk.successor_id, lk.dep_type) for lk in links
                 if lk.predecessor_id in ids and lk.successor_id in ids]

    if rows:
        starts = [r.start.date() for r in rows] + [r.baseline_start.date() for r in rows if r.baseline_start]
        ends = [r.finish.date() for r in rows] + [r.baseline_finish.date() for r in rows if r.baseline_finish]
        start, end = min(starts), max(ends)
    else:
        start = end = project.planned_start
    if project.planned_finish and project.planned_finish > end and (project.planned_finish - end).days < 120:
        end = project.planned_finish
    # margine visivo e allineamento al lunedì
    start = start - timedelta(days=start.weekday())
    end = end + timedelta(days=(6 - end.weekday()))

    bounds = [b for wd in range(7) if (b := cal.week.get(wd))]
    day_start = min((b[0][0] for b in bounds), default=480)
    day_end = max((b[-1][1] for b in bounds), default=1020)
    return ExportData(project=project_out(session, project), rows=rows, links=out_links, hours_per_day=hpd, cal=cal,
                      day_start=day_start, day_end=day_end, start=start, end=end, baseline_label=base_label)


def choose_scale(data: ExportData, scale: str) -> str:
    if scale in ("day", "week", "month"):
        return scale
    span = (data.end - data.start).days + 1
    if span <= 92:
        return "day"
    if span <= 400:
        return "week"
    return "month"


def periods(data: ExportData, scale: str) -> list[Period]:
    out: list[Period] = []
    d = data.start
    while d <= data.end:
        if scale == "day":
            nxt = d + timedelta(days=1)
            label = f"{d.day}"
            top = f"{MESI[d.month - 1]} {d.year}"
        elif scale == "week":
            nxt = d + timedelta(days=7)
            label = f"{d.day:02d}/{d.month:02d}"
            top = f"{MESI[d.month - 1]} {d.year}"
        else:
            nxt = (d.replace(day=1) + timedelta(days=32)).replace(day=1)
            label = MESI_BREVI[d.month - 1]
            top = str(d.year)
        out.append(Period(d, min(nxt - timedelta(days=1), data.end), label, top))
        d = nxt
    return out


STATUS_IT = {"not_started": "Non iniziata", "in_progress": "In corso", "blocked": "Bloccata",
             "completed": "Completata", "cancelled": "Annullata"}
