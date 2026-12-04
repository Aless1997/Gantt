import type { ConstraintType, DepType, Priority, ProjectStatus, ProjectType, ResourceType, SchedulingMode, TaskStatus } from "../api/types";

export const PROJECT_STATUS: Record<ProjectStatus, string> = {
  draft: "Bozza",
  planned: "Pianificato",
  in_progress: "In corso",
  on_hold: "Sospeso",
  completed: "Completato",
  cancelled: "Annullato",
};

export const PRIORITY: Record<Priority, string> = {
  low: "Bassa",
  normal: "Normale",
  high: "Alta",
  urgent: "Urgente",
};

export const PROJECT_TYPE: Record<ProjectType, string> = {
  project: "Progetto",
  production_order: "Commessa produttiva",
  maintenance: "Manutenzione",
  other: "Altro",
};

export const TASK_STATUS: Record<TaskStatus, string> = {
  not_started: "Non iniziata",
  in_progress: "In corso",
  blocked: "Bloccata",
  completed: "Completata",
  cancelled: "Annullata",
};

export const SCHED_MODE: Record<SchedulingMode, string> = {
  auto: "Automatica",
  manual: "Manuale",
};

export const DEP_TYPE: Record<DepType, string> = {
  FS: "Fine-Inizio (FS)",
  SS: "Inizio-Inizio (SS)",
  FF: "Fine-Fine (FF)",
  SF: "Inizio-Fine (SF)",
};

export const CONSTRAINT: Record<ConstraintType, string> = {
  ASAP: "Il prima possibile",
  ALAP: "Il più tardi possibile",
  SNET: "Non iniziare prima di",
  SNLT: "Non iniziare dopo",
  FNET: "Non finire prima di",
  FNLT: "Non finire dopo",
  MSO: "Deve iniziare il",
  MFO: "Deve finire il",
};

export const CONSTRAINT_SHORT: Record<ConstraintType, string> = {
  ASAP: "",
  ALAP: "Più tardi",
  SNET: "Non prima",
  SNLT: "Non dopo (inizio)",
  FNET: "Non fine prima",
  FNLT: "Non fine dopo",
  MSO: "Inizio fisso",
  MFO: "Fine fissa",
};

export const DATED_CONSTRAINTS: ConstraintType[] = ["SNET", "SNLT", "FNET", "FNLT", "MSO", "MFO"];

export const RESOURCE_TYPE: Record<ResourceType, string> = {
  person: "Persona",
  machine: "Macchina",
  department: "Reparto",
  work_center: "Centro di lavoro",
  supplier: "Fornitore",
  other: "Altro",
};

export const WEEKDAYS = ["Lunedì", "Martedì", "Mercoledì", "Giovedì", "Venerdì", "Sabato", "Domenica"];

export function minutesToHHMM(m: number): string {
  const h = Math.floor(m / 60);
  const mm = m % 60;
  return `${String(h).padStart(2, "0")}:${String(mm).padStart(2, "0")}`;
}

export function hhmmToMinutes(s: string): number | null {
  const m = /^(\d{1,2}):(\d{2})$/.exec(s.trim());
  if (!m) return null;
  const v = Number(m[1]) * 60 + Number(m[2]);
  return v >= 0 && v <= 1440 ? v : null;
}
