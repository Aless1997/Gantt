import { useState } from "react";
import { Link } from "react-router-dom";
import { format } from "date-fns";
import { useQueryClient } from "@tanstack/react-query";
import { Check, X } from "lucide-react";
import { api } from "../../api/client";
import { useProjects, useResources } from "../../api/hooks";
import type { LevelingCandidate, LevelingEpisode } from "../../api/types";
import { useToast } from "../../components/Toast";
import { fmtDate, fmtDateTime, fmtNumber } from "../../lib/format";
import { fmtWorkDays } from "../../lib/duration";
import { PRIORITY } from "../../lib/labels";

export function LevelingView() {
  const toast = useToast();
  const qc = useQueryClient();
  const projects = useProjects({});
  const resources = useResources(false);
  const [projectId, setProjectId] = useState("");
  const [resourceId, setResourceId] = useState("");
  const [horizon, setHorizon] = useState(120);
  const [statusDate, setStatusDate] = useState(format(new Date(), "yyyy-MM-dd"));
  const [episodes, setEpisodes] = useState<LevelingEpisode[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [rejected, setRejected] = useState<Set<string>>(new Set());

  const compute = async () => {
    setBusy(true);
    try {
      const res = await api.post<LevelingEpisode[]>("/api/leveling/proposals", {
        project_id: projectId ? Number(projectId) : null,
        resource_id: resourceId ? Number(resourceId) : null,
        horizon_days: horizon,
        status_date: statusDate || null,
      });
      setEpisodes(res);
      setRejected(new Set());
    } catch (e) {
      toast.error(e);
    } finally {
      setBusy(false);
    }
  };

  const approve = async (c: LevelingCandidate) => {
    try {
      await api.post("/api/leveling/apply", { task_id: c.task_id, start: c.proposed_start });
      qc.invalidateQueries({ queryKey: ["schedule"] });
      qc.invalidateQueries({ queryKey: ["resource-load"] });
      qc.invalidateQueries({ queryKey: ["projects"] });
      toast.show(`«${c.task_name}» posticipata al ${fmtDateTime(c.proposed_start)}. Proposte ricalcolate.`, "success");
      await compute(); // ogni proposta è calcolata sul piano attuale: dopo un'approvazione vanno ricalcolate
    } catch (e) {
      toast.error(e);
    }
  };

  const key = (e: LevelingEpisode, c: LevelingCandidate) => `${e.resource_id}-${e.first_day}-${c.task_id}`;

  return (
    <>
      <div className="filters">
        <select value={projectId} onChange={(e) => setProjectId(e.target.value)} aria-label="Progetto">
          <option value="">Tutti i progetti</option>
          {projects.data?.map((p) => <option key={p.id} value={p.id}>{p.code} – {p.name}</option>)}
        </select>
        <select value={resourceId} onChange={(e) => setResourceId(e.target.value)} aria-label="Risorsa">
          <option value="">Tutte le risorse</option>
          {resources.data?.map((r) => <option key={r.id} value={r.id}>{r.code} – {r.name}</option>)}
        </select>
        <label className="inline-field">
          Dalla data <input type="date" value={statusDate} onChange={(e) => setStatusDate(e.target.value)} />
        </label>
        <label className="inline-field">
          Orizzonte
          <select value={horizon} onChange={(e) => setHorizon(Number(e.target.value))}>
            <option value={30}>30 giorni</option>
            <option value={60}>60 giorni</option>
            <option value={120}>120 giorni</option>
            <option value={365}>1 anno</option>
          </select>
        </label>
        <button className="btn btn-primary" disabled={busy} onClick={compute}>
          {busy ? "Calcolo in corso…" : "Calcola proposte"}
        </button>
      </div>
      <details className="rules">
        <summary>Come vengono calcolate le proposte</summary>
        <ol>
          <li>Si cercano i giorni in cui una risorsa ha più ore assegnate che disponibili, su tutte le commesse attive.</li>
          <li>Si propongono solo attività automatiche, non iniziate, senza data fissa (MSO/MFO), di progetti pianificati in avanti.</li>
          <li>Per ogni attività si cerca il primo inizio successivo in cui tutte le sue risorse hanno capacità per l'intera durata.</li>
          <li>L'effetto sulla consegna è calcolato ricalcolando il progetto con la nuova data. Le attività critiche o vincolate sono evidenziate.</li>
          <li>Nulla viene modificato finché non si approva. L'approvazione imposta il vincolo «Non iniziare prima di» e ricalcola il piano.</li>
        </ol>
      </details>
      <div className="leveling-list">
        {episodes === null ? (
          <div className="empty">Premere «Calcola proposte» per analizzare i sovraccarichi.</div>
        ) : episodes.length === 0 ? (
          <div className="empty">Nessun sovraccarico nel periodo analizzato.</div>
        ) : (
          episodes.map((e) => (
            <div key={`${e.resource_id}-${e.first_day}`} className="episode">
              <div className="episode-head">
                <b>{e.resource_code} – {e.resource_name}</b>
                <span className="late">
                  sovraccarico dal {fmtDate(e.first_day)} al {fmtDate(e.last_day)} · {e.days} giorni · {fmtNumber(e.overload_hours)} h in eccesso · picco {fmtNumber(e.peak_saturation, 0)}%
                </span>
              </div>
              {e.reason && <p className="muted">{e.reason}</p>}
              {e.candidates.filter((c) => !rejected.has(key(e, c))).length > 0 && (
                <table className="data-table compact">
                  <thead>
                    <tr>
                      <th>Attività</th>
                      <th>Inizio attuale</th>
                      <th>Inizio proposto</th>
                      <th className="num">Ritardo</th>
                      <th className="num">Margine</th>
                      <th>Effetto sulla consegna</th>
                      <th>Note</th>
                      <th style={{ width: 170 }} />
                    </tr>
                  </thead>
                  <tbody>
                    {e.candidates.filter((c) => !rejected.has(key(e, c))).map((c) => (
                      <tr key={c.task_id}>
                        <td>
                          <Link to={`/progetti/${c.project_id}/gantt`}>{c.project_code}</Link> · {c.wbs} {c.task_name}
                          {c.critical && <span className="badge crit-badge">Critica</span>}
                          {c.constrained && <span className="badge" title="L'attività ha già un vincolo di data">Vincolata</span>}
                          <span className="muted small"> · priorità {PRIORITY[c.priority].toLowerCase()}</span>
                        </td>
                        <td>{fmtDateTime(c.current_start)}</td>
                        <td>{c.proposed_start ? <b>{fmtDateTime(c.proposed_start)}</b> : <span className="muted">nessuna</span>}</td>
                        <td className="num">{fmtWorkDays(c.delay_minutes, c.hours_per_day)}</td>
                        <td className="num">{fmtWorkDays(c.total_float, c.hours_per_day)}</td>
                        <td className={c.finish_delta_minutes ? (c.exceeds_deadline ? "late" : "warn-text") : ""}>
                          {c.finish_delta_minutes === null
                            ? ""
                            : c.finish_delta_minutes === 0
                              ? "nessuno"
                              : `+${fmtWorkDays(c.finish_delta_minutes, c.hours_per_day)} (fine ${fmtDate(c.new_project_finish)})`}
                          {c.exceeds_deadline && " · oltre la consegna prevista"}
                        </td>
                        <td className="small note-cell">{c.note !== e.reason ? c.note : ""}</td>
                        <td style={{ textAlign: "right" }}>
                          <button className="btn btn-sm btn-primary" disabled={!c.proposed_start || busy} onClick={() => approve(c)}>
                            <Check size={13} /> Approva
                          </button>{" "}
                          <button className="btn btn-sm" onClick={() => setRejected(new Set(rejected).add(key(e, c)))}>
                            <X size={13} /> Rifiuta
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          ))
        )}
      </div>
    </>
  );
}
