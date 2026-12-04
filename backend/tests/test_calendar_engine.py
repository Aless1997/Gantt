from datetime import date, datetime

import pytest

from app.scheduling.calendar_engine import (
    CalendarError,
    CalendarExceptionDef,
    WorkCalendar,
    easter_sunday,
    standard_week,
)


def dt(s: str) -> datetime:
    return datetime.strptime(s, "%Y-%m-%d %H:%M")


@pytest.fixture
def cal() -> WorkCalendar:
    # 2026-12-07 è lunedì; 2026-12-08 Immacolata (festivo)
    return WorkCalendar(standard_week(), [CalendarExceptionDef(date(2026, 12, 8), date(2026, 12, 8))])


def test_next_start_snaps(cal):
    assert cal.next_start(dt("2026-12-07 07:00")) == dt("2026-12-07 08:00")
    assert cal.next_start(dt("2026-12-07 12:00")) == dt("2026-12-07 13:00")
    assert cal.next_start(dt("2026-12-07 17:00")) == dt("2026-12-09 08:00")  # salta festivo
    assert cal.next_start(dt("2026-12-11 18:00")) == dt("2026-12-14 08:00")  # venerdì sera -> lunedì
    assert cal.next_start(dt("2026-12-07 10:30")) == dt("2026-12-07 10:30")


def test_prev_finish(cal):
    assert cal.prev_finish(dt("2026-12-14 08:00")) == dt("2026-12-11 17:00")
    assert cal.prev_finish(dt("2026-12-07 12:30")) == dt("2026-12-07 12:00")
    assert cal.prev_finish(dt("2026-12-07 17:00")) == dt("2026-12-07 17:00")
    assert cal.prev_finish(dt("2026-12-09 00:00")) == dt("2026-12-07 17:00")


def test_add_full_day_ends_at_1700(cal):
    assert cal.add_work(dt("2026-12-07 08:00"), 480) == dt("2026-12-07 17:00")
    # 2 giorni dal lunedì: saltato il festivo di martedì
    assert cal.add_work(dt("2026-12-07 08:00"), 960) == dt("2026-12-09 17:00")


def test_add_partial_day(cal):
    assert cal.add_work(dt("2026-12-07 10:00"), 240) == dt("2026-12-07 15:00")
    assert cal.add_work(dt("2026-12-07 11:30"), 30) == dt("2026-12-07 12:00")
    assert cal.add_work(dt("2026-12-07 12:00"), 30) == dt("2026-12-07 13:30")


def test_add_negative(cal):
    assert cal.add_work(dt("2026-12-09 17:00"), -480) == dt("2026-12-09 08:00")
    assert cal.add_work(dt("2026-12-09 08:00"), -60) == dt("2026-12-07 16:00")
    assert cal.add_work(dt("2026-12-14 08:00"), -480) == dt("2026-12-11 08:00")


def test_add_zero_returns_same(cal):
    assert cal.add_work(dt("2026-12-07 17:00"), 0) == dt("2026-12-07 17:00")


def test_work_between(cal):
    assert cal.work_between(dt("2026-12-07 08:00"), dt("2026-12-07 17:00")) == 480
    assert cal.work_between(dt("2026-12-07 08:00"), dt("2026-12-09 17:00")) == 960
    assert cal.work_between(dt("2026-12-07 11:00"), dt("2026-12-07 14:00")) == 120
    assert cal.work_between(dt("2026-12-09 17:00"), dt("2026-12-07 08:00")) == -960


def test_roundtrip_add_between(cal):
    start = dt("2026-12-03 09:15")
    for m in (1, 45, 480, 1000, 4800, 12345):
        end = cal.add_work(start, m)
        assert cal.work_between(cal.next_start(start), end) == m


def test_recurring_exception():
    c = WorkCalendar(standard_week(), [CalendarExceptionDef(date(2020, 12, 25), date(2020, 12, 26), recurring_yearly=True)])
    assert not c.is_working_day(date(2026, 12, 25))
    assert c.is_working_day(date(2026, 12, 24))
    # anno precedente alla prima occorrenza: eccezione non applicata (25/12/2019 era mercoledì)
    assert c.is_working_day(date(2019, 12, 25))


def test_special_working_exception():
    sat = date(2026, 12, 12)
    c = WorkCalendar(standard_week(), [CalendarExceptionDef(sat, sat, ((8 * 60, 12 * 60),))])
    assert c.is_working_day(sat)
    assert c.add_work(dt("2026-12-11 16:00"), 120) == dt("2026-12-12 09:00")


def test_milestone_snap(cal):
    assert cal.milestone_snap(dt("2026-12-07 17:00")) == dt("2026-12-07 17:00")
    assert cal.milestone_snap(dt("2026-12-07 18:00")) == dt("2026-12-09 08:00")


def test_empty_calendar_rejected():
    with pytest.raises(CalendarError):
        WorkCalendar({i: () for i in range(7)})


def test_easter():
    assert easter_sunday(2026) == date(2026, 4, 5)
    assert easter_sunday(2027) == date(2027, 3, 28)
    assert easter_sunday(2025) == date(2025, 4, 20)
