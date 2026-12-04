"""Motore di calendario lavorativo (puro, senza dipendenze dal DB).

Convenzioni (documentate in docs/SCHEDULING.md):
- I tempi sono `datetime` locali naive con risoluzione al minuto.
- Ogni giorno ha una lista ordinata di intervalli lavorativi [inizio, fine) in minuti.
- `add_work(t, m)` con m > 0 consuma m minuti lavorativi in avanti partendo da t;
  se il consumo termina esattamente alla fine di un intervallo, il risultato è quella
  fine (es. 17:00) e NON l'inizio del giorno successivo. Questo rende la data di fine
  di un'attività "venerdì 17:00" e non "lunedì 08:00".
- `add_work(t, m)` con m < 0 consuma all'indietro; se termina esattamente all'inizio
  di un intervallo il risultato è quell'inizio (es. 08:00).
- `next_start(t)`: primo istante >= t in cui il lavoro può INIZIARE (t dentro [s, e)).
- `prev_finish(t)`: ultimo istante <= t in cui il lavoro può FINIRE (t dentro (s, e]).
"""
from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

# Limite di sicurezza: oltre questa distanza senza tempo lavorativo il calendario è considerato invalido.
MAX_SEARCH_DAYS = 366 * 10

Interval = tuple[int, int]


class CalendarError(ValueError):
    """Calendario non utilizzabile (es. nessun tempo lavorativo)."""


@dataclass(frozen=True)
class CalendarExceptionDef:
    start_date: date
    end_date: date
    intervals: tuple[Interval, ...] = ()  # vuoto = non lavorativo
    recurring_yearly: bool = False

    def covers(self, d: date) -> bool:
        if not self.recurring_yearly:
            return self.start_date <= d <= self.end_date
        # Ricorrenza annuale: confronto su (mese, giorno). Gestisce anche intervalli a cavallo d'anno.
        md = (d.month, d.day)
        s = (self.start_date.month, self.start_date.day)
        e = (self.end_date.month, self.end_date.day)
        if d.year < self.start_date.year:
            return False
        if s <= e:
            return s <= md <= e
        return md >= s or md <= e


def _normalize(intervals: Iterable[Sequence[int]]) -> tuple[Interval, ...]:
    out = sorted((int(a), int(b)) for a, b in intervals)
    merged: list[list[int]] = []
    for a, b in out:
        if not (0 <= a < b <= 1440):
            raise CalendarError(f"Intervallo orario non valido: {a}-{b}")
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    return tuple((a, b) for a, b in merged)


def _at(d: date, minute: int) -> datetime:
    return datetime.combine(d, time()) + timedelta(minutes=minute)


def _minute_of(t: datetime) -> int:
    return t.hour * 60 + t.minute


