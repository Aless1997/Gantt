"""Motore di pianificazione (puro, senza DB): CPM con passata in avanti e all'indietro,
vincoli, pianificazione in avanti o a ritroso, tempo lavorativo e trascorso, roll-up.

Regole complete in docs/SCHEDULING.md. In sintesi:

Attività «fissate» (non spostate dal calcolo): manuali, completate (stato completata o 100%),
iniziate (data inizio effettiva), vincolo «Deve iniziare il» (MSO) o «Deve finire il» (MFO).
Le altre attività automatiche sono calcolate dalle dipendenze e dai vincoli.

Candidati per tipo di collegamento (P = predecessore, D = durata del successore, lag nel
calendario del successore oppure in tempo trascorso 24/7 se il collegamento lo indica):
    FS: inizio >= P.fine + lag
    SS: inizio >= P.inizio + lag
    FF: fine   >= P.fine + lag     -> inizio >= (P.fine + lag) - D
    SF: fine   >= P.inizio + lag   -> inizio >= (P.inizio + lag) - D

Passata in avanti  -> date «al più presto» (ES/EF).
Passata all'indietro, ancorata alla fine del progetto -> date «al più tardi» (LS/LF).
Margine totale = tempo lavorativo tra ES e LS (può essere negativo). Critica se margine <= 0.

Pianificazione in avanti: date pianificate = ES/EF; le attività ALAP vengono spostate
al più tardi senza ritardare i successori (margine libero).
Pianificazione a ritroso: date pianificate = LS/LF dalla data di consegna; le ES/EF
servono solo per il margine.
"""
from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass, field
from datetime import datetime

from .calendar_engine import ELAPSED_CALENDAR, WorkCalendar

AUTO = "auto"
MANUAL = "manual"
COMPLETED = "completed"
CANCELLED = "cancelled"
FORWARD = "forward"
BACKWARD = "backward"

CONSTRAINTS_WITH_DATE = {"SNET", "SNLT", "FNET", "FNLT", "MSO", "MFO"}


class SchedulingCycleError(ValueError):
    def __init__(self, task_ids: list[int], message: str | None = None) -> None:
        self.task_ids = task_ids
        super().__init__(message or "Dipendenza circolare rilevata")


@dataclass
class SchedTask:
    id: int
    name: str
    parent_id: int | None
    start: datetime
    finish: datetime
    duration: int
    calendar: WorkCalendar
    is_milestone: bool = False
    mode: str = AUTO
    percent: float = 0.0
    status: str = "not_started"
    constraint_type: str = "ASAP"
    constraint_date: datetime | None = None
    actual_start: datetime | None = None
    actual_finish: datetime | None = None
    duration_elapsed: bool = False


@dataclass(frozen=True)
class SchedLink:
    id: int
    pred: int
    succ: int
    type: str = "FS"
    lag: int = 0
    lag_elapsed: bool = False


@dataclass
class TaskResult:
    start: datetime
    finish: datetime
    duration: int
    percent: float
    status: str
    task_type: str  # task | summary | milestone
    early_start: datetime | None = None
    early_finish: datetime | None = None
    late_start: datetime | None = None
    late_finish: datetime | None = None
    total_float: int | None = None  # minuti lavorativi, negativo = ritardo rispetto ai vincoli
    critical: bool = False


@dataclass
class ScheduleWarning:
    code: str
    message: str
    task_id: int | None = None
    link_id: int | None = None


@dataclass
class ScheduleResult:
    tasks: dict[int, TaskResult] = field(default_factory=dict)
    warnings: list[ScheduleWarning] = field(default_factory=list)
    start: datetime | None = None
    finish: datetime | None = None


def _fmt(t: datetime) -> str:
    return t.strftime("%d/%m/%Y %H:%M")


def build_children(tasks: dict[int, SchedTask]) -> dict[int, list[int]]:
    children: dict[int, list[int]] = defaultdict(list)
    for t in tasks.values():
        if t.parent_id is not None and t.parent_id in tasks:
            children[t.parent_id].append(t.id)
    return children


def ancestors_of(task_id: int, tasks: dict[int, SchedTask]) -> list[int]:
    out: list[int] = []
    seen = {task_id}
    p = tasks[task_id].parent_id
    while p is not None and p in tasks:
        if p in seen:
            raise SchedulingCycleError([task_id, p], "Gerarchia WBS circolare")
        out.append(p)
        seen.add(p)
        p = tasks[p].parent_id
    return out


