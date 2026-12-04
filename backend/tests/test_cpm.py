"""Fase 2: CPM (date al più tardi, margine totale, percorso critico), vincoli, ALAP,
pianificazione a ritroso e tempo trascorso. Valori attesi calcolati a mano.

Calendario: lun-ven 08-12/13-17, 8/12/2026 festivo. Inizio progetto lunedì 7/12/2026.
Giorni lavorativi: 7, 9, 10, 11, 14, 15, 16, 17, 18 dicembre...
"""
from datetime import date, datetime

from app.scheduling import CalendarExceptionDef, SchedLink, SchedTask, WorkCalendar, schedule, standard_week

D = 480
CAL = WorkCalendar(standard_week(), [CalendarExceptionDef(date(2026, 12, 8), date(2026, 12, 8))])
PSTART = datetime(2026, 12, 7)


def dt(s: str) -> datetime:
    return datetime.strptime(s, "%Y-%m-%d %H:%M")


def T(i, dur=D, parent=None, **kw) -> SchedTask:
    base = dict(id=i, name=f"T{i}", parent_id=parent, start=dt("2026-12-07 08:00"), finish=dt("2026-12-07 17:00"),
                duration=dur, calendar=CAL)
    base.update(kw)
    return SchedTask(**base)


def L(i, p, s, t="FS", lag=0, elapsed=False) -> SchedLink:
    return SchedLink(id=i, pred=p, succ=s, type=t, lag=lag, lag_elapsed=elapsed)


def run(tasks, links, **kw):
    return schedule(tasks, links, PSTART, CAL, **kw)


# ---------------------------------------------------------------- CPM di base
def test_cpm_network_late_dates_float_and_critical_path():
    # A(2) -> B(3) -> D(2) -> M ; A -> C(1) -> D
    tasks = [T(1, 2 * D), T(2, 3 * D), T(3, D), T(4, 2 * D), T(5, 0, is_milestone=True)]
    links = [L(1, 1, 2), L(2, 1, 3), L(3, 2, 4), L(4, 3, 4), L(5, 4, 5)]
    r = run(tasks, links).tasks
    assert r[4].finish == dt("2026-12-16 17:00")
    assert r[5].start == dt("2026-12-16 17:00")
    # C: ES 10/12, LS 14/12 -> margine 2 giorni
    assert r[3].early_start == dt("2026-12-10 08:00")
    assert r[3].late_start == dt("2026-12-14 08:00")
    assert r[3].late_finish == dt("2026-12-14 17:00")
    assert r[3].total_float == 2 * D
    assert not r[3].critical
    for tid in (1, 2, 4, 5):
        assert r[tid].total_float == 0, tid
        assert r[tid].critical, tid
    assert r[2].late_start == dt("2026-12-10 08:00")


def test_parallel_independent_task_has_float_to_project_end():
    r = run([T(1, 5 * D), T(2, D)], []).tasks
    assert r[1].critical
    assert r[2].total_float == 4 * D
    assert r[2].late_finish == r[1].finish


def test_float_with_lag_and_ss_ff():
    # A(4) SS+1g -> B(2); A FF -> C(1). Fine progetto = fine A (11/12... 7,9,10,11)
    tasks = [T(1, 4 * D), T(2, 2 * D), T(3, D)]
    r = run(tasks, [L(1, 1, 2, "SS", D), L(2, 1, 3, "FF")]).tasks
    assert r[2].start == dt("2026-12-09 08:00") and r[2].finish == dt("2026-12-10 17:00")
    assert r[3].finish == dt("2026-12-11 17:00")
    assert r[1].critical and r[3].critical
    # B può finire al più tardi l'11/12 (fine progetto): margine 1 giorno
    assert r[2].total_float == D
    # A non è vincolata più di così da B (SS): resta critica per FF con C
    assert r[1].total_float == 0


def test_summary_float_is_min_of_children():
    tasks = [T(10, 0), T(1, 3 * D, parent=10), T(2, D, parent=10), T(3, D)]
    r = run(tasks, [L(1, 10, 3)]).tasks
    assert r[10].critical
    assert r[10].total_float == 0
    assert r[2].total_float == 2 * D
    assert r[10].late_finish == r[1].late_finish


