import { NavLink, Outlet } from "react-router-dom";
import { useAuth } from "../auth";

const NAV = [
  ["/", "Overview"], ["/projects", "Projects"], ["/tasks", "Tasks"], ["/workforce", "Workforce"],
  ["/process", "Process Analysis"], ["/analytics", "Analytics"], ["/decisions", "Decision Support"],
  ["/reports", "Reports"], ["/settings", "Settings"],
];

export default function Layout() {
  const { user, logout } = useAuth();
  return (
    <div className="flex min-h-screen">
      <aside className="w-60 shrink-0 bg-navy-900 text-slate-300 flex flex-col">
        <div className="px-5 py-5 border-b border-navy-700">
          <div className="text-white font-semibold leading-tight">IT Operations Platform</div>
          <div className="text-xs text-slate-400 mt-1">Management &amp; Analytics</div>
        </div>
        <nav className="flex-1 py-3">
          {NAV.map(([to, label]) => (
            <NavLink key={to} to={to} end={to === "/"}
              className={({ isActive }) =>
                `block px-5 py-2.5 text-sm border-l-2 ${isActive ? "bg-navy-800 text-white border-sky-400" : "border-transparent hover:bg-navy-800 hover:text-white"}`}>
              {label}
            </NavLink>
          ))}
        </nav>
        <div className="px-5 py-4 border-t border-navy-700 text-sm">
          <div className="text-white">{user?.full_name}</div>
          <div className="text-xs text-slate-400 mb-2">{user?.role}</div>
          <button onClick={logout} className="text-xs text-sky-300 hover:text-white underline">Sign out</button>
        </div>
      </aside>
      <main className="flex-1 min-w-0 p-6 lg:p-8"><Outlet /></main>
    </div>
  );
}
