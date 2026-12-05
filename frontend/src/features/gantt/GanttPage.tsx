import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { format } from "date-fns";
import {
  AlertTriangle, ArrowLeft, ChevronsDownUp, ChevronsUpDown, ClipboardPaste, Columns3, Copy, CopyPlus, Diamond,
  IndentDecrease, IndentIncrease, Link2, Pencil, Plus, Search, Trash2, Unlink, CalendarClock, Info, Route, Layers,
  FileText, FileSpreadsheet,
} from "lucide-react";
import { api } from "../../api/client";
import { useBaselineComparison, useBaselines, useNonWorking, useSchedule, useScheduleMutation } from "../../api/hooks";
import type { DepType, Schedule, Task, TaskCreate } from "../../api/types";
import { ContextMenu, type MenuEntry } from "../../components/ContextMenu";
import { ConfirmDialog } from "../../components/Modal";
import { useToast } from "../../components/Toast";
import { rememberProject } from "../../components/Layout";
import { fmtDate, fmtPercent } from "../../lib/format";
import { fmtWorkDays, parsePredecessors } from "../../lib/duration";
import { PROJECT_STATUS, TASK_STATUS } from "../../lib/labels";
import { ProjectForm } from "../projects/ProjectForm";
import { ROW_H, EMPTY_FILTER, buildRows, dropTarget, isFilterActive, predecessorText, type GanttFilter } from "./model";
import { COLUMNS, useCollapsed, useGanttPrefs, type ColId } from "./prefs";
import { TaskGrid, cellToUpdate, type CellEdit } from "./TaskGrid";
import { Timeline } from "./Timeline";
import { TaskDialog } from "./TaskDialog";
import { LinkDialog } from "./LinkDialog";
import { TimeScale, ZOOMS, timelineRange, type Zoom } from "./timeScale";
import { BaselineDialog } from "./BaselineDialog";
import { ExportDialog, type ExportFormat } from "./ExportDialog";

