// Durate: il backend usa minuti. In interfaccia si mostrano giorni lavorativi
// (1 g = ore/giorno del calendario del progetto) oppure giorni trascorsi («gt», 1 gt = 24 h).
import { fmtNumber } from "./format";
import type { DepType } from "../api/types";

const ELAPSED_DAY = 1440;

/** Formatta minuti: "3 g", "0,5 g"; se trascorsi "2 gt". */
export function fmtDuration(minutes: number, hoursPerDay: number, elapsed = false): string {
  const days = minutes / (elapsed ? ELAPSED_DAY : hoursPerDay * 60);
  return `${fmtNumber(Math.round(days * 100) / 100)} ${elapsed ? "gt" : "g"}`;
}

/** Formatta un lag: "+2 g", "-4 h", "+3 gt", "" se zero. */
export function fmtLag(minutes: number, hoursPerDay: number, elapsed = false): string {
  if (!minutes) return "";
  const sign = minutes > 0 ? "+" : "-";
  const abs = Math.abs(minutes);
  const mpd = elapsed ? ELAPSED_DAY : hoursPerDay * 60;
  const t = elapsed ? "t" : "";
  if (abs % mpd === 0) return `${sign}${abs / mpd} g${t}`;
  if (abs % 60 === 0) return `${sign}${abs / 60} h${t}`;
  return `${sign}${fmtNumber(abs / mpd)} g${t}`;
}

const UNIT_RE =
  /^([+-]?\d+(?:[.,]\d+)?)\s*(gt|ggt|giorni\s*trascorsi|ht|ore\s*trascorse|g|gg|giorni|giorno|d|h|ore|ora|m|min|minuti|s|sett|settimane|settimana|w)?$/i;

export interface ParsedDuration {
  minutes: number;
  elapsed: boolean;
}

/**
 * Interpreta una durata digitata: numero senza unità = giorni lavorativi.
 * Unità lavorative: g, h, min, sett (= 5 g). Unità trascorse (24/7): gt, ht.
 */
export function parseDurationEx(input: string, hoursPerDay: number): ParsedDuration | null {
  const s = input.trim().toLowerCase();
  if (!s) return null;
  const m = UNIT_RE.exec(s);
  if (!m) return null;
  const n = Number(m[1].replace(",", "."));
  if (!Number.isFinite(n)) return null;
  const unit = (m[2] ?? "g").replace(/\s+/g, " ");
  const mpd = hoursPerDay * 60;
  if (["gt", "ggt", "giorni trascorsi"].includes(unit)) return { minutes: Math.round(n * ELAPSED_DAY), elapsed: true };
  if (["ht", "ore trascorse"].includes(unit)) return { minutes: Math.round(n * 60), elapsed: true };
  let minutes: number;
  if (["h", "ore", "ora"].includes(unit)) minutes = n * 60;
  else if (["m", "min", "minuti"].includes(unit)) minutes = n;
  else if (["s", "sett", "settimane", "settimana", "w"].includes(unit)) minutes = n * 5 * mpd;
  else minutes = n * mpd;
  return { minutes: Math.round(minutes), elapsed: false };
}

/** Minuti della durata digitata (lavorativi o trascorsi secondo l'unità). */
export function parseDuration(input: string, hoursPerDay: number): number | null {
  return parseDurationEx(input, hoursPerDay)?.minutes ?? null;
}

export interface ParsedPredecessor {
  wbs: string;
  type: DepType;
  lagMinutes: number;
  lagElapsed: boolean;
}

/**
 * Interpreta la colonna «Predecessori»: elenco separato da ";" di riferimenti WBS
 * con tipo e ritardo opzionali, es. "1.2; 3SS+2g; 4FF-4h; 5+3gt".
 */
export function parsePredecessors(input: string, hoursPerDay: number): ParsedPredecessor[] | string {
  const parts = input
    .split(";")
    .map((p) => p.trim())
    .filter(Boolean);
  const out: ParsedPredecessor[] = [];
  for (const p of parts) {
    const m = /^(\d+(?:\.\d+)*)\s*(FS|SS|FF|SF|II|FI|IF)?\s*([+-].+)?$/i.exec(p.replace(/\s+/g, ""));
    if (!m) return `Riferimento non valido: «${p}». Usare il codice WBS, es. 1.2FS+2g`;
    const type = mapType((m[2] ?? "FS").toUpperCase());
    let lag = 0;
    let elapsed = false;
    if (m[3]) {
      const l = parseDurationEx(m[3], hoursPerDay);
      if (l === null) return `Ritardo non valido in «${p}»`;
      lag = l.minutes;
      elapsed = l.elapsed;
    }
    out.push({ wbs: m[1], type, lagMinutes: lag, lagElapsed: elapsed });
  }
  return out;
}

// Accetta anche le sigle italiane di MS Project: FI (fine-inizio), II, FF, IF
function mapType(t: string): DepType {
  switch (t) {
    case "FI":
      return "FS";
    case "II":
      return "SS";
    case "IF":
      return "SF";
    default:
      return t as DepType;
  }
}

export function fmtPredecessor(wbs: string, type: DepType, lag: number, hoursPerDay: number, elapsed = false): string {
  const lagS = fmtLag(lag, hoursPerDay, elapsed).replace(" ", "");
  if (type === "FS" && !lagS) return wbs;
  return `${wbs}${type}${lagS}`;
}

/** Margine totale/scostamento in giorni lavorativi con segno: "+2 g", "-0,5 g", "0 g". */
export function fmtWorkDays(minutes: number | null | undefined, hoursPerDay: number, signed = false): string {
  if (minutes === null || minutes === undefined) return "";
  const days = Math.round((minutes / (hoursPerDay * 60)) * 100) / 100;
  const s = fmtNumber(days);
  return `${signed && days > 0 ? "+" : ""}${s} g`;
}
