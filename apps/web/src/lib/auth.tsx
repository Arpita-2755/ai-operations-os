"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

import { api, tokenStore, TokenSchema } from "@/lib/api";
import { MeSchema, type Me } from "@/lib/schemas";

interface AuthState {
  me: Me | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  can: (perm: string) => boolean;
}

const AuthContext = createContext<AuthState | null>(null);

async function fetchMe(): Promise<Me | null> {
  if (!tokenStore.access) return null;
  try {
    return await api("/auth/me", MeSchema);
  } catch {
    return null;
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<Me | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    void fetchMe().then((user) => {
      if (!cancelled) {
        setMe(user);
        setLoading(false);
      }
    });
    return () => {
      cancelled = true;
    };
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const t = await api("/auth/login", TokenSchema, {
      method: "POST",
      body: { email, password },
      auth: false,
    });
    tokenStore.set(t.access_token, t.refresh_token);
    const user = await fetchMe();
    if (!user) throw new Error("Signed in, but the profile could not be loaded. Please retry.");
    setMe(user);
  }, []);

  const logout = useCallback(async () => {
    const refresh = tokenStore.refresh;
    if (refresh) {
      try {
        await api("/auth/logout", MeSchema.optional(), { method: "POST", body: { refresh_token: refresh } });
      } catch {
        /* token may already be invalid; local logout still proceeds */
      }
    }
    tokenStore.clear();
    setMe(null);
  }, []);

  const can = useCallback((perm: string) => Boolean(me?.permissions.includes(perm)), [me]);

  const value = useMemo(() => ({ me, loading, login, logout, can }), [me, loading, login, logout, can]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside <AuthProvider>");
  return ctx;
}
