import { useState } from "react";
import { Modal } from "../../components/Modal";
import { useToast } from "../../components/Toast";
import { api } from "../../api/client";
import type { Dependency, DepType, Schedule } from "../../api/types";
import { fmtLag, parseDurationEx } from "../../lib/duration";
import { DEP_TYPE } from "../../lib/labels";

interface Props {
  dep: Dependency;
  schedule: Schedule;
  run: (fn: () => Promise<Schedule>, msg?: string) => Promise<boolean>;
  onClose: () => void;
}

export function LinkDialog({ dep, schedule, run, onClose }: Props) {
  const toast = useToast();
  const hpd = schedule.hours_per_day;
  const pred = schedule.tasks.find((t) => t.id === dep.predecessor_id);
  const succ = schedule.tasks.find((t) => t.id === dep.successor_id);
  const [type, setType] = useState<DepType>(dep.dep_type);
  const [lag, setLag] = useState(fmtLag(dep.lag_minutes, hpd, dep.lag_elapsed));

  const save = async () => {
    const l = lag.trim() ? parseDurationEx(lag, hpd) : { minutes: 0, elapsed: false };
    if (l === null) {
      toast.show("Ritardo non valido", "error");
      return;
    }
    const body = { dep_type: type, lag_minutes: l.minutes, lag_elapsed: l.elapsed };
    if (await run(() => api.patch<Schedule>(`/api/dependencies/${dep.id}`, body), "Collegamento aggiornato")) onClose();
  };
  const remove = async () => {
    if (await run(() => api.del<Schedule>(`/api/dependencies/${dep.id}`), "Collegamento eliminato")) onClose();
  };

  return (
    <Modal
      title="Collegamento tra attività"
      onClose={onClose}
      width={480}
      footer={
        <>
          <button className="btn btn-danger" onClick={remove}>
            Elimina collegamento
          </button>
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
      <p>
        Da: <b>{pred?.wbs} {pred?.name}</b>
        <br />A: <b>{succ?.wbs} {succ?.name}</b>
      </p>
      <label className="field">
        <span>Tipo</span>
        <select value={type} onChange={(e) => setType(e.target.value as DepType)}>
          {Object.entries(DEP_TYPE).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </select>
      </label>
      <label className="field">
        <span>Ritardo (+) / anticipo (−): lavorativo (2g, 4h) o trascorso (3gt, 12ht)</span>
        <input value={lag} placeholder="0" onChange={(e) => setLag(e.target.value)} onKeyDown={(e) => e.key === "Enter" && save()} />
      </label>
    </Modal>
  );
}
