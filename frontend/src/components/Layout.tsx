import { NavLink, Outlet, useMatch } from "react-router-dom";
import { CalendarDays, FolderKanban, GanttChartSquare, Users } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";

// La sidebar mostra solo le sezioni effettivamente implementate.
// Le sezioni delle fasi successive verranno aggiunte quando funzionanti (vedi PLAN.md).
export function Layout() {
  const ganttMatch = useMatch("/progetti/:id/gantt");
  const lastProject = ganttMatch?.params.id ?? readLastProject();
  const health = useQuery({
    queryKey: ["health"],
    queryFn: () => api.get<{ version: string }>("/api/health"),
    refetchInterval: 30_000,
  });

  return (
    <div className="app">
      <nav className="sidebar" aria-label="Navigazione principale">
        <div className="brand" title="Project & Production Planner">
          <GanttChartSquare size={20} />
          <span>Planner</span>
        </div>
        <NavLink to="/progetti" end className="nav-item">
          <FolderKanban size={16} />
          <span>Progetti e commesse</span>
        </NavLink>
        {lastProject ? (
          <NavLink to={`/progetti/${lastProject}/gantt`} className="nav-item">
            <GanttChartSquare size={16} />
            <span>Gantt / Pianificazione</span>
          </NavLink>
        ) : (
          <span className="nav-item nav-hint" title="Aprire un progetto dall'elenco per visualizzarne il Gantt">
            <GanttChartSquare size={16} />
            <span>Gantt (apri un progetto)</span>
          </span>
        )}
        <NavLink to="/risorse" className="nav-item">
          <Users size={16} />
          <span>Risorse e capacità</span>
        </NavLink>
        <NavLink to="/calendari" className="nav-item">
          <CalendarDays size={16} />
          <span>Calendari</span>
        </NavLink>
        <div className="sidebar-footer">
          {health.isError ? (
            <span className="status-dot err" title="Server non raggiungibile">Server non raggiungibile</span>
          ) : (
            <span className="status-dot ok">v{health.data?.version ?? "…"} · locale</span>
          )}
        </div>
      </nav>
      <main className="workspace">
        <Outlet />
      </main>
    </div>
  );
}

export function rememberProject(id: number) {
  try {
    localStorage.setItem("planner.lastProject", String(id));
  } catch {
    /* storage non disponibile */
  }
}

function readLastProject(): string | null {
  try {
    return localStorage.getItem("planner.lastProject");
  } catch {
    return null;
  }
}
