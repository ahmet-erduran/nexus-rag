import { useQueryClient } from "@tanstack/react-query";
import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

import { api, onSessionEnd, refreshSession, setAccessToken } from "./api/client";
import type { Session, User } from "./api/types";

interface Auth {
  user: User | null;
  loading: boolean;
  signIn: (email: string, password: string) => Promise<void>;
  register: (name: string, email: string, password: string) => Promise<void>;
  signOut: () => Promise<void>;
}

const AuthContext = createContext<Auth | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const queries = useQueryClient();
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    onSessionEnd(() => {
      queries.clear();
      setUser(null);
    });
    refreshSession()
      .then((session) => setUser(session.user))
      .catch(() => setUser(null))
      .finally(() => setLoading(false));
  }, [queries]);

  const auth = useMemo<Auth>(() => {
    const start = (session: Session) => {
      setAccessToken(session.access_token);
      setUser(session.user);
    };
    return {
      user,
      loading,
      signIn: async (email, password) => start(await api.post("/auth/login", { email, password })),
      register: async (display_name, email, password) =>
        start(await api.post("/auth/register", { display_name, email, password })),
      signOut: async () => {
        await api.post("/auth/logout");
        setAccessToken(null);
        // Nothing of this account may stay visible to the next one.
        queries.clear();
        setUser(null);
      },
    };
  }, [user, loading, queries]);

  return <AuthContext value={auth}>{children}</AuthContext>;
}

export function useAuth(): Auth {
  const auth = useContext(AuthContext);
  if (!auth) throw new Error("useAuth needs AuthProvider");
  return auth;
}
