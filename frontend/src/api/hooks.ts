import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, qs } from "./client";
import type {
  Baseline,
  BaselineComparison,
  CalendarDetail,
  CalendarSummary,
  NonWorking,
  Project,
  ProjectInput,
  Resource,
  ResourceLoad,
  Schedule,
} from "./types";

export interface ProjectFilters {
  q?: string;
  status?: string[];
  priority?: string[];
  project_type?: string[];
  client?: string;
  period_from?: string;
  period_to?: string;
  archived?: boolean;
  templates?: boolean;
}

export const keys = {
  projects: (f?: ProjectFilters) => ["projects", f ?? {}] as const,
  project: (id: number) => ["project", id] as const,
  schedule: (id: number) => ["schedule", id] as const,
  calendars: ["calendars"] as const,
  calendar: (id: number) => ["calendar", id] as const,
  clients: ["clients"] as const,
};

export function useProjects(f: ProjectFilters) {
  return useQuery({
    queryKey: keys.projects(f),
    queryFn: () => api.get<Project[]>(`/api/projects${qs({ ...f })}`),
  });
}

export function useClients() {
  return useQuery({ queryKey: keys.clients, queryFn: () => api.get<string[]>("/api/projects/clients") });
}

export function useProject(id: number | null) {
  return useQuery({
    queryKey: keys.project(id ?? 0),
    queryFn: () => api.get<Project>(`/api/projects/${id}`),
    enabled: id !== null,
  });
}

export function useSchedule(id: number | null) {
  return useQuery({
    queryKey: keys.schedule(id ?? 0),
    queryFn: () => api.get<Schedule>(`/api/projects/${id}/schedule`),
    enabled: id !== null,
  });
}

export function useCalendars() {
  return useQuery({ queryKey: keys.calendars, queryFn: () => api.get<CalendarSummary[]>("/api/calendars") });
}

export function useCalendar(id: number | null) {
  return useQuery({
    queryKey: keys.calendar(id ?? 0),
    queryFn: () => api.get<CalendarDetail>(`/api/calendars/${id}`),
    enabled: id !== null,
  });
}

export function useNonWorking(calendarId: number | null, start: string, end: string) {
  return useQuery({
    queryKey: ["nonworking", calendarId, start, end],
    queryFn: () => api.get<NonWorking>(`/api/calendars/${calendarId}/nonworking${qs({ start, end })}`),
    enabled: calendarId !== null && !!start && !!end,
    staleTime: 60_000,
  });
}

/** Invalida tutto ciò che dipende dai progetti dopo una modifica. */
export function useInvalidateProjects() {
  const qc = useQueryClient();
  return () => {
    qc.invalidateQueries({ queryKey: ["projects"] });
    qc.invalidateQueries({ queryKey: ["project"] });
    qc.invalidateQueries({ queryKey: keys.clients });
  };
}

export function useSaveProject() {
  const invalidate = useInvalidateProjects();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, data }: { id?: number; data: ProjectInput }) =>
      id ? api.patch<Project>(`/api/projects/${id}`, data) : api.post<Project>("/api/projects", data),
    onSuccess: (p) => {
      invalidate();
      qc.invalidateQueries({ queryKey: keys.schedule(p.id) });
      qc.invalidateQueries({ queryKey: ["baseline-cmp", p.id] });
    },
  });
}

/** Mutazione generica sul piano: la risposta del backend è il piano aggiornato. */
export function useScheduleMutation(projectId: number) {
  const qc = useQueryClient();
  const invalidate = useInvalidateProjects();
  return useMutation({
    mutationFn: (fn: () => Promise<Schedule>) => fn(),
    onSuccess: (data) => {
      qc.setQueryData(keys.schedule(projectId), data);
      qc.invalidateQueries({ queryKey: ["baseline-cmp", projectId] });
      qc.invalidateQueries({ queryKey: ["resource-load"] });
      invalidate();
    },
  });
}

export function useBaselines(projectId: number) {
  return useQuery({
    queryKey: ["baselines", projectId],
    queryFn: () => api.get<Baseline[]>(`/api/projects/${projectId}/baselines`),
  });
}

export function useBaselineComparison(projectId: number, number: number | null) {
  return useQuery({
    queryKey: ["baseline-cmp", projectId, number],
    queryFn: () => api.get<BaselineComparison>(`/api/projects/${projectId}/baselines/${number}/comparison`),
    enabled: number !== null,
    retry: false,
  });
}

export function useResources(includeInactive = true) {
  return useQuery({
    queryKey: ["resources", includeInactive],
    queryFn: () => api.get<Resource[]>(`/api/resources${qs({ include_inactive: includeInactive })}`),
  });
}

export interface LoadQuery {
  start: string;
  end: string;
  granularity: "day" | "week" | "month";
  resource_type?: string;
  project_id?: number | null;
  include_inactive?: boolean;
}

export function useResourceLoad(q: LoadQuery) {
  return useQuery({
    queryKey: ["resource-load", q],
    queryFn: () =>
      api.get<ResourceLoad>(
        `/api/resources-load${qs({
          start: q.start, end: q.end, granularity: q.granularity, resource_type: q.resource_type ? [q.resource_type] : undefined,
          project_id: q.project_id ?? undefined, include_inactive: q.include_inactive,
        })}`,
      ),
    enabled: !!q.start && !!q.end && q.end >= q.start,
  });
}
