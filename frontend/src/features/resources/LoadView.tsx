import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { addDays, format } from "date-fns";
import { useQuery } from "@tanstack/react-query";
import { api, qs } from "../../api/client";
import { useProjects, useResourceLoad, type LoadQuery } from "../../api/hooks";
import type { LoadCell, LoadDetailDay, Resource } from "../../api/types";
import { fmtDate, fmtNumber } from "../../lib/format";
import { RESOURCE_TYPE } from "../../lib/labels";

const KEY = "planner.loadView";

function defaults(): LoadQuery {
  const today = new Date();
  return { start: format(today, "yyyy-MM-dd"), end: format(addDays(today, 84), "yyyy-MM-dd"), granularity: "week" };
}

function load(): LoadQuery {
  try {
    const raw = localStorage.getItem(KEY);
    return raw ? { ...defaults(), ...JSON.parse(raw) } : defaults();
  } catch {
    return defaults();
  }
}

/** Classe colore della cella in base alla saturazione. */
export function satClass(c: LoadCell): string {
  if (c.available <= 0 && c.assigned <= 0) return "sat-off";
  if (c.overload_hours > 0.01) return "sat-over";
  if (c.assigned <= 0) return "sat-idle";
  const s = c.saturation ?? 0;
  if (s >= 85) return "sat-high";
  return "sat-ok";
}

