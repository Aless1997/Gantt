import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Trash2 } from "lucide-react";
import { ApiError, api } from "../../api/client";
import { useBaselines } from "../../api/hooks";
import type { Baseline } from "../../api/types";
import { ConfirmDialog, Modal } from "../../components/Modal";
import { useToast } from "../../components/Toast";
import { fmtDate, fmtDateTime } from "../../lib/format";

interface Props {
  projectId: number;
  current: number | null;
  onSelect: (n: number | null) => void;
  onClose: () => void;
}

export function BaselineDialog({ projectId, current, onSelect, onClose }: Props) {
  const toast = useToast();
  const qc = useQueryClient();
  const list = useBaselines(projectId);
  const used = new Set((list.data ?? []).map((b) => b.number));
  const firstFree = [...Array(11).keys()].find((n) => !used.has(n)) ?? 0;
  const [number, setNumber] = useState<number>(firstFree);
  const [name, setName] = useState("");
  const [confirmOverwrite, setConfirmOverwrite] = useState<Baseline | null>(null);
  const [confirmDelete, setConfirmDelete] = useState<Baseline | null>(null);

  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["baselines", projectId] });
    qc.invalidateQueries({ queryKey: ["baseline-cmp", projectId] });
  };

  const save = async (overwrite: boolean) => {
    try {
      await api.post(`/api/projects/${projectId}/baselines`, { number, name: name.trim() || null, overwrite });
      refresh();
      toast.show(`Baseline ${number} salvata`, "success");
      onSelect(number);
      setConfirmOverwrite(null);
      setName("");
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) {
        setConfirmOverwrite(list.data?.find((b) => b.number === number) ?? null);
      } else toast.error(e);
    }
  };

  return (
    <Modal title="Baseline del progetto" onClose={onClose} width={640}
      footer={<button className="btn" onClick={onClose}>Chiudi</button>}>
      <p className="muted">
        Una baseline è un'istantanea del piano (date, durate, milestone, avanzamento, ore stimate) da confrontare con
        il piano aggiornato. Si possono conservare fino a 11 baseline (0-10).
      </p>
      <h3 className="section-title">Salva il piano corrente</h3>
      <div className="form-row">
        <label className="field" style={{ width: 110 }}>
          <span>Numero</span>
          <select value={number} onChange={(e) => setNumber(Number(e.target.value))}>
            {[...Array(11).keys()].map((n) => (
              <option key={n} value={n}>
                Baseline {n}{used.has(n) ? " (esistente)" : ""}
              </option>
            ))}
          </select>
        </label>
        <label className="field" style={{ flex: 1 }}>
          <span>Descrizione</span>
          <input value={name} placeholder={`Baseline ${number}`} onChange={(e) => setName(e.target.value)} />
        </label>
        <button className="btn btn-primary" style={{ marginBottom: 8 }} onClick={() => save(false)}>
          Salva baseline
        </button>
      </div>

      <h3 className="section-title">Baseline salvate</h3>
      {list.data?.length ? (
        <table className="data-table compact">
          <thead>
            <tr>
              <th>N.</th>
              <th>Descrizione</th>
              <th>Salvata il</th>
              <th>Fine prevista</th>
              <th className="num">Attività</th>
              <th style={{ width: 150 }} />
            </tr>
          </thead>
          <tbody>
            {list.data.map((b) => (
              <tr key={b.id} className={current === b.number ? "row-active" : ""}>
                <td>{b.number}</td>
                <td>{b.name}</td>
                <td>{fmtDateTime(b.updated_at)}</td>
                <td>{fmtDate(b.project_finish)}</td>
                <td className="num">{b.task_count}</td>
                <td style={{ textAlign: "right" }}>
                  {current === b.number ? (
                    <button className="btn btn-sm" onClick={() => onSelect(null)}>Nascondi</button>
                  ) : (
                    <button className="btn btn-sm" onClick={() => onSelect(b.number)}>Confronta</button>
                  )}
                  <button className="icon-btn danger" title="Elimina baseline" onClick={() => setConfirmDelete(b)}>
                    <Trash2 size={14} />
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <p className="muted">Nessuna baseline salvata.</p>
      )}

      {confirmOverwrite && (
        <ConfirmDialog
          title="Sovrascrivere la baseline?"
          message={
            <>
              La baseline {confirmOverwrite.number} «{confirmOverwrite.name}», salvata il {fmtDateTime(confirmOverwrite.updated_at)},
              verrà sostituita con il piano corrente. I valori precedenti andranno persi.
            </>
          }
          confirmLabel="Sovrascrivi"
          danger
          onCancel={() => setConfirmOverwrite(null)}
          onConfirm={() => save(true)}
        />
      )}
      {confirmDelete && (
        <ConfirmDialog
          title="Elimina baseline"
          danger
          message={<>Eliminare la baseline {confirmDelete.number} «{confirmDelete.name}»?</>}
          confirmLabel="Elimina"
          onCancel={() => setConfirmDelete(null)}
          onConfirm={async () => {
            try {
              await api.del(`/api/baselines/${confirmDelete.id}`);
              if (current === confirmDelete.number) onSelect(null);
              refresh();
              setConfirmDelete(null);
            } catch (e) {
              toast.error(e);
            }
          }}
        />
      )}
    </Modal>
  );
}