@dataclass
class WorkCalendar:
    """Calendario: settimana tipo (weekday 0=lun..6=dom) + eccezioni."""

    week: dict[int, tuple[Interval, ...]]
    exceptions: list[CalendarExceptionDef] = field(default_factory=list)
    hours_per_day: float = 8.0
    _cache: dict[date, tuple[Interval, ...]] = field(default_factory=dict, repr=False)

    def __post_init__(self) -> None:
        self.week = {wd: _normalize(self.week.get(wd, ())) for wd in range(7)}
        if not any(self.week.values()) and not any(e.intervals for e in self.exceptions):
            raise CalendarError("Il calendario non contiene alcun orario lavorativo")

    @property
    def minutes_per_day(self) -> int:
        return int(round(self.hours_per_day * 60))

    # ------------------------------------------------------------------ giorni
    def intervals_for(self, d: date) -> tuple[Interval, ...]:
        cached = self._cache.get(d)
        if cached is not None:
            return cached
        result = self.week[d.weekday()]
        # Le eccezioni definite dopo prevalgono (l'ordine è quello di inserimento/data).
        for exc in self.exceptions:
            if exc.covers(d):
                result = _normalize(exc.intervals) if exc.intervals else ()
        self._cache[d] = result
        return result

    def is_working_day(self, d: date) -> bool:
        return bool(self.intervals_for(d))

    # ------------------------------------------------------------------ snap
    def next_start(self, t: datetime) -> datetime:
        """Primo istante >= t in cui il lavoro può iniziare."""
        t = _trim(t)
        d = t.date()
        m = _minute_of(t)
        for _ in range(MAX_SEARCH_DAYS):
            for a, b in self.intervals_for(d):
                if m < b:
                    return _at(d, max(a, m))
            d += timedelta(days=1)
            m = 0
        raise CalendarError("Nessun tempo lavorativo trovato nel calendario (ricerca in avanti)")

    def prev_finish(self, t: datetime) -> datetime:
        """Ultimo istante <= t in cui il lavoro può terminare."""
        t = _trim(t)
        d = t.date()
        m = _minute_of(t)
        if m == 0 and t.time() == time():
            # mezzanotte: appartiene alla fine del giorno precedente
            d -= timedelta(days=1)
            m = 1440
        for _ in range(MAX_SEARCH_DAYS):
            for a, b in reversed(self.intervals_for(d)):
                if m > a:
                    return _at(d, min(b, m))
            d -= timedelta(days=1)
            m = 1440
        raise CalendarError("Nessun tempo lavorativo trovato nel calendario (ricerca all'indietro)")

    def is_within_work(self, t: datetime) -> bool:
        """True se t è dentro o sul bordo di un intervallo lavorativo (s <= t <= e)."""
        t = _trim(t)
        m = _minute_of(t)
        return any(a <= m <= b for a, b in self.intervals_for(t.date()))

    def milestone_snap(self, t: datetime) -> datetime:
        """Una milestone resta dov'è se cade dentro/sul bordo di un intervallo lavorativo,
        altrimenti si sposta al successivo inizio lavorativo."""
        return _trim(t) if self.is_within_work(t) else self.next_start(t)

    # ------------------------------------------------------------------ aritmetica
    def add_work(self, t: datetime, minutes: int) -> datetime:
        """Aggiunge (o sottrae, se negativo) minuti lavorativi a t."""
        if minutes == 0:
            return _trim(t)
        if minutes > 0:
            return self._forward(t, minutes)
        return self._backward(t, -minutes)

    def _forward(self, t: datetime, minutes: int) -> datetime:
        t = self.next_start(t)
        d = t.date()
        m = _minute_of(t)
        remaining = minutes
        days = 0
        while True:
            for a, b in self.intervals_for(d):
                if b <= m:
                    continue
                s = max(a, m)
                avail = b - s
                if remaining <= avail:
                    return _at(d, s + remaining)
                remaining -= avail
            d += timedelta(days=1)
            m = 0
            days += 1
            if days > MAX_SEARCH_DAYS * 4:
                raise CalendarError("Durata troppo lunga o calendario senza tempo lavorativo")

    def _backward(self, t: datetime, minutes: int) -> datetime:
        t = self.prev_finish(t)
        d = t.date()
        m = _minute_of(t)
        if m == 0:  # fine alle 24:00 del giorno precedente
            d -= timedelta(days=1)
            m = 1440
        remaining = minutes
        days = 0
        while True:
            for a, b in reversed(self.intervals_for(d)):
                if a >= m:
                    continue
                e = min(b, m)
                avail = e - a
                if remaining <= avail:
                    return _at(d, e - remaining)
                remaining -= avail
            d -= timedelta(days=1)
            m = 1440
            days += 1
            if days > MAX_SEARCH_DAYS * 4:
                raise CalendarError("Durata troppo lunga o calendario senza tempo lavorativo")

    def work_between(self, a: datetime, b: datetime) -> int:
        """Minuti lavorativi tra a e b (negativo se b < a)."""
        if b < a:
            return -self.work_between(b, a)
        a, b = _trim(a), _trim(b)
        total = 0
        d = a.date()
        while d <= b.date():
            lo = _minute_of(a) if d == a.date() else 0
            hi = _minute_of(b) if d == b.date() else 1440
            for s, e in self.intervals_for(d):
                ov = min(e, hi) - max(s, lo)
                if ov > 0:
                    total += ov
            d += timedelta(days=1)
        return total

    def nonworking_days(self, start: date, end: date) -> list[date]:
        out: list[date] = []
        d = start
        while d <= end:
            if not self.intervals_for(d):
                out.append(d)
            d += timedelta(days=1)
        return out

    def day_bounds(self, d: date) -> tuple[int, int] | None:
        iv = self.intervals_for(d)
        if not iv:
            return None
        return iv[0][0], iv[-1][1]


def _trim(t: datetime) -> datetime:
    """Risoluzione al minuto (secondi e microsecondi azzerati)."""
    return t.replace(second=0, microsecond=0)


def standard_week() -> dict[int, tuple[Interval, ...]]:
    """Lunedì-venerdì 08:00-12:00 e 13:00-17:00."""
    day = ((8 * 60, 12 * 60), (13 * 60, 17 * 60))
    return {0: day, 1: day, 2: day, 3: day, 4: day, 5: (), 6: ()}


def easter_sunday(year: int) -> date:
    """Algoritmo anonimo gregoriano (Meeus/Jones/Butcher)."""
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    ll = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * ll) // 451
    month = (h + ll - 7 * m + 114) // 31
    day = ((h + ll - 7 * m + 114) % 31) + 1
    return date(year, month, day)


# Festività nazionali italiane a data fissa (giorno, mese, nome)
ITALIAN_FIXED_HOLIDAYS: list[tuple[int, int, str]] = [
    (1, 1, "Capodanno"),
    (6, 1, "Epifania"),
    (25, 4, "Festa della Liberazione"),
    (1, 5, "Festa del Lavoro"),
    (2, 6, "Festa della Repubblica"),
    (15, 8, "Ferragosto"),
    (1, 11, "Ognissanti"),
    (8, 12, "Immacolata Concezione"),
    (25, 12, "Natale"),
    (26, 12, "Santo Stefano"),
]


# Calendario «tempo trascorso» (24 ore su 24, 7 giorni su 7) per durate e ritardi trascorsi.
# 1 giorno trascorso = 24 ore.
ELAPSED_CALENDAR = WorkCalendar({wd: ((0, 1440),) for wd in range(7)}, [], hours_per_day=24.0)
