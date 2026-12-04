import { memo, useEffect, useRef, useState } from "react";
import { AlertTriangle, ChevronDown, ChevronRight, Lock, Hand, Diamond, Users } from "lucide-react";
import type { BaselineTaskCompare, Task, TaskStatus, Priority, SchedulingMode } from "../../api/types";
import { fmtDate, fmtNumber, fmtPercent, parseItNumber, toLocalIso } from "../../lib/format";
import { fmtDuration, fmtWorkDays, parseDurationEx } from "../../lib/duration";
import { CONSTRAINT, CONSTRAINT_SHORT, PRIORITY, SCHED_MODE, TASK_STATUS } from "../../lib/labels";
import { ROW_H, isLate, type Row } from "./model";
import type { ColDef, ColId } from "./prefs";
import { addDays, parseISO } from "date-fns";

export interface CellEdit {
  taskId: number;
  col: ColId;
}

interface Props {
  rows: Row[];
  cols: ColDef[];
  widths: Record<string, number>;
  onResizeCol: (id: ColId, w: number) => void;
  selection: Set<number>;
  scrollTop: number;
  height: number;
  hoursPerDay: number;
  predText: Map<number, string>;
  warnByTask: Map<number, string[]>;
  baseMap: Map<number, BaselineTaskCompare> | null;
  showCritical: boolean;
  resText: Map<number, string>;
  overMap: Map<number, string[]>;
  editing: CellEdit | null;
  setEditing: (e: CellEdit | null) => void;
  onRowClick: (id: number, e: React.MouseEvent) => void;
  onToggle: (id: number) => void;
  onOpen: (id: number, tab?: "res") => void;
  onContextMenu: (e: React.MouseEvent, id: number) => void;
  onCommit: (task: Task, col: ColId, value: string) => void;
  onDropRow: (movingId: number, target: Task, where: "before" | "after" | "child") => void;
  onWheel: (dy: number) => void;
  bodyRef: React.RefObject<HTMLDivElement>;
}

const EDITABLE: ColId[] = ["name", "duration", "start", "finish", "predecessors", "percent", "status", "assignee", "priority", "mode", "work"];
const SUMMARY_EDITABLE: ColId[] = ["name", "assignee", "priority"];

export function canEdit(task: Task, col: ColId): boolean {
  if (!EDITABLE.includes(col)) return false;
  if (task.task_type === "summary") return SUMMARY_EDITABLE.includes(col) || col === "predecessors";
  if (task.task_type === "milestone" && (col === "duration" || col === "finish")) return false;
  return true;
}

export function TaskGrid(props: Props) {
  const { rows, cols, widths, scrollTop, height, bodyRef } = props;
  const total = cols.reduce((s, c) => s + widths[c.id], 0);
  const first = Math.max(0, Math.floor(scrollTop / ROW_H) - 5);
  const last = Math.min(rows.length, Math.ceil((scrollTop + height) / ROW_H) + 5);
  const [dragOver, setDragOver] = useState<{ id: number; where: "before" | "after" | "child" } | null>(null);
  const dragId = useRef<number | null>(null);
  const headerRef = useRef<HTMLDivElement>(null);

  const startResize = (e: React.PointerEvent, id: ColId) => {
    e.preventDefault();
    e.stopPropagation();
    const x0 = e.clientX;
    const w0 = widths[id];
    const min = cols.find((c) => c.id === id)!.min;
    const move = (ev: PointerEvent) => props.onResizeCol(id, Math.max(min, w0 + ev.clientX - x0));
    const up = () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  };

  return (
    <div className="grid">
      <div className="grid-header" ref={headerRef} style={{ width: total }}>
        {cols.map((c) => (
          <div key={c.id} className={`gh-cell ${c.align ?? ""}`} style={{ width: widths[c.id] }} title={c.label}>
            {c.label}
            <span className="col-resizer" onPointerDown={(e) => startResize(e, c.id)} />
          </div>
        ))}
      </div>
      <div
        className="grid-body"
        onScroll={(e) => {
          // l'intestazione segue lo scorrimento orizzontale delle righe
          if (headerRef.current) headerRef.current.style.transform = `translateX(${-e.currentTarget.scrollLeft}px)`;
        }}
        ref={bodyRef}
        onWheel={(e) => {
          if (!e.shiftKey) props.onWheel(e.deltaY);
        }}
      >
        <div style={{ height: rows.length * ROW_H + ROW_H * 2, width: total, position: "relative" }}>
          {rows.slice(first, last).map((r) => (
            <GridRow
              {...props}
              key={r.task.id}
              row={r}
              selected={props.selection.has(r.task.id)}
              rowPred={props.predText.get(r.task.id) ?? ""}
              warnings={props.warnByTask.get(r.task.id)}
              editingCol={props.editing?.taskId === r.task.id ? props.editing.col : null}
              dropHint={dragOver?.id === r.task.id ? dragOver.where : null}
              onDragStartRow={(id) => (dragId.current = id)}
              onDragOverRow={(id, where) => setDragOver({ id, where })}
              onDropOnRow={(target, where) => {
                const m = dragId.current;
                setDragOver(null);
                dragId.current = null;
                if (m !== null) props.onDropRow(m, target, where);
              }}
              onDragEndRow={() => {
                setDragOver(null);
                dragId.current = null;
              }}
            />
          ))}
        </div>
      </div>
    </div>
  );
}

