"use client";

import { useQueryClient } from "@tanstack/react-query";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import {
  isSessionNearExpiry,
  login,
  logoutSession,
  refreshSession,
  subscribeSessionChanges,
} from "@/lib/auth-api";

interface AuthContextValue {
  accessToken: string | null;
  initializing: boolean;
  login: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

function proactiveRefreshDelayMs(expiresInSeconds: number): number | null {
  if (!Number.isFinite(expiresInSeconds) || expiresInSeconds <= 0) return null;
  const lifetimeMs = expiresInSeconds * 1000;
  if (lifetimeMs <= 60_000) {
    return Math.max(1_000, Math.floor(lifetimeMs / 2));
  }
  return lifetimeMs - 60_000;
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const queryClient = useQueryClient();
  const [accessToken, setAccessToken] = useState<string | null>(null);
  const [initializing, setInitializing] = useState(true);
  const refreshTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const clearScheduledRefresh = useCallback(() => {
    if (refreshTimerRef.current !== null) {
      clearTimeout(refreshTimerRef.current);
      refreshTimerRef.current = null;
    }
  }, []);

  const scheduleRefresh = useCallback(
    (expiresInSeconds: number) => {
      clearScheduledRefresh();
      const delayMs = proactiveRefreshDelayMs(expiresInSeconds);
      if (delayMs === null) return;
      refreshTimerRef.current = setTimeout(() => {
        refreshTimerRef.current = null;
        void refreshSession().catch(() => undefined);
      }, delayMs);
    },
    [clearScheduledRefresh],
  );

  useEffect(() => {
    let active = true;
    const unsubscribe = subscribeSessionChanges((session) => {
      if (!active) return;
      if (session) {
        queryClient.setQueryData(
          ["current-user", session.accessToken],
          session.user,
        );
        setAccessToken(session.accessToken);
        scheduleRefresh(session.expiresIn);
      } else {
        clearScheduledRefresh();
        setAccessToken(null);
        queryClient.removeQueries({ queryKey: ["current-user"] });
      }
    });

    const handleVisibilityChange = () => {
      if (document.visibilityState === "visible" && isSessionNearExpiry()) {
        void refreshSession().catch(() => undefined);
      }
    };
    document.addEventListener("visibilitychange", handleVisibilityChange);

    void refreshSession()
      .catch(() => null)
      .finally(() => {
        if (active) setInitializing(false);
      });

    return () => {
      active = false;
      unsubscribe();
      document.removeEventListener("visibilitychange", handleVisibilityChange);
      clearScheduledRefresh();
    };
  }, [clearScheduledRefresh, queryClient, scheduleRefresh]);

  const loginAction = useCallback(
    async (email: string, password: string) => {
      const session = await login(email, password);
      queryClient.setQueryData(
        ["current-user", session.accessToken],
        session.user,
      );
      setAccessToken(session.accessToken);
      scheduleRefresh(session.expiresIn);
    },
    [queryClient, scheduleRefresh],
  );

  const logoutAction = useCallback(async () => {
    clearScheduledRefresh();
    try {
      await logoutSession();
    } finally {
      setAccessToken(null);
      queryClient.removeQueries({ queryKey: ["current-user"] });
    }
  }, [clearScheduledRefresh, queryClient]);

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