def find_cycle(nodes: set[int], edges: dict[int, set[int]]) -> list[int]:
    """Restituisce un ciclo (lista di nodi) se presente tra `nodes`, altrimenti []."""
    color: dict[int, int] = {}
    stack_path: list[int] = []

    def dfs(start: int) -> list[int]:
        it_stack = [(start, iter(sorted(edges.get(start, ()))))]
        color[start] = 1
        stack_path.append(start)
        while it_stack:
            node, it = it_stack[-1]
            nxt = next(it, None)
            if nxt is None:
                color[node] = 2
                stack_path.pop()
                it_stack.pop()
                continue
            if nxt not in nodes:
                continue
            c = color.get(nxt, 0)
            if c == 1:
                return stack_path[stack_path.index(nxt):] + [nxt]
            if c == 0:
                color[nxt] = 1
                stack_path.append(nxt)
                it_stack.append((nxt, iter(sorted(edges.get(nxt, ())))))
        return []

    for n in sorted(nodes):
        if color.get(n, 0) == 0:
            cyc = dfs(n)
            if cyc:
                return cyc
    return []


def _leaves(children: dict[int, list[int]], tid: int, cache: dict[int, list[int]]) -> list[int]:
    if tid in cache:
        return cache[tid]
    out: list[int] = []
    stack = [tid]
    while stack:
        n = stack.pop()
        ch = children.get(n)
        if ch:
            stack.extend(ch)
        else:
            out.append(n)
    cache[tid] = out
    return out


