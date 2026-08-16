/** PHEHSE 360 — auth context: login/logout, current user, role helpers. */
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { api, loadTokens, saveTokens, type TokenBundle } from "./client";

export interface AuthUser {
  userId: string;
  tenantId: string;
  roles: string[];
  userType: string;
  email?: string;
  fullName?: string;
}

interface AuthCtx {
  user: AuthUser | null;
  login: (tenantId: string, email: string, password: string) => Promise<void>;
  logout: () => void;
  hasRole: (...roles: string[]) => boolean;
}

const Ctx = createContext<AuthCtx>(null!);

function toUser(t: TokenBundle | null): AuthUser | null {
  if (!t) return null;
  return {
    userId: t.user_id,
    tenantId: t.tenant_id,
    roles: t.roles ?? [],
    userType: t.user_type,
  };
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(() => toUser(loadTokens()));

  useEffect(() => {
    const onLogout = () => setUser(null);
    window.addEventListener("phehse360:logout", onLogout);
    return () => window.removeEventListener("phehse360:logout", onLogout);
  }, []);

  useEffect(() => {
    if (!user) return;
    api<{ email: string; full_name: string }>("/auth/me")
      .then((me) =>
        setUser((u) => (u ? { ...u, email: me.email, fullName: me.full_name } : u)),
      )
      .catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user?.userId]);

  const login = useCallback(async (tenantId: string, email: string, password: string) => {
    const t = await api<TokenBundle>("/auth/login", {
      method: "POST",
      json: { tenant_id: tenantId, email, password },
    });
    saveTokens(t);
    setUser(toUser(t));
  }, []);

  const logout = useCallback(() => {
    saveTokens(null);
    setUser(null);
  }, []);

  const hasRole = useCallback(
    (...roles: string[]) =>
      !!user && (user.roles.includes("super_admin") || roles.some((r) => user.roles.includes(r))),
    [user],
  );

  const value = useMemo(() => ({ user, login, logout, hasRole }), [user, login, logout, hasRole]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export const useAuth = () => useContext(Ctx);
