import React from "react";
import ReactDOM from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";
import { ToastProvider } from "./components/Toast";
import { ProjectsPage } from "./features/projects/ProjectsPage";
import { GanttPage } from "./features/gantt/GanttPage";
import { CalendarsPage } from "./features/calendars/CalendarsPage";
import { ResourcesPage } from "./features/resources/ResourcesPage";
import "./styles.css";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: { retry: 1, refetchOnWindowFocus: false, staleTime: 5_000 },
  },
});

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <QueryClientProvider client={queryClient}>
      <ToastProvider>
        <BrowserRouter>
          <Routes>
            <Route element={<Layout />}>
              <Route path="/" element={<Navigate to="/progetti" replace />} />
              <Route path="/progetti" element={<ProjectsPage />} />
              <Route path="/progetti/:id/gantt" element={<GanttPage />} />
              <Route path="/calendari" element={<CalendarsPage />} />
              <Route path="/risorse" element={<ResourcesPage />} />
              <Route path="*" element={<Navigate to="/progetti" replace />} />
            </Route>
          </Routes>
        </BrowserRouter>
      </ToastProvider>
    </QueryClientProvider>
  </React.StrictMode>,
);
