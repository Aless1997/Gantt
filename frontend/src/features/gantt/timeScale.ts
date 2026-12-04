// Scala temporale del Gantt. SOLO rappresentazione: nessun calcolo di pianificazione avviene qui.
//
// Mappatura: ogni giorno di calendario occupa `pxPerDay` pixel. All'interno del giorno la
// posizione è proporzionale alla frazione della finestra lavorativa [dayStart, dayEnd]
// (es. 08:00-17:00). Così un'attività lun 08:00 – ven 17:00 occupa esattamente 5 colonne.
import { addDays, differenceInCalendarDays, format, getISOWeek, startOfDay, startOfMonth, startOfQuarter, startOfYear, addMonths, addQuarters, addYears, startOfISOWeek, addWeeks } from "date-fns";
import { it } from "date-fns/locale";
import { parseLocal, toLocalIso } from "../../lib/format";

export type Zoom = "hour" | "day" | "week" | "month" | "quarter" | "year";

export const ZOOMS: { id: Zoom; label: string; pxPerDay: number }[] = [
  { id: "hour", label: "Ore", pxPerDay: 270 },
  { id: "day", label: "Giorni", pxPerDay: 32 },
  { id: "week", label: "Settimane", pxPerDay: 14 },
  { id: "month", label: "Mesi", pxPerDay: 4 },
  { id: "quarter", label: "Trimestri", pxPerDay: 1.6 },
  { id: "year", label: "Anni", pxPerDay: 0.6 },
];

export interface HeaderCell {
  x: number;
  w: number;
  label: string;
  title?: string;
}

export class TimeScale {
  readonly origin: Date;
  readonly end: Date;
  readonly pxPerDay: number;
  readonly zoom: Zoom;
  readonly dayStart: number; // minuti
  readonly dayEnd: number;

  constructor(origin: Date, end: Date, zoom: Zoom, dayStart = 480, dayEnd = 1020) {
    this.origin = startOfDay(origin);
    this.end = startOfDay(end);
    this.zoom = zoom;
    this.pxPerDay = ZOOMS.find((z) => z.id === zoom)!.pxPerDay;
    this.dayStart = dayStart;
    this.dayEnd = Math.max(dayEnd, dayStart + 1);
  }

  get days(): number {
    return differenceInCalendarDays(this.end, this.origin) + 1;
  }

  get width(): number {
    return this.days * this.pxPerDay;
  }

  /** Posizione x di un istante. */
  x(value: string | Date): number {
    const d = typeof value === "string" ? parseLocal(value) : value;
    const dayIdx = differenceInCalendarDays(d, this.origin);
    const minute = d.getHours() * 60 + d.getMinutes();
    const frac = Math.min(1, Math.max(0, (minute - this.dayStart) / (this.dayEnd - this.dayStart)));
    return (dayIdx + frac) * this.pxPerDay;
  }

  /** x del bordo sinistro del giorno. */
  dayX(d: Date): number {
    return differenceInCalendarDays(d, this.origin) * this.pxPerDay;
  }

  /**
   * Istante corrispondente a una posizione, arrotondato per il trascinamento:
   * - zoom «ore»: passo di 30 minuti nella finestra lavorativa;
   * - altri zoom: confine di giorno (mezzanotte). Il backend aggancia poi l'inizio al primo
   *   istante lavorativo e la fine all'ultimo istante lavorativo precedente.
   */
  dateAt(x: number): string {
    if (this.zoom === "hour") {
      const dayIdx = Math.floor(x / this.pxPerDay);
      const frac = x / this.pxPerDay - dayIdx;
      const span = this.dayEnd - this.dayStart;
      let minute = this.dayStart + Math.round((frac * span) / 30) * 30;
      minute = Math.min(this.dayEnd, Math.max(this.dayStart, minute));
      const d = addDays(this.origin, dayIdx);
      d.setHours(Math.floor(minute / 60), minute % 60, 0, 0);
      return toLocalIso(d);
    }
    const dayIdx = Math.round(x / this.pxPerDay);
    return toLocalIso(addDays(this.origin, dayIdx));
  }

