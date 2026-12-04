import { useState } from "react";
import { Modal } from "../../components/Modal";
import { useToast } from "../../components/Toast";
import { useCalendars, useProjects, useSaveProject } from "../../api/hooks";
import type { Priority, Project, ProjectInput, ProjectStatus, ProjectType, ScheduleFrom } from "../../api/types";
import { PRIORITY, PROJECT_STATUS, PROJECT_TYPE } from "../../lib/labels";
import { parseItNumber } from "../../lib/format";
import { format } from "date-fns";

interface Props {
  project?: Project | null;
  onClose: () => void;
  onSaved?: (p: Project) => void;
}

const COLORS = ["#2563eb", "#0891b2", "#059669", "#65a30d", "#ca8a04", "#ea580c", "#dc2626", "#db2777", "#7c3aed", "#475569"];

export function ProjectForm({ project, onClose, onSaved }: Props) {
  const isNew = !project;
  const toast = useToast();
  const calendars = useCalendars();
  const templates = useProjects({ templates: true });
  const allProjects = useProjects({});
  const save = useSaveProject();

  const [f, setF] = useState(() => ({
    code: project?.code ?? "",
    name: project?.name ?? "",
    client: project?.client ?? "",
    manager: project?.manager ?? "",
    description: project?.description ?? "",
    notes: project?.notes ?? "",
    project_type: (project?.project_type ?? "project") as ProjectType,
    status: (project?.status ?? "draft") as ProjectStatus,
    priority: (project?.priority ?? "normal") as Priority,
    planned_start: project?.planned_start ?? format(new Date(), "yyyy-MM-dd"),
    planned_finish: project?.planned_finish ?? "",
    actual_start: project?.actual_start ?? "",
    actual_finish: project?.actual_finish ?? "",
    budget: project?.budget != null ? String(project.budget).replace(".", ",") : "",
    color: project?.color ?? COLORS[0],
    calendar_id: project?.calendar_id ? String(project.calendar_id) : "",
    parent_project_id: project?.parent_project_id ? String(project.parent_project_id) : "",
    template_id: "",
    schedule_from: (project?.schedule_from ?? "start") as ScheduleFrom,
  }));
  const set = <K extends keyof typeof f>(k: K, v: (typeof f)[K]) => setF((s) => ({ ...s, [k]: v }));

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    const budget = f.budget.trim() ? parseItNumber(f.budget) : null;
    if (f.budget.trim() && budget === null) {
      toast.show("Budget non valido", "error");
      return;
    }
    const data: ProjectInput = {
      code: f.code.trim(),
      name: f.name.trim(),
      client: f.client,
      manager: f.manager,
      description: f.description,
      notes: f.notes,
      project_type: f.project_type,
      status: f.status,
      priority: f.priority,
      planned_start: f.planned_start,
      planned_finish: f.planned_finish || null,
      actual_start: f.actual_start || null,
      actual_finish: f.actual_finish || null,
      budget,
      color: f.color,
      parent_project_id: f.parent_project_id ? Number(f.parent_project_id) : null,
      schedule_from: f.schedule_from,
    };
    if (f.schedule_from === "finish" && !f.planned_finish) {
      toast.show("La pianificazione a ritroso richiede la data di fine prevista (consegna)", "error");
      return;
    }
    if (f.calendar_id) data.calendar_id = Number(f.calendar_id);
    if (isNew && f.template_id) data.template_id = Number(f.template_id);
    try {
      const p = await save.mutateAsync({ id: project?.id, data });
      toast.show(isNew ? `Progetto ${p.code} creato` : "Modifiche salvate", "success");
      onSaved?.(p);
      onClose();
    } catch (err) {
      toast.error(err);
    }
  };

  return (
    <Modal
      title={isNew ? "Nuovo progetto / commessa" : `Scheda ${project!.code}`}
      onClose={onClose}
      width={720}
      footer={
        <>
          <button className="btn" type="button" onClick={onClose}>
            Annulla
          </button>
          <button className="btn btn-primary" type="submit" form="project-form" disabled={save.isPending}>
            {isNew ? "Crea" : "Salva"}
          </button>
        </>
      }
    >
      <form id="project-form" className="form-grid" onSubmit={submit}>
        <label className="field">
          <span>Codice *</span>
          <input required maxLength={50} value={f.code} onChange={(e) => set("code", e.target.value)} />
        </label>
        <label className="field span-2">
          <span>Nome *</span>
          <input required maxLength={200} value={f.name} onChange={(e) => set("name", e.target.value)} />
        </label>
        <label className="field">
          <span>Tipologia</span>
          <select value={f.project_type} onChange={(e) => set("project_type", e.target.value as ProjectType)}>
            {Object.entries(PROJECT_TYPE).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
        </label>
        <label className="field">
          <span>Stato</span>
          <select value={f.status} onChange={(e) => set("status", e.target.value as ProjectStatus)}>
            {Object.entries(PROJECT_STATUS).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
        </label>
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
          <span>Cliente</span>
          <input maxLength={200} value={f.client} onChange={(e) => set("client", e.target.value)} />
        </label>
        <label className="field">
          <span>Responsabile</span>
          <input maxLength={150} value={f.manager} onChange={(e) => set("manager", e.target.value)} />
        </label>
        <label className="field">
          <span>Budget (EUR)</span>
          <input inputMode="decimal" value={f.budget} placeholder="es. 12.500,00" onChange={(e) => set("budget", e.target.value)} />
        </label>
        <label className="field">
          <span>Inizio previsto *</span>
          <input type="date" required value={f.planned_start} onChange={(e) => set("planned_start", e.target.value)} />
        </label>
        <label className="field">
          <span>Fine prevista (consegna)</span>
          <input type="date" value={f.planned_finish} onChange={(e) => set("planned_finish", e.target.value)} />
        </label>
        <label className="field">
          <span>Pianifica da</span>
          <select value={f.schedule_from} onChange={(e) => set("schedule_from", e.target.value as ScheduleFrom)}
            title="In avanti: le attività partono il prima possibile dall'inizio. A ritroso: terminano il più tardi possibile entro la consegna.">
            <option value="start">Data di inizio (in avanti)</option>
            <option value="finish">Data di consegna (a ritroso)</option>
          </select>
        </label>
        <label className="field">
          <span>Calendario</span>
          <select value={f.calendar_id} onChange={(e) => set("calendar_id", e.target.value)}>
            {!f.calendar_id && <option value="">Predefinito</option>}
            {calendars.data?.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
                {c.is_default ? " (predefinito)" : ""}
              </option>
            ))}
          </select>
        </label>
        <label className="field">
          <span>Inizio effettivo</span>
          <input type="date" value={f.actual_start} onChange={(e) => set("actual_start", e.target.value)} />
        </label>
        <label className="field">
          <span>Fine effettiva</span>
          <input type="date" value={f.actual_finish} onChange={(e) => set("actual_finish", e.target.value)} />
        </label>
        <label className="field">
          <span>Progetto principale</span>
          <select value={f.parent_project_id} onChange={(e) => set("parent_project_id", e.target.value)}>
            <option value="">— nessuno —</option>
            {allProjects.data
              ?.filter((p) => p.id !== project?.id)
              .map((p) => (
                <option key={p.id} value={p.id}>
                  {p.code} – {p.name}
                </option>
              ))}
          </select>
        </label>
        {isNew && (
          <label className="field span-2">
            <span>Crea da modello</span>
            <select value={f.template_id} onChange={(e) => set("template_id", e.target.value)}>
              <option value="">— progetto vuoto —</option>
              {templates.data?.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.code} – {t.name} ({t.task_count} attività)
                </option>
              ))}
            </select>
          </label>
        )}
        <div className="field">
          <span>Colore</span>
          <div className="color-row">
            {COLORS.map((c) => (
              <button
                type="button"
                key={c}
                className={`swatch ${f.color === c ? "sel" : ""}`}
                style={{ background: c }}
                onClick={() => set("color", c)}
                aria-label={`Colore ${c}`}
              />
            ))}
            <input type="color" value={f.color} onChange={(e) => set("color", e.target.value)} title="Colore personalizzato" />
          </div>
        </div>
        <label className="field span-3">
          <span>Descrizione</span>
          <textarea rows={2} value={f.description} onChange={(e) => set("description", e.target.value)} />
        </label>
        <label className="field span-3">
          <span>Note</span>
          <textarea rows={2} value={f.notes} onChange={(e) => set("notes", e.target.value)} />
        </label>
      </form>
    </Modal>
  );
}