export function LoadView() {
  const [q, setQ] = useState<LoadQuery>(load);
  const [sel, setSel] = useState<{ resource: Resource; start: string; end: string } | null>(null);
  useEffect(() => {
    try {
      localStorage.setItem(KEY, JSON.stringify(q));
    } catch {
      /* ignora */
    }
  }, [q]);
  const projects = useProjects({});
  const data = useResourceLoad(q);
  const set = (p: Partial<LoadQuery>) => setQ((s) => ({ ...s, ...p }));

  return (
    <>
      <div className="filters">
        <label className="inline-field">
          Dal <input type="date" value={q.start} onChange={(e) => set({ start: e.target.value })} />
        </label>
        <label className="inline-field">
          al <input type="date" value={q.end} onChange={(e) => set({ end: e.target.value })} />
        </label>
        <select value={q.granularity} onChange={(e) => set({ granularity: e.target.value as LoadQuery["granularity"] })} aria-label="Dettaglio">
          <option value="day">Per giorno</option>
          <option value="week">Per settimana</option>
          <option value="month">Per mese</option>
        </select>
        <select value={q.resource_type ?? ""} onChange={(e) => set({ resource_type: e.target.value || undefined })} aria-label="Tipologia">
          <option value="">Tutte le tipologie</option>
          {Object.entries(RESOURCE_TYPE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <select value={q.project_id ?? ""} onChange={(e) => set({ project_id: e.target.value ? Number(e.target.value) : null })} aria-label="Progetto">
          <option value="">Risorse di tutti i progetti</option>
          {projects.data?.map((p) => <option key={p.id} value={p.id}>{p.code} – {p.name}</option>)}
        </select>
        <label className="chk">
          <input type="checkbox" checked={!!q.include_inactive} onChange={(e) => set({ include_inactive: e.target.checked })} /> Non attive
        </label>
        <div className="spacer" />
        <div className="legend">
          <span className="sat-idle">inattiva</span>
          <span className="sat-ok">&lt; 85%</span>
          <span className="sat-high">85-100%</span>
          <span className="sat-over">sovraccarico</span>
          <span className="sat-off">non lavorativo</span>
        </div>
      </div>
      <p className="muted small">
        Ore assegnate / disponibili, considerando tutte le commesse attive (il filtro progetto limita solo le risorse mostrate).
        Fare clic su una cella per vedere giorno per giorno le attività che generano il carico.
      </p>
      <div className="table-wrap load-wrap">
        {data.isLoading ? (
          <div className="empty">Calcolo del carico…</div>
        ) : data.isError ? (
          <div className="empty error">{(data.error as Error).message}</div>
        ) : !data.data || data.data.rows.length === 0 ? (
          <div className="empty">Nessuna risorsa da mostrare. Creare le risorse nella scheda «Anagrafica» e assegnarle alle attività.</div>
        ) : (
          <table className="data-table load-table">
            <thead>
              <tr>
                <th className="sticky-col">Risorsa</th>
                <th className="num">Totale</th>
                {data.data.periods.map((p) => (
                  <th key={p.start} className="num" title={`${fmtDate(p.start)} – ${fmtDate(p.end)}`}>{p.label}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {data.data.rows.map((row) => (
                <tr key={row.resource.id}>
                  <td className="sticky-col" title={RESOURCE_TYPE[row.resource.resource_type]}>
                    <span className="mono">{row.resource.code}</span> {row.resource.name}
                  </td>
                  <td className={`num load-cell ${satClass(row.total)}`} onClick={() => setSel({ resource: row.resource, start: data.data!.start, end: data.data!.end })}>
                    <CellText c={row.total} />
                  </td>
                  {row.cells.map((c, i) => (
                    <td
                      key={i}
                      className={`num load-cell ${satClass(c)} ${sel?.resource.id === row.resource.id && sel.start === data.data!.periods[i].start ? "cell-sel" : ""}`}
                      title={cellTitle(c)}
                      onClick={() => setSel({ resource: row.resource, start: data.data!.periods[i].start, end: data.data!.periods[i].end })}
                    >
                      <CellText c={c} />
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
      {sel && <Detail resource={sel.resource} start={sel.start} end={sel.end} onClose={() => setSel(null)} />}
    </>
  );
}

function CellText({ c }: { c: LoadCell }) {
  if (c.available <= 0 && c.assigned <= 0) return <span className="muted">–</span>;
  return (
    <>
      <b>{fmtNumber(c.assigned, 1)}</b>
      <span className="muted">/{fmtNumber(c.available, 0)}</span>
    </>
  );
}

function cellTitle(c: LoadCell): string {
  const parts = [`Assegnate ${fmtNumber(c.assigned)} h su ${fmtNumber(c.available)} h disponibili`];
  if (c.saturation !== null) parts.push(`saturazione ${fmtNumber(c.saturation, 0)}%`);
  if (c.overload_hours > 0) parts.push(`sovraccarico ${fmtNumber(c.overload_hours)} h in ${c.overloaded_days} giorni`);
  return parts.join(" · ");
}

function Detail({ resource, start, end, onClose }: { resource: Resource; start: string; end: string; onClose: () => void }) {
  const tooLong = (new Date(end).getTime() - new Date(start).getTime()) / 86400000 > 186;
  const q = useQuery({
    queryKey: ["load-detail", resource.id, start, end],
    queryFn: () => api.get<LoadDetailDay[]>(`/api/resources/${resource.id}/load-detail${qs({ start, end })}`),
    enabled: !tooLong,
  });
  const days = (q.data ?? []).filter((d) => d.assigned > 0 || d.available > 0);
  return (
    <div className="detail-box">
      <div className="detail-head">
        <b>{resource.code} – {resource.name}</b>
        <span className="muted"> · dal {fmtDate(start)} al {fmtDate(end)}</span>
        <div className="spacer" />
        <button className="btn btn-sm" onClick={onClose}>Chiudi</button>
      </div>
      {tooLong ? (
        <p className="muted">Selezionare un periodo di al massimo 6 mesi per il dettaglio giornaliero.</p>
      ) : q.isLoading ? (
        <p className="muted">Caricamento…</p>
      ) : (
        <table className="data-table compact">
          <thead>
            <tr>
              <th>Giorno</th>
              <th className="num">Disponibili</th>
              <th className="num">Assegnate</th>
              <th>Attività</th>
            </tr>
          </thead>
          <tbody>
            {days.map((d) => (
              <tr key={d.day} className={d.assigned > d.available + 0.01 ? "row-over" : ""}>
                <td>{fmtDate(d.day)}</td>
                <td className="num">{fmtNumber(d.available)} h</td>
                <td className="num">{fmtNumber(d.assigned)} h</td>
                <td className="wrap-cell">
                  {d.tasks.map((t) => (
                    <Link key={t.task_id} className={`task-chip ${t.critical ? "crit" : ""}`} to={`/progetti/${t.project_id}/gantt`} title="Apri il Gantt della commessa">
                      {t.project_code} · {t.wbs} {t.task_name} ({fmtNumber(t.hours)} h)
                    </Link>
                  ))}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
