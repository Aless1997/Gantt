// Formati italiani: date gg/mm/aaaa, numeri con virgola decimale, valuta EUR.
import { format, parseISO } from "date-fns";
import { it } from "date-fns/locale";

export function parseLocal(iso: string): Date {
  // parseISO interpreta le stringhe senza fuso come ora locale
  return parseISO(iso);
}

export function fmtDate(iso: string | null | undefined): string {
  if (!iso) return "";
  return format(parseLocal(iso), "dd/MM/yyyy");
}

export function fmtDateTime(iso: string | null | undefined): string {
  if (!iso) return "";
  return format(parseLocal(iso), "dd/MM/yyyy HH:mm");
}

export function fmtDateLong(d: Date): string {
  return format(d, "EEEE d MMMM yyyy", { locale: it });
}

const nf = new Intl.NumberFormat("it-IT", { maximumFractionDigits: 2 });
const nf0 = new Intl.NumberFormat("it-IT", { maximumFractionDigits: 0 });
const cf = new Intl.NumberFormat("it-IT", { style: "currency", currency: "EUR" });

export function fmtNumber(n: number | null | undefined, decimals = 2): string {
  if (n === null || n === undefined || Number.isNaN(n)) return "";
  return decimals === 0 ? nf0.format(n) : nf.format(n);
}

export function fmtPercent(n: number | null | undefined): string {
  if (n === null || n === undefined) return "";
  return `${nf0.format(n)}%`;
}

export function fmtCurrency(n: number | null | undefined): string {
  if (n === null || n === undefined) return "";
  return cf.format(n);
}

/** "2026-12-07" (data locale) -> ISO date string yyyy-MM-dd */
export function toDateInput(iso: string | null | undefined): string {
  if (!iso) return "";
  return iso.slice(0, 10);
}

/** Valore per <input type="datetime-local"> */
export function toDateTimeInput(iso: string | null | undefined): string {
  if (!iso) return "";
  return iso.slice(0, 16);
}

/** Date -> "yyyy-MM-ddTHH:mm:00" locale (senza fuso) */
export function toLocalIso(d: Date): string {
  return format(d, "yyyy-MM-dd'T'HH:mm:00");
}

/** Parsing numeri in formato italiano ("1.234,5" o "1234.5") */
export function parseItNumber(s: string): number | null {
  const t = s.trim().replace(/\s/g, "");
  if (!t) return null;
  let norm = t;
  if (t.includes(",")) norm = t.replace(/\./g, "").replace(",", ".");
  const n = Number(norm);
  return Number.isFinite(n) ? n : null;
}
