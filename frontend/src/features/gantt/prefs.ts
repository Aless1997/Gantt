// Preferenze di visualizzazione del Gantt salvate localmente (localStorage).
import { useEffect, useState } from "react";
import type { Zoom } from "./timeScale";

export type ColId =
  | "info"
  | "wbs"
  | "name"
  | "duration"
  | "start"
  | "finish"
  | "predecessors"
  | "percent"
  | "status"
  | "assignee"
  | "priority"
  | "mode"
  | "work"
  | "resources"
  | "float"
  | "late_start"
  | "late_finish"
  | "constraint"
  | "constraint_date"
  | "bl_start"
  | "bl_finish"
  | "var_start"
  | "var_finish";

export interface ColDef {
  id: ColId;
  label: string;
  width: number;
  min: number;
  align?: "right" | "center";
  hideable: boolean;
}

export const COLUMNS: ColDef[] = [
  { id: "info", label: "", width: 30, min: 24, align: "center", hideable: false },
  { id: "wbs", label: "WBS", width: 52, min: 36, hideable: true },
  { id: "name", label: "Nome attività", width: 240, min: 120, hideable: false },
  { id: "duration", label: "Durata", width: 70, min: 50, align: "right", hideable: true },
  { id: "start", label: "Inizio", width: 88, min: 70, hideable: true },
  { id: "finish", label: "Fine", width: 88, min: 70, hideable: true },
  { id: "predecessors", label: "Predecessori", width: 100, min: 60, hideable: true },
  { id: "percent", label: "% compl.", width: 64, min: 50, align: "right", hideable: true },
  { id: "status", label: "Stato", width: 96, min: 70, hideable: true },
  { id: "assignee", label: "Responsabile", width: 110, min: 60, hideable: true },
  { id: "priority", label: "Priorità", width: 76, min: 56, hideable: true },
  { id: "mode", label: "Modalità", width: 82, min: 60, hideable: true },
  { id: "work", label: "Ore stimate", width: 76, min: 56, align: "right", hideable: true },
  { id: "resources", label: "Risorse", width: 150, min: 70, hideable: true },
  { id: "float", label: "Margine tot.", width: 74, min: 56, align: "right", hideable: true },
  { id: "late_start", label: "Inizio più tardi", width: 92, min: 70, hideable: true },
  { id: "late_finish", label: "Fine più tardi", width: 92, min: 70, hideable: true },
  { id: "constraint", label: "Vincolo", width: 110, min: 70, hideable: true },
  { id: "constraint_date", label: "Data vincolo", width: 88, min: 70, hideable: true },
  { id: "bl_start", label: "Inizio baseline", width: 92, min: 70, hideable: true },
  { id: "bl_finish", label: "Fine baseline", width: 92, min: 70, hideable: true },
  { id: "var_start", label: "Var. inizio", width: 72, min: 56, align: "right", hideable: true },
  { id: "var_finish", label: "Var. fine", width: 72, min: 56, align: "right", hideable: true },
];

export interface GanttPrefs {
  zoom: Zoom;
  gridWidth: number;
  hidden: ColId[];
  widths: Partial<Record<ColId, number>>;
  showLinks: boolean;
  showLabels: boolean;
  showCritical: boolean;
  baseline: number | null;
}

const DEFAULT: GanttPrefs = {
  zoom: "day",
  gridWidth: 640,
  hidden: ["status", "assignee", "priority", "mode", "work", "float", "late_start", "late_finish", "constraint",
    "constraint_date", "bl_start", "bl_finish", "var_start", "var_finish"],
  widths: {},
  showLinks: true,
  showLabels: true,
  showCritical: false,
  baseline: null,
};

const KEY = "planner.ganttPrefs";

// Colonne esistenti prima che le preferenze registrassero l'elenco delle colonne note (Fase 1)
const PHASE1_COLUMNS: ColId[] = ["info", "wbs", "name", "duration", "start", "finish", "predecessors", "percent", "status",
  "assignee", "priority", "mode", "work"];

/** Le colonne aggiunte dopo il salvataggio delle preferenze assumono la visibilità predefinita. */
export function migratePrefs(stored: Partial<GanttPrefs> & { known?: ColId[] }): GanttPrefs {
  const known = new Set(stored.known ?? PHASE1_COLUMNS);
  const hidden = new Set(stored.hidden ?? DEFAULT.hidden);
  for (const c of COLUMNS) if (!known.has(c.id) && DEFAULT.hidden.includes(c.id)) hidden.add(c.id);
  const { known: _ignored, ...rest } = stored;
  void _ignored;
  return { ...DEFAULT, ...rest, hidden: [...hidden] };
}

export function useGanttPrefs(): [GanttPrefs, (p: Partial<GanttPrefs>) => void] {
  const [prefs, setPrefs] = useState<GanttPrefs>(() => {
    try {
      const raw = localStorage.getItem(KEY);
      return raw ? migratePrefs(JSON.parse(raw)) : DEFAULT;
    } catch {
      return DEFAULT;
    }
  });
  useEffect(() => {
    try {
      localStorage.setItem(KEY, JSON.stringify({ ...prefs, known: COLUMNS.map((c) => c.id) }));
    } catch {
      /* ignora */
    }
  }, [prefs]);
  return [prefs, (p) => setPrefs((s) => ({ ...s, ...p }))];
}

export function useCollapsed(projectId: number): [Set<number>, (s: Set<number>) => void] {
  const key = `planner.collapsed.${projectId}`;
  const [set, setSet] = useState<Set<number>>(() => {
    try {
      return new Set(JSON.parse(localStorage.getItem(key) ?? "[]") as number[]);
    } catch {
      return new Set();
    }
  });
  const update = (s: Set<number>) => {
    setSet(s);
    try {
      localStorage.setItem(key, JSON.stringify([...s]));
    } catch {
      /* ignora */
    }
  };
  return [set, update];
}
