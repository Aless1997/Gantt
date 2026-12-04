import { describe, expect, it } from "vitest";
import type { Task } from "../../api/types";
import { EMPTY_FILTER, buildRows, dropTarget, predecessorText } from "./model";

function t(id: number, parent: number | null, level: number, sort: number, extra: Partial<Task> = {}): Task {
  return {
    id, project_id: 1, parent_id: parent, sort_order: sort, wbs: "", level, name: `T${id}`, description: null, notes: null,
    task_type: "task", is_milestone: false, scheduling_mode: "auto", start: "2026-12-07T08:00:00", finish: "2026-12-07T17:00:00",
    duration_minutes: 480, duration_elapsed: false, remaining_minutes: 480, percent_complete: 0, status: "not_started", priority: "normal",
    constraint_type: "ASAP", constraint_date: null, calendar_id: null, assignee: null, work_hours: null,
    actual_start: null, actual_finish: null, early_start: null, early_finish: null, late_start: null,
    late_finish: null, total_float: null, is_critical: false, updated_at: "", ...extra,
  };
}

// 1 (riepilogo) > 2, 3 ; 4
const tasks = [
  t(1, null, 0, 0, { wbs: "1", task_type: "summary" }),
  t(2, 1, 1, 0, { wbs: "1.1", name: "Saldatura" }),
  t(3, 1, 1, 1, { wbs: "1.2", task_type: "milestone", is_milestone: true }),
  t(4, null, 0, 1, { wbs: "2" }),
];

describe("buildRows", () => {
  it("nasconde i figli dei riepiloghi compressi", () => {
    expect(buildRows(tasks, new Set(), EMPTY_FILTER).map((r) => r.task.id)).toEqual([1, 2, 3, 4]);
    const rows = buildRows(tasks, new Set([1]), EMPTY_FILTER);
    expect(rows.map((r) => r.task.id)).toEqual([1, 4]);
    expect(rows[0].collapsed).toBe(true);
    expect(rows[1].index).toBe(1);
  });

  it("filtro: mostra corrispondenze e antenati", () => {
    const rows = buildRows(tasks, new Set([1]), { ...EMPTY_FILTER, text: "sald" });
    expect(rows.map((r) => r.task.id)).toEqual([1, 2]);
    expect(buildRows(tasks, new Set(), { ...EMPTY_FILTER, onlyMilestones: true }).map((r) => r.task.id)).toEqual([1, 3]);
  });
});

describe("dropTarget", () => {
  it("calcola padre e indice", () => {
    expect(dropTarget(tasks, 4, tasks[1], "before")).toEqual({ parent_id: 1, index: 0 });
    expect(dropTarget(tasks, 4, tasks[1], "after")).toEqual({ parent_id: 1, index: 1 });
    expect(dropTarget(tasks, 2, tasks[3], "child")).toEqual({ parent_id: 4, index: 0 });
    expect(dropTarget(tasks, 2, tasks[2], "after")).toEqual({ parent_id: 1, index: 1 });
  });
  it("impedisce spostamenti non validi", () => {
    expect(dropTarget(tasks, 1, tasks[1], "child")).toBeNull(); // dentro un proprio discendente
    expect(dropTarget(tasks, 4, tasks[2], "child")).toBeNull(); // sotto una milestone
    expect(dropTarget(tasks, 2, tasks[1], "before")).toBeNull(); // su se stesso
  });
});

describe("predecessorText", () => {
  it("formatta i predecessori in ordine WBS", () => {
    const deps = [
      { id: 1, project_id: 1, predecessor_id: 3, successor_id: 4, dep_type: "SS" as const, lag_minutes: 960, lag_elapsed: false },
      { id: 2, project_id: 1, predecessor_id: 2, successor_id: 4, dep_type: "FS" as const, lag_minutes: 0, lag_elapsed: false },
    ];
    expect(predecessorText(tasks, deps, 8).get(4)).toBe("1.1; 1.2SS+2g");
  });
});
