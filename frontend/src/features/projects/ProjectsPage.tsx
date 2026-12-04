import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Archive, ArchiveRestore, Copy, FileStack, GanttChartSquare, Pencil, Plus, Search, Trash2 } from "lucide-react";
import { useClients, useInvalidateProjects, useProjects, type ProjectFilters } from "../../api/hooks";
import { api } from "../../api/client";
import type { Project } from "../../api/types";
import { ConfirmDialog, Modal } from "../../components/Modal";
import { useToast } from "../../components/Toast";
import { fmtCurrency, fmtDate, fmtPercent } from "../../lib/format";
import { PRIORITY, PROJECT_STATUS, PROJECT_TYPE } from "../../lib/labels";
import { ProjectForm } from "./ProjectForm";
import { rememberProject } from "../../components/Layout";

type View = "active" | "archived" | "templates";
type SortKey = "code" | "name" | "client" | "status" | "priority" | "planned_start" | "scheduled_finish" | "percent_complete";

const PRIORITY_ORDER = { low: 0, normal: 1, high: 2, urgent: 3 } as const;
const FILTER_KEY = "planner.projectFilters";

interface StoredFilters {
  view: View;
  q: string;
  status: string;
  priority: string;
  type: string;
  client: string;
  from: string;
  to: string;
  sort: SortKey;
  dir: 1 | -1;
}

const DEFAULT_FILTERS: StoredFilters = {
  view: "active", q: "", status: "", priority: "", type: "", client: "", from: "", to: "", sort: "code", dir: 1,
};

function loadFilters(): StoredFilters {
  try {
    const raw = localStorage.getItem(FILTER_KEY);
    return raw ? { ...DEFAULT_FILTERS, ...JSON.parse(raw) } : DEFAULT_FILTERS;
  } catch {
    return DEFAULT_FILTERS;
  }
}

