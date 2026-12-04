import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { Pencil, Plus, Power, Search, Trash2 } from "lucide-react";
import { api } from "../../api/client";
import { useResources } from "../../api/hooks";
import type { Resource } from "../../api/types";
import { ConfirmDialog } from "../../components/Modal";
import { useToast } from "../../components/Toast";
import { fmtCurrency, fmtNumber, fmtPercent } from "../../lib/format";
import { RESOURCE_TYPE } from "../../lib/labels";
import { ResourceForm } from "./ResourceForm";
import { LoadView } from "./LoadView";
import { LevelingView } from "./LevelingView";

type Tab = "registry" | "load" | "leveling";

export function ResourcesPage() {
  const [params, setParams] = useSearchParams();
  const tab = (params.get("vista") as Tab) || "registry";
  const setTab = (t: Tab) => setParams((p) => {
    p.set("vista", t);
    return p;
  });
  return (
    <div className="page">
      <header className="page-header">
        <h1>Risorse e capacità</h1>
        <div className="tabs" role="tablist">
          {([["registry", "Anagrafica"], ["load", "Carico"], ["leveling", "Livellamento"]] as [Tab, string][]).map(([t, l]) => (
            <button key={t} role="tab" aria-selected={tab === t} className={`tab ${tab === t ? "active" : ""}`} onClick={() => setTab(t)}>
              {l}
            </button>
          ))}
        </div>
      </header>
      {tab === "registry" && <Registry />}
      {tab === "load" && <LoadView />}
      {tab === "leveling" && <LevelingView />}
    </div>
  );
}

function Registry() {
  const toast = useToast();
  const qc = useQueryClient();
  const resources = useResources(true);
  const [q, setQ] = useState(() => {
    try {
      return localStorage.getItem("planner.resQ") ?? "";
    } catch {
      return "";
    }
  });
  const [type, setType] = useState("");
  const [showInactive, setShowInactive] = useState(true);
  const [editing, setEditing] = useState<Resource | null | "new">(null);
  const [deleting, setDeleting] = useState<Resource | null>(null);
  useEffect(() => {
    try {
      localStorage.setItem("planner.resQ", q);
    } catch {
      /* ignora */
    }
  }, [q]);

  const rows = useMemo(
    () =>
      (resources.data ?? []).filter(
        (r) =>
          (showInactive || r.active) &&
          (!type || r.resource_type === type) &&
          (!q.trim() || `${r.code} ${r.name}`.toLowerCase().includes(q.trim().toLowerCase())),
      ),
    [resources.data, q, type, showInactive],
  );

  const toggleActive = async (r: Resource) => {
    try {
      await api.patch(`/api/resources/${r.id}`, { active: !r.active });
      qc.invalidateQueries({ queryKey: ["resources"] });
      qc.invalidateQueries({ queryKey: ["resource-load"] });
      toast.show(r.active ? "Risorsa disattivata" : "Risorsa riattivata", "success");
    } catch (e) {
      toast.error(e);
    }
  };

  return (
    <>
      <div className="filters">
        <div className="search">
          <Search size={14} />
          <input placeholder="Cerca per codice o nome" value={q} onChange={(e) => setQ(e.target.value)} />
        </div>
        <select value={type} onChange={(e) => setType(e.target.value)} aria-label="Filtro tipologia">
          <option value="">Tutte le tipologie</option>
          {Object.entries(RESOURCE_TYPE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <label className="chk">
          <input type="checkbox" checked={showInactive} onChange={(e) => setShowInactive(e.target.checked)} /> Mostra non attive
        </label>
        <div className="spacer" />
        <button className="btn btn-primary" onClick={() => setEditing("new")}>
          <Plus size={15} /> Nuova risorsa
        </button>
      </div>
      <div className="table-wrap">
        {resources.isLoading ? (
          <div className="empty">Caricamento…</div>
        ) : rows.length === 0 ? (
          <div className="empty">
            {resources.data?.length ? "Nessuna risorsa corrisponde ai filtri." : (
              <>
                <p>Nessuna risorsa. Inserire persone, macchine, reparti o fornitori da assegnare alle attività.</p>
                <button className="btn btn-primary" onClick={() => setEditing("new")}><Plus size={15} /> Nuova risorsa</button>
              </>
            )}
          </div>
        ) : (
          <table className="data-table">
            <thead>
              <tr>
                <th>Codice</th>
                <th>Nome</th>
                <th>Tipologia</th>
                <th className="num">Capacità</th>
                <th className="num">Efficienza</th>
                <th className="num">Ore/giorno</th>
                <th className="num">Costo orario</th>
                <th className="num">Assegnazioni</th>
                <th>Stato</th>
                <th className="actions-col">Azioni</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id} className={r.active ? "" : "inactive-row"} onDoubleClick={() => setEditing(r)}>
                  <td className="mono">{r.code}</td>
                  <td>{r.name}</td>
                  <td>{RESOURCE_TYPE[r.resource_type]}</td>
                  <td className="num">{fmtPercent(r.max_units * 100)}</td>
                  <td className="num">{fmtPercent(r.efficiency * 100)}</td>
                  <td className="num">{fmtNumber(r.hours_per_day)} h</td>
                  <td className="num">{fmtCurrency(r.hourly_cost)}</td>
                  <td className="num">{r.assignment_count}</td>
                  <td>{r.active ? <span className="badge st-in_progress">Attiva</span> : <span className="badge">Non attiva</span>}</td>
                  <td className="actions-col">
                    <button className="icon-btn" title="Modifica" onClick={() => setEditing(r)}><Pencil size={15} /></button>
                    <button className="icon-btn" title={r.active ? "Disattiva" : "Riattiva"} onClick={() => toggleActive(r)}><Power size={15} /></button>
                    <button
                      className="icon-btn danger"
                      title={r.assignment_count ? "Assegnata ad attività: disattivarla invece di eliminarla" : "Elimina"}
                      disabled={r.assignment_count > 0}
                      onClick={() => setDeleting(r)}
                    >
                      <Trash2 size={15} />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
      <div className="page-footer">{rows.length} risorse</div>
      {editing && <ResourceForm resource={editing === "new" ? null : editing} onClose={() => setEditing(null)} />}
      {deleting && (
        <ConfirmDialog
          title="Elimina risorsa"
          danger
          message={<>Eliminare definitivamente la risorsa <b>{deleting.code} – {deleting.name}</b>?</>}
          confirmLabel="Elimina"
          onCancel={() => setDeleting(null)}
          onConfirm={async () => {
            try {
              await api.del(`/api/resources/${deleting.id}`);
              qc.invalidateQueries({ queryKey: ["resources"] });
              setDeleting(null);
            } catch (e) {
              toast.error(e);
            }
          }}
        />
      )}
    </>
  );
}
