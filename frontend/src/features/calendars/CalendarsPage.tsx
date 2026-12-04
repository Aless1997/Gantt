import { useEffect, useState } from "react";
import { Plus, Trash2, Star } from "lucide-react";
import { useQueryClient } from "@tanstack/react-query";
import { api } from "../../api/client";
import { useCalendar, useCalendars } from "../../api/hooks";
import type { CalendarDetail, CalendarException, WorkingTime } from "../../api/types";
import { ConfirmDialog, Modal } from "../../components/Modal";
import { useToast } from "../../components/Toast";
import { fmtDate, parseItNumber } from "../../lib/format";
import { WEEKDAYS, hhmmToMinutes, minutesToHHMM } from "../../lib/labels";

export function CalendarsPage() {
  const cals = useCalendars();
  const [selected, setSelected] = useState<number | null>(null);
  const [creating, setCreating] = useState(false);
  useEffect(() => {
    if (selected === null && cals.data?.length) setSelected(cals.data.find((c) => c.is_default)?.id ?? cals.data[0].id);
  }, [cals.data, selected]);

  return (
    <div className="page">
      <header className="page-header">
        <h1>Calendari di lavoro</h1>
        <div className="spacer" />
        <button className="btn btn-primary" onClick={() => setCreating(true)}>
          <Plus size={15} /> Nuovo calendario
        </button>
      </header>
      <div className="two-cols">
        <aside className="list-panel">
          {cals.data?.map((c) => (
            <button key={c.id} className={`list-item ${selected === c.id ? "active" : ""}`} onClick={() => setSelected(c.id)}>
              {c.is_default && <Star size={12} />} {c.name}
              <span className="muted small"> · {String(c.hours_per_day).replace(".", ",")} h/g</span>
            </button>
          ))}
        </aside>
        <section className="detail-panel">{selected !== null && <CalendarEditor id={selected} onDeleted={() => setSelected(null)} />}</section>
      </div>
      {creating && <NewCalendarDialog onClose={() => setCreating(false)} onCreated={(id) => setSelected(id)} />}
    </div>
  );
}

function useInvalidateCalendars() {
  const qc = useQueryClient();
  return () => {
    qc.invalidateQueries({ queryKey: ["calendars"] });
    qc.invalidateQueries({ queryKey: ["calendar"] });
    qc.invalidateQueries({ queryKey: ["nonworking"] });
    qc.invalidateQueries({ queryKey: ["schedule"] });
    qc.invalidateQueries({ queryKey: ["projects"] });
  };
}

function CalendarEditor({ id, onDeleted }: { id: number; onDeleted: () => void }) {
  const cal = useCalendar(id);
  if (cal.isLoading || !cal.data) return <div className="empty">Caricamento…</div>;
  return <CalendarForm key={`${cal.data.id}-${cal.data.working_times.length}-${cal.data.hours_per_day}`} cal={cal.data} onDeleted={onDeleted} />;
}

