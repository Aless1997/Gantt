"""Livellamento assistito delle risorse: proposte leggibili, nessuno spostamento automatico.

Regole (docs/RESOURCES.md, «Livellamento»):
1. Si cercano gli episodi di sovraccarico (giorni consecutivi, salti ≤ 3 giorni) da oggi all'orizzonte,
   considerando il carico di tutte le commesse attive.
2. Per ogni episodio si valutano le attività che lavorano sulla risorsa in quei giorni. Sono spostabili solo
   attività automatiche, non iniziate (0%, senza inizio effettivo), non completate/annullate, senza vincolo
   rigido (MSO/MFO), di progetti pianificati in avanti.
3. Per ciascuna si cerca il primo inizio successivo all'attuale (a passi di un giorno lavorativo) in cui
   TUTTE le sue risorse hanno capacità sufficiente per l'intera durata, tenendo fermo il resto del carico.
4. Si calcola l'effetto sulla fine del progetto con un ricalcolo «what-if» (vincolo SNET alla nuova data).
5. Ordinamento: prima le attività non critiche, poi minor slittamento della consegna, maggior margine,
   priorità più bassa, minor ritardo. Si mostrano le prime 3 per episodio.
6. Ogni proposta è calcolata sul piano attuale: dopo averne approvata una le proposte vanno ricalcolate.
   Spostare un'attività può spostare i suoi successori (e quindi il carico di altre risorse).
"""
from __future__ import annotations

import logging
from collections import defaultdict
from datetime import date, datetime, time, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..errors import DomainError
from ..models import Project, ResourceAssignment, Task
from ..schemas import LevelingCandidate, LevelingEpisode
from .calendars import CalendarCache
from .planning import replan, simulate
from .resource_load import EPS, LoadCalculator, distribute

log = logging.getLogger(__name__)

PRIORITY_RANK = {"low": 0, "normal": 1, "high": 2, "urgent": 3}
SEARCH_DAYS = 365  # ricerca della prima data utile


def eligibility(task: Task, project: Project) -> str | None:
    """None se l'attività può essere spostata dal livellamento, altrimenti il motivo."""
    if project.archived_at is not None or project.is_template:
        return "progetto archiviato o modello"
    if project.schedule_from == "finish":
        return "progetto pianificato a ritroso"
    if task.task_type == "summary":
        return "attività riepilogativa"
    if task.scheduling_mode != "auto":
        return "pianificazione manuale"
    if task.status in ("completed", "cancelled", "in_progress") or task.percent_complete > 0 or task.actual_start:
        return "attività già iniziata o chiusa"
    if task.constraint_type in ("MSO", "MFO"):
        return "vincolo a data fissa"
    return None


