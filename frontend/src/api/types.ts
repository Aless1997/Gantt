// Tipi allineati agli schemi Pydantic del backend (backend/app/schemas).
// Le date-ora sono stringhe ISO locali senza fuso ("2026-12-07T08:00:00").

export type ProjectStatus = "draft" | "planned" | "in_progress" | "on_hold" | "completed" | "cancelled";
export type Priority = "low" | "normal" | "high" | "urgent";
export type ProjectType = "project" | "production_order" | "maintenance" | "other";
export type TaskStatus = "not_started" | "in_progress" | "blocked" | "completed" | "cancelled";
export type TaskType = "task" | "summary" | "milestone";
export type SchedulingMode = "auto" | "manual";
export type DepType = "FS" | "SS" | "FF" | "SF";
export type ConstraintType = "ASAP" | "ALAP" | "SNET" | "SNLT" | "FNET" | "FNLT" | "MSO" | "MFO";
export type ScheduleFrom = "start" | "finish";

export interface Project {
  id: number;
  code: string;
  name: string;
  client: string | null;
  description: string | null;
  manager: string | null;
  project_type: ProjectType;
  status: ProjectStatus;
  priority: Priority;
  planned_start: string;
  planned_finish: string | null;
  actual_start: string | null;
  actual_finish: string | null;
  budget: number | null;
  notes: string | null;
  color: string;
  calendar_id: number;
  parent_project_id: number | null;
  is_template: boolean;
  schedule_from: ScheduleFrom;
  archived_at: string | null;
  created_at: string;
  updated_at: string;
  scheduled_start: string | null;
  scheduled_finish: string | null;
  percent_complete: number;
  task_count: number;
  late: boolean;
}

export type ProjectInput = Partial<
  Omit<Project, "id" | "archived_at" | "created_at" | "updated_at" | "scheduled_start" | "scheduled_finish" | "percent_complete" | "task_count" | "late">
> & { template_id?: number | null };

export interface Task {
  id: number;
  project_id: number;
  parent_id: number | null;
  sort_order: number;
  wbs: string;
  level: number;
  name: string;
  description: string | null;
  notes: string | null;
  task_type: TaskType;
  is_milestone: boolean;
  scheduling_mode: SchedulingMode;
  start: string;
  finish: string;
  duration_minutes: number;
  duration_elapsed: boolean;
  remaining_minutes: number;
  percent_complete: number;
  status: TaskStatus;
  priority: Priority;
  constraint_type: ConstraintType;
  constraint_date: string | null;
  calendar_id: number | null;
  assignee: string | null;
  work_hours: number | null;
  actual_start: string | null;
  actual_finish: string | null;
  early_start: string | null;
  early_finish: string | null;
  late_start: string | null;
  late_finish: string | null;
  total_float: number | null;
  is_critical: boolean;
  updated_at: string;
}

export interface TaskUpdate {
  name?: string;
  description?: string | null;
  notes?: string | null;
  duration_minutes?: number;
  duration_elapsed?: boolean;
  start?: string;
  finish?: string;
  is_milestone?: boolean;
  scheduling_mode?: SchedulingMode;
  percent_complete?: number;
  status?: TaskStatus;
  priority?: Priority;
  constraint_type?: ConstraintType;
  constraint_date?: string | null;
  calendar_id?: number | null;
  assignee?: string | null;
  work_hours?: number | null;
  actual_start?: string | null;
  actual_finish?: string | null;
}

export interface TaskCreate {
  name: string;
  parent_id?: number | null;
  after_task_id?: number | null;
  duration_minutes?: number;
  is_milestone?: boolean;
  scheduling_mode?: SchedulingMode;
  start?: string;
}

export interface Dependency {
  id: number;
  project_id: number;
  predecessor_id: number;
  successor_id: number;
  dep_type: DepType;
  lag_minutes: number;
  lag_elapsed: boolean;
}

export interface ScheduleWarning {
  code: string;
  message: string;
  task_id: number | null;
  link_id: number | null;
}

export interface Schedule {
  project: Project;
  tasks: Task[];
  dependencies: Dependency[];
  warnings: ScheduleWarning[];
  changed_task_ids: number[];
  hours_per_day: number;
  created_ids: number[];
  assignments: Assignment[];
  overallocations: Overallocation[];
}

