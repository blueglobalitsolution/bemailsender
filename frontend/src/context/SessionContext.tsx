import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { apiFetch } from "../lib/api";

export type Capabilities = {
  plan: string | null;
  status: string | null;
  mail: boolean;
  scrape: boolean;
  ai: boolean;
  team: boolean;
  daily_send_cap: number;
  weekly_scrape_cap: number;
  active: boolean;
};

export type OrganizationInfo = {
  id: number;
  name: string;
  website: string;
  phone: string;
  address: string;
  country: string;
  use_case: string;
  expected_monthly_volume: number | null;
  requested_plan: string;
  plan: string;
  status: "pending" | "active" | "suspended";
  onboarding_completed: boolean;
  custom_limits?: Record<string, number>;
  weekly_scrape_used?: number;
  notes?: string;
};

export type SessionUser = {
  id: number;
  email: string;
  role: "super_admin" | "admin" | "member";
  full_name: string;
  first_name: string;
  last_name: string;
  company_name: string;
  organization: OrganizationInfo | null;
  capabilities: Capabilities;
};

type SessionValue = {
  user: SessionUser | null;
  ready: boolean;
  refresh: () => Promise<SessionUser | null>;
  signIn: (access: string, user: SessionUser) => void;
  signOut: () => void;
};

const SessionContext = createContext<SessionValue | null>(null);

export function homeFor(user: SessionUser | null): string {
  if (!user) return "/login";
  if (user.role === "super_admin") return "/platform";
  const org = user.organization;
  if (!org || !org.onboarding_completed || org.status !== "active") return "/onboarding";
  return "/analytics";
}

export function SessionProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<SessionUser | null>(null);
  const [ready, setReady] = useState(false);

  const refresh = useCallback(async () => {
    const token = localStorage.getItem("access_token");
    if (!token) {
      setUser(null);
      setReady(true);
      return null;
    }
    try {
      const res = await apiFetch("/api/auth/me/");
      if (!res.ok) {
        localStorage.removeItem("access_token");
        setUser(null);
        setReady(true);
        return null;
      }
      const data = (await res.json()) as SessionUser;
      setUser(data);
      setReady(true);
      return data;
    } catch {
      setReady(true);
      return null;
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const signIn = (access: string, next: SessionUser) => {
    localStorage.setItem("access_token", access);
    setUser(next);
    setReady(true);
  };

  const signOut = () => {
    localStorage.removeItem("access_token");
    setUser(null);
  };

  return (
    <SessionContext.Provider value={{ user, ready, refresh, signIn, signOut }}>
      {children}
    </SessionContext.Provider>
  );
}

export function useSession() {
  const ctx = useContext(SessionContext);
  if (!ctx) throw new Error("useSession must be used inside SessionProvider");
  return ctx;
}