def test_completed_tasks_are_not_critical():
    done = T(1, D, status="completed", percent=100)
    r = run([done, T(2, D)], [L(1, 1, 2)]).tasks
    assert not r[1].critical
    assert r[2].critical


# ---------------------------------------------------------------- vincoli
def test_fnlt_conflict_gives_negative_float_and_warning():
    r = run([T(1, 5 * D, constraint_type="FNLT", constraint_date=dt("2026-12-10 17:00"))], [])
    t = r.tasks[1]
    assert t.finish == dt("2026-12-14 17:00")
    assert t.late_finish == dt("2026-12-10 17:00")
    assert t.late_start == dt("2026-12-03 08:00")
    assert t.total_float == -2 * D
    assert t.critical
    assert any(w.code == "CONSTRAINT_CONFLICT" for w in r.warnings)


def test_snlt_conflict():
    tasks = [T(1, 2 * D), T(2, D, constraint_type="SNLT", constraint_date=dt("2026-12-07 08:00"))]
    r = run(tasks, [L(1, 1, 2)])
    assert r.tasks[2].start == dt("2026-12-10 08:00")  # i collegamenti prevalgono
    assert r.tasks[2].total_float < 0
    assert any(w.code == "CONSTRAINT_CONFLICT" and w.task_id == 2 for w in r.warnings)


def test_fnet():
    r = run([T(1, D, constraint_type="FNET", constraint_date=dt("2026-12-11 17:00"))], [])
    assert r.tasks[1].start == dt("2026-12-11 08:00")


def test_mso_fixed_start_and_successor():
    tasks = [T(1, 2 * D), T(2, D, constraint_type="MSO", constraint_date=dt("2026-12-14 08:00")), T(3, D)]
    r = run(tasks, [L(1, 1, 2), L(2, 2, 3)])
    assert r.tasks[2].start == dt("2026-12-14 08:00")
    assert r.tasks[3].start == dt("2026-12-15 08:00")
    assert not r.warnings


def test_mso_earlier_than_predecessor_warns():
    tasks = [T(1, 2 * D), T(2, D, constraint_type="MSO", constraint_date=dt("2026-12-07 08:00"))]
    r = run(tasks, [L(1, 1, 2)])
    assert r.tasks[2].start == dt("2026-12-07 08:00")
    assert any(w.code == "LINK_VIOLATED" and w.task_id == 2 for w in r.warnings)


def test_mfo():
    r = run([T(1, 2 * D, constraint_type="MFO", constraint_date=dt("2026-12-11 17:00"))], [])
    assert r.tasks[1].start == dt("2026-12-10 08:00")
    assert r.tasks[1].finish == dt("2026-12-11 17:00")


def test_alap_uses_free_float():
    # A(3) -> C(1); B(1) ALAP -> C. C inizia 11/12 -> B finisce il 10/12
    tasks = [T(1, 3 * D), T(2, D, constraint_type="ALAP"), T(3, D)]
    r = run(tasks, [L(1, 1, 3), L(2, 2, 3)]).tasks
    assert r[3].start == dt("2026-12-11 08:00")
    assert r[2].start == dt("2026-12-10 08:00")
    assert r[2].early_start == dt("2026-12-07 08:00")
    assert r[2].critical  # già spostata al più tardi: margine residuo zero
    assert r[2].total_float == 0


def test_alap_without_successors_goes_to_project_end():
    r = run([T(1, 5 * D), T(2, D, constraint_type="ALAP")], []).tasks
    assert r[2].finish == r[1].finish


def test_alap_chain_does_not_delay_project():
    tasks = [T(1, 5 * D), T(2, D, constraint_type="ALAP"), T(3, D, constraint_type="ALAP")]
    r = run(tasks, [L(1, 2, 3)]).tasks
    assert r[3].finish == r[1].finish
    assert r[2].finish == dt("2026-12-11 17:00")


# ---------------------------------------------------------------- a ritroso
def test_backward_scheduling_from_delivery_date():
    tasks = [T(1, 2 * D), T(2, 3 * D), T(3, D)]
    r = run(tasks, [L(1, 1, 2)], direction="backward", project_finish=dt("2026-12-18 23:59"))
    t = r.tasks
    assert t[2].finish == dt("2026-12-18 17:00") and t[2].start == dt("2026-12-16 08:00")
    assert t[1].finish == dt("2026-12-15 17:00") and t[1].start == dt("2026-12-14 08:00")
    assert t[3].start == dt("2026-12-18 08:00")
    assert t[1].critical and t[2].critical
    assert t[3].total_float == 4 * D and not t[3].critical
    assert not r.warnings


