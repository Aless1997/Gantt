import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Modal } from "../../components/Modal";
import { useToast } from "../../components/Toast";
import { api } from "../../api/client";
import { useCalendars } from "../../api/hooks";
import type { Resource, ResourceInput, ResourceType } from "../../api/types";
import { RESOURCE_TYPE } from "../../lib/labels";
import { parseItNumber } from "../../lib/format";

export function ResourceForm({ resource, onClose }: { resource: Resource | null; onClose: () => void }) {
  const toast = useToast();
  const qc = useQueryClient();
  const calendars = useCalendars();
  const isNew = !resource;
  const num = (n: number | null | undefined) => (n === null || n === undefined ? "" : String(n).replace(".", ","));
  const [f, setF] = useState({
    code: resource?.code ?? "",
    name: resource?.name ?? "",
    resource_type: (resource?.resource_type ?? "person") as ResourceType,
    description: resource?.description ?? "",
    max_units: num(resource ? resource.max_units * 100 : 100),
    calendar_id: resource?.calendar_id ? String(resource.calendar_id) : "",
    hourly_cost: num(resource?.hourly_cost),
    efficiency: num(resource ? resource.efficiency * 100 : 100),
    active: resource?.active ?? true,
    notes: resource?.notes ?? "",
  });
  const set = <K extends keyof typeof f>(k: K, v: (typeof f)[K]) => setF((s) => ({ ...s, [k]: v }));

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    const mu = parseItNumber(f.max_units);
    const eff = parseItNumber(f.efficiency);
    const cost = f.hourly_cost.trim() ? parseItNumber(f.hourly_cost) : null;
    if (mu === null || mu <= 0) return toast.show("Capacità non valida", "error");
    if (eff === null || eff <= 0 || eff > 200) return toast.show("Efficienza non valida (1-200%)", "error");
    if (f.hourly_cost.trim() && (cost === null || cost < 0)) return toast.show("Costo orario non valido", "error");
    const body: ResourceInput = {
      code: f.code.trim(),
      name: f.name.trim(),
      resource_type: f.resource_type,
      description: f.description,
      max_units: mu / 100,
      calendar_id: f.calendar_id ? Number(f.calendar_id) : null,
      hourly_cost: cost,
      efficiency: eff / 100,
      active: f.active,
      notes: f.notes,
    };
    try {
      if (isNew) await api.post("/api/resources", body);
      else await api.patch(`/api/resources/${resource!.id}`, body);
      qc.invalidateQueries({ queryKey: ["resources"] });
      qc.invalidateQueries({ queryKey: ["resource-load"] });
      qc.invalidateQueries({ queryKey: ["schedule"] });
      toast.show(isNew ? "Risorsa creata" : "Risorsa salvata", "success");
      onClose();
    } catch (err) {
      toast.error(err);
    }
  };

  return (
    <Modal
      title={isNew ? "Nuova risorsa" : `Risorsa ${resource!.code}`}
      onClose={onClose}
      width={640}
      footer={
        <>
          <button className="btn" onClick={onClose}>Annulla</button>
          <button className="btn btn-primary" type="submit" form="resource-form">{isNew ? "Crea" : "Salva"}</button>
        </>
      }
    >
      <form id="resource-form" className="form-grid" onSubmit={save}>
        <label className="field">
          <span>Codice *</span>
          <input required maxLength={50} value={f.code} onChange={(e) => set("code", e.target.value)} />
        </label>
        <label className="field span-2">
          <span>Nome *</span>
          <input required maxLength={150} value={f.name} onChange={(e) => set("name", e.target.value)} />
        </label>
        <label className="field">
          <span>Tipologia</span>
          <select value={f.resource_type} onChange={(e) => set("resource_type", e.target.value as ResourceType)}>
            {Object.entries(RESOURCE_TYPE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </label>
        <label className="field" title="100% = una unità a tempo pieno. Es. reparto di 3 persone = 300%">
          <span>Capacità (unità %)</span>
          <input value={f.max_units} onChange={(e) => set("max_units", e.target.value)} />
        </label>
        <label className="field" title="Coefficiente di disponibilità: 90% = 10% del tempo non produttivo">
          <span>Efficienza (%)</span>
          <input value={f.efficiency} onChange={(e) => set("efficiency", e.target.value)} />
        </label>
        <label className="field">
          <span>Calendario</span>
          <select value={f.calendar_id} onChange={(e) => set("calendar_id", e.target.value)}>
            <option value="">Predefinito</option>
            {calendars.data?.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
        </label>
        <label className="field">
          <span>Costo orario (EUR)</span>
          <input value={f.hourly_cost} placeholder="facoltativo" onChange={(e) => set("hourly_cost", e.target.value)} />
        </label>
        <label className="field checkbox-field">
          <input type="checkbox" checked={f.active} onChange={(e) => set("active", e.target.checked)} />
          <span>Attiva</span>
        </label>
        <p className="muted small span-3">
          Ore disponibili al giorno = ore lavorative del calendario × capacità × efficienza.
        </p>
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