export interface CalendarSummary {
  id: number;
  name: string;
  is_default: boolean;
  hours_per_day: number;
}

export interface WorkingTime {
  id?: number;
  weekday: number;
  start_minute: number;
  end_minute: number;
}

export interface CalendarException {
  id: number;
  calendar_id: number;
  name: string;
  start_date: string;
  end_date: string;
  recurring_yearly: boolean;
  intervals: [number, number][] | null;
}

export interface CalendarDetail extends CalendarSummary {
  description: string | null;
  working_times: WorkingTime[];
  exceptions: CalendarException[];
}

export interface NonWorking {
  calendar_id: number;
  start: string;
  end: string;
  days: string[];
  day_start_minute: number;
  day_end_minute: number;
}

export interface Baseline {
  id: number;
  project_id: number;
  number: number;
  name: string;
  project_start: string | null;
  project_finish: string | null;
  created_at: string;
  updated_at: string;
  task_count: number;
}

export interface BaselineTaskCompare {
  task_id: number;
  baseline_start: string;
  baseline_finish: string;
  baseline_duration: number;
  baseline_percent: number;
  start_variance: number;
  finish_variance: number;
  duration_variance: number;
  expected_percent: number;
  progress_variance: number;
}

export interface BaselineComparison {
  baseline: Baseline;
  status_date: string;
  project_finish: string | null;
  baseline_finish: string | null;
  finish_slip: number | null;
  late_tasks: number;
  tasks_not_in_baseline: number;
  expected_percent: number;
  actual_percent: number;
  tasks: BaselineTaskCompare[];
}

// ============================================================ Fase 3: risorse
export type ResourceType = "person" | "machine" | "department" | "work_center" | "supplier" | "other";

export interface Resource {
  id: number;
  code: string;
  name: string;
  resource_type: ResourceType;
  description: string | null;
  max_units: number;
  calendar_id: number | null;
  hourly_cost: number | null;
  efficiency: number;
  active: boolean;
  notes: string | null;
  created_at: string;
  updated_at: string;
  assignment_count: number;
  hours_per_day: number;
}

export type ResourceInput = Partial<Omit<Resource, "id" | "created_at" | "updated_at" | "assignment_count" | "hours_per_day">>;

export interface Assignment {
  id: number;
  task_id: number;
  resource_id: number;
  resource_code: string;
  resource_name: string;
  resource_type: ResourceType;
  units: number;
  work_hours: number;
  role: string | null;
  cost: number | null;
}

export interface Overallocation {
  task_id: number;
  resource_id: number;
  first_day: string;
  last_day: string;
  days: number;
}

export interface LoadCell {
  available: number;
  assigned: number;
  saturation: number | null;
  overload_hours: number;
  overloaded_days: number;
}

export interface ResourceLoad {
  start: string;
  end: string;
  granularity: "day" | "week" | "month";
  periods: { start: string; end: string; label: string }[];
  rows: { resource: Resource; cells: LoadCell[]; total: LoadCell }[];
}

export interface LoadDetailDay {
  day: string;
  available: number;
  assigned: number;
  tasks: { task_id: number; hours: number; task_name: string; wbs: string; project_id: number; project_code: string; critical: boolean }[];
}

export interface LevelingCandidate {
  task_id: number;
  task_name: string;
  wbs: string;
  project_id: number;
  project_code: string;
  resource_ids: number[];
  current_start: string;
  current_finish: string;
  proposed_start: string | null;
  proposed_finish: string | null;
  delay_minutes: number | null;
  total_float: number | null;
  critical: boolean;
  constrained: boolean;
  priority: Priority;
  project_finish: string | null;
  new_project_finish: string | null;
  finish_delta_minutes: number | null;
  exceeds_deadline: boolean;
  hours_per_day: number;
  note: string | null;
}

export interface LevelingEpisode {
  resource_id: number;
  resource_code: string;
  resource_name: string;
  first_day: string;
  last_day: string;
  days: number;
  overload_hours: number;
  peak_saturation: number;
  candidates: LevelingCandidate[];
  reason: string | null;
}