def test_backward_scheduling_warns_when_start_before_project():
    tasks = [T(1, 2 * D), T(2, 3 * D)]
    r = run(tasks, [L(1, 1, 2)], direction="backward", project_finish=dt("2026-12-09 23:59"))
    assert r.tasks[2].start == dt("2026-12-04 08:00")
    assert r.tasks[1].start == dt("2026-12-02 08:00")
    assert any(w.code == "START_BEFORE_PROJECT" for w in r.warnings)


def test_backward_with_fixed_task_and_snet_conflict():
    tasks = [T(1, D, mode="manual", start=dt("2026-12-17 08:00"), finish=dt("2026-12-17 17:00")),
             T(2, D, constraint_type="SNET", constraint_date=dt("2026-12-18 08:00"))]
    r = run(tasks, [L(1, 2, 1)], direction="backward", project_finish=dt("2026-12-18 23:59"))
    # T2 deve finire prima della manuale (17/12): inizia il 16/12, in conflitto con SNET 18/12
    assert r.tasks[2].start == dt("2026-12-16 08:00")
    assert any(w.code == "CONSTRAINT_CONFLICT" for w in r.warnings)


def test_backward_without_finish_falls_back_to_forward():
    r = run([T(1, D)], [], direction="backward", project_finish=None)
    assert r.tasks[1].start == dt("2026-12-07 08:00")
    assert any(w.code == "NO_FINISH_DATE" for w in r.warnings)


# ---------------------------------------------------------------- tempo trascorso
def test_elapsed_lag_vs_working_lag():
    # A venerdì 11/12; lag 2 giorni trascorsi -> domenica 17:00 -> lunedì 08:00
    a = T(1, D, constraint_type="SNET", constraint_date=dt("2026-12-11 08:00"))
    r = run([a, T(2, D), T(3, D)], [L(1, 1, 2, lag=2 * 1440, elapsed=True), L(2, 1, 3, lag=2 * D)]).tasks
    assert r[2].start == dt("2026-12-14 08:00")
    assert r[3].start == dt("2026-12-16 08:00")


def test_elapsed_duration_runs_over_weekend():
    a = T(1, D, constraint_type="SNET", constraint_date=dt("2026-12-11 08:00"))
    cure = T(2, 2 * 1440, duration_elapsed=True)  # stagionatura 2 giorni trascorsi
    r = run([a, cure, T(3, D)], [L(1, 1, 2), L(2, 2, 3)]).tasks
    assert r[2].start == dt("2026-12-11 17:00")
    assert r[2].finish == dt("2026-12-13 17:00")
    assert r[2].duration == 2 * 1440
    assert r[3].start == dt("2026-12-14 08:00")
    assert r[1].critical and r[2].critical and r[3].critical


def test_milestones_and_multiple_preds_in_backward_pass():
    # A(1), B(3) -> M; M -> C(1). A ha margine 2g
    tasks = [T(1, D), T(2, 3 * D), T(4, 0, is_milestone=True), T(3, D)]
    r = run(tasks, [L(1, 1, 4), L(2, 2, 4), L(3, 4, 3)]).tasks
    assert r[4].start == dt("2026-12-10 17:00")
    assert r[4].late_start == dt("2026-12-10 17:00")
    assert r[1].total_float == 2 * D
    assert r[2].critical and r[4].critical and r[3].critical


def test_backward_with_completed_task_keeps_critical_chain():
    # Attività già completata all'inizio: non deve «regalare» margine al lavoro residuo
    done = T(1, D, status="completed", percent=100, start=dt("2026-12-07 08:00"), finish=dt("2026-12-07 17:00"))
    tasks = [done, T(2, 2 * D), T(3, D)]
    r = run(tasks, [L(1, 1, 2), L(2, 2, 3)], direction="backward", project_finish=dt("2026-12-18 23:59"))
    t = r.tasks
    assert t[3].finish == dt("2026-12-18 17:00")
    assert t[2].start == dt("2026-12-16 08:00")
    assert t[2].critical and t[3].critical
    assert not t[1].critical
    assert not any(w.code == "START_BEFORE_PROJECT" for w in r.warnings)
