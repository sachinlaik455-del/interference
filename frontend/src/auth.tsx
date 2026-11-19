import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api } from "./api";

export interface User {
  id: string;
  email: string;
  plan: string;
  is_guest: boolean;
  created_at?: string;
}

interface AuthCtx {
  user: User | null;
  loading: boolean;
  refresh: () => Promise<void>;
  logout: () => Promise<void>;
}

const Ctx = createContext<AuthCtx>({ user: null, loading: true, refresh: async () => {}, logout: async () => {} });

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  const refresh = useCallback(async () => {
    try {
      setUser(await api.get<User>("/api/auth/me"));
    } catch {
      // No session yet: protection works without an account, so start a guest
      // identity automatically. Signing in or registering upgrades it later.
      try {
        const guest = await api.post<User>("/api/auth/guest");
        setUser({ ...guest, email: "guest", is_guest: true });
      } catch {
        setUser(null);
      }
    } finally {
      setLoading(false);
    }
  }, []);

  const logout = useCallback(async () => {
    await api.post("/api/auth/logout");
    // Return to a fresh guest identity instead of a locked-out state.
    try {
      const guest = await api.post<User>("/api/auth/guest");
      setUser({ ...guest, email: "guest", is_guest: true });
    } catch {
      setUser(null);
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  return <Ctx.Provider value={{ user, loading, refresh, logout }}>{children}</Ctx.Provider>;
}

export function useAuth() {
  return useContext(Ctx);
}
