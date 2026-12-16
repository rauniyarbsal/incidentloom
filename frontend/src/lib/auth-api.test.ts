import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import {
  getCurrentUser,
  login,
  logoutSession,
  refreshSession,
  resetAuthSessionState,
  subscribeSessionChanges,
} from "./auth-api";
import {
  createIncident,
  listIncidents,
  transitionIncident,
} from "./incidents-api";
import { retryOutboxEvent } from "./outbox-api";
import { searchKnowledge } from "./search-api";
import type { Incident } from "@/types/incidents";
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

function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

describe("session refresh and authenticatedRequest", () => {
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

  test("executes successful authenticated request without refreshing", async () => {
    const fetchMock = vi.fn().mockResolvedValueOnce(
      jsonResponse({
        items: [],
        total: 0,
        offset: 0,
        limit: 50,
        retrievalMode: "semantic",
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    const result = await searchKnowledge("active-token", {
      query: "latency",
      type: "",
      serviceId: "",
      incidentId: "",
      status: "",
      mode: "semantic",
    });

    expect(result.retrievalMode).toBe("semantic");
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(new Headers(init.headers).get("Authorization")).toBe(
      "Bearer active-token",
    );
  });

  test("recovers GET request from expired access token via single refresh and retry", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse(makeSession("tok-1", "csrf-1")))
      .mockResolvedValueOnce(
        jsonResponse({ detail: "Invalid or expired access token" }, 401),
      )
      .mockResolvedValueOnce(jsonResponse(makeSession("tok-2", "csrf-2")))
      .mockResolvedValueOnce(
        jsonResponse({
          items: [],
          total: 1,
          offset: 0,
          limit: 50,
          retrievalMode: "semantic",
        }),
      );
    vi.stubGlobal("fetch", fetchMock);

    await login("demo@incidentloom.app", "Secret123456!");
    const result = await searchKnowledge("tok-1", {
      query: "rollback",
      type: "",
      serviceId: "",
      incidentId: "",
      status: "",
      mode: "semantic",
    });

    expect(result.total).toBe(1);
    expect(fetchMock).toHaveBeenCalledTimes(4);
    const [refreshUrl, refreshInit] = fetchMock.mock.calls[2] as [
      string,
      RequestInit,
    ];
    expect(refreshUrl).toContain("/auth/refresh");
    expect(refreshInit.credentials).toBe("include");
    expect(new Headers(refreshInit.headers).get("X-CSRF-Token")).toBe("csrf-1");

    const [, retryInit] = fetchMock.mock.calls[3] as [string, RequestInit];
    expect(new Headers(retryInit.headers).get("Authorization")).toBe(
      "Bearer tok-2",
    );

    // Subsequent logout uses the rotated CSRF token from refresh
    fetchMock.mockResolvedValueOnce(new Response(null, { status: 204 }));
    await logoutSession();
    const [, logoutInit] = fetchMock.mock.calls[4] as [string, RequestInit];
    expect(new Headers(logoutInit.headers).get("X-CSRF-Token")).toBe("csrf-2");
  });

  test("deduplicates concurrent 401 refreshes into one single-flight refresh", async () => {
    const refreshGate = deferred<Response>();
    const fetchMock = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const auth = new Headers(init?.headers).get("Authorization");
      if (url.endsWith("/auth/login")) {
        return Promise.resolve(jsonResponse(makeSession("tok-1", "csrf-1")));
      }
      if (url.endsWith("/auth/refresh")) {
        return refreshGate.promise;
      }
      if (auth === "Bearer tok-1") {
        return Promise.resolve(
          jsonResponse({ detail: "Invalid or expired access token" }, 401),
        );
      }
      if (auth === "Bearer tok-2") {
        if (url.includes("/incidents")) {
          return Promise.resolve(jsonResponse({ items: [], total: 0 }));
        }
        if (url.includes("/me")) {
          return Promise.resolve(
            jsonResponse(makeSession("tok-2", "csrf-2").user),
          );
        }
        return Promise.resolve(
          jsonResponse({
            items: [],
            total: 2,
            offset: 0,
            limit: 50,
            retrievalMode: "keyword",
          }),
        );
      }
      return Promise.resolve(jsonResponse({ detail: "Unexpected" }, 500));
    });
    vi.stubGlobal("fetch", fetchMock);

    await login("demo@incidentloom.app", "Secret123456!");

    const p1 = searchKnowledge("tok-1", {
      query: "rollback",
      type: "",
      serviceId: "",
      incidentId: "",
      status: "",
      mode: "keyword",
    });
    const p2 = listIncidents("tok-1", { query: "", severity: "", status: "" });
    const p3 = getCurrentUser("tok-1");

    await vi.waitFor(() => {
      const refreshCalls = fetchMock.mock.calls.filter(([u]) =>
        String(u).endsWith("/auth/refresh"),
      );
      expect(refreshCalls).toHaveLength(1);
    });

    refreshGate.resolve(jsonResponse(makeSession("tok-2", "csrf-2")));
    const [searchRes, incRes, meRes] = await Promise.all([p1, p2, p3]);

    expect(searchRes.total).toBe(2);
    expect(incRes.total).toBe(0);
    expect(meRes.email).toBe("demo@incidentloom.app");
    const refreshCalls = fetchMock.mock.calls.filter(([u]) =>
      String(u).endsWith("/auth/refresh"),
    );
    expect(refreshCalls).toHaveLength(1);

    // Call still holding superseded tok-1 uses tok-2 directly without another 401
    await listIncidents("tok-1", { query: "", severity: "", status: "" });
    const latestAuth = new Headers(
      (fetchMock.mock.calls.at(-1)?.[1] as RequestInit).headers,
    ).get("Authorization");
    expect(latestAuth).toBe("Bearer tok-2");
  });

  test("clears session when refresh fails with 401 without retrying request", async () => {
    const notifications: Array<TokenResponse | null> = [];
    const unsubscribe = subscribeSessionChanges((s) => notifications.push(s));
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse(makeSession("tok-1", "csrf-1")))
      .mockResolvedValueOnce(
        jsonResponse({ detail: "Invalid or expired access token" }, 401),
      )
      .mockResolvedValueOnce(
        jsonResponse({ detail: "Refresh token expired" }, 401),
      );
    vi.stubGlobal("fetch", fetchMock);

    await login("demo@incidentloom.app", "Secret123456!");
    await expect(
      searchKnowledge("tok-1", {
        query: "latency",
        type: "",
        serviceId: "",
        incidentId: "",
        status: "",
        mode: "keyword",
      }),
    ).rejects.toThrow("Invalid or expired access token");

    expect(fetchMock).toHaveBeenCalledTimes(3);
    expect(notifications.at(-1)).toBeNull();
    unsubscribe();
  });

  test("stops after one retry on repeated 401 responses", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse(makeSession("tok-1", "csrf-1")))
      .mockResolvedValueOnce(
        jsonResponse({ detail: "Invalid or expired access token" }, 401),
      )
      .mockResolvedValueOnce(jsonResponse(makeSession("tok-2", "csrf-2")))
      .mockResolvedValueOnce(
        jsonResponse({ detail: "Invalid or expired access token" }, 401),
      );
    vi.stubGlobal("fetch", fetchMock);

    await login("demo@incidentloom.app", "Secret123456!");
    await expect(getCurrentUser("tok-1")).rejects.toThrow(
      "Invalid or expired access token",
    );

    const refreshCalls = fetchMock.mock.calls.filter(([u]) =>
      String(u).endsWith("/auth/refresh"),
    );
    const meCalls = fetchMock.mock.calls.filter(([u]) =>
      String(u).endsWith("/me"),
    );
    expect(refreshCalls).toHaveLength(1);
    expect(meCalls).toHaveLength(2);
  });

  test("discards stale refresh response when logout happens mid-flight", async () => {
    const refreshGate = deferred<Response>();
    const notifications: Array<TokenResponse | null> = [];
    const unsubscribe = subscribeSessionChanges((s) => notifications.push(s));

    const fetchMock = vi.fn((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/auth/login")) {
        return Promise.resolve(jsonResponse(makeSession("tok-1", "csrf-1")));
      }
      if (url.endsWith("/auth/refresh")) {
        return refreshGate.promise;
      }
      if (url.endsWith("/auth/logout")) {
        return Promise.resolve(new Response(null, { status: 204 }));
      }
      return Promise.resolve(
        jsonResponse({ detail: "Invalid or expired access token" }, 401),
      );
    });
    vi.stubGlobal("fetch", fetchMock);

    await login("demo@incidentloom.app", "Secret123456!");
    const pendingSearch = searchKnowledge("tok-1", {
      query: "latency",
      type: "",
      serviceId: "",
      incidentId: "",
      status: "",
      mode: "keyword",
    });

    await vi.waitFor(() => {
      expect(
        fetchMock.mock.calls.some(([u]) => String(u).endsWith("/auth/refresh")),
      ).toBe(true);
    });

    await logoutSession();
    refreshGate.resolve(jsonResponse(makeSession("tok-stale", "csrf-stale")));

    await expect(pendingSearch).rejects.toThrow(
      "Invalid or expired access token",
    );
    expect(notifications.at(-1)).toBeNull();
    // Stale token must NOT restore session or trigger retry
    const searchCalls = fetchMock.mock.calls.filter(([u]) =>
      String(u).includes("/search"),
    );
    expect(searchCalls).toHaveLength(1);
    unsubscribe();
  });

  test("bootstraps CSRF before refresh when cookie/token is absent", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse({ csrfToken: "boot-csrf" }))
      .mockResolvedValueOnce(jsonResponse(makeSession("tok-1", "csrf-1")));
    vi.stubGlobal("fetch", fetchMock);

    const session = await refreshSession();
    expect(session?.accessToken).toBe("tok-1");
    expect(String(fetchMock.mock.calls[0]?.[0])).toContain("/auth/csrf");
    expect(
      new Headers((fetchMock.mock.calls[1]?.[1] as RequestInit).headers).get(
        "X-CSRF-Token",
      ),
    ).toBe("boot-csrf");
  });

  test("does not auto-replay non-idempotent POST on unexpected 401", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse(makeSession("tok-1", "csrf-1")))
      .mockResolvedValueOnce(
        jsonResponse({ detail: "Invalid or expired access token" }, 401),
      )
      .mockResolvedValueOnce(jsonResponse(makeSession("tok-2", "csrf-2")));
    vi.stubGlobal("fetch", fetchMock);

    await login("demo@incidentloom.app", "Secret123456!");
    await expect(
      createIncident("tok-1", {
        title: "Checkout regression",
        description: "Elevated 502 responses",
        severity: "sev2",
        startedAt: "2026-12-16T00:00:00Z",
        detectedAt: "2026-12-16T00:00:00Z",
        affectedServices: [],
      }),
    ).rejects.toThrow(/not retried automatically/i);

    const postIncidents = fetchMock.mock.calls.filter(
      ([u, init]) =>
        String(u).endsWith("/incidents") &&
        (init as RequestInit)?.method === "POST",
    );
    expect(postIncidents).toHaveLength(1);
  });

  test("refreshes proactively before sending POST/PATCH when token is near expiry", async () => {
    const sampleIncident = {
      id: "inc-1",
      number: 1,
      title: "Checkout regression",
      description: "Elevated 502",
      severity: "sev2",
      status: "triggered",
      version: 3,
      serviceIds: [],
      startedAt: "2026-12-16T00:00:00Z",
      detectedAt: "2026-12-16T00:00:00Z",
      updatedAt: "2026-12-16T00:00:00Z",
    } as unknown as Incident;

    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse(makeSession("tok-1", "csrf-1", 600)))
      .mockResolvedValueOnce(jsonResponse(makeSession("tok-2", "csrf-2", 600)))
      .mockResolvedValueOnce(
        jsonResponse({
          ...sampleIncident,
          status: "investigating",
          version: 4,
        }),
      );
    vi.stubGlobal("fetch", fetchMock);

    await login("demo@incidentloom.app", "Secret123456!");
    // Advance clock to 9m50s (within 15s leeway before 10m expiry)
    vi.advanceTimersByTime(590_000);

    const updated = await transitionIncident(
      "tok-1",
      sampleIncident,
      "investigating",
      "Started triage",
    );
    expect(updated.status).toBe("investigating");

    expect(fetchMock).toHaveBeenCalledTimes(3);
    expect(String(fetchMock.mock.calls[1]?.[0])).toContain("/auth/refresh");
    const [transitionUrl, transitionInit] = fetchMock.mock.calls[2] as [
      string,
      RequestInit,
    ];
    expect(transitionUrl).toContain("/incidents/inc-1/transitions");
    expect(new Headers(transitionInit.headers).get("Authorization")).toBe(
      "Bearer tok-2",
    );
    expect(new Headers(transitionInit.headers).get("If-Match")).toBe('"3"');
  });

  test("preserves module-specific error fallback prefix on non-401 errors", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(new Response("error", { status: 503 }));
    vi.stubGlobal("fetch", fetchMock);

    await expect(retryOutboxEvent("tok-1", "evt-1")).rejects.toThrow(
      "Operations request failed (503)",
    );
  });
});
