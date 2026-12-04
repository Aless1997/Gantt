import { Plus, Trash2 } from "lucide-react";
import { useResources } from "../../api/hooks";
import type { Assignment, Task } from "../../api/types";
import { fmtCurrency, fmtNumber, parseItNumber } from "../../lib/format";
import { RESOURCE_TYPE } from "../../lib/labels";

export interface AsgRow {
  resource_id: number | "";
  units: string; // percentuale, es. "50"
  hours: string; // ore di lavoro; se modificate determinano le unità
  hoursEdited: boolean;
  role: string;
}

export function rowsFromAssignments(list: Assignment[]): AsgRow[] {
  return list.map((a) => ({
    resource_id: a.resource_id,
    units: fmtNumber(a.units * 100),
    hours: fmtNumber(a.work_hours),
    hoursEdited: false,
    role: a.role ?? "",
  }));
}

/** Converte le righe nel formato API. Ritorna un messaggio d'errore se non valide. */
export function rowsToItems(rows: AsgRow[]): { resource_id: number; units?: number; work_hours?: number; role: string | null }[] | string {
  const out = [];
  for (const r of rows) {
    if (r.resource_id === "") continue;
    if (r.hoursEdited) {
      const h = parseItNumber(r.hours);
      if (h === null || h < 0) return "Ore di lavoro non valide";
      out.push({ resource_id: r.resource_id, work_hours: h, role: r.role.trim() || null });
    } else {
      const u = parseItNumber(r.units.replace("%", ""));
      if (u === null || u <= 0) return "Percentuale di allocazione non valida";
      out.push({ resource_id: r.resource_id, units: u / 100, role: r.role.trim() || null });
    }
  }
  return out;
}

/** Ore lavorative dell'attività su cui si applica la percentuale (anteprima; il valore definitivo è del backend). */
function taskHours(task: Task): number | null {
  if (task.is_milestone || task.duration_minutes === 0) return 0;
  if (task.duration_elapsed) return null; // dipende dal calendario della risorsa
  return task.duration_minutes / 60;
}

export function AssignmentsEditor({ task, rows, setRows, saved }: { task: Task; rows: AsgRow[]; setRows: (r: AsgRow[]) => void; saved: Assignment[] }) {
  const resources = useResources(true);
  const th = taskHours(task);
  const upd = (i: number, patch: Partial<AsgRow>) => setRows(rows.map((r, j) => (j === i ? { ...r, ...patch } : r)));
  const used = new Set(rows.map((r) => r.resource_id));
  const savedById = new Map(saved.map((a) => [a.resource_id, a]));

  if (task.task_type === "summary") {
    return <p className="muted">Le risorse si assegnano alle attività di dettaglio, non ai riepiloghi.</p>;
  }
  return (
    <div>
      <table className="data-table compact">
        <thead>
          <tr>
            <th>Risorsa</th>
            <th style={{ width: 90 }} className="num">Unità %</th>
            <th style={{ width: 100 }} className="num">Ore lavoro</th>
            <th style={{ width: 150 }}>Ruolo</th>
            <th style={{ width: 90 }} className="num">Costo</th>
            <th style={{ width: 36 }} />
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => {
            const pct = parseItNumber(r.units.replace("%", ""));
            const preview = !r.hoursEdited && th !== null && pct !== null ? fmtNumber((th * pct) / 100) : r.hours;
            const s = r.resource_id !== "" ? savedById.get(r.resource_id) : undefined;
            return (
              <tr key={i}>
                <td>
                  <select value={r.resource_id} onChange={(e) => upd(i, { resource_id: e.target.value ? Number(e.target.value) : "" })}>
                    <option value="">— selezionare —</option>
                    {resources.data
                      ?.filter((x) => (x.active || x.id === r.resource_id) && (x.id === r.resource_id || !used.has(x.id)))
                      .map((x) => (
                        <option key={x.id} value={x.id}>
                          {x.code} – {x.name} ({RESOURCE_TYPE[x.resource_type].toLowerCase()})
                        </option>
                      ))}
                  </select>
                </td>
                <td>
                  <input className="num" value={r.hoursEdited ? "" : r.units} placeholder={r.hoursEdited ? "da ore" : "100"}
                    onChange={(e) => upd(i, { units: e.target.value, hoursEdited: false })} />
                </td>
                <td>
                  <input className="num" value={r.hoursEdited ? r.hours : preview} placeholder={th === null ? "calcolate" : ""}
                    disabled={th === 0}
                    onChange={(e) => upd(i, { hours: e.target.value, hoursEdited: true })} />
                </td>
                <td>
                  <input value={r.role} maxLength={100} onChange={(e) => upd(i, { role: e.target.value })} />
                </td>
                <td className="num">{s && !r.hoursEdited ? fmtCurrency(s.cost) : ""}</td>
                <td>
                  <button className="icon-btn danger" title="Rimuovi" onClick={() => setRows(rows.filter((_, j) => j !== i))}>
                    <Trash2 size={14} />
                  </button>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <button className="btn btn-ghost" onClick={() => setRows([...rows, { resource_id: "", units: "100", hours: "", hoursEdited: false, role: "" }])}>
        <Plus size={14} /> Aggiungi risorsa
      </button>
      <p className="muted small">
        Unità fisse: ore = durata lavorativa × unità %. Se si inseriscono le ore, la percentuale viene ricavata. Allungando
        l'attività le ore aumentano. Le date dell'assegnazione coincidono con quelle dell'attività.
      </p>
    </div>
  );
}