interface RowProps extends Props {
  row: Row;
  selected: boolean;
  rowPred: string;
  warnings?: string[];
  editingCol: ColId | null;
  dropHint: "before" | "after" | "child" | null;
  onDragStartRow: (id: number) => void;
  onDragOverRow: (id: number, where: "before" | "after" | "child") => void;
  onDropOnRow: (target: Task, where: "before" | "after" | "child") => void;
  onDragEndRow: () => void;
}

const GridRow = memo(function GridRow(p: RowProps) {
  const t = p.row.task;
  const cls = [
    "g-row",
    p.selected ? "sel" : "",
    t.task_type === "summary" ? "summary" : "",
    t.status === "completed" ? "done" : "",
    p.dropHint ? `drop-${p.dropHint}` : "",
    p.showCritical && t.is_critical ? "critical" : "",
  ].join(" ");

  const whereFromEvent = (e: React.DragEvent): "before" | "after" | "child" => {
    const rect = (e.currentTarget as HTMLElement).getBoundingClientRect();
    const rel = (e.clientY - rect.top) / rect.height;
    return rel < 0.25 ? "before" : rel > 0.75 ? "after" : "child";
  };

  return (
    <div
      className={cls}
      style={{ top: p.row.index * ROW_H, height: ROW_H }}
      onMouseDown={(e) => {
        if ((e.target as HTMLElement).closest("input,select")) return;
        p.onRowClick(t.id, e);
      }}
      onDoubleClick={(e) => {
        const col = (e.target as HTMLElement).closest<HTMLElement>("[data-col]")?.dataset.col as ColId | undefined;
        if (col && canEdit(t, col)) p.setEditing({ taskId: t.id, col });
        else if (col === "resources") p.onOpen(t.id, "res");
        else if (col !== "info") p.onOpen(t.id);
      }}
      onContextMenu={(e) => {
        e.preventDefault();
        p.onContextMenu(e, t.id);
      }}
      onDragOver={(e) => {
        e.preventDefault();
        p.onDragOverRow(t.id, whereFromEvent(e));
      }}
      onDrop={(e) => {
        e.preventDefault();
        p.onDropOnRow(t, whereFromEvent(e));
      }}
    >
      {p.cols.map((c) => (
        <div key={c.id} data-col={c.id} className={`g-cell ${c.align ?? ""} ${canEdit(t, c.id) ? "editable" : ""}`} style={{ width: p.widths[c.id] }}>
          {p.editingCol === c.id ? (
            <CellEditor task={t} col={c.id} hoursPerDay={p.hoursPerDay} initial={editValue(t, c.id, p.rowPred, p.hoursPerDay)} onDone={(v) => {
              p.setEditing(null);
              if (v !== null) p.onCommit(t, c.id, v);
            }} />
          ) : (
            renderCell(p, c.id)
          )}
        </div>
      ))}
    </div>
  );
});

