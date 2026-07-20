"use client";

import { useQueryClient } from "@tanstack/react-query";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";
import { login, logoutSession, refreshSession } from "@/lib/auth-api";

interface AuthContextValue {
  accessToken: string | null;
  initializing: boolean;
  login: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const queryClient = useQueryClient();
  const [accessToken, setAccessToken] = useState<string | null>(null);
  const [initializing, setInitializing] = useState(true);

  useEffect(() => {
    let active = true;
    void refreshSession()
      .then((session) => {
        if (active) setAccessToken(session?.accessToken ?? null);
      })
      .finally(() => {
        if (active) setInitializing(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const loginAction = useCallback(
    async (email: string, password: string) => {
      const session = await login(email, password);
      setAccessToken(session.accessToken);
      queryClient.setQueryData(
        ["current-user", session.accessToken],
        session.user,
      );
    },
    [queryClient],
  );

  const logoutAction = useCallback(async () => {
    try {
      await logoutSession();
    } finally {
      setAccessToken(null);
      queryClient.removeQueries({ queryKey: ["current-user"] });
    }
  }, [queryClient]);

  const value = useMemo(
    () => ({
      accessToken,
      initializing,
      login: loginAction,
      logout: logoutAction,
    }),
    [accessToken, initializing, loginAction, logoutAction],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used within AuthProvider");
  return context;
}
