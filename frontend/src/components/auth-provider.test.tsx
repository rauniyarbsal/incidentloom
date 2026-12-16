import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import { AuthProvider, useAuth } from "./auth-provider";
import { resetAuthSessionState } from "@/lib/auth-api";
import { searchKnowledge } from "@/lib/search-api";
import type { TokenResponse } from "@/types/auth";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function makeSession(
  accessToken: string,
  csrfToken: string,
  expiresIn = 600,
): TokenResponse {
  return {
    accessToken,
    tokenType: "Bearer",
    expiresIn,
    csrfToken,
    user: {
      id: "user-1",
      email: "demo@incidentloom.app",
      displayName: "Demo Responder",
      role: "responder",
      capabilities: ["view_incidents"],
      organization: {
        id: "org-1",
        name: "IncidentLoom Demo",
        slug: "incidentloom-demo",
      },
    },
  };
}

function SessionProbe() {
  const { accessToken, initializing, logout } = useAuth();
  return (
    <div>
      <span data-testid="init">{String(initializing)}</span>
      <span data-testid="token">{accessToken ?? "none"}</span>
      <button onClick={() => void logout()}>Sign out</button>
    </div>
  );
}

describe("AuthProvider", () => {
  beforeEach(() => {
    resetAuthSessionState();
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-12-16T00:00:00Z"));
  });

  afterEach(() => {
    resetAuthSessionState();
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  test("synchronizes token and current-user cache on mount and proactive refresh", async () => {
    const queryClient = new QueryClient();
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse({ csrfToken: "csrf-boot" }))
      .mockResolvedValueOnce(jsonResponse(makeSession("tok-1", "csrf-1", 120)))
      .mockResolvedValueOnce(jsonResponse(makeSession("tok-2", "csrf-2", 120)));
    vi.stubGlobal("fetch", fetchMock);

    render(
      <QueryClientProvider client={queryClient}>
        <AuthProvider>
          <SessionProbe />
        </AuthProvider>
      </QueryClientProvider>,
    );

    await act(async () => {
      await Promise.resolve();
      await Promise.resolve();
    });

    expect(screen.getByTestId("init").textContent).toBe("false");
    expect(screen.getByTestId("token").textContent).toBe("tok-1");
    expect(queryClient.getQueryData(["current-user", "tok-1"])).toBeTruthy();

    // Proactive refresh fires 60s before 120s expiry
    await act(async () => {
      await vi.advanceTimersByTimeAsync(60_000);
    });

    expect(screen.getByTestId("token").textContent).toBe("tok-2");
    expect(queryClient.getQueryData(["current-user", "tok-2"])).toBeTruthy();
  });

  test("updates React AuthProvider state when a GET request recovers from 401", async () => {
    const queryClient = new QueryClient();
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse({ csrfToken: "csrf-boot" }))
      .mockResolvedValueOnce(jsonResponse(makeSession("tok-1", "csrf-1", 600)))
      .mockResolvedValueOnce(
        jsonResponse({ detail: "Invalid or expired access token" }, 401),
      )
      .mockResolvedValueOnce(jsonResponse(makeSession("tok-2", "csrf-2", 600)))
      .mockResolvedValueOnce(
        jsonResponse({
          items: [],
          total: 0,
          offset: 0,
          limit: 50,
          retrievalMode: "semantic",
        }),
      );
    vi.stubGlobal("fetch", fetchMock);

    render(
      <QueryClientProvider client={queryClient}>
        <AuthProvider>
          <SessionProbe />
        </AuthProvider>
      </QueryClientProvider>,
    );

    await act(async () => {
      await Promise.resolve();
      await Promise.resolve();
    });
    expect(screen.getByTestId("token").textContent).toBe("tok-1");

    await act(async () => {
      await searchKnowledge("tok-1", {
        query: "rollback",
        type: "",
        serviceId: "",
        incidentId: "",
        status: "",
        mode: "semantic",
      });
    });

    expect(screen.getByTestId("token").textContent).toBe("tok-2");
    expect(queryClient.getQueryData(["current-user", "tok-2"])).toBeTruthy();
  });

  test("clears session when refresh returns 401 without leaving stale token", async () => {
    const queryClient = new QueryClient();
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse({ csrfToken: "csrf-boot" }))
      .mockResolvedValueOnce(jsonResponse(makeSession("tok-1", "csrf-1", 120)))
      .mockResolvedValueOnce(jsonResponse({ detail: "Refresh expired" }, 401));
    vi.stubGlobal("fetch", fetchMock);

    render(
      <QueryClientProvider client={queryClient}>
        <AuthProvider>
          <SessionProbe />
        </AuthProvider>
      </QueryClientProvider>,
    );

    await act(async () => {
      await Promise.resolve();
      await Promise.resolve();
    });
    expect(screen.getByTestId("token").textContent).toBe("tok-1");

    await act(async () => {
      await vi.advanceTimersByTimeAsync(60_000);
    });

    vi.useRealTimers();
    await waitFor(() =>
      expect(screen.getByTestId("token").textContent).toBe("none"),
    );
    expect(queryClient.getQueryData(["current-user", "tok-1"])).toBeUndefined();
  });

  test("logout during an in-flight proactive refresh prevents session resurrection", async () => {
    const queryClient = new QueryClient();
    let resolveProactive!: (value: Response) => void;
    const proactivePromise = new Promise<Response>((resolve) => {
      resolveProactive = resolve;
    });

    const fetchMock = vi.fn((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/auth/csrf")) {
        return Promise.resolve(jsonResponse({ csrfToken: "csrf-boot" }));
      }
      if (url.endsWith("/auth/logout")) {
        return Promise.resolve(new Response(null, { status: 204 }));
      }
      if (url.endsWith("/auth/refresh")) {
        const refreshCalls = fetchMock.mock.calls.filter(([u]) =>
          String(u).endsWith("/auth/refresh"),
        ).length;
        if (refreshCalls === 1) {
          return Promise.resolve(
            jsonResponse(makeSession("tok-1", "csrf-1", 120)),
          );
        }
        return proactivePromise;
      }
      return Promise.resolve(jsonResponse({}, 404));
    });
    vi.stubGlobal("fetch", fetchMock);

    render(
      <QueryClientProvider client={queryClient}>
        <AuthProvider>
          <SessionProbe />
        </AuthProvider>
      </QueryClientProvider>,
    );

    await act(async () => {
      await Promise.resolve();
      await Promise.resolve();
    });
    expect(screen.getByTestId("token").textContent).toBe("tok-1");

    // Start proactive refresh
    await act(async () => {
      await vi.advanceTimersByTimeAsync(60_000);
    });

    // User signs out while proactive refresh is still on the wire
    await act(async () => {
      screen.getByRole("button", { name: "Sign out" }).click();
      await Promise.resolve();
    });
    expect(screen.getByTestId("token").textContent).toBe("none");

    // Stale proactive refresh resolves after logout
    await act(async () => {
      resolveProactive(
        jsonResponse(makeSession("tok-stale", "csrf-stale", 120)),
      );
      await Promise.resolve();
      await Promise.resolve();
    });

    expect(screen.getByTestId("token").textContent).toBe("none");
    expect(
      queryClient.getQueryData(["current-user", "tok-stale"]),
    ).toBeUndefined();
  });
});