def proposals(
    session: Session,
    project_id: int | None = None,
    resource_id: int | None = None,
    horizon_days: int = 120,
    today: date | None = None,
    max_episodes: int = 30,
) -> list[LevelingEpisode]:
    today = today or date.today()
    end = today + timedelta(days=horizon_days)
    # Il carico si calcola sempre su TUTTE le risorse: la verifica di capacità di una proposta deve
    # considerare ogni risorsa dell'attività, non solo quella filtrata.
    calc = LoadCalculator(session, today, end + timedelta(days=SEARCH_DAYS))
    tasks_cache: dict[int, Task] = {}
    projects_cache: dict[int, Project] = {}
    finish_cache: dict[int, datetime | None] = {}

    def task(tid: int) -> Task:
        if tid not in tasks_cache:
            tasks_cache[tid] = session.get(Task, tid)
        return tasks_cache[tid]

    def project(pid: int) -> Project:
        if pid not in projects_cache:
            projects_cache[pid] = session.get(Project, pid)
        return projects_cache[pid]

    def current_finish(pid: int) -> datetime | None:
        if pid not in finish_cache:
            finish_cache[pid] = session.scalar(
                select(Task.finish).where(Task.project_id == pid).order_by(Task.finish.desc()).limit(1)
            )
        return finish_cache[pid]

    cals = CalendarCache(session)
    impact_cache: dict[tuple[int, datetime], tuple] = {}
    episodes: list[LevelingEpisode] = []
    for rid, res in calc.resources.items():
        if resource_id is not None and rid != resource_id:
            continue
        for days in calc.episodes(rid, today, end):
            over = sum(calc.assigned[rid][d] - calc.available(rid, d) for d in days)
            peak = max(
                (calc.assigned[rid][d] / calc.available(rid, d) * 100.0) if calc.available(rid, d) > 0 else 999.0
                for d in days
            )
            tids = {tid for d in days for tid, _h in calc.contrib[(rid, d)]}
            cands: list[LevelingCandidate] = []
            reasons: list[str] = []
            for tid in sorted(tids):
                t = task(tid)
                p = project(t.project_id)
                if project_id is not None and p.id != project_id:
                    continue
                why = eligibility(t, p)
                if why:
                    reasons.append(f"«{t.name}»: {why}")
                    continue
                cands.append(_candidate(session, calc, cals, t, p, current_finish(p.id)))
            if not cands and project_id is not None and not reasons:
                continue  # episodio che non riguarda il progetto filtrato
            # Il ricalcolo «what-if» (costoso) solo per i candidati più promettenti
            cands.sort(key=lambda c: (c.proposed_start is None, c.critical, -(c.total_float or 0),
                                      PRIORITY_RANK.get(c.priority, 1), c.delay_minutes or 0))
            cands = cands[:5]
            for c in cands:
                _add_impact(session, cals, c, task(c.task_id), project(c.project_id), impact_cache)
            cands.sort(key=lambda c: (
                c.proposed_start is None,
                c.critical,
                c.finish_delta_minutes if c.finish_delta_minutes is not None else 10**9,
                -(c.total_float or 0),
                PRIORITY_RANK.get(c.priority, 1),
                c.delay_minutes or 0,
            ))
            reason = None
            if not cands:
                reason = "Nessuna attività spostabile. " + "; ".join(reasons[:5])
            elif all(c.proposed_start is None for c in cands):
                reason = next((c.note for c in cands if c.note and "spostarla non basta" in c.note),
                              f"Nessuna data utile entro {SEARCH_DAYS} giorni per le attività coinvolte.")
            episodes.append(
                LevelingEpisode(
                    resource_id=rid, resource_code=res.code, resource_name=res.name, first_day=days[0],
                    last_day=days[-1], days=len(days), overload_hours=round(over, 2), peak_saturation=round(peak, 1),
                    candidates=cands[:3], reason=reason,
                )
            )
    episodes.sort(key=lambda e: (e.first_day, e.resource_code))
    return episodes[:max_episodes]