export function ProjectsPage() {
  const navigate = useNavigate();
  const toast = useToast();
  const invalidate = useInvalidateProjects();
  const [flt, setFlt] = useState<StoredFilters>(loadFilters);
  const [editing, setEditing] = useState<Project | null | "new">(null);
  const [duplicating, setDuplicating] = useState<{ p: Project; asTemplate: boolean } | null>(null);
  const [deleting, setDeleting] = useState<Project | null>(null);
  const [archiving, setArchiving] = useState<Project | null>(null);

  useEffect(() => {
    try {
      localStorage.setItem(FILTER_KEY, JSON.stringify(flt));
    } catch {
      /* ignora */
    }
  }, [flt]);

  const filters: ProjectFilters = {
    q: flt.q || undefined,
    status: flt.status ? [flt.status] : undefined,
    priority: flt.priority ? [flt.priority] : undefined,
    project_type: flt.type ? [flt.type] : undefined,
    client: flt.client || undefined,
    period_from: flt.from || undefined,
    period_to: flt.to || undefined,
    archived: flt.view === "archived",
    templates: flt.view === "templates",
  };
  const projects = useProjects(filters);
  const clients = useClients();

  const rows = useMemo(() => {
    const list = [...(projects.data ?? [])];
    const k = flt.sort;
    list.sort((a, b) => {
      let va: string | number = "";
      let vb: string | number = "";
      if (k === "priority") {
        va = PRIORITY_ORDER[a.priority];
        vb = PRIORITY_ORDER[b.priority];
      } else if (k === "percent_complete") {
        va = a.percent_complete;
        vb = b.percent_complete;
      } else {
        va = ((a[k] as string | null) ?? "").toString().toLowerCase();
        vb = ((b[k] as string | null) ?? "").toString().toLowerCase();
      }
      return va < vb ? -flt.dir : va > vb ? flt.dir : 0;
    });
    return list;
  }, [projects.data, flt.sort, flt.dir]);

  const setF = (patch: Partial<StoredFilters>) => setFlt((s) => ({ ...s, ...patch }));
  const sortBy = (k: SortKey) => setF({ sort: k, dir: flt.sort === k ? (flt.dir === 1 ? -1 : 1) : 1 });
  const hasFilters = flt.q || flt.status || flt.priority || flt.type || flt.client || flt.from || flt.to;

  const openGantt = (p: Project) => {
    rememberProject(p.id);
    navigate(`/progetti/${p.id}/gantt`);
  };

  const act = async (fn: () => Promise<unknown>, msg: string) => {
    try {
      await fn();
      invalidate();
      toast.show(msg, "success");
    } catch (e) {
      toast.error(e);
    }
  };

  const Th = ({ k, children, className }: { k: SortKey; children: React.ReactNode; className?: string }) => (
    <th className={`sortable ${className ?? ""}`} onClick={() => sortBy(k)} aria-sort={flt.sort === k ? (flt.dir === 1 ? "ascending" : "descending") : "none"}>
      {children}
      {flt.sort === k && <span className="sort-ind">{flt.dir === 1 ? "▲" : "▼"}</span>}
    </th>
  );

  return (
    <div className="page">
      <header className="page-header">
        <h1>Progetti e commesse</h1>
        <div className="tabs" role="tablist">
          {(["active", "archived", "templates"] as View[]).map((v) => (
            <button key={v} role="tab" aria-selected={flt.view === v} className={`tab ${flt.view === v ? "active" : ""}`} onClick={() => setF({ view: v })}>
              {v === "active" ? "Attivi" : v === "archived" ? "Archiviati" : "Modelli"}
            </button>
          ))}
        </div>
        <div className="spacer" />
        <button className="btn btn-primary" onClick={() => setEditing("new")}>
          <Plus size={15} /> Nuovo progetto
        </button>
      </header>

      <div className="filters">
        <div className="search">
          <Search size={14} />
          <input placeholder="Cerca per codice o nome" value={flt.q} onChange={(e) => setF({ q: e.target.value })} />
        </div>
        <select value={flt.status} onChange={(e) => setF({ status: e.target.value })} aria-label="Filtro stato">
          <option value="">Tutti gli stati</option>
          {Object.entries(PROJECT_STATUS).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </select>
        <select value={flt.priority} onChange={(e) => setF({ priority: e.target.value })} aria-label="Filtro priorità">
          <option value="">Tutte le priorità</option>
          {Object.entries(PRIORITY).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </select>
        <select value={flt.type} onChange={(e) => setF({ type: e.target.value })} aria-label="Filtro tipologia">
          <option value="">Tutte le tipologie</option>
          {Object.entries(PROJECT_TYPE).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </select>
        <select value={flt.client} onChange={(e) => setF({ client: e.target.value })} aria-label="Filtro cliente">
          <option value="">Tutti i clienti</option>
          {clients.data?.map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </select>
        <label className="inline-field">
          Periodo dal
          <input type="date" value={flt.from} onChange={(e) => setF({ from: e.target.value })} />
        </label>
        <label className="inline-field">
          al
          <input type="date" value={flt.to} onChange={(e) => setF({ to: e.target.value })} />
        </label>
        {hasFilters && (
          <button className="btn btn-ghost" onClick={() => setF({ q: "", status: "", priority: "", type: "", client: "", from: "", to: "" })}>
            Azzera filtri
          </button>
        )}
      </div>

      <div className="table-wrap">
        {projects.isLoading ? (
          <div className="empty">Caricamento…</div>
        ) : projects.isError ? (
          <div className="empty error">{(projects.error as Error).message}</div>
        ) : rows.length === 0 ? (
          <div className="empty">
            {hasFilters ? (
              "Nessun progetto corrisponde ai filtri."
            ) : flt.view === "templates" ? (
              <>Nessun modello. Per creare un modello usare «Salva come modello» su un progetto esistente.</>
            ) : flt.view === "archived" ? (
              "Nessun progetto archiviato."
            ) : (
              <>
                <p>Nessun progetto. Creare il primo progetto o commessa per iniziare la pianificazione.</p>
                <button className="btn btn-primary" onClick={() => setEditing("new")}>
                  <Plus size={15} /> Nuovo progetto
                </button>
              </>
            )}
          </div>
        ) : (
          <table className="data-table">
            <thead>
              <tr>
                <th style={{ width: 8 }} />
                <Th k="code">Codice</Th>
                <Th k="name">Nome</Th>
                <Th k="client">Cliente</Th>
                <th>Tipologia</th>
                <Th k="status">Stato</Th>
                <Th k="priority">Priorità</Th>
                <Th k="planned_start">Inizio</Th>
                <Th k="scheduled_finish">Fine calcolata</Th>
                <th>Fine prevista</th>
                <Th k="percent_complete" className="num">Avanz.</Th>
                <th className="num">Attività</th>
                <th className="num">Budget</th>
                <th className="actions-col">Azioni</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((p) => (
                <tr key={p.id} onDoubleClick={() => openGantt(p)}>
                  <td>
                    <span className="color-dot" style={{ background: p.color }} />
                  </td>
                  <td className="mono">{p.code}</td>
                  <td>
                    <button className="link" onClick={() => openGantt(p)} title="Apri il Gantt">
                      {p.name}
                    </button>
                  </td>
                  <td>{p.client}</td>
                  <td>{PROJECT_TYPE[p.project_type]}</td>
                  <td>
                    <span className={`badge st-${p.status}`}>{PROJECT_STATUS[p.status]}</span>
                  </td>
                  <td>
                    <span className={`prio prio-${p.priority}`}>{PRIORITY[p.priority]}</span>
                  </td>
                  <td>{fmtDate(p.scheduled_start ?? p.planned_start)}</td>
                  <td className={p.late ? "late" : ""} title={p.late ? "La fine calcolata supera la fine prevista" : undefined}>
                    {fmtDate(p.scheduled_finish)}
                  </td>
                  <td>{fmtDate(p.planned_finish)}</td>
                  <td className="num">
                    <div className="mini-progress" title={fmtPercent(p.percent_complete)}>
                      <div style={{ width: `${p.percent_complete}%` }} />
                    </div>
                    {fmtPercent(p.percent_complete)}
                  </td>
                  <td className="num">{p.task_count}</td>
                  <td className="num">{fmtCurrency(p.budget)}</td>
                  <td className="actions-col">
                    <button className="icon-btn" title="Apri Gantt" onClick={() => openGantt(p)}>
                      <GanttChartSquare size={15} />
                    </button>
                    <button className="icon-btn" title="Modifica scheda" onClick={() => setEditing(p)}>
                      <Pencil size={15} />
                    </button>
                    <button className="icon-btn" title="Duplica" onClick={() => setDuplicating({ p, asTemplate: false })}>
                      <Copy size={15} />
                    </button>
                    {!p.is_template && (
                      <button className="icon-btn" title="Salva come modello" onClick={() => setDuplicating({ p, asTemplate: true })}>
                        <FileStack size={15} />
                      </button>
                    )}
                    {flt.view === "active" && (
                      <button className="icon-btn" title="Archivia" onClick={() => setArchiving(p)}>
                        <Archive size={15} />
                      </button>
                    )}
                    {flt.view === "archived" && (
                      <button className="icon-btn" title="Ripristina" onClick={() => act(() => api.post(`/api/projects/${p.id}/restore`), "Progetto ripristinato")}>
                        <ArchiveRestore size={15} />
                      </button>
                    )}
                    {(flt.view === "archived" || flt.view === "templates") && (
                      <button className="icon-btn danger" title="Elimina definitivamente" onClick={() => setDeleting(p)}>
                        <Trash2 size={15} />
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
      <div className="page-footer">{rows.length} elementi</div>

      {editing && <ProjectForm project={editing === "new" ? null : editing} onClose={() => setEditing(null)} />}
      {duplicating && <DuplicateDialog {...duplicating} onClose={() => setDuplicating(null)} />}
      {archiving && (
        <ConfirmDialog
          title="Archivia progetto"
          message={
            <>
              Archiviare <b>{archiving.code} – {archiving.name}</b>? Il progetto non comparirà più tra gli attivi ma resterà
              consultabile e ripristinabile dalla scheda «Archiviati».
            </>
          }
          confirmLabel="Archivia"
          onCancel={() => setArchiving(null)}
          onConfirm={async () => {
            await act(() => api.post(`/api/projects/${archiving.id}/archive`), "Progetto archiviato");
            setArchiving(null);
          }}
        />
      )}
      {deleting && (
        <ConfirmDialog
          title="Elimina definitivamente"
          danger
          message={
            <>
              Il progetto <b>{deleting.code}</b> verrà eliminato con tutte le sue {deleting.task_count} attività e dipendenze.
              L'operazione non è reversibile (salvo ripristino da backup).
            </>
          }
          requireText={deleting.code}
          confirmLabel="Elimina"
          onCancel={() => setDeleting(null)}
          onConfirm={async () => {
            await act(() => api.post(`/api/projects/${deleting.id}/delete`, { confirm_code: deleting.code }), "Progetto eliminato");
            setDeleting(null);
          }}
        />
      )}
    </div>
  );
}

function DuplicateDialog({ p, asTemplate, onClose }: { p: Project; asTemplate: boolean; onClose: () => void }) {
  const toast = useToast();
  const invalidate = useInvalidateProjects();
  const [code, setCode] = useState(asTemplate ? `MOD-${p.code}` : `${p.code}-COPIA`);
  const [name, setName] = useState(asTemplate ? `Modello ${p.name}` : `${p.name} (copia)`);
  const [start, setStart] = useState(p.planned_start);
  const [busy, setBusy] = useState(false);
  const run = async () => {
    setBusy(true);
    try {
      await api.post(`/api/projects/${p.id}/duplicate`, { code, name, planned_start: start, as_template: asTemplate });
      invalidate();
      toast.show(asTemplate ? "Modello creato" : "Progetto duplicato", "success");
      onClose();
    } catch (e) {
      toast.error(e);
    } finally {
      setBusy(false);
    }
  };
  return (
    <Modal
      title={asTemplate ? "Salva come modello" : "Duplica progetto"}
      onClose={onClose}
      width={480}
      footer={
        <>
          <button className="btn" onClick={onClose}>
            Annulla
          </button>
          <button className="btn btn-primary" disabled={busy || !code.trim() || !name.trim()} onClick={run}>
            {asTemplate ? "Crea modello" : "Duplica"}
          </button>
        </>
      }
    >
      <p className="muted">
        Vengono copiate attività, struttura WBS e dipendenze. Avanzamenti e date effettive non vengono copiati.
      </p>
      <label className="field">
        <span>Nuovo codice</span>
        <input value={code} onChange={(e) => setCode(e.target.value)} />
      </label>
      <label className="field">
        <span>Nome</span>
        <input value={name} onChange={(e) => setName(e.target.value)} />
      </label>
      <label className="field">
        <span>Data di inizio</span>
        <input type="date" value={start} onChange={(e) => setStart(e.target.value)} />
      </label>
    </Modal>
  );
}
