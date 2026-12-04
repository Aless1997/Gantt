from datetime import date, datetime

import pytest

from app.scheduling import (
    CalendarExceptionDef,
    SchedLink,
    SchedTask,
    SchedulingCycleError,
    WorkCalendar,
    schedule,
    standard_week,
    validate_new_link,
)

D = 480  # 1 giorno


def dt(s: str) -> datetime:
    return datetime.strptime(s, "%Y-%m-%d %H:%M")


CAL = WorkCalendar(standard_week(), [CalendarExceptionDef(date(2026, 12, 8), date(2026, 12, 8))])
PSTART = dt("2026-12-07 00:00")  # lunedì


def T(i, dur=D, parent=None, **kw) -> SchedTask:
    base = dict(
        id=i,
        name=f"T{i}",
        parent_id=parent,
        start=dt("2026-12-07 08:00"),
        finish=dt("2026-12-07 17:00"),
        duration=dur,
        calendar=CAL,
    )
    base.update(kw)
    return SchedTask(**base)


def L(i, p, s, t="FS", lag=0) -> SchedLink:
    return SchedLink(id=i, pred=p, succ=s, type=t, lag=lag)


def run(tasks, links, deadline=None):
    return schedule(tasks, links, PSTART, CAL, deadline)


def test_no_predecessor_starts_at_project_start():
    r = run([T(1, 2 * D)], [])
    assert r.tasks[1].start == dt("2026-12-07 08:00")
    assert r.tasks[1].finish == dt("2026-12-09 17:00")  # salta festivo 8/12


def test_fs_chain_and_holiday():
    r = run([T(1), T(2), T(3, 3 * D)], [L(1, 1, 2), L(2, 2, 3)])
    assert r.tasks[2].start == dt("2026-12-09 08:00")
    assert r.tasks[2].finish == dt("2026-12-09 17:00")
    assert r.tasks[3].start == dt("2026-12-10 08:00")
    assert r.tasks[3].finish == dt("2026-12-14 17:00")


def test_fs_with_lag_and_lead():
    r = run([T(1, 2 * D), T(2), T(3)], [L(1, 1, 2, lag=D), L(2, 1, 3, lag=-D)])
    # T1: lun 7 + mer 9 (festivo 8) -> fine mer 17:00
    assert r.tasks[2].start == dt("2026-12-11 08:00")  # +1 g lavorativo dopo gio 10
    assert r.tasks[3].start == dt("2026-12-09 08:00")  # anticipo di 1 g


def test_ss_ff_sf():
    r = run(
        [T(1, 3 * D), T(2, D), T(3, D), T(4, D)],
        [L(1, 1, 2, "SS", 120), L(2, 1, 3, "FF"), L(3, 1, 4, "SF", 2 * D)],
    )
    t1 = r.tasks[1]
    assert t1.finish == dt("2026-12-10 17:00")
    assert r.tasks[2].start == dt("2026-12-07 10:00")
    assert r.tasks[3].finish == dt("2026-12-10 17:00")
    assert r.tasks[3].start == dt("2026-12-10 08:00")
    # SF: fine >= inizio T1 + 2g = mer 9 17:00 -> inizio mer 9 08:00
    assert r.tasks[4].finish == dt("2026-12-09 17:00")


def test_multiple_predecessors_takes_latest():
    r = run([T(1, D), T(2, 3 * D), T(3, D)], [L(1, 1, 3), L(2, 2, 3)])
    assert r.tasks[3].start == dt("2026-12-11 08:00")


def test_milestone_after_task_sits_at_finish():
    r = run([T(1, D), T(2, 0, is_milestone=True)], [L(1, 1, 2)])
    assert r.tasks[2].start == r.tasks[2].finish == dt("2026-12-07 17:00")
    assert r.tasks[2].task_type == "milestone"


def test_task_after_milestone_starts_next_working_moment():
    r = run([T(1, D), T(2, 0, is_milestone=True), T(3, D)], [L(1, 1, 2), L(2, 2, 3)])
    assert r.tasks[3].start == dt("2026-12-09 08:00")


def test_sub_day_durations():
    r = run([T(1, 240), T(2, 360)], [L(1, 1, 2)])
    assert r.tasks[1].finish == dt("2026-12-07 12:00")
    assert r.tasks[2].start == dt("2026-12-07 13:00")
    assert r.tasks[2].finish == dt("2026-12-09 10:00")  # lun 13-17 (4h) + festivo + mer 08-10


