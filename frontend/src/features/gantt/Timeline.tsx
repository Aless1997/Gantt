import { useMemo, useRef, useState } from "react";
import { parseISO, addDays } from "date-fns";
import type { BaselineTaskCompare, Dependency, DepType, Task } from "../../api/types";
import { fmtDate, fmtDateTime, fmtPercent } from "../../lib/format";
import { fmtDuration, fmtWorkDays } from "../../lib/duration";
import { CONSTRAINT, TASK_STATUS } from "../../lib/labels";
import { ROW_H, type Row } from "./model";
import type { TimeScale } from "./timeScale";

interface Props {
  rows: Row[];
  scale: TimeScale;
  deps: Dependency[];
  color: string;
  selection: Set<number>;
  selectedLink: number | null;
  warnByTask: Map<number, string[]>;
  nonWorking: string[];
  deadline: string | null;
  hoursPerDay: number;
  showLinks: boolean;
  showLabels: boolean;
  showCritical: boolean;
  baseMap: Map<number, BaselineTaskCompare> | null;
  resText: Map<number, string>;
  overMap: Map<number, string[]>;
  scrollTop: number;
  scrollLeft: number;
  viewW: number;
  viewH: number;
  predText: Map<number, string>;
  bodyRef: React.RefObject<HTMLDivElement>;
  headerRef: React.RefObject<HTMLDivElement>;
  onScroll: (top: number, left: number) => void;
  onSelect: (id: number, e: React.MouseEvent | React.PointerEvent) => void;
  onOpen: (id: number) => void;
  onMove: (id: number, newStart: string) => void;
  onResize: (id: number, newFinish: string) => void;
  onLink: (pred: number, succ: number, type: DepType) => void;
  onLinkSelect: (depId: number | null) => void;
  onLinkOpen: (depId: number) => void;
  onContextMenu: (e: React.MouseEvent, id: number) => void;
}

type Drag =
  | { kind: "move" | "resize"; id: number; x0: number; dx: number; moved: boolean }
  | { kind: "link"; id: number; side: "start" | "finish"; x: number; y: number; targetId: number | null; targetSide: "start" | "finish" | null };

const BAR_Y0 = 6;
const BAR_H0 = ROW_H - 12;
const BL_H = 5; // altezza barra baseline
const SUM_H = 8;
const MS = 7; // semi-diagonale milestone