function CalendarForm({ cal, onDeleted }: { cal: CalendarDetail; onDeleted: () => void }) {
  const toast = useToast();
  const invalidate = useInvalidateCalendars();
  const [name, setName] = useState(cal.name);
  const [hpd, setHpd] = useState(String(cal.hours_per_day).replace(".", ","));
  const [week, setWeek] = useState<{ weekday: number; start: string; end: string }[]>(() =>
    cal.working_times.map((w) => ({ weekday: w.weekday, start: minutesToHHMM(w.start_minute), end: minutesToHHMM(w.end_minute) })),
  );
  const [year, setYear] = useState(new Date().getFullYear());
  const [excDialog, setExcDialog] = useState<CalendarException | "new" | null>(null);
  const [confirmDel, setConfirmDel] = useState(false);

  const saveWeek = async () => {
    const wt: WorkingTime[] = [];
    for (const w of week) {
      const a = hhmmToMinutes(w.start);
      const b = hhmmToMinutes(w.end);
      if (a === null || b === null || a >= b) {
        toast.show(`Orario non valido per ${WEEKDAYS[w.weekday]}`, "error");
        return;
      }
      wt.push({ weekday: w.weekday, start_minute: a, end_minute: b });
    }
    const h = parseItNumber(hpd);
    if (h === null || h <= 0 || h > 24) {
      toast.show("Ore al giorno non valide", "error");
      return;
    }
    try {
      await api.patch(`/api/calendars/${cal.id}`, { name, hours_per_day: h, working_times: wt });
      invalidate();
      toast.show("Calendario salvato. I progetti che lo usano sono stati ripianificati.", "success");
    } catch (e) {
      toast.error(e);
    }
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

  const sortedExc = [...cal.exceptions].sort((a, b) => a.start_date.localeCompare(b.start_date));

  return (
    <div className="calendar-form">
      <div className="form-row">
        <label className="field">
          <span>Nome</span>
          <input value={name} onChange={(e) => setName(e.target.value)} />
        </label>
        <label className="field" style={{ maxWidth: 160 }}>
          <span>Ore per giorno di durata</span>
          <input value={hpd} onChange={(e) => setHpd(e.target.value)} title="Quante ore lavorative corrispondono a «1 giorno» di durata" />
        </label>
        <div className="spacer" />
        {!cal.is_default && (
          <>
            <button className="btn" onClick={() => act(() => api.patch(`/api/calendars/${cal.id}`, { is_default: true }), "Calendario predefinito impostato")}>
              <Star size={14} /> Imposta predefinito
            </button>
            <button className="btn btn-danger" onClick={() => setConfirmDel(true)}>
              <Trash2 size={14} /> Elimina
            </button>
          </>
        )}
      </div>

      <h3 className="section-title">Settimana lavorativa tipo</h3>
      <table className="data-table compact week-table">
        <thead>
          <tr>
            <th>Giorno</th>
            <th>Intervalli lavorativi</th>
          </tr>
        </thead>
        <tbody>
          {WEEKDAYS.map((label, wd) => {
            const items = week.map((w, i) => ({ ...w, i })).filter((w) => w.weekday === wd);
            return (
              <tr key={wd}>
                <td style={{ width: 110 }}>{label}</td>
                <td>
                  <div className="intervals">
                    {items.length === 0 && <span className="muted">Non lavorativo</span>}
                    {items.map((w) => (
                      <span key={w.i} className="interval">
                        <input type="time" value={w.start} onChange={(e) => setWeek(week.map((x, j) => (j === w.i ? { ...x, start: e.target.value } : x)))} />
                        –
                        <input type="time" value={w.end} onChange={(e) => setWeek(week.map((x, j) => (j === w.i ? { ...x, end: e.target.value } : x)))} />
                        <button className="icon-btn" title="Rimuovi intervallo" onClick={() => setWeek(week.filter((_, j) => j !== w.i))}>
                          <Trash2 size={13} />
                        </button>
                      </span>
                    ))}
                    <button className="btn btn-ghost btn-sm" onClick={() => setWeek([...week, { weekday: wd, start: "08:00", end: "12:00" }])}>
                      <Plus size={13} /> Intervallo
                    </button>
                  </div>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <div className="form-actions">
        <button className="btn btn-primary" onClick={saveWeek}>
          Salva calendario
        </button>
      </div>

      <h3 className="section-title">Festività, chiusure ed eccezioni</h3>
      <div className="form-row">
        <button className="btn" onClick={() => setExcDialog("new")}>
          <Plus size={14} /> Nuova eccezione
        </button>
        <span className="spacer" />
        <label className="inline-field">
          Festività nazionali italiane per l'anno
          <input type="number" style={{ width: 80 }} value={year} onChange={(e) => setYear(Number(e.target.value))} />
        </label>
        <button className="btn" onClick={() => act(() => api.post(`/api/calendars/${cal.id}/italian-holidays?year=${year}`), `Festività ${year} aggiunte`)}>
          Aggiungi festività {year}
        </button>
      </div>
      <table className="data-table compact">
        <thead>
          <tr>
            <th>Descrizione</th>
            <th>Dal</th>
            <th>Al</th>
            <th>Tipo</th>
            <th>Ricorrente</th>
            <th style={{ width: 70 }} />
          </tr>
        </thead>
        <tbody>
          {sortedExc.length === 0 && (
            <tr>
              <td colSpan={6} className="muted">
                Nessuna eccezione.
              </td>
            </tr>
          )}
          {sortedExc.map((e) => (
            <tr key={e.id} onDoubleClick={() => setExcDialog(e)}>
              <td>{e.name}</td>
              <td>{fmtDate(e.start_date)}</td>
              <td>{fmtDate(e.end_date)}</td>
              <td>{e.intervals?.length ? `Orario speciale ${e.intervals.map(([a, b]) => `${minutesToHHMM(a)}-${minutesToHHMM(b)}`).join(", ")}` : "Non lavorativo"}</td>
              <td>{e.recurring_yearly ? "Ogni anno" : ""}</td>
              <td>
                <button className="icon-btn" title="Modifica" onClick={() => setExcDialog(e)}>
                  ✎
                </button>
                <button className="icon-btn danger" title="Elimina" onClick={() => act(() => api.del(`/api/calendars/${cal.id}/exceptions/${e.id}`), "Eccezione eliminata")}>
                  <Trash2 size={13} />
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      {excDialog && <ExceptionDialog calId={cal.id} exc={excDialog === "new" ? null : excDialog} onClose={() => setExcDialog(null)} onSaved={invalidate} />}
      {confirmDel && (
        <ConfirmDialog
          title="Elimina calendario"
          danger
          message={<>Eliminare il calendario «{cal.name}»? Non è possibile se è usato da un progetto.</>}
          confirmLabel="Elimina"
          onCancel={() => setConfirmDel(false)}
          onConfirm={async () => {
            try {
              await api.del(`/api/calendars/${cal.id}`);
              invalidate();
              setConfirmDel(false);
              onDeleted();
            } catch (e) {
              toast.error(e);
            }
          }}
        />
      )}
    </div>
  );
}

function ExceptionDialog({ calId, exc, onClose, onSaved }: { calId: number; exc: CalendarException | null; onClose: () => void; onSaved: () => void }) {
  const toast = useToast();
  const [name, setName] = useState(exc?.name ?? "");
  const [from, setFrom] = useState(exc?.start_date ?? "");
  const [to, setTo] = useState(exc?.end_date ?? "");
  const [recurring, setRecurring] = useState(exc?.recurring_yearly ?? false);
  const [working, setWorking] = useState(!!exc?.intervals?.length);
  const [ivs, setIvs] = useState<{ start: string; end: string }[]>(
    exc?.intervals?.map(([a, b]) => ({ start: minutesToHHMM(a), end: minutesToHHMM(b) })) ?? [{ start: "08:00", end: "12:00" }],
  );
  const save = async () => {
    let intervals: [number, number][] | null = null;
    if (working) {
      intervals = [];
      for (const iv of ivs) {
        const a = hhmmToMinutes(iv.start);
        const b = hhmmToMinutes(iv.end);
        if (a === null || b === null || a >= b) {
          toast.show("Intervallo orario non valido", "error");
          return;
        }
        intervals.push([a, b]);
      }
    }
    const body = { name, start_date: from, end_date: to || from, recurring_yearly: recurring, intervals };
    try {
      if (exc) await api.put(`/api/calendars/${calId}/exceptions/${exc.id}`, body);
      else await api.post(`/api/calendars/${calId}/exceptions`, body);
      onSaved();
      toast.show("Eccezione salvata. I progetti interessati sono stati ripianificati.", "success");
      onClose();
    } catch (e) {
      toast.error(e);
    }
  };
  return (
    <Modal
      title={exc ? "Modifica eccezione" : "Nuova eccezione"}
      onClose={onClose}
      width={480}
      footer={
        <>
          <button className="btn" onClick={onClose}>
            Annulla
          </button>
          <button className="btn btn-primary" disabled={!name.trim() || !from} onClick={save}>
            Salva
          </button>
        </>
      }
    >
      <label className="field">
        <span>Descrizione</span>
        <input value={name} onChange={(e) => setName(e.target.value)} placeholder="es. Chiusura estiva" />
      </label>
      <div className="form-row">
        <label className="field">
          <span>Dal</span>
          <input type="date" value={from} onChange={(e) => setFrom(e.target.value)} />
        </label>
        <label className="field">
          <span>Al</span>
          <input type="date" value={to} onChange={(e) => setTo(e.target.value)} />
        </label>
      </div>
      <label className="chk block">
        <input type="checkbox" checked={recurring} onChange={(e) => setRecurring(e.target.checked)} /> Si ripete ogni anno
      </label>
      <label className="chk block">
        <input type="checkbox" checked={working} onChange={(e) => setWorking(e.target.checked)} /> Giorni lavorativi con orario speciale (es. turno del
        sabato)
      </label>
      {working && (
        <div className="intervals">
          {ivs.map((iv, i) => (
            <span key={i} className="interval">
              <input type="time" value={iv.start} onChange={(e) => setIvs(ivs.map((x, j) => (j === i ? { ...x, start: e.target.value } : x)))} />–
              <input type="time" value={iv.end} onChange={(e) => setIvs(ivs.map((x, j) => (j === i ? { ...x, end: e.target.value } : x)))} />
              <button className="icon-btn" onClick={() => setIvs(ivs.filter((_, j) => j !== i))} title="Rimuovi">
                <Trash2 size={13} />
              </button>
            </span>
          ))}
          <button className="btn btn-ghost btn-sm" onClick={() => setIvs([...ivs, { start: "13:00", end: "17:00" }])}>
            <Plus size={13} /> Intervallo
          </button>
        </div>
      )}
    </Modal>
  );
}

function NewCalendarDialog({ onClose, onCreated }: { onClose: () => void; onCreated: (id: number) => void }) {
  const toast = useToast();
  const invalidate = useInvalidateCalendars();
  const cals = useCalendars();
  const [name, setName] = useState("");
  const [copyFrom, setCopyFrom] = useState("");
  const create = async () => {
    try {
      const c = await api.post<CalendarDetail>("/api/calendars", { name, copy_from_id: copyFrom ? Number(copyFrom) : null });
      invalidate();
      onCreated(c.id);
      onClose();
    } catch (e) {
      toast.error(e);
    }
  };
  return (
    <Modal
      title="Nuovo calendario"
      onClose={onClose}
      width={440}
      footer={
        <>
          <button className="btn" onClick={onClose}>
            Annulla
          </button>
          <button className="btn btn-primary" disabled={!name.trim()} onClick={create}>
            Crea
          </button>
        </>
      }
    >
      <label className="field">
        <span>Nome</span>
        <input value={name} onChange={(e) => setName(e.target.value)} placeholder="es. Turno reparto saldatura" />
      </label>
      <label className="field">
        <span>Copia da</span>
        <select value={copyFrom} onChange={(e) => setCopyFrom(e.target.value)}>
          <option value="">Settimana standard (lun-ven 8-12, 13-17), senza festività</option>
          {cals.data?.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </select>
      </label>
    </Modal>
  );
}