function renderCell(p: RowProps, col: ColId) {
  const t = p.row.task;
  switch (col) {
    case "info":
      return (
        <span className="info-icons">
          {p.overMap.get(t.id) && (
            <span title={p.overMap.get(t.id)!.join("\n")} className="over-icon">
              <Users size={13} />
            </span>
          )}
          {p.warnings && (
            <span title={p.warnings.join("\n")} className="warn-icon">
              <AlertTriangle size={13} />
            </span>
          )}
          {!p.warnings && t.constraint_type !== "ASAP" && (
            <span title={`Vincolo: ${CONSTRAINT[t.constraint_type].toLowerCase()}${t.constraint_date ? ` ${fmtDate(t.constraint_date)}` : ""}`}>
              <Lock size={12} />
            </span>
          )}
          {!p.warnings && t.constraint_type === "ASAP" && t.scheduling_mode === "manual" && (
            <span title="Pianificazione manuale">
              <Hand size={12} />
            </span>
          )}
        </span>
      );
    case "wbs":
      return (
        <span
          className="drag-handle"
          draggable
          title="Trascinare per spostare nella gerarchia (sopra/sotto = stesso livello, centro = sottoattività)"
          onDragStart={(e) => {
            e.dataTransfer.effectAllowed = "move";
            e.dataTransfer.setData("text/plain", String(t.id));
            p.onDragStartRow(t.id);
          }}
          onDragEnd={p.onDragEndRow}
        >
          {t.wbs}
        </span>
      );
    case "name":
      return (
        <span className="name-cell" style={{ paddingLeft: t.level * 16 }}>
          {p.row.hasChildren ? (
            <button
              className="toggle"
              onMouseDown={(e) => e.stopPropagation()}
              onClick={(e) => {
                e.stopPropagation();
                p.onToggle(t.id);
              }}
              aria-label={p.row.collapsed ? "Espandi" : "Comprimi"}
            >
              {p.row.collapsed ? <ChevronRight size={14} /> : <ChevronDown size={14} />}
            </button>
          ) : (
            <span className="toggle-space" />
          )}
          {t.task_type === "milestone" && <Diamond size={11} className="ms-icon" />}
          <span className={`name-text ${isLate(t) ? "late" : ""}`} title={t.name}>
            {t.name}
          </span>
        </span>
      );
    case "duration":
      return fmtDuration(t.duration_minutes, p.hoursPerDay, t.duration_elapsed);
    case "start":
      return <span title={t.start.replace("T", " ").slice(0, 16)}>{fmtDate(t.start)}</span>;
    case "finish":
      return <span title={t.finish.replace("T", " ").slice(0, 16)}>{fmtDate(t.finish)}</span>;
    case "predecessors":
      return <span title={p.rowPred}>{p.rowPred}</span>;
    case "percent":
      return fmtPercent(t.percent_complete);
    case "status":
      return <span className={`tstatus ts-${t.status}`}>{TASK_STATUS[t.status]}</span>;
    case "assignee":
      return t.assignee ?? "";
    case "priority":
      return PRIORITY[t.priority];
    case "mode":
      return SCHED_MODE[t.scheduling_mode];
    case "work":
      return t.work_hours != null ? fmtNumber(t.work_hours) : "";
    case "resources":
      return <span title={p.resText.get(t.id) ?? "Doppio clic per assegnare risorse"}>{p.resText.get(t.id) ?? ""}</span>;
    case "float":
      return <span className={t.total_float !== null && t.total_float < 0 ? "late" : ""}>{fmtWorkDays(t.total_float, p.hoursPerDay)}</span>;
    case "late_start":
      return <span title={t.late_start?.replace("T", " ").slice(0, 16)}>{fmtDate(t.late_start)}</span>;
    case "late_finish":
      return <span title={t.late_finish?.replace("T", " ").slice(0, 16)}>{fmtDate(t.late_finish)}</span>;
    case "constraint":
      return <span title={CONSTRAINT[t.constraint_type]}>{CONSTRAINT_SHORT[t.constraint_type]}</span>;
    case "constraint_date":
      return fmtDate(t.constraint_date);
    case "bl_start":
      return fmtDate(p.baseMap?.get(t.id)?.baseline_start);
    case "bl_finish":
      return fmtDate(p.baseMap?.get(t.id)?.baseline_finish);
    case "var_start":
    case "var_finish": {
      const b = p.baseMap?.get(t.id);
      if (!b) return "";
      const v = col === "var_start" ? b.start_variance : b.finish_variance;
      return <span className={v > 0 ? "late" : v < 0 ? "ahead" : ""}>{fmtWorkDays(v, p.hoursPerDay, true)}</span>;
    }
  }
}

function editValue(t: Task, col: ColId, predText: string, hpd: number): string {
  switch (col) {
    case "name":
      return t.name;
    case "duration":
      return fmtDuration(t.duration_minutes, hpd, t.duration_elapsed);
    case "start":
      return t.start.slice(0, 10);
    case "finish":
      return t.finish.slice(0, 10);
    case "predecessors":
      return predText;
    case "percent":
      return String(t.percent_complete);
    case "status":
      return t.status;
    case "assignee":
      return t.assignee ?? "";
    case "priority":
      return t.priority;
    case "mode":
      return t.scheduling_mode;
    case "work":
      return t.work_hours != null ? String(t.work_hours).replace(".", ",") : "";
    default:
      return "";
  }
}