export function Timeline(p: Props) {
  const { rows, scale } = p;
  // con baseline visibile la barra corrente si assottiglia per far posto alla baseline sotto
  const BAR_Y = p.baseMap ? 4 : BAR_Y0;
  const BAR_H = p.baseMap ? BAR_H0 - 4 : BAR_H0;
  const svgRef = useRef<SVGSVGElement>(null);
  const [drag, setDrag] = useState<Drag | null>(null);
  const [hover, setHover] = useState<{ id: number; x: number; y: number } | null>(null);
  const dragRef = useRef<Drag | null>(null);

  const rowOf = useMemo(() => new Map(rows.map((r) => [r.task.id, r])), [rows]);
  const height = rows.length * ROW_H + ROW_H * 2;
  const width = scale.width;
  const [top, bottom] = useMemo(() => scale.headers(), [scale]);

  const first = Math.max(0, Math.floor(p.scrollTop / ROW_H) - 5);
  const last = Math.min(rows.length, Math.ceil((p.scrollTop + p.viewH) / ROW_H) + 5);
  const xMin = p.scrollLeft - 400;
  const xMax = p.scrollLeft + p.viewW + 400;
  const visibleRows = rows.slice(first, last);

  // geometria barra per attività
  const geom = (t: Task) => {
    const x1 = scale.x(t.start);
    const x2 = Math.max(scale.x(t.finish), x1 + (t.task_type === "milestone" ? 0 : 2));
    return { x1, x2 };
  };

  const setDragBoth = (d: Drag | null) => {
    dragRef.current = d;
    setDrag(d);
  };

  const svgPoint = (e: React.PointerEvent | PointerEvent) => {
    const r = svgRef.current!.getBoundingClientRect();
    return { x: e.clientX - r.left, y: e.clientY - r.top };
  };

  const onBarDown = (e: React.PointerEvent, t: Task, kind: "move" | "resize") => {
    if (e.button !== 0) return;
    e.stopPropagation();
    p.onSelect(t.id, e);
    p.onLinkSelect(null);
    if (t.task_type === "summary") return; // le date dei riepiloghi sono calcolate
    svgRef.current?.setPointerCapture(e.pointerId);
    setDragBoth({ kind, id: t.id, x0: svgPoint(e).x, dx: 0, moved: false });
  };

  const onHandleDown = (e: React.PointerEvent, t: Task, side: "start" | "finish") => {
    if (e.button !== 0) return;
    e.stopPropagation();
    svgRef.current?.setPointerCapture(e.pointerId);
    const pt = svgPoint(e);
    setDragBoth({ kind: "link", id: t.id, side, x: pt.x, y: pt.y, targetId: null, targetSide: null });
  };

  const onPointerMove = (e: React.PointerEvent) => {
    const d = dragRef.current;
    if (!d) return;
    const pt = svgPoint(e);
    if (d.kind === "link") {
      const idx = Math.floor(pt.y / ROW_H);
      const r = rows[idx];
      let targetId: number | null = null;
      let targetSide: "start" | "finish" | null = null;
      if (r && r.task.id !== d.id) {
        const g = geom(r.task);
        if (pt.x >= g.x1 - 12 && pt.x <= g.x2 + 12) {
          targetId = r.task.id;
          targetSide = pt.x < (g.x1 + g.x2) / 2 ? "start" : "finish";
        }
      }
      setDragBoth({ ...d, x: pt.x, y: pt.y, targetId, targetSide });
    } else {
      const dx = pt.x - d.x0;
      setDragBoth({ ...d, dx, moved: d.moved || Math.abs(dx) > 3 });
    }
  };

  const onPointerUp = (e: React.PointerEvent) => {
    const d = dragRef.current;
    setDragBoth(null);
    try {
      svgRef.current?.releasePointerCapture(e.pointerId);
    } catch {
      /* già rilasciato */
    }
    if (!d) return;
    if (d.kind === "link") {
      if (d.targetId !== null && d.targetSide) {
        const type: DepType = d.side === "finish" ? (d.targetSide === "start" ? "FS" : "FF") : d.targetSide === "start" ? "SS" : "SF";
        p.onLink(d.id, d.targetId, type);
      }
      return;
    }
    if (!d.moved) return;
    const r = rowOf.get(d.id);
    if (!r) return;
    const g = geom(r.task);
    if (d.kind === "move") p.onMove(d.id, scale.dateAt(g.x1 + d.dx));
    else p.onResize(d.id, scale.dateAt(g.x2 + d.dx));
  };

  // --------------------------------------------------------------- collegamenti
  const linkPaths = useMemo(() => {
    if (!p.showLinks) return [];
    const out: { dep: Dependency; d: string; critical: boolean }[] = [];
    const yTop = (first - 20) * ROW_H;
    const yBot = (last + 20) * ROW_H;
    for (const dep of p.deps) {
      const a = rowOf.get(dep.predecessor_id);
      const b = rowOf.get(dep.successor_id);
      if (!a || !b) continue;
      const y1 = a.index * ROW_H + ROW_H / 2;
      const y2 = b.index * ROW_H + ROW_H / 2;
      if (Math.max(y1, y2) < yTop && Math.min(y1, y2) < yTop) continue;
      if (Math.min(y1, y2) > yBot) continue;
      const ga = geom(a.task);
      const gb = geom(b.task);
      const aMs = a.task.task_type === "milestone";
      const bMs = b.task.task_type === "milestone";
      const fromFinish = dep.dep_type === "FS" || dep.dep_type === "FF";
      const toStart = dep.dep_type === "FS" || dep.dep_type === "SS";
      const x1 = fromFinish ? ga.x2 + (aMs ? MS : 0) : ga.x1 - (aMs ? MS : 0);
      const x2 = toStart ? gb.x1 - (bMs ? MS : 0) : gb.x2 + (bMs ? MS : 0);
      const critical = p.showCritical && a.task.is_critical && b.task.is_critical;
      out.push({ dep, d: routeLink(x1, y1, x2, y2, fromFinish, toStart), critical });
    }
    return out;
  }, [p.deps, rowOf, scale, first, last, p.showLinks, p.showCritical]);

  const nonWorkingRects = useMemo(() => {
    if (scale.pxPerDay < 3) return [];
    return p.nonWorking
      .map((d) => {
        const x = scale.dayX(parseISO(d));
        return { d, x };
      })
      .filter((r) => r.x + scale.pxPerDay >= xMin && r.x <= xMax);
  }, [p.nonWorking, scale, xMin, xMax]);

  const todayX = scale.x(new Date());
  const deadlineX = p.deadline ? scale.dayX(addDays(parseISO(p.deadline), 1)) : null;

  const hoverTask = hover ? rowOf.get(hover.id)?.task : null;
  const dragTask = drag ? rowOf.get(drag.id)?.task : null;

  return (
    <div className="timeline">
      <div className="tl-header" ref={p.headerRef}>
        <div style={{ width, height: 46, position: "relative" }}>
          {top
            .filter((c) => c.x + c.w >= xMin && c.x <= xMax)
            .map((c) => (
              <div key={`t${c.x}`} className="tl-hcell top" style={{ left: c.x, width: c.w }} title={c.title}>
                <span className="sticky-label">{c.label}</span>
              </div>
            ))}
          {bottom
            .filter((c) => c.x + c.w >= xMin && c.x <= xMax)
            .map((c) => (
              <div key={`b${c.x}`} className="tl-hcell bottom" style={{ left: c.x, width: c.w }} title={c.title}>
                {c.label}
              </div>
            ))}
        </div>
      </div>
      <div
        className="tl-body"
        ref={p.bodyRef}
        onScroll={(e) => p.onScroll(e.currentTarget.scrollTop, e.currentTarget.scrollLeft)}
      >
        <svg
          ref={svgRef}
          width={width}
          height={height}
          className={`tl-svg ${drag ? "dragging" : ""}`}
          onPointerMove={onPointerMove}
          onPointerUp={onPointerUp}
          onPointerCancel={() => setDragBoth(null)}
          onPointerDown={() => p.onLinkSelect(null)}
        >
          <defs>
            <marker id="arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
              <path d="M0,0 L8,4 L0,8 z" className="arrow-head" />
            </marker>
            <marker id="arrow-sel" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
              <path d="M0,0 L8,4 L0,8 z" className="arrow-head sel" />
            </marker>
            <marker id="arrow-crit" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
              <path d="M0,0 L8,4 L0,8 z" className="arrow-head crit" />
            </marker>
            <pattern id="manual-hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
              <rect width="6" height="6" fill={p.color} opacity="0.35" />
              <line x1="0" y1="0" x2="0" y2="6" stroke={p.color} strokeWidth="2" opacity="0.6" />
            </pattern>
          </defs>

          {/* sfondo: giorni non lavorativi e righe selezionate */}
          {nonWorkingRects.map((r) => (
            <rect key={r.d} x={r.x} y={0} width={scale.pxPerDay} height={height} className="nonworking" />
          ))}
          {bottom
            .filter((c) => c.x >= xMin && c.x <= xMax && c.w >= 6)
            .map((c) => (
              <line key={`gl${c.x}`} x1={c.x} x2={c.x} y1={0} y2={height} className="gridline" />
            ))}
          {visibleRows
            .filter((r) => p.selection.has(r.task.id))
            .map((r) => (
              <rect key={`sel${r.task.id}`} x={0} y={r.index * ROW_H} width={width} height={ROW_H} className="row-sel" />
            ))}
          {todayX >= 0 && todayX <= width && <line x1={todayX} x2={todayX} y1={0} y2={height} className="today-line" />}
          {deadlineX !== null && (
            <line x1={deadlineX} x2={deadlineX} y1={0} y2={height} className="deadline-line">
              <title>Fine prevista del progetto: {fmtDate(p.deadline)}</title>
            </line>
          )}

          {/* collegamenti */}
          {/* baseline */}
          {p.baseMap &&
            visibleRows.map((r) => {
              const b = p.baseMap!.get(r.task.id);
              if (!b) return null;
              const bx1 = scale.x(b.baseline_start);
              const bx2 = scale.x(b.baseline_finish);
              const by = r.index * ROW_H + ROW_H - BL_H - 3;
              if (b.baseline_duration === 0 && r.task.task_type !== "summary") {
                const cy = by + BL_H / 2;
                return <path key={`bl${r.task.id}`} d={`M${bx1},${cy - 4} l4,4 l-4,4 l-4,-4 z`} className="baseline-ms" pointerEvents="none" />;
              }
              return (
                <rect key={`bl${r.task.id}`} x={bx1} y={by} width={Math.max(2, bx2 - bx1)} height={BL_H}
                  className={r.task.task_type === "summary" ? "baseline-bar summary" : "baseline-bar"} pointerEvents="none" />
              );
            })}

          {linkPaths.map(({ dep, d, critical }) => {
            const sel = p.selectedLink === dep.id;
            return (
              <g key={dep.id} className={`link ${sel ? "sel" : ""} ${critical ? "crit" : ""}`}>
                <path d={d} className="link-hit" onPointerDown={(e) => { e.stopPropagation(); p.onLinkSelect(dep.id); }} onDoubleClick={() => p.onLinkOpen(dep.id)} />
                <path d={d} className="link-line" markerEnd={sel ? "url(#arrow-sel)" : critical ? "url(#arrow-crit)" : "url(#arrow)"} />
              </g>
            );
          })}

          {/* barre */}
          {visibleRows.map((r) => {
            const t = r.task;
            const { x1, x2 } = geom(t);
            const y = r.index * ROW_H;
            const sel = p.selection.has(t.id);
            const warn = p.warnByTask.has(t.id);
            const crit = p.showCritical && t.is_critical;
            const isDragged = drag && drag.kind !== "link" && drag.id === t.id && drag.moved;
            const common = {
              onPointerEnter: (e: React.PointerEvent) => setHover({ id: t.id, x: e.clientX, y: e.clientY }),
              onPointerMove: (e: React.PointerEvent) => !drag && setHover({ id: t.id, x: e.clientX, y: e.clientY }),
              onPointerLeave: () => setHover(null),
              onDoubleClick: () => p.onOpen(t.id),
              onContextMenu: (e: React.MouseEvent) => {
                e.preventDefault();
                p.onContextMenu(e, t.id);
              },
            };
            let shape: JSX.Element;
            if (t.task_type === "milestone") {
              const cx = x1;
              const cy = y + BAR_Y + BAR_H / 2;
              shape = (
                <g {...common}>
                  <path
                    d={`M${cx},${cy - MS} L${cx + MS},${cy} L${cx},${cy + MS} L${cx - MS},${cy} Z`}
                    className={`milestone ${sel ? "sel" : ""} ${warn ? "warn" : ""} ${t.status === "completed" ? "done" : ""} ${crit ? "crit" : ""}`}
                    onPointerDown={(e) => onBarDown(e, t, "move")}
                  />
                  {p.showLabels && (
                    <text x={cx + MS + 4} y={cy + 4} className="bar-label">
                      {t.name} {fmtDate(t.start)}
                    </text>
                  )}
                </g>
              );
            } else if (t.task_type === "summary") {
              const sy = p.baseMap ? y + 4 : y + (ROW_H - SUM_H) / 2 - 2;
              const w = x2 - x1;
              shape = (
                <g {...common} onPointerDown={(e) => onBarDown(e, t, "move")}>
                  <rect x={x1} y={sy} width={w} height={SUM_H} className={`summary-bar ${sel ? "sel" : ""} ${crit ? "crit" : ""}`} />
                  <rect x={x1} y={sy} width={(w * t.percent_complete) / 100} height={SUM_H / 2} className="summary-progress" />
                  <path d={`M${x1},${sy} l6,0 l-6,${SUM_H + 5} z`} className="summary-cap" />
                  <path d={`M${x2},${sy} l-6,0 l6,${SUM_H + 5} z`} className="summary-cap" />
                  {p.showLabels && (
                    <text x={x2 + 8} y={y + ROW_H / 2 + 3} className="bar-label summary-label">
                      {t.name}
                    </text>
                  )}
                </g>
              );
            } else {
              const w = Math.max(2, x2 - x1);
              const manual = t.scheduling_mode === "manual";
              shape = (
                <g {...common}>
                  <rect
                    x={x1}
                    y={y + BAR_Y}
                    width={w}
                    height={BAR_H}
                    rx={3}
                    className={`task-bar ${sel ? "sel" : ""} ${warn ? "warn" : ""} ${t.status === "completed" ? "done" : ""} ${manual ? "manual" : ""}`}
                    style={{ fill: manual ? "url(#manual-hatch)" : crit ? "var(--critical)" : p.color }}
                    onPointerDown={(e) => onBarDown(e, t, "move")}
                  />
                  {t.percent_complete > 0 && (
                    <rect x={x1} y={y + BAR_Y + BAR_H / 2 - 3} width={(w * t.percent_complete) / 100} height={6} className="progress-bar" pointerEvents="none" />
                  )}
                  <rect x={x2 - 5} y={y + BAR_Y} width={8} height={BAR_H} className="resize-handle" onPointerDown={(e) => onBarDown(e, t, "resize")}>
                    <title>Trascinare per modificare la durata</title>
                  </rect>
                  {p.showLabels && (
                    <text x={x2 + 12} y={y + ROW_H / 2 + 4} className="bar-label">
                      {p.resText.get(t.id) ? `${t.name} · ${p.resText.get(t.id)}` : t.assignee ? `${t.name} · ${t.assignee}` : t.name}
                    </text>
                  )}
                </g>
              );
            }
            const hx1 = t.task_type === "milestone" ? x1 - MS - 4 : x1 - 4;
            const hx2 = t.task_type === "milestone" ? x1 + MS + 4 : x2 + 4;
            return (
              <g key={t.id} className={`bar-group ${isDragged ? "ghosted" : ""}`}>
                {shape}
                {/* maniglie per creare collegamenti */}
                <circle cx={hx1} cy={y + ROW_H / 2} r={4} className="link-handle" onPointerDown={(e) => onHandleDown(e, t, "start")}>
                  <title>Trascinare su un'altra attività per collegare dall'inizio</title>
                </circle>
                <circle cx={hx2} cy={y + ROW_H / 2} r={4} className="link-handle" onPointerDown={(e) => onHandleDown(e, t, "finish")}>
                  <title>Trascinare su un'altra attività per collegare dalla fine</title>
                </circle>
              </g>
            );
          })}

          {/* anteprima trascinamento */}
          {drag && drag.kind !== "link" && drag.moved && dragTask && (() => {
            const r = rowOf.get(drag.id)!;
            const g = geom(dragTask);
            const y = r.index * ROW_H;
            const nx1 = drag.kind === "move" ? g.x1 + drag.dx : g.x1;
            const nx2 = drag.kind === "move" ? g.x2 + drag.dx : Math.max(g.x1 + 2, g.x2 + drag.dx);
            const label =
              drag.kind === "move"
                ? `Inizio: ${fmtDate(scale.dateAt(nx1))}`
                : `Fine: ${fmtDate(toPrevDay(scale.dateAt(nx2), scale.zoom === "hour"))}`;
            return (
              <g pointerEvents="none">
                {dragTask.task_type === "milestone" ? (
                  <path d={`M${nx1},${y + ROW_H / 2 - MS} l${MS},${MS} l-${MS},${MS} l-${MS},-${MS} z`} className="ghost" />
                ) : (
                  <rect x={nx1} y={y + BAR_Y} width={Math.max(2, nx2 - nx1)} height={BAR_H} rx={3} className="ghost" />
                )}
                <text x={nx1} y={y - 2} className="drag-label">
                  {label}
                </text>
              </g>
            );
          })()}
          {drag && drag.kind === "link" && dragTask && (() => {
            const r = rowOf.get(drag.id)!;
            const g = geom(dragTask);
            const sx = drag.side === "start" ? g.x1 : g.x2;
            const sy = r.index * ROW_H + ROW_H / 2;
            const label =
              drag.targetId !== null && drag.targetSide
                ? `${drag.side === "finish" ? "F" : "S"}${drag.targetSide === "start" ? "S" : "F"}`
                : "";
            return (
              <g pointerEvents="none">
                <line x1={sx} y1={sy} x2={drag.x} y2={drag.y} className="link-preview" />
                {label && (
                  <text x={drag.x + 10} y={drag.y - 6} className="drag-label">
                    Collegamento {label}
                  </text>
                )}
              </g>
            );
          })()}
        </svg>
      </div>
      {hover && hoverTask && !drag && (
        <div
          className="gantt-tooltip"
          style={{
            left: hover.x > window.innerWidth - 400 ? hover.x - 14 : hover.x + 14,
            top: hover.y > window.innerHeight - 260 ? hover.y - 14 : hover.y + 14,
            transform: `translate(${hover.x > window.innerWidth - 400 ? "-100%" : "0"}, ${hover.y > window.innerHeight - 260 ? "-100%" : "0"})`,
          }}
        >
          <div className="tt-title">
            {hoverTask.wbs} {hoverTask.name}
          </div>
          <div>
            Inizio: <b>{fmtDateTime(hoverTask.start)}</b>
          </div>
          <div>
            Fine: <b>{fmtDateTime(hoverTask.finish)}</b>
          </div>
          <div>Durata: {fmtDuration(hoverTask.duration_minutes, p.hoursPerDay)}</div>
          <div>Avanzamento: {fmtPercent(hoverTask.percent_complete)}</div>
          <div>Stato: {TASK_STATUS[hoverTask.status]}</div>
          {hoverTask.assignee && <div>Responsabile: {hoverTask.assignee}</div>}
          {p.resText.get(hoverTask.id) && <div>Risorse: {p.resText.get(hoverTask.id)}</div>}
          {p.overMap.get(hoverTask.id)?.map((w, i) => (
            <div key={`o${i}`} className="tt-warn">
              {w}
            </div>
          ))}
          {p.predText.get(hoverTask.id) && <div>Predecessori: {p.predText.get(hoverTask.id)}</div>}
          {hoverTask.total_float !== null && (
            <div>
              Margine totale: {fmtWorkDays(hoverTask.total_float, p.hoursPerDay)}
              {hoverTask.is_critical ? " · critica" : ""}
            </div>
          )}
          {hoverTask.constraint_type !== "ASAP" && (
            <div>
              Vincolo: {CONSTRAINT[hoverTask.constraint_type].toLowerCase()} {fmtDate(hoverTask.constraint_date)}
            </div>
          )}
          {p.baseMap?.get(hoverTask.id) && (() => {
            const b = p.baseMap!.get(hoverTask.id)!;
            return (
              <div>
                Baseline: {fmtDate(b.baseline_start)} → {fmtDate(b.baseline_finish)} (fine {fmtWorkDays(b.finish_variance, p.hoursPerDay, true)})
              </div>
            );
          })()}
          {hoverTask.scheduling_mode === "manual" && <div>Pianificazione manuale</div>}
          {p.warnByTask.get(hoverTask.id)?.map((w, i) => (
            <div key={i} className="tt-warn">
              {w}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

/** La fine trascinata a mezzanotte corrisponde alla fine del giorno precedente. */
function toPrevDay(iso: string, hourZoom: boolean): string {
  return hourZoom ? iso : fmtIsoDay(addDays(parseISO(iso), -1));
}

function fmtIsoDay(d: Date): string {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const dd = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${dd}T00:00:00`;
}

/** Percorso ortogonale tra due ancore (uscita a destra dalla fine / a sinistra dall'inizio). */
export function routeLink(x1: number, y1: number, x2: number, y2: number, fromFinish: boolean, toStart: boolean): string {
  const G = 8;
  const ymid = y2 > y1 ? y2 - ROW_H / 2 : y2 + ROW_H / 2;
  if (fromFinish && toStart) {
    if (x2 - x1 >= 2 * G) return `M${x1},${y1} H${x1 + G} V${y2} H${x2}`;
    return `M${x1},${y1} H${x1 + G} V${ymid} H${x2 - G} V${y2} H${x2}`;
  }
  if (!fromFinish && toStart) {
    const xm = Math.min(x1, x2) - G;
    return `M${x1},${y1} H${xm} V${y2} H${x2}`;
  }
  if (fromFinish && !toStart) {
    const xm = Math.max(x1, x2) + G;
    return `M${x1},${y1} H${xm} V${y2} H${x2}`;
  }
  // SF: dall'inizio del predecessore alla fine del successore (entrata da destra)
  if (x1 - G >= x2 + G) return `M${x1},${y1} H${x1 - G} V${y2} H${x2}`;
  return `M${x1},${y1} H${x1 - G} V${ymid} H${x2 + G} V${y2} H${x2}`;
}