# ============================================================================ motore
class _Engine:
    def __init__(self, tasks_list: list[SchedTask], links: list[SchedLink], project_calendar: WorkCalendar) -> None:
        self.tasks = {t.id: t for t in tasks_list}
        self.children = build_children(self.tasks)
        self.pcal = project_calendar
        self.warnings: list[ScheduleWarning] = []
        self._leaf_cache: dict[int, list[int]] = {}
        self.incoming: dict[int, list[SchedLink]] = defaultdict(list)  # foglia -> collegamenti in ingresso
        self.outgoing: dict[int, list[tuple[SchedLink, int]]] = defaultdict(list)  # foglia pred -> (link, foglia succ)
        edges: dict[int, set[int]] = defaultdict(set)
        for link in links:
            if link.pred not in self.tasks or link.succ not in self.tasks:
                continue
            if self.is_summary(link.succ):
                if link.type not in ("FS", "SS"):
                    self.warnings.append(
                        ScheduleWarning(
                            "LINK_IGNORED",
                            f"Collegamento {link.type} verso l'attività riepilogativa «{self.tasks[link.succ].name}» "
                            "ignorato: sulle attività riepilogative sono ammessi solo collegamenti FS e SS in ingresso.",
                            link.succ,
                            link.id,
                        )
                    )
                    continue
                targets = self.leaves(link.succ)
            else:
                targets = [link.succ]
            preds = self.leaves(link.pred) if self.is_summary(link.pred) else [link.pred]
            for leaf in targets:
                self.incoming[leaf].append(link)
                edges[link.pred].add(leaf)
                for pl in preds:
                    self.outgoing[pl].append((link, leaf))
        for t in self.tasks.values():
            if t.parent_id is not None and t.parent_id in self.tasks:
                edges[t.id].add(t.parent_id)
        self.order = self._topo(edges)
        self.pinned: dict[int, tuple[datetime, datetime]] = {}
        self.pin_kind: dict[int, str] = {}
        for tid in self.order:
            if not self.is_summary(tid):
                p = self._pinned(self.tasks[tid])
                if p is not None:
                    self.pinned[tid] = p

    # ------------------------------------------------------------------ utilità
    def is_summary(self, tid: int) -> bool:
        return bool(self.children.get(tid))

    def leaves(self, tid: int) -> list[int]:
        return _leaves(self.children, tid, self._leaf_cache)

    def cal(self, t: SchedTask) -> WorkCalendar:
        return ELAPSED_CALENDAR if t.duration_elapsed else t.calendar

    @staticmethod
    def dur(t: SchedTask) -> int:
        return 0 if t.is_milestone else t.duration

    @staticmethod
    def zero(t: SchedTask) -> bool:
        return t.is_milestone or t.duration == 0

    def snap_start(self, t: SchedTask, x: datetime) -> datetime:
        c = self.cal(t)
        return c.milestone_snap(x) if self.zero(t) else c.next_start(x)

    def snap_finish(self, t: SchedTask, x: datetime) -> datetime:
        # Simmetrico a snap_start: anche le milestone si agganciano all'ultimo istante lavorativo
        # (un istante alle 08:00 equivale, in tempo lavorativo, alle 17:00 del giorno precedente).
        return self.cal(t).prev_finish(x)

    def span(self, t: SchedTask, start: datetime) -> datetime:
        return start if self.zero(t) else self.cal(t).add_work(start, self.dur(t))

    def back(self, t: SchedTask, finish: datetime) -> datetime:
        return finish if self.zero(t) else self.cal(t).add_work(finish, -self.dur(t))

    def lag_cal(self, link: SchedLink, succ: SchedTask) -> WorkCalendar:
        return ELAPSED_CALENDAR if link.lag_elapsed else self.cal(succ)

    def _topo(self, edges: dict[int, set[int]]) -> list[int]:
        indeg = {tid: 0 for tid in self.tasks}
        for _src, dsts in edges.items():
            for d in dsts:
                indeg[d] += 1
        queue = deque(sorted(tid for tid, n in indeg.items() if n == 0))
        order: list[int] = []
        while queue:
            n = queue.popleft()
            order.append(n)
            for d in sorted(edges.get(n, ())):
                indeg[d] -= 1
                if indeg[d] == 0:
                    queue.append(d)
        if len(order) != len(self.tasks):
            done = set(order)
            remaining = {tid for tid in self.tasks if tid not in done}
            cyc = find_cycle(remaining, edges)
            names = " → ".join(f"«{self.tasks[i].name}»" for i in cyc) if cyc else ""
            raise SchedulingCycleError(cyc or sorted(remaining), f"Dipendenza circolare: {names}".strip())
        return order

    def _pinned(self, t: SchedTask) -> tuple[datetime, datetime] | None:
        if t.mode == MANUAL:
            self.pin_kind[t.id] = "manuale"
            return t.start, max(t.finish, t.start)
        if t.status == COMPLETED or t.percent >= 100:
            self.pin_kind[t.id] = "completata"
            s = t.actual_start or t.start
            f = t.actual_finish or t.finish
            return s, max(f, s)
        if t.actual_start is not None:
            self.pin_kind[t.id] = "già iniziata"
            s = t.actual_start
            f = t.actual_finish if t.actual_finish and t.actual_finish >= s else self.span(t, s)
            return s, f
        if t.constraint_type == "MSO" and t.constraint_date is not None:
            self.pin_kind[t.id] = "con vincolo «Deve iniziare il»"
            s = self.snap_start(t, t.constraint_date)
            return s, self.span(t, s)
        if t.constraint_type == "MFO" and t.constraint_date is not None:
            self.pin_kind[t.id] = "con vincolo «Deve finire il»"
            f = self.snap_finish(t, t.constraint_date)
            return self.back(t, f), f
        return None

    # ------------------------------------------------------------------ vincoli dei collegamenti
    def start_from_link(self, link: SchedLink, succ: SchedTask, pred_dates: tuple[datetime, datetime]) -> datetime:
        """Inizio minimo del successore imposto dal collegamento (non agganciato al calendario)."""
        ps, pf = pred_dates
        lc = self.lag_cal(link, succ)
        if link.type == "FS":
            return lc.add_work(pf, link.lag)
        if link.type == "SS":
            return lc.add_work(ps, link.lag)
        f = lc.add_work(pf if link.type == "FF" else ps, link.lag)
        return self.back(succ, self.snap_finish(succ, f)) if not self.zero(succ) else f

    def finish_bound(self, link: SchedLink, pred: SchedTask, succ: SchedTask, succ_dates: tuple[datetime, datetime]) -> datetime:
        """Fine massima del predecessore consentita dal collegamento, date del successore note."""
        ss, sf = succ_dates
        lc = self.lag_cal(link, succ)
        if link.type == "FS":
            return lc.add_work(ss, -link.lag)
        if link.type == "FF":
            return lc.add_work(sf, -link.lag)
        latest_start = lc.add_work(ss if link.type == "SS" else sf, -link.lag)
        return self.span(pred, self.snap_start(pred, latest_start))

    # ------------------------------------------------------------------ passate
    def rollup(self, dates: dict[int, tuple[datetime, datetime]]) -> None:
        for tid in self.order:
            if self.is_summary(tid):
                ch = self.children[tid]
                dates[tid] = (min(dates[c][0] for c in ch), max(dates[c][1] for c in ch))

    def forward(self, anchor: datetime, use_pinned: dict[int, tuple[datetime, datetime]]) -> dict[int, tuple[datetime, datetime]]:
        E: dict[int, tuple[datetime, datetime]] = {}
        for tid in self.order:
            if self.is_summary(tid):
                ch = self.children[tid]
                E[tid] = (min(E[c][0] for c in ch), max(E[c][1] for c in ch))
                continue
            if tid in use_pinned:
                E[tid] = use_pinned[tid]
                continue
            t = self.tasks[tid]
            cands = [anchor]
            if t.constraint_type == "SNET" and t.constraint_date is not None:
                cands.append(t.constraint_date)
            elif t.constraint_type == "FNET" and t.constraint_date is not None:
                cands.append(self.back(t, self.snap_finish(t, t.constraint_date)))
            for link in self.incoming.get(tid, ()):
                cands.append(self.start_from_link(link, t, E[link.pred]))
            s = self.snap_start(t, max(cands))
            E[tid] = (s, self.span(t, s))
        return E

    def backward(self, anchor: datetime) -> dict[int, tuple[datetime, datetime]]:
        """Date al più tardi. Ai predecessori si propagano le date al più tardi dei successori,
        oppure le date effettive se il successore è fissato."""
        L: dict[int, tuple[datetime, datetime]] = {}
        prop: dict[int, tuple[datetime, datetime]] = {}
        for tid in reversed(self.order):
            if self.is_summary(tid):
                continue
            t = self.tasks[tid]
            cands = [anchor]
            for link, s_id in self.outgoing.get(tid, ()):
                cands.append(self.finish_bound(link, t, self.tasks[s_id], prop[s_id]))
            if t.constraint_type == "FNLT" and t.constraint_date is not None:
                cands.append(t.constraint_date)
            elif t.constraint_type == "SNLT" and t.constraint_date is not None:
                cands.append(self.span(t, self.snap_start(t, t.constraint_date)))
            lf = self.snap_finish(t, min(cands))
            L[tid] = (self.back(t, lf), lf)
            prop[tid] = self.pinned.get(tid, L[tid])
        self.rollup(L)
        return L

    # ------------------------------------------------------------------ calcolo completo
    def run(
        self, project_start: datetime, direction: str, project_finish: datetime | None, deadline: datetime | None
    ) -> ScheduleResult:
        result = ScheduleResult(warnings=self.warnings)
        if not self.tasks:
            return result
        pstart = self.pcal.next_start(project_start)

        if direction == BACKWARD and project_finish is not None:
            anchor_f = self.pcal.prev_finish(project_finish)
            L = self.backward(anchor_f)
            sched: dict[int, tuple[datetime, datetime]] = {}
            for tid in self.order:
                if not self.is_summary(tid):
                    sched[tid] = self.pinned.get(tid, L[tid])
            self.rollup(sched)
            # Inizio calcolato del lavoro da pianificare: le attività fissate (es. già completate) non
            # spostano l'ancora, altrimenti tutto il lavoro residuo risulterebbe con margine.
            free = [v[0] for k, v in sched.items() if not self.is_summary(k) and k not in self.pinned]
            first = min(free) if free else min(v[0] for k, v in sched.items() if not self.is_summary(k))
            E = self.forward(first, self.pinned)
            if first < pstart:
                self.warnings.append(
                    ScheduleWarning(
                        "START_BEFORE_PROJECT",
                        f"Con la consegna al {anchor_f.strftime('%d/%m/%Y')} il progetto dovrebbe iniziare il "
                        f"{_fmt(first)}, prima della data di inizio prevista ({pstart.strftime('%d/%m/%Y')}).",
                    )
                )
        else:
            if direction == BACKWARD:
                self.warnings.append(
                    ScheduleWarning("NO_FINISH_DATE", "Pianificazione a ritroso senza data di fine prevista: uso la pianificazione in avanti.")
                )
            E = self.forward(pstart, self.pinned)
            sched = dict(E)
            alap = [tid for tid in self.order if not self.is_summary(tid) and tid not in self.pinned
                    and self.tasks[tid].constraint_type == "ALAP"]
            pf = max(v[1] for k, v in E.items() if not self.is_summary(k))
            if alap:
                self._place_alap(sched, pf)
                self.rollup(sched)
            pf = max(v[1] for k, v in sched.items() if not self.is_summary(k))
            L = self.backward(pf)

        self._check(sched, direction)
        # Margine misurato dalla data pianificata in avanti (per le ALAP già spostate è il margine residuo),
        # dalle date al più presto nella pianificazione a ritroso.
        base = E if direction == BACKWARD and project_finish is not None else sched
        self._results(result, sched, base, E, L)
        result.start = min(r.start for r in result.tasks.values())
        result.finish = max(r.finish for r in result.tasks.values())
        if deadline is not None and direction != BACKWARD and result.finish > deadline:
            self.warnings.append(
                ScheduleWarning(
                    "DEADLINE_EXCEEDED",
                    f"La fine calcolata ({_fmt(result.finish)}) supera la data di fine prevista del progetto "
                    f"({deadline.strftime('%d/%m/%Y')}).",
                )
            )
        return result

    def _place_alap(self, sched: dict[int, tuple[datetime, datetime]], pf: datetime) -> None:
        """ALAP: in ordine inverso, ogni attività ALAP viene spostata alla fine più tarda che non ritarda
        le date pianificate dei successori né la fine del progetto (margine libero)."""
        for tid in reversed(self.order):
            if self.is_summary(tid) or tid in self.pinned or self.tasks[tid].constraint_type != "ALAP":
                continue
            t = self.tasks[tid]
            cands = [pf]
            for link, s_id in self.outgoing.get(tid, ()):
                cands.append(self.finish_bound(link, t, self.tasks[s_id], sched[s_id]))
            lf = self.snap_finish(t, min(cands))
            ls = self.back(t, lf)
            if ls > sched[tid][0]:
                sched[tid] = (ls, lf)

    def _check(self, sched: dict[int, tuple[datetime, datetime]], direction: str) -> None:
        for tid in self.order:
            if self.is_summary(tid):
                continue
            t = self.tasks[tid]
            s, f = sched[tid]
            for link in self.incoming.get(tid, ()):
                need = self.snap_start(t, self.start_from_link(link, t, sched[link.pred]))
                if s < need:
                    kind = self.pin_kind.get(tid, "")
                    who = f"L'attività {kind} «{t.name}»" if kind else f"L'attività «{t.name}»"
                    self.warnings.append(
                        ScheduleWarning(
                            "LINK_VIOLATED",
                            f"{who} inizia il {_fmt(s)} ma il collegamento {link.type} da «{self.tasks[link.pred].name}» "
                            f"richiederebbe {_fmt(need)}.",
                            tid,
                            link.id,
                        )
                    )
            cd = t.constraint_date
            if cd is None or tid in self.pinned and t.constraint_type not in ("MSO", "MFO"):
                continue
            ct = t.constraint_type
            msg = None
            if ct == "SNLT" and s > self.snap_start(t, cd):
                msg = f"«{t.name}» dovrebbe iniziare entro il {_fmt(cd)} ma i predecessori la portano al {_fmt(s)}."
            elif ct == "FNLT" and f > cd:
                msg = f"«{t.name}» dovrebbe finire entro il {_fmt(cd)} ma i predecessori la portano al {_fmt(f)}."
            elif ct == "SNET" and direction == BACKWARD and s < self.snap_start(t, cd):
                msg = f"«{t.name}» non dovrebbe iniziare prima del {_fmt(cd)} ma la consegna richiede l'inizio il {_fmt(s)}."
            elif ct == "FNET" and direction == BACKWARD and f < self.snap_finish(t, cd):
                msg = f"«{t.name}» non dovrebbe finire prima del {_fmt(cd)} ma la consegna richiede la fine il {_fmt(f)}."
            if msg:
                self.warnings.append(ScheduleWarning("CONSTRAINT_CONFLICT", msg, tid))

    def _results(self, result: ScheduleResult, sched, base, E, L) -> None:
        res = result.tasks
        agg: dict[int, tuple[float, float, int, float]] = {}
        statuses: dict[int, list[str]] = defaultdict(list)
        for tid in self.order:
            t = self.tasks[tid]
            s, f = sched[tid]
            if self.is_summary(tid):
                ch = self.children[tid]
                sw = swp = sp = 0.0
                nl = 0
                for c in ch:
                    a = agg[c]
                    sw, swp, nl, sp = sw + a[0], swp + a[1], nl + a[2], sp + a[3]
                    statuses[tid].extend(statuses[c])
                agg[tid] = (sw, swp, nl, sp)
                pct = (swp / sw) if sw > 0 else ((sp / nl) if nl else 0.0)
                floats = [res[c].total_float for c in ch if res[c].total_float is not None]
                res[tid] = TaskResult(
                    start=s, finish=f, duration=t.calendar.work_between(s, f), percent=round(pct, 2),
                    status=_summary_status(statuses[tid], pct), task_type="summary",
                    early_start=E[tid][0], early_finish=E[tid][1], late_start=L[tid][0], late_finish=L[tid][1],
                    total_float=min(floats) if floats else None, critical=any(res[c].critical for c in ch),
                )
                continue
            if tid in self.pinned or t.mode == MANUAL:
                real_dur = 0 if t.is_milestone else max(0, self.cal(t).work_between(s, f))
            else:
                real_dur = self.dur(t)
            # sempre in tempo lavorativo (anche per durate trascorse)
            tf = t.calendar.work_between(base[tid][0], L[tid][0])
            done = t.status in (COMPLETED, CANCELLED) or t.percent >= 100
            res[tid] = TaskResult(
                start=s, finish=f, duration=real_dur, percent=t.percent, status=t.status,
                task_type="milestone" if t.is_milestone else "task",
                early_start=E[tid][0], early_finish=E[tid][1], late_start=L[tid][0], late_finish=L[tid][1],
                total_float=tf, critical=(tf <= 0 and not done),
            )
            if t.status == CANCELLED:
                agg[tid] = (0.0, 0.0, 0, 0.0)
            else:
                agg[tid] = (float(real_dur), real_dur * t.percent, 1, t.percent)
                statuses[tid].append(t.status if t.percent <= 0 or t.status != "not_started" else "in_progress")


