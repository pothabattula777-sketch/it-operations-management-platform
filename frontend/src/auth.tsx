import { createContext, useContext, useEffect, useState, ReactNode } from "react";
import { api, getToken, setToken } from "./api";

export interface User { username: string; full_name: string; role: string }
interface Ctx { user: User | null; loading: boolean; login: (u: string, p: string) => Promise<void>; logout: () => void }
const AuthCtx = createContext<Ctx>(null!);
export const useAuth = () => useContext(AuthCtx);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(!!getToken());

  const logout = () => { setToken(null); setUser(null); };

  useEffect(() => {
    window.addEventListener("auth:logout", logout);
    if (getToken()) api<User>("/auth/me").then(setUser).catch(() => setToken(null)).finally(() => setLoading(false));
    return () => window.removeEventListener("auth:logout", logout);
  }, []);

  const login = async (username: string, password: string) => {
  const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "";

  const res = await fetch(`${API_BASE_URL}/api/auth/login`, {
    method: "POST",
    body: new URLSearchParams({ username, password }),
  });

  if (!res.ok) {
    throw new Error(
      (await res.json().catch(() => ({}))).detail ?? "Sign-in failed"
    );
  }

  setToken((await res.json()).access_token);
  setUser(await api<User>("/auth/me"));
};

  return <AuthCtx.Provider value={{ user, loading, login, logout }}>{children}</AuthCtx.Provider>;
}

// UI convenience only: the server enforces every permission.
export const canManage = (role?: string) => role === "Administrator" || role === "Project Manager";
export const canOperate = (role?: string) => canManage(role) || role === "Team Lead";
export const isAdmin = (role?: string) => role === "Administrator";
export const canReviewDecisions = (role?: string) => role === "Administrator" || role === "Project Manager" || role === "Operations Manager";