  /** Righe di intestazione: [superiore, inferiore]. */
  headers(): [HeaderCell[], HeaderCell[]] {
    switch (this.zoom) {
      case "hour":
        return [this.unitCells("day"), this.hourCells()];
      case "day":
        return [this.unitCells("month"), this.unitCells("day")];
      case "week":
        return [this.unitCells("month"), this.unitCells("week")];
      case "month":
        return [this.unitCells("year"), this.unitCells("month")];
      case "quarter":
        return [this.unitCells("year"), this.unitCells("quarter")];
      case "year":
        return [this.unitCells("year"), this.unitCells("quarter")];
    }
  }

  private unitCells(unit: "day" | "week" | "month" | "quarter" | "year"): HeaderCell[] {
    const cells: HeaderCell[] = [];
    const startFn = { day: startOfDay, week: startOfISOWeek, month: startOfMonth, quarter: startOfQuarter, year: startOfYear }[unit];
    const addFn = { day: addDays, week: addWeeks, month: addMonths, quarter: addQuarters, year: addYears }[unit];
    let cur = startFn(this.origin);
    const limit = addDays(this.end, 1);
    let guard = 0;
    while (cur < limit && guard++ < 20000) {
      const next = addFn(cur, 1);
      const x0 = Math.max(0, this.dayX(cur));
      const x1 = Math.min(this.width, this.dayX(next));
      if (x1 > x0) cells.push({ x: x0, w: x1 - x0, ...this.label(unit, cur, x1 - x0) });
      cur = next;
    }
    return cells;
  }

  private label(unit: string, d: Date, w: number): { label: string; title: string } {
    switch (unit) {
      case "day": {
        const title = format(d, "EEEE dd/MM/yyyy", { locale: it });
        if (this.zoom === "hour") return { label: w > 120 ? format(d, "EEE dd/MM/yyyy", { locale: it }) : format(d, "dd/MM"), title };
        return { label: w >= 22 ? `${format(d, "EEEEE", { locale: it }).toUpperCase()} ${format(d, "d")}` : format(d, "d"), title };
      }
      case "week":
        return { label: w > 60 ? `Sett. ${getISOWeek(d)} · ${format(d, "dd/MM")}` : `S${getISOWeek(d)}`, title: `Settimana ${getISOWeek(d)} dal ${format(d, "dd/MM/yyyy")}` };
      case "month": {
        const full = format(d, "MMMM yyyy", { locale: it });
        return { label: w > 90 ? full : w > 30 ? format(d, "MMM", { locale: it }) : format(d, "MMMMM", { locale: it }), title: full };
      }
      case "quarter": {
        const q = Math.floor(d.getMonth() / 3) + 1;
        return { label: w > 50 ? `T${q} ${format(d, "yyyy")}` : `T${q}`, title: `${q}° trimestre ${format(d, "yyyy")}` };
      }
      default:
        return { label: format(d, "yyyy"), title: format(d, "yyyy") };
    }
  }

  private hourCells(): HeaderCell[] {
    const cells: HeaderCell[] = [];
    const span = this.dayEnd - this.dayStart;
    for (let i = 0; i < this.days; i++) {
      for (let m = Math.ceil(this.dayStart / 60) * 60; m < this.dayEnd; m += 60) {
        const x = (i + (m - this.dayStart) / span) * this.pxPerDay;
        const w = Math.min((60 / span) * this.pxPerDay, (i + 1) * this.pxPerDay - x);
        cells.push({ x, w, label: String(m / 60), title: `${String(m / 60).padStart(2, "0")}:00` });
      }
    }
    return cells;
  }
}

/** Intervallo visualizzato: dalle date del progetto con margini. */
export function timelineRange(starts: string[], finishes: string[], projectStart: string, deadline: string | null): [Date, Date] {
  let min = parseLocal(projectStart);
  let max = addDays(min, 60);
  for (const s of starts) {
    const d = parseLocal(s);
    if (d < min) min = d;
  }
  for (const f of finishes) {
    const d = parseLocal(f);
    if (d > max) max = d;
  }
  if (deadline) {
    const d = parseLocal(deadline);
    if (d > max) max = d;
  }
  const today = new Date();
  if (today > max && differenceInCalendarDays(today, max) < 365) max = today;
  if (today < min && differenceInCalendarDays(min, today) < 365) min = today;
  return [addDays(startOfISOWeek(min), -7), addDays(max, 45)];
}