def schedule(
    tasks_list: list[SchedTask],
    links: list[SchedLink],
    project_start: datetime,
    project_calendar: WorkCalendar,
    deadline: datetime | None = None,
    *,
    direction: str = FORWARD,
    project_finish: datetime | None = None,
) -> ScheduleResult:
    """Calcola il piano. `direction`: 'forward' (dall'inizio) o 'backward' (a ritroso da `project_finish`)."""
    eng = _Engine(tasks_list, links, project_calendar)
    return eng.run(project_start, direction, project_finish, deadline)


def _summary_status(statuses: list[str], pct: float) -> str:
    active = [s for s in statuses if s != CANCELLED]
    if not active:
        return CANCELLED if statuses else "not_started"
    if all(s == COMPLETED for s in active):
        return COMPLETED
    if any(s == "blocked" for s in active):
        return "blocked"
    if pct > 0 or any(s in ("in_progress", COMPLETED) for s in active):
        return "in_progress"
    return "not_started"


def validate_new_link(tasks_list: list[SchedTask], links: list[SchedLink], new: SchedLink) -> None:
    """Verifica che il nuovo collegamento sia valido. Solleva ValueError/SchedulingCycleError."""
    tasks = {t.id: t for t in tasks_list}
    if new.pred == new.succ:
        raise ValueError("Un'attività non può essere collegata a se stessa.")
    if new.pred not in tasks or new.succ not in tasks:
        raise ValueError("Le attività collegate devono appartenere allo stesso progetto.")
    if new.pred in ancestors_of(new.succ, tasks) or new.succ in ancestors_of(new.pred, tasks):
        raise ValueError("Non è possibile collegare un'attività riepilogativa alle proprie sottoattività.")
    children = build_children(tasks)
    if children.get(new.succ) and new.type not in ("FS", "SS"):
        raise ValueError("Verso un'attività riepilogativa sono ammessi solo collegamenti FS o SS.")
    others = [lk for lk in links if lk.id != new.id and not (lk.pred == new.pred and lk.succ == new.succ)]
    check_cycles(tasks_list, others + [new])


def check_cycles(tasks_list: list[SchedTask], links: list[SchedLink]) -> None:
    """Solleva SchedulingCycleError se il grafo (collegamenti + gerarchia) contiene cicli."""
    tasks = {t.id: t for t in tasks_list}
    children = build_children(tasks)
    cache: dict[int, list[int]] = {}
    edges: dict[int, set[int]] = defaultdict(set)
    for lk in links:
        if lk.pred not in tasks or lk.succ not in tasks:
            continue
        targets = _leaves(children, lk.succ, cache) if children.get(lk.succ) else [lk.succ]
        for leaf in targets:
            edges[lk.pred].add(leaf)
    for t in tasks.values():
        if t.parent_id is not None and t.parent_id in tasks:
            edges[t.id].add(t.parent_id)
    cyc = find_cycle(set(tasks), edges)
    if cyc:
        names = " → ".join(f"«{tasks[i].name}»" for i in cyc)
        raise SchedulingCycleError(cyc, f"Il collegamento creerebbe una dipendenza circolare: {names}")