function CellEditor({ col, initial, onDone }: { task: Task; col: ColId; hoursPerDay: number; initial: string; onDone: (v: string | null) => void }) {
  const [v, setV] = useState(initial);
  const ref = useRef<HTMLInputElement & HTMLSelectElement>(null);
  const done = useRef(false);
  useEffect(() => {
    ref.current?.focus();
    if (ref.current && "select" in ref.current && col !== "status" && col !== "priority" && col !== "mode") ref.current.select?.();
  }, [col]);
  const finish = (val: string | null) => {
    if (done.current) return;
    done.current = true;
    onDone(val);
  };
  const onKey = (e: React.KeyboardEvent) => {
    e.stopPropagation();
    if (e.key === "Enter") finish(v);
    if (e.key === "Escape") finish(null);
  };
  const common = {
    ref,
    className: "cell-input",
    onKeyDown: onKey,
    onBlur: () => finish(v),
    onMouseDown: (e: React.MouseEvent) => e.stopPropagation(),
  };
  if (col === "status")
    return (
      <select {...common} value={v} onChange={(e) => { setV(e.target.value); finish(e.target.value); }}>
        {(Object.keys(TASK_STATUS) as TaskStatus[]).map((k) => (
          <option key={k} value={k}>{TASK_STATUS[k]}</option>
        ))}
      </select>
    );
  if (col === "priority")
    return (
      <select {...common} value={v} onChange={(e) => { setV(e.target.value); finish(e.target.value); }}>
        {(Object.keys(PRIORITY) as Priority[]).map((k) => (
          <option key={k} value={k}>{PRIORITY[k]}</option>
        ))}
      </select>
    );
  if (col === "mode")
    return (
      <select {...common} value={v} onChange={(e) => { setV(e.target.value); finish(e.target.value); }}>
        {(Object.keys(SCHED_MODE) as SchedulingMode[]).map((k) => (
          <option key={k} value={k}>{SCHED_MODE[k]}</option>
        ))}
      </select>
    );
  if (col === "start" || col === "finish") return <input {...common} type="date" value={v} onChange={(e) => setV(e.target.value)} />;
  return <input {...common} value={v} onChange={(e) => setV(e.target.value)} />;
}

/** Converte il valore digitato in una modifica API. Ritorna stringa di errore se non valido. */
export function cellToUpdate(task: Task, col: ColId, value: string, hpd: number): Record<string, unknown> | string | null {
  switch (col) {
    case "name": {
      const s = value.trim();
      if (!s) return "Il nome non può essere vuoto";
      return s === task.name ? null : { name: s };
    }
    case "duration": {
      const d = parseDurationEx(value, hpd);
      if (d === null || d.minutes < 0) return "Durata non valida (es. 3, 2,5g, 4h, 1 sett, 2gt)";
      if (d.minutes === task.duration_minutes && d.elapsed === task.duration_elapsed) return null;
      return d.elapsed === task.duration_elapsed
        ? { duration_minutes: d.minutes }
        : { duration_minutes: d.minutes, duration_elapsed: d.elapsed };
    }
    case "start": {
      if (!value) return null;
      if (value === task.start.slice(0, 10)) return null;
      return { start: `${value}T00:00:00` };
    }
    case "finish": {
      if (!value) return null;
      if (value === task.finish.slice(0, 10)) return null;
      // fine «a fine giornata»: mezzanotte del giorno successivo, il backend aggancia all'ultimo istante lavorativo
      return { finish: toLocalIso(addDays(parseISO(value), 1)) };
    }
    case "percent": {
      const n = parseItNumber(value.replace("%", ""));
      if (n === null || n < 0 || n > 100) return "Percentuale non valida (0-100)";
      return n === task.percent_complete ? null : { percent_complete: n };
    }
    case "status":
      return value === task.status ? null : { status: value };
    case "priority":
      return value === task.priority ? null : { priority: value };
    case "mode":
      return value === task.scheduling_mode ? null : { scheduling_mode: value };
    case "assignee": {
      const s = value.trim();
      return s === (task.assignee ?? "") ? null : { assignee: s || null };
    }
    case "work": {
      if (!value.trim()) return task.work_hours == null ? null : { work_hours: null };
      const n = parseItNumber(value);
      if (n === null || n < 0) return "Ore non valide";
      return { work_hours: n };
    }
    default:
      return null;
  }
}
