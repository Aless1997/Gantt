import { useMemo, useState } from "react";
import { Plus, Trash2 } from "lucide-react";
import { Modal } from "../../components/Modal";
import { useToast } from "../../components/Toast";
import { api } from "../../api/client";
import { useCalendars } from "../../api/hooks";
import type { ConstraintType, DepType, Priority, Schedule, SchedulingMode, Task, TaskStatus, TaskUpdate } from "../../api/types";
import { fmtDuration, fmtLag, fmtWorkDays, parseDurationEx } from "../../lib/duration";
import { fmtDateTime, parseItNumber, toDateTimeInput } from "../../lib/format";
import { CONSTRAINT, DATED_CONSTRAINTS, DEP_TYPE, PRIORITY, SCHED_MODE, TASK_STATUS } from "../../lib/labels";
import { AssignmentsEditor, rowsFromAssignments, rowsToItems, type AsgRow } from "./AssignmentsEditor";

interface Props {
  task: Task;
  schedule: Schedule;
  run: (fn: () => Promise<Schedule>, msg?: string) => Promise<boolean>;
  initialTab?: "gen" | "res";
  onClose: () => void;
}

interface PredRow {
  predecessor_id: number | "";
  dep_type: DepType;
  lag: string;
}

export function TaskDialog({ task, schedule, run, initialTab = "gen", onClose }: Props) {
  const toast = useToast();
  const calendars = useCalendars();
  const hpd = schedule.hours_per_day;
  const isSummary = task.task_type === "summary";
  const [tab, setTab] = useState<"gen" | "pred" | "res" | "note">(initialTab);
  const savedAsg = useMemo(() => schedule.assignments.filter((a) => a.task_id === task.id), [schedule.assignments, task.id]);
  const [asgRows, setAsgRows] = useState<AsgRow[]>(() => rowsFromAssignments(savedAsg));
  const [asgDirty, setAsgDirty] = useState(false);
  const [f, setF] = useState(() => ({
    name: task.name,
    is_milestone: task.is_milestone,
    scheduling_mode: task.scheduling_mode,
    duration: fmtDuration(task.duration_minutes, hpd, task.duration_elapsed),
    start: toDateTimeInput(task.start),
    finish: toDateTimeInput(task.finish),
    constraint_type: task.constraint_type,
    constraint_date: toDateTimeInput(task.constraint_date),
    percent: String(task.percent_complete),
    status: task.status,
    priority: task.priority,
    assignee: task.assignee ?? "",
    work_hours: task.work_hours != null ? String(task.work_hours).replace(".", ",") : "",
    actual_start: toDateTimeInput(task.actual_start),
    actual_finish: toDateTimeInput(task.actual_finish),
    calendar_id: task.calendar_id ? String(task.calendar_id) : "",
    description: task.description ?? "",
    notes: task.notes ?? "",
  }));
  const set = <K extends keyof typeof f>(k: K, v: (typeof f)[K]) => setF((s) => ({ ...s, [k]: v }));

  const initialPreds = useMemo<PredRow[]>(
    () =>
      schedule.dependencies
        .filter((d) => d.successor_id === task.id)
        .map((d) => ({ predecessor_id: d.predecessor_id, dep_type: d.dep_type, lag: fmtLag(d.lag_minutes, hpd, d.lag_elapsed) })),
    [schedule.dependencies, task.id, hpd],
  );
  const [preds, setPreds] = useState<PredRow[]>(initialPreds);
  const successors = schedule.dependencies.filter((d) => d.predecessor_id === task.id);
  const taskById = useMemo(() => new Map(schedule.tasks.map((t) => [t.id, t])), [schedule.tasks]);
  const candidates = schedule.tasks.filter((t) => t.id !== task.id);

  const buildUpdate = (): TaskUpdate | string => {
    const u: TaskUpdate = {};
    if (f.name.trim() !== task.name) u.name = f.name.trim();
    if (!f.name.trim()) return "Il nome è obbligatorio";
    if ((f.description || null) !== (task.description || null)) u.description = f.description || null;
    if ((f.notes || null) !== (task.notes || null)) u.notes = f.notes || null;
    if (f.priority !== task.priority) u.priority = f.priority;
    if ((f.assignee.trim() || null) !== (task.assignee || null)) u.assignee = f.assignee.trim() || null;
    const wh = f.work_hours.trim() ? parseItNumber(f.work_hours) : null;
    if (f.work_hours.trim() && (wh === null || wh < 0)) return "Ore stimate non valide";
    if (wh !== task.work_hours) u.work_hours = wh;
    if (isSummary) return u;

    if (f.is_milestone !== task.is_milestone) u.is_milestone = f.is_milestone;
    if (f.scheduling_mode !== task.scheduling_mode) u.scheduling_mode = f.scheduling_mode;
    const cal = f.calendar_id ? Number(f.calendar_id) : null;
    if (cal !== task.calendar_id) u.calendar_id = cal;
    if (!f.is_milestone) {
      const dur = parseDurationEx(f.duration, hpd);
      if (dur === null || dur.minutes < 0) return "Durata non valida (es. 3, 2,5g, 4h, 2gt)";
      if (dur.minutes !== task.duration_minutes || dur.elapsed !== task.duration_elapsed) u.duration_minutes = dur.minutes;
      if (dur.elapsed !== task.duration_elapsed) u.duration_elapsed = dur.elapsed;
    }
    if (f.start !== toDateTimeInput(task.start)) u.start = `${f.start}:00`;
    if (!f.is_milestone && f.finish !== toDateTimeInput(task.finish) && u.duration_minutes === undefined) u.finish = `${f.finish}:00`;
    const dated = DATED_CONSTRAINTS.includes(f.constraint_type);
    if (f.constraint_type !== task.constraint_type) {
      u.constraint_type = f.constraint_type;
      if (dated) {
        if (!f.constraint_date) return "Indicare la data del vincolo";
        u.constraint_date = `${f.constraint_date}:00`;
      }
    } else if (dated && f.constraint_date !== toDateTimeInput(task.constraint_date) && u.start === undefined) {
      if (!f.constraint_date) return "Indicare la data del vincolo";
      u.constraint_date = `${f.constraint_date}:00`;
    }
    const pct = parseItNumber(f.percent);
    if (pct === null || pct < 0 || pct > 100) return "Percentuale non valida";
    if (f.status !== task.status) u.status = f.status;
    if (pct !== task.percent_complete) u.percent_complete = pct;
    if (f.actual_start !== toDateTimeInput(task.actual_start)) u.actual_start = f.actual_start ? `${f.actual_start}:00` : null;
    if (f.actual_finish !== toDateTimeInput(task.actual_finish)) u.actual_finish = f.actual_finish ? `${f.actual_finish}:00` : null;
    return u;
  };

  const predsChanged = () =>
    JSON.stringify(preds.map((p) => [p.predecessor_id, p.dep_type, parseDurationEx(p.lag || "0", hpd)])) !==
    JSON.stringify(initialPreds.map((p) => [p.predecessor_id, p.dep_type, parseDurationEx(p.lag || "0", hpd)]));

  const save = async () => {
    const u = buildUpdate();
    if (typeof u === "string") {
      toast.show(u, "error");
      return;
    }
    let items: { predecessor_id: number; dep_type: DepType; lag_minutes: number; lag_elapsed: boolean }[] | null = null;
    if (predsChanged()) {
      items = [];
      for (const p of preds) {
        if (p.predecessor_id === "") continue;
        const lag = p.lag.trim() ? parseDurationEx(p.lag, hpd) : { minutes: 0, elapsed: false };
        if (lag === null) {
          toast.show(`Ritardo non valido: «${p.lag}»`, "error");
          return;
        }
        items.push({ predecessor_id: p.predecessor_id, dep_type: p.dep_type, lag_minutes: lag.minutes, lag_elapsed: lag.elapsed });
      }
    }
    if (Object.keys(u).length > 0) {
      const ok = await run(() => api.patch<Schedule>(`/api/tasks/${task.id}`, u));
      if (!ok) return;
    }
    if (items) {
      const ok = await run(() => api.put<Schedule>(`/api/tasks/${task.id}/predecessors`, { items }));
      if (!ok) return;
    }
    if (asgDirty) {
      const asg = rowsToItems(asgRows);
      if (typeof asg === "string") {
        toast.show(asg, "error");
        return;
      }
      const ok = await run(() => api.put<Schedule>(`/api/tasks/${task.id}/assignments`, { items: asg }), "Risorse aggiornate");
      if (!ok) return;
    }
    onClose();
  };

  return (
    <Modal
      title={`${task.wbs} – ${task.name}`}
      onClose={onClose}
      width={720}
      footer={
        <>
          <span className="muted small">
            Calcolato: {fmtDateTime(task.start)} → {fmtDateTime(task.finish)}
          </span>
          <div className="spacer" />
          <button className="btn" onClick={onClose}>
            Annulla
          </button>
          <button className="btn btn-primary" onClick={save}>
            Salva
          </button>
        </>
      }
    >
      <div className="tabs small-tabs">
        <button className={`tab ${tab === "gen" ? "active" : ""}`} onClick={() => setTab("gen")}>
          Generale
        </button>
        <button className={`tab ${tab === "pred" ? "active" : ""}`} onClick={() => setTab("pred")}>
          Predecessori e successori
        </button>
        <button className={`tab ${tab === "res" ? "active" : ""}`} onClick={() => setTab("res")}>
          Risorse{savedAsg.length ? ` (${savedAsg.length})` : ""}
        </button>
        <button className={`tab ${tab === "note" ? "active" : ""}`} onClick={() => setTab("note")}>
          Descrizione e note
        </button>
      </div>

      {tab === "gen" && (
        <div className="form-grid">
          <label className="field span-3">
            <span>Nome</span>
            <input value={f.name} onChange={(e) => set("name", e.target.value)} />
          </label>
          {isSummary && (
            <p className="muted span-3">
              Attività riepilogativa: inizio, fine, durata, stato e avanzamento sono calcolati dalle sottoattività (avanzamento
              ponderato sulla durata).
            </p>
          )}
          {!isSummary && (
            <>
              <label className="field">
                <span>Pianificazione</span>
                <select value={f.scheduling_mode} onChange={(e) => set("scheduling_mode", e.target.value as SchedulingMode)}>
                  {Object.entries(SCHED_MODE).map(([k, v]) => (
                    <option key={k} value={k}>
                      {v}
                    </option>
                  ))}
                </select>
              </label>
              <label className="field checkbox-field">
                <input type="checkbox" checked={f.is_milestone} onChange={(e) => set("is_milestone", e.target.checked)} />
                <span>Milestone (durata zero)</span>
              </label>
              <label className="field">
                <span>Durata</span>
                <input value={f.is_milestone ? "0 g" : f.duration} disabled={f.is_milestone} onChange={(e) => set("duration", e.target.value)} placeholder="es. 3, 2,5g, 4h, 2gt" title="g = giorni lavorativi, gt = giorni trascorsi (24 h, weekend compresi)" />
              </label>
              <label className="field">
                <span>Inizio</span>
                <input type="datetime-local" value={f.start} onChange={(e) => set("start", e.target.value)} />
              </label>
              <label className="field">
                <span>Fine</span>
                <input type="datetime-local" value={f.finish} disabled={f.is_milestone} onChange={(e) => set("finish", e.target.value)} />
              </label>
              <label className="field">
                <span>Calendario</span>
                <select value={f.calendar_id} onChange={(e) => set("calendar_id", e.target.value)}>
                  <option value="">Del progetto</option>
                  {calendars.data?.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                </select>
              </label>
              <label className="field">
                <span>Vincolo</span>
                <select value={f.constraint_type} onChange={(e) => set("constraint_type", e.target.value as ConstraintType)}>
                  {Object.entries(CONSTRAINT).map(([k, v]) => (
                    <option key={k} value={k}>
                      {v}
                    </option>
                  ))}
                </select>
              </label>
              <label className="field">
                <span>Data vincolo</span>
                <input type="datetime-local" value={f.constraint_date} disabled={!DATED_CONSTRAINTS.includes(f.constraint_type)} onChange={(e) => set("constraint_date", e.target.value)} />
              </label>
              <div className="field muted small">
                <span>&nbsp;</span>
                {f.scheduling_mode === "auto"
                  ? schedule.project.schedule_from === "finish"
                    ? "Modificare l'inizio imposta il vincolo «Non iniziare dopo»."
                    : "Modificare l'inizio imposta il vincolo «Non iniziare prima di»."
                  : "Le attività manuali non vengono spostate dal ricalcolo."}
              </div>
              <label className="field">
                <span>% completamento</span>
                <input value={f.percent} onChange={(e) => set("percent", e.target.value)} />
              </label>
              <label className="field">
                <span>Stato</span>
                <select value={f.status} onChange={(e) => set("status", e.target.value as TaskStatus)}>
                  {Object.entries(TASK_STATUS).map(([k, v]) => (
                    <option key={k} value={k}>
                      {v}
                    </option>
                  ))}
                </select>
              </label>
              <div />
              <label className="field">
                <span>Inizio effettivo</span>
                <input type="datetime-local" value={f.actual_start} onChange={(e) => set("actual_start", e.target.value)} />
              </label>
              <label className="field">
                <span>Fine effettiva</span>
                <input type="datetime-local" value={f.actual_finish} onChange={(e) => set("actual_finish", e.target.value)} />
              </label>
              <div />
            </>
          )}
          <label className="field">
            <span>Priorità</span>
            <select value={f.priority} onChange={(e) => set("priority", e.target.value as Priority)}>
              {Object.entries(PRIORITY).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            <span>Responsabile</span>
            <input value={f.assignee} onChange={(e) => set("assignee", e.target.value)} />
          </label>
          <label className="field">
            <span>Ore di lavoro stimate</span>
            <input value={f.work_hours} onChange={(e) => set("work_hours", e.target.value)} />
          </label>
          <div className="cpm-box span-3">
            <div>
              <span className="muted">Al più presto</span> {fmtDateTime(task.early_start)} → {fmtDateTime(task.early_finish)}
            </div>
            <div>
              <span className="muted">Al più tardi</span> {fmtDateTime(task.late_start)} → {fmtDateTime(task.late_finish)}
            </div>
            <div>
              <span className="muted">Margine totale</span>{" "}
              <b className={task.total_float !== null && task.total_float < 0 ? "late" : ""}>{fmtWorkDays(task.total_float, hpd)}</b>
              {task.is_critical && <span className="badge crit-badge">Critica</span>}
            </div>
          </div>
        </div>
      )}

      {tab === "pred" && (
        <div>
          <h3 className="section-title">Predecessori</h3>
          <table className="data-table compact">
            <thead>
              <tr>
                <th>Attività</th>
                <th style={{ width: 170 }}>Tipo</th>
                <th style={{ width: 110 }}>Ritardo (+) / anticipo (−)</th>
                <th style={{ width: 36 }} />
              </tr>
            </thead>
            <tbody>
              {preds.map((p, i) => (
                <tr key={i}>
                  <td>
                    <select
                      value={p.predecessor_id}
                      onChange={(e) => setPreds(preds.map((x, j) => (j === i ? { ...x, predecessor_id: e.target.value ? Number(e.target.value) : "" } : x)))}
                    >
                      <option value="">— selezionare —</option>
                      {candidates.map((t) => (
                        <option key={t.id} value={t.id}>
                          {t.wbs} {t.name}
                        </option>
                      ))}
                    </select>
                  </td>
                  <td>
                    <select value={p.dep_type} onChange={(e) => setPreds(preds.map((x, j) => (j === i ? { ...x, dep_type: e.target.value as DepType } : x)))}>
                      {Object.entries(DEP_TYPE).map(([k, v]) => (
                        <option key={k} value={k}>
                          {v}
                        </option>
                      ))}
                    </select>
                  </td>
                  <td>
                    <input value={p.lag} placeholder="0" onChange={(e) => setPreds(preds.map((x, j) => (j === i ? { ...x, lag: e.target.value } : x)))} />
                  </td>
                  <td>
                    <button className="icon-btn danger" title="Rimuovi" onClick={() => setPreds(preds.filter((_, j) => j !== i))}>
                      <Trash2 size={14} />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <button className="btn btn-ghost" onClick={() => setPreds([...preds, { predecessor_id: "", dep_type: "FS", lag: "" }])}>
            <Plus size={14} /> Aggiungi predecessore
          </button>
          <p className="muted small">
            Ritardo in giorni lavorativi (es. 2, -1, 4h) oppure trascorsi, weekend compresi (es. 3gt, 12ht). I cicli vengono rifiutati.
          </p>
          <h3 className="section-title">Successori</h3>
          {successors.length === 0 ? (
            <p className="muted">Nessun successore.</p>
          ) : (
            <ul className="plain-list">
              {successors.map((d) => {
                const s = taskById.get(d.successor_id);
                return (
                  <li key={d.id}>
                    {s?.wbs} {s?.name} — {d.dep_type} {fmtLag(d.lag_minutes, hpd, d.lag_elapsed)}
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      )}

      {tab === "res" && (
        <AssignmentsEditor
          task={task}
          saved={savedAsg}
          rows={asgRows}
          setRows={(r) => {
            setAsgRows(r);
            setAsgDirty(true);
          }}
        />
      )}

      {tab === "note" && (
        <div>
          <label className="field">
            <span>Descrizione</span>
            <textarea rows={4} value={f.description} onChange={(e) => set("description", e.target.value)} />
          </label>
          <label className="field">
            <span>Note</span>
            <textarea rows={6} value={f.notes} onChange={(e) => set("notes", e.target.value)} />
          </label>
        </div>
      )}
    </Modal>
  );
}
