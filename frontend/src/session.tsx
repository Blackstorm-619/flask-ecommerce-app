import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

import { api } from "./api/client";
import type { User } from "./api/types";

interface Session {
  /** undefined while the first /auth/me call is in flight. */
  user: User | null | undefined;
  login: (username: string, password: string) => Promise<void>;
  register: (username: string, email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  /** Re-read the user (wallet, cart count) after something changed it. */
  refresh: () => Promise<void>;
}

const SessionContext = createContext<Session | null>(null);

export function SessionProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null | undefined>(undefined);

  const refresh = useCallback(async () => {
    try {
      setUser((await api.me()).user);
    } catch {
      setUser(null);
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const value = useMemo<Session>(
    () => ({
      user,
      refresh,
      login: async (username, password) => setUser((await api.login(username, password)).user),
      register: async (username, email, password) => setUser((await api.register(username, email, password)).user),
      logout: async () => {
        await api.logout();
        setUser(null);
      },
    }),
    [user, refresh],
  );

  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession(): Session {
  const session = useContext(SessionContext);
  if (session === null) throw new Error("useSession must be used inside <SessionProvider>.");
  return session;
}
