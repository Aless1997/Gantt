import { useState } from "react";
import { api, saveBlob } from "../../api/client";
import { Modal } from "../../components/Modal";
import { useToast } from "../../components/Toast";

export type ExportFormat = "pdf" | "xlsx";

interface Props {
  projectId: number;
  format: ExportFormat;
  visibleTaskIds: number[];
  totalTasks: number;
  baseline: number | null;
  showCritical: boolean;
  onClose: () => void;
}

const KEY = "planner.exportPrefs";

function loadPrefs(): { paper: "A4" | "A3"; scale: "auto" | "day" | "week" | "month"; links: boolean } {
  try {
    return { paper: "A4", scale: "auto", links: true, ...JSON.parse(localStorage.getItem(KEY) ?? "{}") };
  } catch {
    return { paper: "A4", scale: "auto", links: true };
  }
}

export function ExportDialog({ projectId, format, visibleTaskIds, totalTasks, baseline, showCritical, onClose }: Props) {
  const toast = useToast();
  const init = loadPrefs();
  const [paper, setPaper] = useState(init.paper);
  const [scale, setScale] = useState(init.scale);
  const [links, setLinks] = useState(init.links);
  const [critical, setCritical] = useState(showCritical);
  const [withBaseline, setWithBaseline] = useState(baseline !== null);
  const filtered = visibleTaskIds.length < totalTasks;
  const [onlyVisible, setOnlyVisible] = useState(filtered);
  const [busy, setBusy] = useState(false);

  const run = async () => {
    setBusy(true);
    try {
      localStorage.setItem(KEY, JSON.stringify({ paper, scale, links }));
    } catch {
      /* ignora */
    }
    try {
      const { blob, filename } = await api.download(`/api/projects/${projectId}/export`, {
        format,
        paper,
        scale,
        links,
        critical,
        baseline: withBaseline ? baseline : null,
        task_ids: onlyVisible ? visibleTaskIds : null,
      });
      saveBlob(blob, filename);
      toast.show(`File «${filename}» salvato nella cartella Download`, "success");
      onClose();
    } catch (e) {
      toast.error(e);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal
      title={format === "pdf" ? "Esporta Gantt in PDF" : "Esporta Gantt in Excel"}
      onClose={onClose}
      width={460}
      footer={
        <>
          <button className="btn" onClick={onClose}>Annulla</button>
          <button className="btn btn-primary" disabled={busy || (onlyVisible && visibleTaskIds.length === 0)} onClick={run}>
            {busy ? "Creazione…" : format === "pdf" ? "Scarica PDF" : "Scarica Excel"}
          </button>
        </>
      }
    >
      {format === "pdf" ? (
        <>
          <p className="muted small">
            Pagine orizzontali con tutta la durata del progetto nella larghezza del foglio; le righe proseguono sulle pagine
            successive con le intestazioni ripetute.
          </p>
          <label className="field">
            <span>Formato carta</span>
            <select value={paper} onChange={(e) => setPaper(e.target.value as "A4" | "A3")}>
              <option value="A4">A4 orizzontale</option>
              <option value="A3">A3 orizzontale (progetti lunghi o con molte attività)</option>
            </select>
          </label>
          <label className="chk block">
            <input type="checkbox" checked={links} onChange={(e) => setLinks(e.target.checked)} /> Mostra i collegamenti tra attività
          </label>
        </>
      ) : (
        <>
          <p className="muted small">
            Foglio «Gantt» con la tabella e le barre colorate nelle celle (pronto per la stampa), foglio «Dati» con tutti i
            valori filtrabili.
          </p>
          <label className="field">
            <span>Una colonna per</span>
            <select value={scale} onChange={(e) => setScale(e.target.value as typeof scale)}>
              <option value="auto">Automatico (in base alla durata)</option>
              <option value="day">Giorno</option>
              <option value="week">Settimana</option>
              <option value="month">Mese</option>
            </select>
          </label>
        </>
      )}
      <label className="chk block">
        <input type="checkbox" checked={critical} onChange={(e) => setCritical(e.target.checked)} /> Evidenzia il percorso critico in rosso
      </label>
      <label className="chk block" title={baseline === null ? "Selezionare una baseline nel Gantt per poterla includere" : undefined}>
        <input type="checkbox" checked={withBaseline} disabled={baseline === null} onChange={(e) => setWithBaseline(e.target.checked)} />{" "}
        Includi il confronto con la baseline {baseline !== null ? baseline : "(nessuna selezionata)"}
      </label>
      <label className="chk block">
        <input type="checkbox" checked={onlyVisible} onChange={(e) => setOnlyVisible(e.target.checked)} /> Solo le righe visibili (
        {visibleTaskIds.length} di {totalTasks}: rispetta filtri e livelli compressi)
      </label>
    </Modal>
  );
}