def test_snet_constraint():
    r = run([T(1, D, constraint_type="SNET", constraint_date=dt("2026-12-10 08:00"))], [])
    assert r.tasks[1].start == dt("2026-12-10 08:00")


def test_snet_earlier_than_predecessor_is_overridden_by_link():
    r = run([T(1, 2 * D), T(2, D, constraint_type="SNET", constraint_date=dt("2026-12-07 08:00"))], [L(1, 1, 2)])
    assert r.tasks[2].start == dt("2026-12-10 08:00")


def test_manual_task_not_moved_but_warned():
    manual = T(2, D, mode="manual", start=dt("2026-12-07 08:00"), finish=dt("2026-12-07 17:00"))
    r = run([T(1, D), manual], [L(1, 1, 2)])
    assert r.tasks[2].start == dt("2026-12-07 08:00")
    assert any(w.code == "LINK_VIOLATED" and w.task_id == 2 for w in r.warnings)


def test_completed_task_not_moved():
    done = T(2, D, status="completed", percent=100, start=dt("2026-12-07 08:00"), finish=dt("2026-12-07 17:00"))
    r = run([T(1, D), done], [L(1, 1, 2)])
    assert r.tasks[2].start == dt("2026-12-07 08:00")


def test_actual_start_pins_start():
    t = T(2, 2 * D, actual_start=dt("2026-12-07 10:00"), percent=20, status="in_progress")
    r = run([T(1, D), t], [L(1, 1, 2)])
    assert r.tasks[2].start == dt("2026-12-07 10:00")
    assert r.tasks[2].finish == dt("2026-12-10 10:00")  # lun 10-17 = 6h, festivo, mer 8h, gio 2h


def test_summary_rollup_and_weighted_progress():
    tasks = [T(10, 0), T(1, D, parent=10, percent=100, status="completed"), T(2, 3 * D, parent=10, percent=0), T(3, D)]
    r = run(tasks, [L(1, 1, 2), L(2, 10, 3)])
    s = r.tasks[10]
    assert s.task_type == "summary"
    assert s.start == dt("2026-12-07 08:00")
    assert s.finish == dt("2026-12-11 17:00")
    assert s.percent == 25.0  # (1*100 + 3*0) / 4
    assert s.status == "in_progress"
    # successore del riepilogo
    assert r.tasks[3].start == dt("2026-12-14 08:00")


def test_link_into_summary_applies_to_children():
    tasks = [T(1, 2 * D), T(10, 0), T(11, D, parent=10), T(12, D, parent=10)]
    r = run(tasks, [L(1, 1, 10)])
    assert r.tasks[11].start == dt("2026-12-10 08:00")
    assert r.tasks[12].start == dt("2026-12-10 08:00")
    assert r.tasks[10].start == dt("2026-12-10 08:00")


def test_ff_into_summary_ignored_with_warning():
    tasks = [T(1, 2 * D), T(10, 0), T(11, D, parent=10)]
    r = run(tasks, [L(1, 1, 10, "FF")])
    assert any(w.code == "LINK_IGNORED" for w in r.warnings)


def test_cycle_detected():
    with pytest.raises(SchedulingCycleError):
        run([T(1), T(2), T(3)], [L(1, 1, 2), L(2, 2, 3), L(3, 3, 1)])


def test_validate_new_link_rejects_cycle_and_hierarchy():
    tasks = [T(1), T(2), T(10, 0), T(11, D, parent=10)]
    links = [L(1, 1, 2)]
    with pytest.raises(SchedulingCycleError):
        validate_new_link(tasks, links, L(99, 2, 1))
    with pytest.raises(ValueError):
        validate_new_link(tasks, links, L(99, 10, 11))
    with pytest.raises(ValueError):
        validate_new_link(tasks, links, L(99, 1, 10, "FF"))
    validate_new_link(tasks, links, L(99, 2, 10, "FS"))


def test_deadline_warning():
    r = run([T(1, 5 * D)], [], deadline=dt("2026-12-10 23:59"))
    assert any(w.code == "DEADLINE_EXCEEDED" for w in r.warnings)


def test_large_chain_performance():
    n = 600
    tasks = [T(i, D) for i in range(1, n + 1)]
    links = [L(i, i, i + 1) for i in range(1, n)]
    r = run(tasks, links)
    assert r.tasks[n].start > r.tasks[1].start
    assert CAL.work_between(r.tasks[1].start, r.tasks[n].finish) == n * D
