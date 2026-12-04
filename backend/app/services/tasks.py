"""Operazioni sulle attività (WBS) e sulle dipendenze.

Semantica delle modifiche (vedi docs/SCHEDULING.md, «Cosa succede quando...»):
- durata: cambia la durata; la fine viene ricalcolata (inizio invariato).
- inizio di un'attività automatica: imposta il vincolo «Non iniziare prima di» (SNET);
  se i predecessori impongono una data successiva prevale il predecessore (avviso).
- inizio di un'attività manuale: sposta l'attività mantenendo la durata.
- fine: ricalcola la durata mantenendo l'inizio (per le milestone sposta la milestone).
- le attività riepilogative non accettano date/durata/avanzamento: sono calcolati.
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..errors import DomainError, NotFoundError
from ..models import Project, Task, TaskDependency
from ..models.enums import DATED_CONSTRAINTS, ConstraintType, SchedulingMode, TaskStatus
from ..scheduling import ELAPSED_CALENDAR, SchedLink, SchedTask, SchedulingCycleError, validate_new_link
from ..schemas import DependencyCreate, DependencyUpdate, TaskCreate, TaskUpdate
from .calendars import CalendarCache
from .planning import children_map, load_links, load_tasks, ordered_tasks, project_start_dt

SUMMARY_LOCKED = {"duration_minutes", "start", "finish", "is_milestone", "scheduling_mode", "percent_complete",
                  "constraint_type", "constraint_date", "actual_start", "actual_finish", "status", "duration_elapsed"}
START_CONSTRAINTS = {"SNET", "SNLT", "MSO"}
FINISH_CONSTRAINTS = {"FNET", "FNLT", "MFO"}


def _drag_constraint(project: Project, task: Task, new_start: datetime, new_finish: datetime) -> None:
    """Spostare un'attività automatica fissa la nuova posizione con un vincolo (come MS Project):
    «Non iniziare prima di» in avanti, «Non iniziare dopo» a ritroso; i vincoli rigidi vengono aggiornati."""
    if task.constraint_type == "MSO":
        task.constraint_date = new_start
    elif task.constraint_type == "MFO":
        task.constraint_date = new_finish
    else:
        task.constraint_type = "SNLT" if project.schedule_from == "finish" else "SNET"
        task.constraint_date = new_start


def get_task(session: Session, task_id: int) -> Task:
    t = session.get(Task, task_id)
    if t is None:
        raise NotFoundError(f"Attività {task_id} non trovata")
    return t


def _calendar_for(session: Session, project: Project, task: Task | None, cache: CalendarCache | None = None):
    cache = cache or CalendarCache(session)
    if task is not None and task.duration_elapsed:
        return ELAPSED_CALENDAR
    if task is not None and task.calendar_id:
        return cache.get(task.calendar_id)
    return cache.get(project.calendar_id)


def descendants_ids(tasks: list[Task], root_id: int) -> set[int]:
    cm = children_map(tasks)
    out: set[int] = set()
    stack = [root_id]
    while stack:
        n = stack.pop()
        for c in cm.get(n, []):
            if c.id not in out:
                out.add(c.id)
                stack.append(c.id)
    return out


def _insert_sibling(tasks: list[Task], task: Task, parent_id: int | None, index: int) -> None:
    """Inserisce `task` tra i figli di parent_id alla posizione index (0 = primo)."""
    siblings = [t for t in children_map(tasks).get(parent_id, []) if t.id != task.id]
    index = max(0, min(index, len(siblings)))
    siblings.insert(index, task)
    task.parent_id = parent_id
    for i, s in enumerate(siblings):
        s.sort_order = i


# ------------------------------------------------------------------ creazione
def create_task(session: Session, project: Project, data: TaskCreate) -> Task:
    tasks = load_tasks(session, project.id)
    by_id = {t.id: t for t in tasks}
    parent_id = data.parent_id
    if parent_id is not None and parent_id not in by_id:
        raise DomainError("L'attività padre indicata non appartiene al progetto")
    cal = CalendarCache(session).get(project.calendar_id)
    duration = 0 if data.is_milestone else (data.duration_minutes if data.duration_minutes is not None else cal.minutes_per_day)

    base_start = data.start or project_start_dt(project)
    start = cal.milestone_snap(base_start) if duration == 0 else cal.next_start(base_start)
    finish = start if duration == 0 else cal.add_work(start, duration)

    task = Task(
        project_id=project.id,
        name=data.name,
        is_milestone=data.is_milestone,
        scheduling_mode=data.scheduling_mode.value,
        duration_minutes=duration,
        start=start,
        finish=finish,
        priority=data.priority.value,
        assignee=data.assignee,
        notes=data.notes,
        sort_order=10**6,
        wbs="",
    )
    if data.start is not None and data.scheduling_mode == SchedulingMode.AUTO:
        task.constraint_type = ConstraintType.SNET.value
        task.constraint_date = start
    session.add(task)
    session.flush()
    tasks.append(task)

    siblings = [t for t in children_map(tasks).get(parent_id, []) if t.id != task.id]
    if data.after_task_id is not None:
        if data.after_task_id not in by_id:
            raise DomainError("L'attività di riferimento non appartiene al progetto")
        ref = by_id[data.after_task_id]
        if ref.parent_id != parent_id:
            raise DomainError("L'attività di riferimento non è allo stesso livello")
        index = next(i for i, s in enumerate(siblings) if s.id == ref.id) + 1
    else:
        index = len(siblings)
    _insert_sibling(tasks, task, parent_id, index)
    session.flush()
    return task


# ------------------------------------------------------------------ modifica
def _apply_status_progress(task: Task, changes: dict) -> None:
    """Mantiene coerenti stato e percentuale di completamento."""
    if "status" in changes and changes["status"] is not None:
        st = TaskStatus(changes["status"])
        task.status = st.value
        if st == TaskStatus.COMPLETED:
            task.percent_complete = 100.0
        elif st == TaskStatus.NOT_STARTED and "percent_complete" not in changes:
            task.percent_complete = 0.0
    if "percent_complete" in changes and changes["percent_complete"] is not None:
        pct = round(float(changes["percent_complete"]), 2)
        task.percent_complete = pct
        if pct >= 100:
            task.status = TaskStatus.COMPLETED.value
        elif pct > 0 and task.status in (TaskStatus.NOT_STARTED.value, TaskStatus.COMPLETED.value):
            task.status = TaskStatus.IN_PROGRESS.value
        elif pct == 0 and task.status == TaskStatus.COMPLETED.value:
            task.status = TaskStatus.NOT_STARTED.value


def update_task(session: Session, project: Project, task: Task, data: TaskUpdate, *, cache: CalendarCache | None = None) -> None:
    changes = data.model_dump(exclude_unset=True)
    if not changes:
        return
    is_summary = task.task_type == "summary" or bool(
        session.scalars(select(Task.id).where(Task.parent_id == task.id).limit(1)).first()
    )
    if is_summary:
        locked = SUMMARY_LOCKED & set(changes)
        if locked:
            raise DomainError(
                "Le attività riepilogative calcolano date, durata, stato e avanzamento dalle sottoattività: "
                "modificare le sottoattività."
            )

    for f in ("name", "description", "notes", "priority", "assignee", "work_hours"):
        if f in changes:
            v = changes[f]
            if f == "name" and v is None:
                raise DomainError("Il nome dell'attività è obbligatorio")
            setattr(task, f, v.value if hasattr(v, "value") else v)

    if "calendar_id" in changes:
        if changes["calendar_id"] is not None:
            (cache or CalendarCache(session)).get(changes["calendar_id"])  # verifica esistenza
        task.calendar_id = changes["calendar_id"]

    if "scheduling_mode" in changes and changes["scheduling_mode"] is not None:
        task.scheduling_mode = SchedulingMode(changes["scheduling_mode"]).value

    if changes.get("duration_elapsed") is not None and bool(changes["duration_elapsed"]) != task.duration_elapsed:
        # Conserva il numero di giorni: 1 g lavorativo <-> 1 g trascorso (24 h)
        mpd = (cache or CalendarCache(session)).get(task.calendar_id or project.calendar_id).minutes_per_day
        if "duration_minutes" not in changes:
            days = task.duration_minutes / (1440 if task.duration_elapsed else mpd)
            task.duration_minutes = int(round(days * (mpd if task.duration_elapsed else 1440)))
        task.duration_elapsed = bool(changes["duration_elapsed"])

    cal = _calendar_for(session, project, task, cache)

    if "is_milestone" in changes and changes["is_milestone"] is not None:
        if changes["is_milestone"] and not task.is_milestone:
            task.is_milestone = True
            task.duration_minutes = 0
            task.finish = task.start
        elif not changes["is_milestone"] and task.is_milestone:
            task.is_milestone = False
            if task.duration_minutes == 0 and "duration_minutes" not in changes:
                task.duration_minutes = cal.minutes_per_day
                task.start = cal.next_start(task.start)
                task.finish = cal.add_work(task.start, task.duration_minutes)

    if "duration_minutes" in changes and changes["duration_minutes"] is not None:
        dur = int(changes["duration_minutes"])
        if task.is_milestone and dur > 0:
            raise DomainError("Una milestone ha durata zero: rimuovere prima il flag milestone")
        task.duration_minutes = dur
        if task.scheduling_mode == SchedulingMode.MANUAL.value or task.status == TaskStatus.COMPLETED.value:
            task.finish = task.start if dur == 0 else cal.add_work(cal.next_start(task.start), dur)

    if "constraint_type" in changes and changes["constraint_type"] is not None:
        ct = ConstraintType(changes["constraint_type"])
        old = task.constraint_type
        task.constraint_type = ct.value
        if ct.value not in DATED_CONSTRAINTS:
            task.constraint_date = None
        elif changes.get("constraint_date") is not None:
            task.constraint_date = changes["constraint_date"]
        elif task.constraint_date is None or (old in START_CONSTRAINTS) != (ct.value in START_CONSTRAINTS):
            # data predefinita: inizio o fine attuale a seconda del tipo di vincolo
            task.constraint_date = task.start if ct.value in START_CONSTRAINTS else task.finish
    elif changes.get("constraint_date") is not None:
        if task.constraint_type not in DATED_CONSTRAINTS:
            task.constraint_type = "SNLT" if project.schedule_from == "finish" else "SNET"
        task.constraint_date = changes["constraint_date"]

    if "start" in changes and changes["start"] is not None:
        new_start: datetime = changes["start"]
        zero = task.is_milestone or task.duration_minutes == 0
        snapped = cal.milestone_snap(new_start) if zero else cal.next_start(new_start)
        if task.scheduling_mode == SchedulingMode.MANUAL.value:
            task.start = snapped
            task.finish = snapped if zero else cal.add_work(snapped, task.duration_minutes)
        else:
            task.start = snapped
            task.finish = snapped if zero else cal.add_work(snapped, task.duration_minutes)
            _drag_constraint(project, task, task.start, task.finish)

    if "finish" in changes and changes["finish"] is not None:
        new_finish: datetime = changes["finish"]
        if task.is_milestone:
            snapped = cal.milestone_snap(new_finish)
            if task.scheduling_mode == SchedulingMode.MANUAL.value:
                task.start = task.finish = snapped
            else:
                task.start = task.finish = snapped
                _drag_constraint(project, task, snapped, snapped)
        else:
            fin = cal.prev_finish(new_finish)
            if fin <= task.start:
                raise DomainError("La data di fine deve essere successiva alla data di inizio")
            task.duration_minutes = cal.work_between(task.start, fin)
            task.finish = fin

    if "actual_start" in changes:
        task.actual_start = changes["actual_start"]
        if task.actual_start is not None and task.status == TaskStatus.NOT_STARTED.value and "status" not in changes:
            task.status = TaskStatus.IN_PROGRESS.value
    if "actual_finish" in changes:
        af = changes["actual_finish"]
        if af is not None:
            start_ref = task.actual_start or task.start
            if af < start_ref:
                raise DomainError("La fine effettiva non può precedere l'inizio effettivo")
            if task.actual_start is None:
                task.actual_start = task.start
            task.actual_finish = af
            if "status" not in changes and "percent_complete" not in changes:
                changes["status"] = TaskStatus.COMPLETED.value
        else:
            task.actual_finish = None

    if task.constraint_type in DATED_CONSTRAINTS and task.constraint_date is None:
        raise DomainError("Indicare la data del vincolo")
    _apply_status_progress(task, changes)
    if task.finish < task.start:
        task.finish = task.start
    session.flush()


# ------------------------------------------------------------------ struttura
def move_task(session: Session, project: Project, task: Task, parent_id: int | None, index: int) -> None:
    tasks = load_tasks(session, project.id)
    by_id = {t.id: t for t in tasks}
    if parent_id is not None:
        if parent_id not in by_id:
            raise DomainError("La nuova attività padre non appartiene al progetto")
        if parent_id == task.id or parent_id in descendants_ids(tasks, task.id):
            raise DomainError("Un'attività non può essere spostata sotto se stessa o una sua sottoattività")
        parent = by_id[parent_id]
        if parent.is_milestone:
            raise DomainError("Una milestone non può avere sottoattività")
    _insert_sibling(tasks, task, parent_id, index)
    session.flush()


def indent_task(session: Session, project: Project, task: Task) -> None:
    tasks = load_tasks(session, project.id)
    siblings = children_map(tasks).get(task.parent_id, [])
    idx = next(i for i, s in enumerate(siblings) if s.id == task.id)
    if idx == 0:
        raise DomainError("Impossibile aumentare il rientro: non c'è un'attività precedente allo stesso livello")
    new_parent = siblings[idx - 1]
    if new_parent.is_milestone:
        raise DomainError("Impossibile aumentare il rientro: l'attività precedente è una milestone")
    n_children = len(children_map(tasks).get(new_parent.id, []))
    _insert_sibling(tasks, task, new_parent.id, n_children)
    session.flush()


def outdent_task(session: Session, project: Project, task: Task) -> None:
    if task.parent_id is None:
        raise DomainError("L'attività è già al primo livello")
    tasks = load_tasks(session, project.id)
    by_id = {t.id: t for t in tasks}
    parent = by_id[task.parent_id]
    grand = parent.parent_id
    siblings = children_map(tasks).get(grand, [])
    pidx = next(i for i, s in enumerate(siblings) if s.id == parent.id)
    _insert_sibling(tasks, task, grand, pidx + 1)
    session.flush()


def delete_tasks(session: Session, project: Project, task_ids: list[int]) -> int:
    tasks = load_tasks(session, project.id)
    by_id = {t.id: t for t in tasks}
    for tid in task_ids:
        if tid not in by_id:
            raise NotFoundError(f"Attività {tid} non trovata nel progetto")
    to_delete: set[int] = set()
    for tid in task_ids:
        to_delete.add(tid)
        to_delete |= descendants_ids(tasks, tid)
    # Cancella prima le foglie (i vincoli FK CASCADE gestiscono comunque figli e collegamenti)
    for t, _lvl in reversed(ordered_tasks(tasks)):
        if t.id in to_delete:
            session.delete(t)
    session.flush()
    return len(to_delete)


def copy_tasks(
    session: Session, project: Project, source_ids: list[int], parent_id: int | None, after_task_id: int | None
) -> list[int]:
    """Copia le attività indicate (con le rispettive sottoattività) e i collegamenti interni alla selezione.
    Usato per «Duplica» e «Incolla». Ritorna gli id delle nuove attività radice."""
    tasks = load_tasks(session, project.id)
    by_id = {t.id: t for t in tasks}
    for sid in source_ids:
        if sid not in by_id:
            raise NotFoundError(f"Attività {sid} non trovata nel progetto")
    if parent_id is not None and parent_id not in by_id:
        raise DomainError("L'attività padre di destinazione non appartiene al progetto")
    if parent_id is not None and by_id[parent_id].is_milestone:
        raise DomainError("Una milestone non può avere sottoattività")
    # Radici della selezione: escludo gli elementi già inclusi tramite un antenato selezionato
    selected = set(source_ids)
    roots = []
    for t, _ in ordered_tasks(tasks):
        if t.id in selected:
            anc = t.parent_id
            covered = False
            while anc is not None:
                if anc in selected:
                    covered = True
                    break
                anc = by_id[anc].parent_id
            if not covered:
                roots.append(t)
    if parent_id is not None:
        for r in roots:
            if parent_id == r.id or parent_id in descendants_ids(tasks, r.id):
                raise DomainError("Non è possibile incollare un'attività dentro se stessa")

    cm = children_map(tasks)
    mapping: dict[int, Task] = {}

    def clone(src: Task, new_parent: int | None, order: int) -> Task:
        c = Task(
            project_id=project.id, parent_id=new_parent, sort_order=order, wbs="", name=src.name,
            description=src.description, notes=src.notes, task_type=src.task_type, is_milestone=src.is_milestone,
            scheduling_mode=src.scheduling_mode, start=src.start, finish=src.finish,
            duration_minutes=src.duration_minutes, duration_elapsed=src.duration_elapsed,
            percent_complete=0.0, status=TaskStatus.NOT_STARTED.value,
            priority=src.priority, constraint_type=src.constraint_type, constraint_date=src.constraint_date,
            calendar_id=src.calendar_id, assignee=src.assignee, work_hours=src.work_hours,
        )
        session.add(c)
        session.flush()
        mapping[src.id] = c
        for i, ch in enumerate(cm.get(src.id, [])):
            clone(ch, c.id, i)
        return c

    new_roots = [clone(r, parent_id, 10**6 + i) for i, r in enumerate(roots)]

    # posizionamento
    all_tasks = load_tasks(session, project.id)
    siblings = [t for t in children_map(all_tasks).get(parent_id, []) if t.id not in {n.id for n in new_roots}]
    if after_task_id is not None:
        ref = next((i for i, s in enumerate(siblings) if s.id == after_task_id), None)
        if ref is None:
            raise DomainError("L'attività di riferimento non è al livello di destinazione")
        insert_at = ref + 1
    else:
        insert_at = len(siblings)
    ordered = siblings[:insert_at] + new_roots + siblings[insert_at:]
    for i, s in enumerate(ordered):
        s.sort_order = i

    # assegnazioni delle attività copiate
    from ..models import ResourceAssignment

    for a in session.scalars(select(ResourceAssignment).where(ResourceAssignment.task_id.in_(mapping.keys()))):
        session.add(ResourceAssignment(task_id=mapping[a.task_id].id, resource_id=a.resource_id, units=a.units,
                                       work_hours=a.work_hours, role=a.role))

    # collegamenti interni alla selezione
    for lk in load_links(session, project.id):
        if lk.predecessor_id in mapping and lk.successor_id in mapping:
            session.add(
                TaskDependency(
                    project_id=project.id, predecessor_id=mapping[lk.predecessor_id].id,
                    successor_id=mapping[lk.successor_id].id, dep_type=lk.dep_type, lag_minutes=lk.lag_minutes,
                    lag_elapsed=lk.lag_elapsed,
                )
            )
    session.flush()
    return [n.id for n in new_roots]


# ------------------------------------------------------------------ dipendenze
def _sched_view(session: Session, project: Project):
    tasks = load_tasks(session, project.id)
    links = load_links(session, project.id)
    cal = CalendarCache(session).get(project.calendar_id)
    st = [
        SchedTask(id=t.id, name=t.name, parent_id=t.parent_id, start=t.start, finish=t.finish,
                  duration=t.duration_minutes, calendar=cal, is_milestone=t.is_milestone)
        for t in tasks
    ]
    sl = [SchedLink(id=lk.id, pred=lk.predecessor_id, succ=lk.successor_id, type=lk.dep_type, lag=lk.lag_minutes) for lk in links]
    return st, sl


def create_dependency(session: Session, project: Project, data: DependencyCreate) -> TaskDependency:
    existing = session.scalars(
        select(TaskDependency).where(
            TaskDependency.predecessor_id == data.predecessor_id, TaskDependency.successor_id == data.successor_id
        )
    ).first()
    if existing is not None:
        raise DomainError("Il collegamento tra queste due attività esiste già")
    reverse = session.scalars(
        select(TaskDependency).where(
            TaskDependency.predecessor_id == data.successor_id, TaskDependency.successor_id == data.predecessor_id
        )
    ).first()
    if reverse is not None:
        raise DomainError("Esiste già un collegamento in senso opposto tra queste attività (dipendenza circolare)")
    st, sl = _sched_view(session, project)
    new = SchedLink(id=-1, pred=data.predecessor_id, succ=data.successor_id, type=data.dep_type.value, lag=data.lag_minutes)
    try:
        validate_new_link(st, sl, new)
    except SchedulingCycleError as exc:
        raise DomainError(str(exc), status_code=409) from exc
    except ValueError as exc:
        raise DomainError(str(exc)) from exc
    dep = TaskDependency(
        project_id=project.id, predecessor_id=data.predecessor_id, successor_id=data.successor_id,
        dep_type=data.dep_type.value, lag_minutes=data.lag_minutes, lag_elapsed=data.lag_elapsed,
    )
    session.add(dep)
    session.flush()
    return dep


def update_dependency(session: Session, project: Project, dep: TaskDependency, data: DependencyUpdate) -> None:
    changes = data.model_dump(exclude_unset=True)
    new_type = changes.get("dep_type") or dep.dep_type
    new_lag = changes.get("lag_minutes", dep.lag_minutes)
    if new_lag is None:
        new_lag = 0
    st, sl = _sched_view(session, project)
    try:
        validate_new_link(st, sl, SchedLink(id=dep.id, pred=dep.predecessor_id, succ=dep.successor_id, type=str(new_type), lag=new_lag))
    except SchedulingCycleError as exc:
        raise DomainError(str(exc), status_code=409) from exc
    except ValueError as exc:
        raise DomainError(str(exc)) from exc
    dep.dep_type = str(getattr(new_type, "value", new_type))
    dep.lag_minutes = int(new_lag)
    if changes.get("lag_elapsed") is not None:
        dep.lag_elapsed = bool(changes["lag_elapsed"])
    session.flush()


def set_predecessors(session: Session, project: Project, task: Task, items: list[DependencyCreate]) -> None:
    """Sostituisce in modo atomico l'insieme dei predecessori di `task` (modifica dalla colonna «Predecessori»)."""
    seen: set[int] = set()
    for it in items:
        if it.successor_id != task.id:
            raise DomainError("Successore non coerente")
        if it.predecessor_id in seen:
            raise DomainError("Lo stesso predecessore è indicato più volte")
        seen.add(it.predecessor_id)
    current = [lk for lk in load_links(session, project.id) if lk.successor_id == task.id]
    by_pred = {lk.predecessor_id: lk for lk in current}
    for lk in current:
        if lk.predecessor_id not in seen:
            session.delete(lk)
    session.flush()
    for it in items:
        lk = by_pred.get(it.predecessor_id)
        if lk is None:
            create_dependency(session, project, it)
        elif lk.dep_type != it.dep_type.value or lk.lag_minutes != it.lag_minutes or lk.lag_elapsed != it.lag_elapsed:
            update_dependency(
                session, project, lk,
                DependencyUpdate(dep_type=it.dep_type, lag_minutes=it.lag_minutes, lag_elapsed=it.lag_elapsed),
            )


def link_chain(session: Session, project: Project, task_ids: list[int]) -> list[int]:
    """Collega in sequenza FS le attività indicate (nell'ordine dato). Ignora coppie già collegate."""
    if len(task_ids) < 2:
        raise DomainError("Selezionare almeno due attività da collegare")
    created: list[int] = []
    existing = {(lk.predecessor_id, lk.successor_id) for lk in load_links(session, project.id)}
    for a, b in zip(task_ids, task_ids[1:]):
        if (a, b) in existing:
            continue
        dep = create_dependency(session, project, DependencyCreate(predecessor_id=a, successor_id=b))
        created.append(dep.id)
    return created
