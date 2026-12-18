import { Navigate, Route, Routes } from "react-router-dom";
import { useAuth } from "./auth";
import Layout from "./components/Layout";
import AnalyticsPage from "./pages/Analytics";
import DecisionsPage from "./pages/Decisions";
import EmployeeDetail from "./pages/EmployeeDetail";
import ProjectDetail from "./pages/ProjectDetail";
import ProjectsPage from "./pages/Projects";
import ReportsPage from "./pages/Reports";
import TaskDetail from "./pages/TaskDetail";
import TasksPage from "./pages/Tasks";
import WorkforcePage from "./pages/Workforce";
import Login from "./pages/Login";
import OverviewPage from "./pages/Overview";
import Placeholder from "./pages/Placeholder";
import ProcessAnalysis from "./pages/ProcessAnalysis";

export default function App() {
  const { user, loading } = useAuth();
  if (loading) return <div className="p-8 text-slate-500">Loading</div>;
  if (!user) return <Login />;
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<OverviewPage />} />
        <Route path="projects" element={<ProjectsPage />} />
        <Route path="projects/:id" element={<ProjectDetail />} />
        <Route path="tasks" element={<TasksPage />} />
        <Route path="tasks/:id" element={<TaskDetail />} />
        <Route path="workforce" element={<WorkforcePage />} />
        <Route path="workforce/:id" element={<EmployeeDetail />} />
        <Route path="process" element={<ProcessAnalysis />} />
        <Route path="analytics" element={<AnalyticsPage />} />
        <Route path="decisions" element={<DecisionsPage />} />
        <Route path="reports" element={<ReportsPage />} />
        <Route path="settings" element={<Placeholder title="Settings" scope="User administration and workflow-stage configuration are not part of Milestones 1 to 4. Teams and employees are managed on the Workforce page." />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}