def _candidate(session: Session, calc: LoadCalculator, cals: CalendarCache, t: Task, p: Project,
               cur_finish: datetime | None) -> LevelingCandidate:
    assigns = list(session.scalars(select(ResourceAssignment).where(ResourceAssignment.task_id == t.id)))
    rids = [a.resource_id for a in assigns]
    cal = cals.get(t.calendar_id or p.calendar_id)
    zero = t.is_milestone or t.duration_minutes == 0
    new_start = new_finish = None
    note = None

    # carico della risorsa senza questa attività
    own: dict[int, dict[date, float]] = defaultdict(dict)
    for al in calc.loads:
        if al.task_id == t.id:
            own[al.resource_id] = al.days

    def fits(s: datetime, f: datetime) -> bool:
        for a in assigns:
            if a.resource_id not in calc.resources:
                continue  # risorsa disattivata: non vincola
            tcal = calc.task_cal(t, p, a.resource_id)
            for d, h in distribute(tcal, s, f, a.units, s.date(), f.date()).items():
                if d > calc.end:
                    return False
                other = calc.assigned[a.resource_id].get(d, 0.0) - own[a.resource_id].get(d, 0.0)
                if other + h > calc.available(a.resource_id, d) + EPS:
                    return False
        return True

    d = t.start.date()
    for _ in range(SEARCH_DAYS):
        d += timedelta(days=1)
        s = cal.next_start(datetime.combine(d, time()))
        if s <= t.start:
            continue
        f = s if zero else cal.add_work(s, t.duration_minutes)
        if fits(s, f):
            new_start, new_finish = s, f
            break
        d = s.date()

    delay = cal.work_between(t.start, new_start) if new_start is not None else None
    if new_start is None:
        note = f"Nessuna data utile entro {SEARCH_DAYS} giorni con la capacità attuale."
        # Caso tipico: l'attività da sola chiede più capacità di quella disponibile
        for a in assigns:
            if a.resource_id not in calc.resources:
                continue
            r = calc.resources[a.resource_id]
            rcal = calc.resource_cal(a.resource_id)
            if a.units > r.max_units * r.efficiency + 1e-9 and rcal.minutes_per_day > 0:
                note = (
                    f"L'attività richiede {a.units * 100:.0f}% di «{r.name}», che ne rende disponibile "
                    f"{r.max_units * r.efficiency * 100:.0f}% (capacità × efficienza): spostarla non basta, "
                    "ridurre le unità assegnate o aumentare la capacità."
                )
                break
    return LevelingCandidate(
        task_id=t.id, task_name=t.name, wbs=t.wbs, project_id=p.id, project_code=p.code, resource_ids=rids,
        current_start=t.start, current_finish=t.finish, proposed_start=new_start, proposed_finish=new_finish,
        delay_minutes=delay, total_float=t.total_float, critical=bool(t.is_critical),
        constrained=t.constraint_type != "ASAP", priority=t.priority, project_finish=cur_finish,
        new_project_finish=None, finish_delta_minutes=None, exceeds_deadline=False,
        hours_per_day=cals.get(p.calendar_id).hours_per_day, note=note,
    )


def _add_impact(session: Session, cals: CalendarCache, c: LevelingCandidate, t: Task, p: Project, cache: dict) -> None:
    """Effetto sulla fine del progetto: ricalcolo «what-if» con vincolo SNET alla data proposta."""
    if c.proposed_start is None:
        return
    key = (t.id, c.proposed_start)
    if key not in cache:
        sim = simulate(session, p, {t.id: c.proposed_start})
        r = sim.tasks.get(t.id)
        cache[key] = (sim.finish, r.start if r else None, r.finish if r else None)
    new_pf, rs, rf = cache[key]
    if rs is not None and rs != c.proposed_start:
        c.note = "I predecessori portano l'attività oltre la data proposta."
        c.proposed_start, c.proposed_finish = rs, rf
    c.new_project_finish = new_pf
    pcal = cals.get(p.calendar_id)
    if c.project_finish and new_pf:
        c.finish_delta_minutes = max(0, pcal.work_between(c.project_finish, new_pf))
    if p.planned_finish and new_pf:
        c.exceeds_deadline = new_pf > datetime.combine(p.planned_finish, time(23, 59))


def apply(session: Session, task: Task, start: datetime):
    """Applica una proposta approvata: vincolo «Non iniziare prima di» alla data proposta + ricalcolo."""
    p = session.get(Project, task.project_id)
    why = eligibility(task, p)
    if why:
        raise DomainError(f"L'attività non può essere spostata dal livellamento: {why}.")
    if start <= task.start:
        raise DomainError("La data proposta deve essere successiva all'inizio attuale.")
    cal = CalendarCache(session).get(task.calendar_id or p.calendar_id)
    task.constraint_type = "SNET"
    task.constraint_date = cal.next_start(start)
    outcome = replan(session, p)
    log.info("Livellamento: «%s» (%s) posticipata al %s", task.name, p.code, task.constraint_date)
    return p, outcome
