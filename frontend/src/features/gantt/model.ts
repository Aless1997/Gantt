import type { Dependency, Task, TaskStatus } from "../../api/types";
import { fmtPredecessor } from "../../lib/duration";

export const ROW_H = 28;

export interface Row {
  task: Task;
  index: number;
  hasChildren: boolean;
  collapsed: boolean;
}

export interface GanttFilter {
  text: string;
  status: TaskStatus | "";
  onlyMilestones: boolean;
  hideCompleted: boolean;
  onlyLate: boolean;
  onlyCritical: boolean;
}

export const EMPTY_FILTER: GanttFilter = {
  text: "", status: "", onlyMilestones: false, hideCompleted: false, onlyLate: false, onlyCritical: false,
};

export function isFilterActive(f: GanttFilter): boolean {
  return !!(f.text.trim() || f.status || f.onlyMilestones || f.hideCompleted || f.onlyLate || f.onlyCritical);
}

/** Attività in ritardo: fine pianificata passata e non completata. */
export function isLate(t: Task, now = new Date()): boolean {
  if (t.status === "completed" || t.status === "cancelled" || t.percent_complete >= 100) return false;
  return new Date(t.finish) < now;
}

function matches(t: Task, f: GanttFilter): boolean {
  const q = f.text.trim().toLowerCase();
  if (q && !(t.name.toLowerCase().includes(q) || t.wbs.startsWith(q) || (t.assignee ?? "").toLowerCase().includes(q))) return false;
  if (f.status && t.status !== f.status) return false;
  if (f.onlyMilestones && t.task_type !== "milestone") return false;
  if (f.hideCompleted && t.status === "completed") return false;
  if (f.onlyLate && !isLate(t)) return false;
  if (f.onlyCritical && !(t.is_critical && t.task_type !== "summary")) return false;
  return true;
}

/**
 * Righe visibili: rispetta la compressione WBS; con un filtro attivo mostra le attività
 * corrispondenti e i loro antenati (per mantenere il contesto gerarchico).
 */
export function buildRows(tasks: Task[], collapsed: Set<number>, filter: GanttFilter): Row[] {
  const hasChildren = new Set<number>();
  for (const t of tasks) if (t.parent_id !== null) hasChildren.add(t.parent_id);
  const rows: Row[] = [];

  if (isFilterActive(filter)) {
    const byId = new Map(tasks.map((t) => [t.id, t]));
    const keep = new Set<number>();
    for (const t of tasks) {
      if (matches(t, filter)) {
        keep.add(t.id);
        let p = t.parent_id;
        while (p !== null && !keep.has(p)) {
          keep.add(p);
          p = byId.get(p)?.parent_id ?? null;
        }
      }
    }
    for (const t of tasks) if (keep.has(t.id)) rows.push({ task: t, index: rows.length, hasChildren: hasChildren.has(t.id), collapsed: false });
    return rows;
  }

  let hideBelow: number | null = null;
  for (const t of tasks) {
    if (hideBelow !== null) {
      if (t.level > hideBelow) continue;
      hideBelow = null;
    }
    const hc = hasChildren.has(t.id);
    const col = hc && collapsed.has(t.id);
    rows.push({ task: t, index: rows.length, hasChildren: hc, collapsed: col });
    if (col) hideBelow = t.level;
  }
  return rows;
}

/** Testo della colonna Predecessori per ogni successore. */
export function predecessorText(tasks: Task[], deps: Dependency[], hoursPerDay: number): Map<number, string> {
  const wbs = new Map(tasks.map((t) => [t.id, t.wbs]));
  const order = new Map(tasks.map((t, i) => [t.id, i]));
  const bySucc = new Map<number, Dependency[]>();
  for (const d of deps) {
    const arr = bySucc.get(d.successor_id) ?? [];
    arr.push(d);
    bySucc.set(d.successor_id, arr);
  }
  const out = new Map<number, string>();
  for (const [succ, arr] of bySucc) {
    arr.sort((a, b) => (order.get(a.predecessor_id) ?? 0) - (order.get(b.predecessor_id) ?? 0));
    out.set(
      succ,
      arr.map((d) => fmtPredecessor(wbs.get(d.predecessor_id) ?? "?", d.dep_type, d.lag_minutes, hoursPerDay, d.lag_elapsed)).join("; "),
    );
  }
  return out;
}

/** Calcola parent/index per lo spostamento di `moving` rispetto a `target`. */
export function dropTarget(
  tasks: Task[],
  movingId: number,
  target: Task,
  where: "before" | "after" | "child",
): { parent_id: number | null; index: number } | null {
  if (movingId === target.id) return null;
  // impedisce di spostare un'attività dentro un proprio discendente
  const byId = new Map(tasks.map((t) => [t.id, t]));
  let p: number | null = where === "child" ? target.id : target.parent_id;
  while (p !== null) {
    if (p === movingId) return null;
    p = byId.get(p)?.parent_id ?? null;
  }
  if (where === "child") {
    if (target.task_type === "milestone") return null;
    const n = tasks.filter((t) => t.parent_id === target.id && t.id !== movingId).length;
    return { parent_id: target.id, index: n };
  }
  const siblings = tasks
    .filter((t) => t.parent_id === target.parent_id && t.id !== movingId)
    .sort((a, b) => a.sort_order - b.sort_order);
  const idx = siblings.findIndex((t) => t.id === target.id);
  return { parent_id: target.parent_id, index: where === "before" ? idx : idx + 1 };
}