export function GanttPage() {
  const params = useParams();
  const projectId = Number(params.id);
  const navigate = useNavigate();
  const toast = useToast();
  const sched = useSchedule(Number.isFinite(projectId) ? projectId : null);
  const mutation = useScheduleMutation(projectId);
  const [prefs, setPrefs] = useGanttPrefs();
  const [collapsed, setCollapsed] = useCollapsed(projectId);
  const [filter, setFilter] = useState<GanttFilter>(EMPTY_FILTER);
  const [selection, setSelection] = useState<Set<number>>(new Set());
  const [anchor, setAnchor] = useState<number | null>(null);
  const [selectedLink, setSelectedLink] = useState<number | null>(null);
  const [editing, setEditing] = useState<CellEdit | null>(null);
  const [dialogTask, setDialogTask] = useState<number | null>(null);
  const [dialogTab, setDialogTab] = useState<"gen" | "res">("gen");
  const openTask = (id: number, tab: "gen" | "res" = "gen") => {
    setDialogTab(tab);
    setDialogTask(id);
  };
  const [dialogLink, setDialogLink] = useState<number | null>(null);
  const [menu, setMenu] = useState<{ x: number; y: number; taskId: number | null } | null>(null);
  const [confirmDelete, setConfirmDelete] = useState<number[] | null>(null);
  const [clipboard, setClipboard] = useState<number[]>([]);
  const [showCols, setShowCols] = useState(false);
  const colsRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!showCols) return;
    const close = (e: MouseEvent) => {
      if (!colsRef.current?.contains(e.target as Node)) setShowCols(false);
    };
    window.addEventListener("mousedown", close);
    return () => window.removeEventListener("mousedown", close);
  }, [showCols]);
  const [showWarnings, setShowWarnings] = useState(false);
  const [editProject, setEditProject] = useState(false);
  const [showBaselines, setShowBaselines] = useState(false);
  const [exportFormat, setExportFormat] = useState<ExportFormat | null>(null);
  const [scroll, setScroll] = useState({ top: 0, left: 0 });
  const [view, setView] = useState({ w: 800, h: 500 });

  const gridBodyRef = useRef<HTMLDivElement>(null);
  const tlBodyRef = useRef<HTMLDivElement>(null);
  const tlHeaderRef = useRef<HTMLDivElement>(null);
  const tlWrapRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (Number.isFinite(projectId)) rememberProject(projectId);
  }, [projectId]);

  const data = sched.data;
  const baselines = useBaselines(projectId);
  // la baseline scelta è salvata nelle preferenze; se non esiste per questo progetto non viene mostrata
  const blNumber = prefs.baseline !== null && baselines.data?.some((b) => b.number === prefs.baseline) ? prefs.baseline : null;
  const comparison = useBaselineComparison(projectId, blNumber);
  const baseMap = useMemo(
    () => (blNumber !== null && comparison.data ? new Map(comparison.data.tasks.map((t) => [t.task_id, t])) : null),
    [blNumber, comparison.data],
  );
  const tasks = useMemo(() => data?.tasks ?? [], [data]);
  const hpd = data?.hours_per_day ?? 8;
  const taskById = useMemo(() => new Map(tasks.map((t) => [t.id, t])), [tasks]);
  const rows = useMemo(() => buildRows(tasks, collapsed, filter), [tasks, collapsed, filter]);
  const predText = useMemo(() => predecessorText(tasks, data?.dependencies ?? [], hpd), [tasks, data?.dependencies, hpd]);
  // risorse assegnate (testo) e sovraccarichi per attività
  const resText = useMemo(() => {
    const m = new Map<number, string[]>();
    for (const a of data?.assignments ?? []) {
      const pct = Math.round(a.units * 100);
      m.set(a.task_id, [...(m.get(a.task_id) ?? []), pct === 100 ? a.resource_name : `${a.resource_name} [${pct}%]`]);
    }
    return new Map([...m].map(([k, v]) => [k, v.join("; ")]));
  }, [data?.assignments]);
  const overMap = useMemo(() => {
    const names = new Map((data?.assignments ?? []).map((a) => [a.resource_id, a.resource_name]));
    const m = new Map<number, string[]>();
    for (const o of data?.overallocations ?? []) {
      const txt = `Risorsa sovraccarica: ${names.get(o.resource_id) ?? o.resource_id} in ${o.days} giorni (dal ${fmtDate(o.first_day)} al ${fmtDate(o.last_day)})`;
      m.set(o.task_id, [...(m.get(o.task_id) ?? []), txt]);
    }
    return m;
  }, [data?.assignments, data?.overallocations]);
  const warnByTask = useMemo(() => {
    const m = new Map<number, string[]>();
    for (const w of data?.warnings ?? []) if (w.task_id !== null) m.set(w.task_id, [...(m.get(w.task_id) ?? []), w.message]);
    return m;
  }, [data?.warnings]);

  // scala temporale
  const [rangeStart, rangeEnd] = useMemo(() => {
    if (!data) return [new Date(), new Date()];
    return timelineRange(tasks.map((t) => t.start), tasks.map((t) => t.finish), `${data.project.planned_start}T00:00:00`, data.project.planned_finish);
  }, [data, tasks]);
  const nonWorking = useNonWorking(data?.project.calendar_id ?? null, format(rangeStart, "yyyy-MM-dd"), format(rangeEnd, "yyyy-MM-dd"));
  const scale = useMemo(
    () => new TimeScale(rangeStart, rangeEnd, prefs.zoom, nonWorking.data?.day_start_minute ?? 480, nonWorking.data?.day_end_minute ?? 1020),
    [rangeStart, rangeEnd, prefs.zoom, nonWorking.data],
  );

  // cambio zoom: mantiene al centro della vista la stessa data
  const prevScale = useRef<TimeScale | null>(null);
  useLayoutEffect(() => {
    const prev = prevScale.current;
    prevScale.current = scale;
    const el = tlBodyRef.current;
    if (!prev || !el || prev.zoom === scale.zoom || prev.origin.getTime() !== scale.origin.getTime()) return;
    const center = el.scrollLeft + el.clientWidth / 2;
    el.scrollLeft = Math.max(0, (center / prev.pxPerDay) * scale.pxPerDay - el.clientWidth / 2);
  }, [scale]);

  // colonne
  const cols = COLUMNS.filter((c) => !prefs.hidden.includes(c.id));
  const widths = Object.fromEntries(COLUMNS.map((c) => [c.id, prefs.widths[c.id] ?? c.width])) as Record<string, number>;

  // dimensioni area timeline
  useLayoutEffect(() => {
    const el = tlWrapRef.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setView({ w: el.clientWidth, h: el.clientHeight }));
    ro.observe(el);
    return () => ro.disconnect();
  }, [data !== undefined]);

  const onTimelineScroll = useCallback((top: number, left: number) => {
    if (gridBodyRef.current && gridBodyRef.current.scrollTop !== top) gridBodyRef.current.scrollTop = top;
    if (tlHeaderRef.current) tlHeaderRef.current.scrollLeft = left;
    setScroll({ top, left });
  }, []);

  const scrollToX = (x: number) => {
    if (tlBodyRef.current) tlBodyRef.current.scrollLeft = Math.max(0, x - 80);
  };

  // posizionamento iniziale: oggi o inizio progetto
  const didInitialScroll = useRef(false);
  useEffect(() => {
    if (!data || didInitialScroll.current || !tlBodyRef.current) return;
    didInitialScroll.current = true;
    const first = tasks[0]?.start ?? `${data.project.planned_start}T08:00:00`;
    scrollToX(scale.x(first));
  }, [data, tasks, scale]);

  // ---------------------------------------------------------------- esecuzione modifiche
  const run = useCallback(
    async (fn: () => Promise<Schedule>, msg?: string): Promise<boolean> => {
      const before = data?.warnings.length ?? 0;
      try {
        const res = await mutation.mutateAsync(fn);
        const moved = res.changed_task_ids.length;
        const parts: string[] = [];
        if (msg) parts.push(msg);
        if (moved > 1) parts.push(`${moved} attività ricalcolate`);
        if (parts.length) toast.show(parts.join(" · "), "success");
        if (res.warnings.length > before) toast.show(res.warnings[res.warnings.length - 1].message, "warning");
        return true;
      } catch (e) {
        toast.error(e);
        return false;
      }
    },
    [mutation, toast, data?.warnings.length],
  );

  const selectedIds = useMemo(() => tasks.filter((t) => selection.has(t.id)).map((t) => t.id), [tasks, selection]);
  const single = selectedIds.length === 1 ? taskById.get(selectedIds[0]) ?? null : null;

  const selectTask = useCallback(
    (id: number, e?: { ctrlKey?: boolean; metaKey?: boolean; shiftKey?: boolean }) => {
      setSelectedLink(null);
      if (e?.shiftKey && anchor !== null) {
        const ia = rows.findIndex((r) => r.task.id === anchor);
        const ib = rows.findIndex((r) => r.task.id === id);
        if (ia >= 0 && ib >= 0) {
          const [a, b] = ia < ib ? [ia, ib] : [ib, ia];
          setSelection(new Set(rows.slice(a, b + 1).map((r) => r.task.id)));
          return;
        }
      }
      if (e?.ctrlKey || e?.metaKey) {
        const s = new Set(selection);
        if (s.has(id)) s.delete(id);
        else s.add(id);
        setSelection(s);
      } else if (!selection.has(id) || selection.size > 1) {
        setSelection(new Set([id]));
      }
      setAnchor(id);
    },
    [anchor, rows, selection],
  );

  // ---------------------------------------------------------------- azioni
  const createTask = async (opts: { milestone?: boolean; asChild?: boolean } = {}) => {
    const ref = single ?? (selectedIds.length ? taskById.get(selectedIds[selectedIds.length - 1]) : null);
    const body: TaskCreate = { name: opts.milestone ? "Nuova milestone" : "Nuova attività", is_milestone: !!opts.milestone };
    if (ref) {
      if (opts.asChild && ref.task_type !== "milestone") body.parent_id = ref.id;
      else {
        body.parent_id = ref.parent_id;
        body.after_task_id = ref.id;
      }
    }
    try {
      const res = await mutation.mutateAsync(() => api.post<Schedule>(`/api/projects/${projectId}/tasks`, body));
      const id = res.created_ids[0];
      if (opts.asChild && ref && collapsed.has(ref.id)) {
        const c = new Set(collapsed);
        c.delete(ref.id);
        setCollapsed(c);
      }
      setSelection(new Set([id]));
      setAnchor(id);
      setEditing({ taskId: id, col: "name" });
      const idx = res.tasks.findIndex((t) => t.id === id);
      if (idx >= 0 && tlBodyRef.current) {
        const y = idx * ROW_H;
        const el = tlBodyRef.current;
        if (y < el.scrollTop || y > el.scrollTop + el.clientHeight - ROW_H * 2) el.scrollTop = y - el.clientHeight / 2;
      }
    } catch (e) {
      toast.error(e);
    }
  };

  const indent = (dir: "in" | "out") => {
    if (!selectedIds.length) return;
    run(() => api.post<Schedule>(`/api/projects/${projectId}/tasks/${dir === "in" ? "indent" : "outdent"}`, { task_ids: selectedIds }));
  };

  const copy = () => {
    if (!selectedIds.length) return;
    setClipboard(selectedIds);
    toast.show(`${selectedIds.length} attività copiate`, "info");
  };

  const paste = () => {
    const valid = clipboard.filter((id) => taskById.has(id));
    if (!valid.length) return;
    const ref = single;
    run(
      () =>
        api.post<Schedule>(`/api/projects/${projectId}/tasks/paste`, {
          source_task_ids: valid,
          parent_id: ref ? ref.parent_id : null,
          after_task_id: ref ? ref.id : null,
        }),
      "Attività incollate",
    );
  };

  const duplicate = () => {
    if (!selectedIds.length) return;
    const last = taskById.get(selectedIds[selectedIds.length - 1])!;
    const sameParent = selectedIds.every((id) => taskById.get(id)?.parent_id === last.parent_id);
    run(
      () =>
        api.post<Schedule>(`/api/projects/${projectId}/tasks/paste`, {
          source_task_ids: selectedIds,
          parent_id: last.parent_id,
          after_task_id: sameParent ? last.id : null,
        }),
      "Attività duplicate",
    );
  };

  const linkSelected = () => {
    if (selectedIds.length < 2) return;
    run(() => api.post<Schedule>(`/api/projects/${projectId}/dependencies/chain`, { task_ids: selectedIds }), "Attività collegate");
  };

  const unlinkSelected = () => {
    const sel = new Set(selectedIds);
    const deps = (data?.dependencies ?? []).filter((d) =>
      selectedIds.length === 1 ? d.predecessor_id === selectedIds[0] || d.successor_id === selectedIds[0] : sel.has(d.predecessor_id) && sel.has(d.successor_id),
    );
    if (!deps.length) {
      toast.show("Nessun collegamento da rimuovere", "info");
      return;
    }
    run(async () => {
      let last: Schedule | null = null;
      for (const d of deps) last = await api.del<Schedule>(`/api/dependencies/${d.id}`);
      return last!;
    }, `${deps.length} collegamenti rimossi`);
  };

  const deleteSelected = () => {
    if (selectedLink !== null) {
      run(() => api.del<Schedule>(`/api/dependencies/${selectedLink}`), "Collegamento eliminato");
      setSelectedLink(null);
      return;
    }
    if (selectedIds.length) setConfirmDelete(selectedIds);
  };

  const onCommitCell = async (task: Task, col: ColId, value: string) => {
    if (col === "predecessors") {
      const parsed = parsePredecessors(value, hpd);
      if (typeof parsed === "string") {
        toast.show(parsed, "error");
        return;
      }
      const byWbs = new Map(tasks.map((t) => [t.wbs, t.id]));
      const items: { predecessor_id: number; dep_type: DepType; lag_minutes: number; lag_elapsed: boolean }[] = [];
      for (const p of parsed) {
        const id = byWbs.get(p.wbs);
        if (id === undefined) {
          toast.show(`Nessuna attività con WBS ${p.wbs}`, "error");
          return;
        }
        items.push({ predecessor_id: id, dep_type: p.type, lag_minutes: p.lagMinutes, lag_elapsed: p.lagElapsed });
      }
      if (value.trim() === (predText.get(task.id) ?? "")) return;
      run(() => api.put<Schedule>(`/api/tasks/${task.id}/predecessors`, { items }));
      return;
    }
    const upd = cellToUpdate(task, col, value, hpd);
    if (upd === null) return;
    if (typeof upd === "string") {
      toast.show(upd, "error");
      return;
    }
    run(() => api.patch<Schedule>(`/api/tasks/${task.id}`, upd));
  };

  const toggle = (id: number) => {
    const c = new Set(collapsed);
    if (c.has(id)) c.delete(id);
    else c.add(id);
    setCollapsed(c);
  };

  // ---------------------------------------------------------------- tastiera
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const tgt = e.target as HTMLElement;
      if (tgt.closest("input,textarea,select,.modal")) return;
      if (dialogTask !== null || dialogLink !== null || confirmDelete || editProject || showBaselines || exportFormat) return;
      const ctrl = e.ctrlKey || e.metaKey;
      if (e.key === "Insert") {
        e.preventDefault();
        createTask();
      } else if (e.key === "Delete") {
        e.preventDefault();
        deleteSelected();
      } else if (e.altKey && e.shiftKey && e.key === "ArrowRight") {
        e.preventDefault();
        indent("in");
      } else if (e.altKey && e.shiftKey && e.key === "ArrowLeft") {
        e.preventDefault();
        indent("out");
      } else if (ctrl && e.key.toLowerCase() === "c") {
        copy();
      } else if (ctrl && e.key.toLowerCase() === "v") {
        paste();
      } else if (ctrl && e.key.toLowerCase() === "d") {
        e.preventDefault();
        duplicate();
      } else if (e.key === "F2" && single) {
        e.preventDefault();
        setEditing({ taskId: single.id, col: "name" });
      } else if (e.key === "Enter" && single) {
        e.preventDefault();
        setDialogTask(single.id);
      } else if ((e.key === "ArrowDown" || e.key === "ArrowUp") && rows.length) {
        e.preventDefault();
        const cur = single ? rows.findIndex((r) => r.task.id === single.id) : -1;
        const next = Math.min(rows.length - 1, Math.max(0, cur + (e.key === "ArrowDown" ? 1 : -1)));
        const id = rows[next].task.id;
        selectTask(id, { shiftKey: e.shiftKey });
        const el = tlBodyRef.current;
        if (el) {
          const y = next * ROW_H;
          if (y < el.scrollTop) el.scrollTop = y;
          else if (y > el.scrollTop + el.clientHeight - ROW_H * 2) el.scrollTop = y - el.clientHeight + ROW_H * 2;
        }
      } else if (e.key === "Escape") {
        setSelection(new Set());
        setSelectedLink(null);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  // ---------------------------------------------------------------- render
  if (!Number.isFinite(projectId)) return <div className="empty">Progetto non valido.</div>;
  if (sched.isLoading) return <div className="empty">Caricamento piano…</div>;
  if (sched.isError || !data)
    return (
      <div className="empty error">
        {(sched.error as Error)?.message ?? "Errore"}{" "}
        <button className="btn" onClick={() => navigate("/progetti")}>
          Torna ai progetti
        </button>
      </div>
    );

  const p = data.project;
  const contextItems = (taskId: number | null): MenuEntry[] => {
    const t = taskId !== null ? taskById.get(taskId) : null;
    return [
      { label: "Dettagli attività…", icon: <Pencil size={14} />, shortcut: "Invio", disabled: !t, onClick: () => t && setDialogTask(t.id) },
      "sep",
      { label: "Inserisci attività sotto", icon: <Plus size={14} />, shortcut: "Ins", onClick: () => createTask() },
      { label: "Inserisci sottoattività", icon: <Plus size={14} />, disabled: !t || t.task_type === "milestone", onClick: () => createTask({ asChild: true }) },
      { label: "Inserisci milestone", icon: <Diamond size={14} />, onClick: () => createTask({ milestone: true }) },
      "sep",
      { label: "Aumenta rientro", icon: <IndentIncrease size={14} />, shortcut: "Alt+Maiusc+→", disabled: !selectedIds.length, onClick: () => indent("in") },
      { label: "Riduci rientro", icon: <IndentDecrease size={14} />, shortcut: "Alt+Maiusc+←", disabled: !selectedIds.length, onClick: () => indent("out") },
      "sep",
      { label: "Copia", icon: <Copy size={14} />, shortcut: "Ctrl+C", disabled: !selectedIds.length, onClick: copy },
      { label: "Incolla dopo", icon: <ClipboardPaste size={14} />, shortcut: "Ctrl+V", disabled: !clipboard.length, onClick: paste },
      { label: "Duplica", icon: <CopyPlus size={14} />, shortcut: "Ctrl+D", disabled: !selectedIds.length, onClick: duplicate },
      "sep",
      { label: "Collega attività selezionate (FS)", icon: <Link2 size={14} />, disabled: selectedIds.length < 2, onClick: linkSelected },
      { label: "Rimuovi collegamenti", icon: <Unlink size={14} />, disabled: !selectedIds.length, onClick: unlinkSelected },
      "sep",
      { label: "Elimina", icon: <Trash2 size={14} />, shortcut: "Canc", danger: true, disabled: !selectedIds.length, onClick: () => setConfirmDelete(selectedIds) },
    ];
  };

  const deleteCount = confirmDelete
    ? (() => {
        const set = new Set(confirmDelete);
        let n = 0;
        for (const t of tasks) {
          let cur: Task | undefined = t;
          while (cur) {
            if (set.has(cur.id)) {
              n++;
              break;
            }
            cur = cur.parent_id !== null ? taskById.get(cur.parent_id) : undefined;
          }
        }
        return n;
      })()
    : 0;

  return (
    <div className="gantt-page">
      <header className="gantt-topbar">
        <button className="icon-btn" title="Torna ai progetti" onClick={() => navigate("/progetti")}>
          <ArrowLeft size={16} />
        </button>
        <span className="color-dot" style={{ background: p.color }} />
        <div className="proj-title">
          <span className="mono">{p.code}</span> <b>{p.name}</b>
          {p.client && <span className="muted"> · {p.client}</span>}
        </div>
        <span className={`badge st-${p.status}`}>{PROJECT_STATUS[p.status]}</span>
        <div className="proj-kpis">
          <span title="Inizio calcolato">Inizio {fmtDate(p.scheduled_start ?? p.planned_start)}</span>
          <span title="Fine calcolata" className={p.late ? "late" : ""}>
            Fine {fmtDate(p.scheduled_finish)}
          </span>
          {p.planned_finish && <span title="Fine prevista (consegna)">Consegna {fmtDate(p.planned_finish)}</span>}
          <span>Avanz. {fmtPercent(p.percent_complete)}</span>
          {p.schedule_from === "finish" && <span className="badge" title="Pianificazione a ritroso dalla data di consegna">A ritroso</span>}
          {comparison.data && (
            <span
              className={comparison.data.finish_slip && comparison.data.finish_slip > 0 ? "late" : ""}
              title={`Baseline ${comparison.data.baseline.number}: fine ${fmtDate(comparison.data.baseline_finish)} · ${comparison.data.late_tasks} attività in ritardo · avanzamento atteso ${fmtPercent(comparison.data.expected_percent)}, reale ${fmtPercent(comparison.data.actual_percent)}`}
            >
              Slittamento {fmtWorkDays(comparison.data.finish_slip, hpd, true)} · atteso {fmtPercent(comparison.data.expected_percent)}
            </span>
          )}
          <span>{p.task_count} attività</span>
        </div>
        <button className="icon-btn" title="Scheda progetto" onClick={() => setEditProject(true)}>
          <Info size={16} />
        </button>
      </header>

      <div className="gantt-toolbar">
        <div className="tb-group">
          <button className="btn btn-sm" onClick={() => createTask()} title="Nuova attività (Ins)">
            <Plus size={14} /> Attività
          </button>
          <button className="btn btn-sm" onClick={() => createTask({ milestone: true })} title="Nuova milestone">
            <Diamond size={13} /> Milestone
          </button>
          <button className="btn btn-sm" disabled={!single || single.task_type === "milestone"} onClick={() => createTask({ asChild: true })} title="Nuova sottoattività dell'attività selezionata">
            <Plus size={14} /> Sottoattività
          </button>
        </div>
        <div className="tb-group">
          <button className="icon-btn" disabled={!selectedIds.length} onClick={() => indent("out")} title="Riduci rientro (Alt+Maiusc+←)">
            <IndentDecrease size={16} />
          </button>
          <button className="icon-btn" disabled={!selectedIds.length} onClick={() => indent("in")} title="Aumenta rientro (Alt+Maiusc+→)">
            <IndentIncrease size={16} />
          </button>
          <button className="icon-btn" disabled={selectedIds.length < 2} onClick={linkSelected} title="Collega attività selezionate (FS)">
            <Link2 size={16} />
          </button>
          <button className="icon-btn" disabled={!selectedIds.length} onClick={unlinkSelected} title="Rimuovi collegamenti">
            <Unlink size={16} />
          </button>
          <button className="icon-btn" disabled={!single} onClick={() => single && setDialogTask(single.id)} title="Dettagli attività (Invio)">
            <Pencil size={16} />
          </button>
          <button className="icon-btn danger" disabled={!selectedIds.length && selectedLink === null} onClick={deleteSelected} title="Elimina (Canc)">
            <Trash2 size={16} />
          </button>
        </div>
        <div className="tb-group">
          <div className="search sm">
            <Search size={13} />
            <input placeholder="Filtra attività" value={filter.text} onChange={(e) => setFilter({ ...filter, text: e.target.value })} />
          </div>
          <select className="sm" value={filter.status} onChange={(e) => setFilter({ ...filter, status: e.target.value as GanttFilter["status"] })} aria-label="Filtro stato">
            <option value="">Tutti gli stati</option>
            {Object.entries(TASK_STATUS).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
          <label className="chk">
            <input type="checkbox" checked={filter.onlyMilestones} onChange={(e) => setFilter({ ...filter, onlyMilestones: e.target.checked })} />
            Milestone
          </label>
          <label className="chk">
            <input type="checkbox" checked={filter.onlyLate} onChange={(e) => setFilter({ ...filter, onlyLate: e.target.checked })} />
            In ritardo
          </label>
          <label className="chk">
            <input type="checkbox" checked={filter.onlyCritical} onChange={(e) => setFilter({ ...filter, onlyCritical: e.target.checked })} />
            Critiche
          </label>
          <label className="chk">
            <input type="checkbox" checked={filter.hideCompleted} onChange={(e) => setFilter({ ...filter, hideCompleted: e.target.checked })} />
            Nascondi completate
          </label>
          {isFilterActive(filter) && (
            <button className="btn btn-ghost btn-sm" onClick={() => setFilter(EMPTY_FILTER)}>
              Azzera
            </button>
          )}
        </div>
        <div className="spacer" />
        <div className="tb-group">
          <button
            className={`btn btn-sm ${prefs.showCritical ? "btn-active-crit" : ""}`}
            title="Evidenzia il percorso critico (attività con margine totale nullo o negativo)"
            aria-pressed={prefs.showCritical}
            onClick={() => setPrefs({ showCritical: !prefs.showCritical })}
          >
            <Route size={14} /> Percorso critico
          </button>
          <select
            className="sm"
            aria-label="Baseline da confrontare"
            value={blNumber ?? ""}
            onChange={(e) => setPrefs({ baseline: e.target.value === "" ? null : Number(e.target.value) })}
          >
            <option value="">Baseline: nessuna</option>
            {baselines.data?.map((b) => (
              <option key={b.id} value={b.number}>
                Baseline {b.number} – {b.name}
              </option>
            ))}
          </select>
          <button className="icon-btn" title="Gestisci baseline (salva, sovrascrivi, elimina)" onClick={() => setShowBaselines(true)}>
            <Layers size={16} />
          </button>
        </div>
        <div className="tb-group">
          <button className="btn btn-sm" title="Esporta il Gantt in PDF (pronto per la stampa)" disabled={!tasks.length} onClick={() => setExportFormat("pdf")}>
            <FileText size={14} /> PDF
          </button>
          <button className="btn btn-sm" title="Esporta il Gantt in Excel, già formattato" disabled={!tasks.length} onClick={() => setExportFormat("xlsx")}>
            <FileSpreadsheet size={14} /> Excel
          </button>
        </div>
        <div className="tb-group">
          <button className="icon-btn" title="Espandi tutto" onClick={() => setCollapsed(new Set())}>
            <ChevronsUpDown size={16} />
          </button>
          <button className="icon-btn" title="Comprimi tutto" onClick={() => setCollapsed(new Set(tasks.filter((t) => t.task_type === "summary").map((t) => t.id)))}>
            <ChevronsDownUp size={16} />
          </button>
          <button className="btn btn-sm" title="Vai a oggi" onClick={() => scrollToX(scale.x(new Date()))}>
            <CalendarClock size={14} /> Oggi
          </button>
          <button className="btn btn-sm" disabled={!single} title="Scorri alla barra dell'attività selezionata" onClick={() => single && scrollToX(scale.x(single.start))}>
            Vai all'attività
          </button>
          <select className="sm" value={prefs.zoom} onChange={(e) => setPrefs({ zoom: e.target.value as Zoom })} aria-label="Zoom">
            {ZOOMS.map((z) => (
              <option key={z.id} value={z.id}>
                Zoom: {z.label}
              </option>
            ))}
          </select>
          <div className="popover-anchor" ref={colsRef}>
            <button className="icon-btn" title="Colonne e visualizzazione" onClick={() => setShowCols(!showCols)}>
              <Columns3 size={16} />
            </button>
            {showCols && (
              <div className="popover">
                <div className="popover-title">Colonne</div>
                {COLUMNS.filter((c) => c.hideable).map((c) => (
                  <label key={c.id} className="chk block">
                    <input
                      type="checkbox"
                      checked={!prefs.hidden.includes(c.id)}
                      onChange={(e) =>
                        setPrefs({ hidden: e.target.checked ? prefs.hidden.filter((h) => h !== c.id) : [...prefs.hidden, c.id] })
                      }
                    />
                    {c.label}
                  </label>
                ))}
                <div className="popover-title">Timeline</div>
                <label className="chk block">
                  <input type="checkbox" checked={prefs.showLinks} onChange={(e) => setPrefs({ showLinks: e.target.checked })} />
                  Collegamenti
                </label>
                <label className="chk block">
                  <input type="checkbox" checked={prefs.showLabels} onChange={(e) => setPrefs({ showLabels: e.target.checked })} />
                  Etichette barre
                </label>
                <button className="btn btn-ghost btn-sm" onClick={() => setPrefs({ widths: {} })}>
                  Ripristina larghezze
                </button>
              </div>
            )}
          </div>
          <button className={`btn btn-sm ${data.warnings.length ? "btn-warn" : ""}`} onClick={() => setShowWarnings(!showWarnings)} title="Avvisi di pianificazione">
            <AlertTriangle size={14} /> {data.warnings.length}
          </button>
        </div>
      </div>

      {showWarnings && (
        <div className="warnings-panel">
          {data.warnings.length === 0 ? (
            <span className="muted">Nessun avviso: il piano è coerente.</span>
          ) : (
            data.warnings.map((w, i) => (
              <div
                key={i}
                className="warning-item"
                onClick={() => {
                  if (w.task_id !== null) {
                    setSelection(new Set([w.task_id]));
                    const t = taskById.get(w.task_id);
                    if (t) scrollToX(scale.x(t.start));
                  }
                }}
              >
                <AlertTriangle size={13} /> {w.message}
              </div>
            ))
          )}
        </div>
      )}

      <div className="gantt-main">
        {tasks.length === 0 ? (
          <div className="empty">
            <p>Il progetto non contiene attività.</p>
            <p className="muted">
              Inserire la prima attività con il pulsante qui sotto o il tasto Ins. Le date vengono calcolate dal motore di
              pianificazione a partire dall'inizio del progetto ({fmtDate(p.planned_start)}).
            </p>
            <button className="btn btn-primary" onClick={() => createTask()}>
              <Plus size={15} /> Prima attività
            </button>
          </div>
        ) : (
          <>
            <div className="grid-pane" style={{ width: prefs.gridWidth }}>
              <TaskGrid
                rows={rows}
                cols={cols}
                widths={widths}
                onResizeCol={(id, w) => setPrefs({ widths: { ...prefs.widths, [id]: w } })}
                selection={selection}
                scrollTop={scroll.top}
                height={view.h}
                hoursPerDay={hpd}
                predText={predText}
                warnByTask={warnByTask}
                baseMap={baseMap}
                showCritical={prefs.showCritical}
                resText={resText}
                overMap={overMap}
                editing={editing}
                setEditing={setEditing}
                onRowClick={(id, e) => selectTask(id, e)}
                onToggle={toggle}
                onOpen={(id, tab) => openTask(id, tab ?? "gen")}
                onContextMenu={(e, id) => {
                  if (!selection.has(id)) selectTask(id);
                  setMenu({ x: e.clientX, y: e.clientY, taskId: id });
                }}
                onCommit={onCommitCell}
                onDropRow={(movingId, target, where) => {
                  const dt = dropTarget(tasks, movingId, target, where);
                  if (!dt) {
                    toast.show("Spostamento non consentito in questa posizione", "error");
                    return;
                  }
                  run(() => api.post<Schedule>(`/api/tasks/${movingId}/move`, dt));
                }}
                onWheel={(dy) => {
                  if (tlBodyRef.current) tlBodyRef.current.scrollTop += dy;
                }}
                bodyRef={gridBodyRef}
              />
            </div>
            <div
              className="splitter"
              title="Trascinare per ridimensionare"
              onPointerDown={(e) => {
                const x0 = e.clientX;
                const w0 = prefs.gridWidth;
                const move = (ev: PointerEvent) => setPrefs({ gridWidth: Math.min(window.innerWidth - 300, Math.max(200, w0 + ev.clientX - x0)) });
                const up = () => {
                  window.removeEventListener("pointermove", move);
                  window.removeEventListener("pointerup", up);
                };
                window.addEventListener("pointermove", move);
                window.addEventListener("pointerup", up);
              }}
            />
            <div className="timeline-pane" ref={tlWrapRef}>
              <Timeline
                rows={rows}
                scale={scale}
                deps={data.dependencies}
                color={p.color}
                selection={selection}
                selectedLink={selectedLink}
                warnByTask={warnByTask}
                nonWorking={nonWorking.data?.days ?? []}
                deadline={p.planned_finish}
                hoursPerDay={hpd}
                showLinks={prefs.showLinks}
                showLabels={prefs.showLabels}
                showCritical={prefs.showCritical}
                baseMap={baseMap}
                resText={resText}
                overMap={overMap}
                scrollTop={scroll.top}
                scrollLeft={scroll.left}
                viewW={view.w}
                viewH={view.h}
                predText={predText}
                bodyRef={tlBodyRef}
                headerRef={tlHeaderRef}
                onScroll={onTimelineScroll}
                onSelect={(id, e) => selectTask(id, e)}
                onOpen={(id) => openTask(id)}
                onMove={(id, start) => {
                  const t = taskById.get(id);
                  if (!t) return;
                  if (start === t.start) return;
                  run(() => api.patch<Schedule>(`/api/tasks/${id}`, { start }));
                }}
                onResize={(id, finish) => run(() => api.patch<Schedule>(`/api/tasks/${id}`, { finish }))}
                onLink={(pred, succ, type) =>
                  run(
                    () => api.post<Schedule>(`/api/projects/${projectId}/dependencies`, { predecessor_id: pred, successor_id: succ, dep_type: type }),
                    `Collegamento ${type} creato`,
                  )
                }
                onLinkSelect={(id) => {
                  setSelectedLink(id);
                  if (id !== null) setSelection(new Set());
                }}
                onLinkOpen={(id) => setDialogLink(id)}
                onContextMenu={(e, id) => {
                  if (!selection.has(id)) selectTask(id);
                  setMenu({ x: e.clientX, y: e.clientY, taskId: id });
                }}
              />
            </div>
          </>
        )}
      </div>
      <div className="statusbar">
        <span>
          {rows.length} righe visibili su {tasks.length}
        </span>
        {selectedIds.length > 0 && <span>{selectedIds.length} selezionate</span>}
        {selectedLink !== null && <span>Collegamento selezionato (Canc per eliminare, doppio clic per modificare)</span>}
        {clipboard.length > 0 && <span>{clipboard.length} negli appunti</span>}
        <span className="spacer" />
        <span className="muted">
          Ins nuova · Canc elimina · F2 rinomina · Invio dettagli · Alt+Maiusc+←/→ rientro · Ctrl+C/V/D
        </span>
        {mutation.isPending && <span className="saving">Salvataggio…</span>}
      </div>

      {menu && <ContextMenu x={menu.x} y={menu.y} items={contextItems(menu.taskId)} onClose={() => setMenu(null)} />}
      {dialogTask !== null && taskById.get(dialogTask) && (
        <TaskDialog key={dialogTask} task={taskById.get(dialogTask)!} schedule={data} run={run} initialTab={dialogTab} onClose={() => setDialogTask(null)} />
      )}
      {dialogLink !== null && data.dependencies.find((d) => d.id === dialogLink) && (
        <LinkDialog dep={data.dependencies.find((d) => d.id === dialogLink)!} schedule={data} run={run} onClose={() => setDialogLink(null)} />
      )}
      {confirmDelete && (
        <ConfirmDialog
          title="Elimina attività"
          danger
          message={
            confirmDelete.length === 1 && deleteCount === 1 ? (
              <>
                Eliminare l'attività <b>{taskById.get(confirmDelete[0])?.name}</b> e i suoi collegamenti?
              </>
            ) : (
              <>
                Verranno eliminate <b>{deleteCount}</b> attività (comprese le sottoattività) e i relativi collegamenti.
              </>
            )
          }
          confirmLabel="Elimina"
          onCancel={() => setConfirmDelete(null)}
          onConfirm={async () => {
            const ids = confirmDelete;
            setConfirmDelete(null);
            if (await run(() => api.post<Schedule>(`/api/projects/${projectId}/tasks/delete`, { task_ids: ids }), "Attività eliminate")) setSelection(new Set());
          }}
        />
      )}
      {editProject && <ProjectForm project={p} onClose={() => setEditProject(false)} />}
      {exportFormat && (
        <ExportDialog
          projectId={projectId}
          format={exportFormat}
          visibleTaskIds={rows.map((r) => r.task.id)}
          totalTasks={tasks.length}
          baseline={blNumber}
          showCritical={prefs.showCritical}
          onClose={() => setExportFormat(null)}
        />
      )}
      {showBaselines && (
        <BaselineDialog
          projectId={projectId}
          current={blNumber}
          onSelect={(n) => setPrefs({ baseline: n })}
          onClose={() => setShowBaselines(false)}
        />
      )}
    </div>
  );
}

