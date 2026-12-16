import type { CurrentUser, TokenResponse } from "@/types/auth";

const apiBaseUrl =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1";

const SAFE_REPLAY_METHODS = new Set(["GET", "HEAD", "OPTIONS"]);
const MAX_REFRESH_LEEWAY_MS = 15_000;
const MAX_SUPERSEDED_TOKENS = 16;

type SessionListener = (session: TokenResponse | null) => void;

export interface AuthenticatedRequestOptions extends RequestInit {
  errorPrefix?: string;
  retryOnUnauthorized?: boolean;
}

let activeAccessToken: string | null = null;
let activeCsrfToken: string | null = null;
let accessTokenExpiresAtMs: number | null = null;
let accessTokenLifetimeMs = 0;
let sessionEpoch = 0;
let inFlightRefresh: {
  epoch: number;
  promise: Promise<TokenResponse | null>;
} | null = null;
const supersededAccessTokens = new Set<string>();
const sessionListeners = new Set<SessionListener>();

function notifySessionListeners(session: TokenResponse | null): void {
  for (const listener of sessionListeners) {
    listener(session);
  }
}

function recordSupersededToken(token: string | null): void {
  if (!token) return;
  if (supersededAccessTokens.size >= MAX_SUPERSEDED_TOKENS) {
    const oldest = supersededAccessTokens.values().next().value;
    if (oldest) supersededAccessTokens.delete(oldest);
  }
  supersededAccessTokens.add(token);
}

function applySession(session: TokenResponse): void {
  if (activeAccessToken && activeAccessToken !== session.accessToken) {
    recordSupersededToken(activeAccessToken);
  }
  activeAccessToken = session.accessToken;
  activeCsrfToken = session.csrfToken;
  accessTokenLifetimeMs = Math.max(0, session.expiresIn * 1000);
  accessTokenExpiresAtMs =
    session.expiresIn > 0 ? Date.now() + accessTokenLifetimeMs : null;
  notifySessionListeners(session);
}

function clearActiveSession({ clearCsrf }: { clearCsrf: boolean }): void {
  activeAccessToken = null;
  accessTokenExpiresAtMs = null;
  accessTokenLifetimeMs = 0;
  supersededAccessTokens.clear();
  if (clearCsrf) activeCsrfToken = null;
  notifySessionListeners(null);
}

function effectiveLeewayMs(): number {
  if (accessTokenLifetimeMs <= 0) return 0;
  return Math.min(MAX_REFRESH_LEEWAY_MS, Math.floor(accessTokenLifetimeMs / 4));
}

export function isSessionNearExpiry(nowMs = Date.now()): boolean {
  if (!activeAccessToken || accessTokenExpiresAtMs === null) return false;
  return nowMs >= accessTokenExpiresAtMs - effectiveLeewayMs();
}

export function subscribeSessionChanges(listener: SessionListener): () => void {
  sessionListeners.add(listener);
  return () => {
    sessionListeners.delete(listener);
  };
}

export function resetAuthSessionState(): void {
  sessionEpoch += 1;
  inFlightRefresh = null;
  activeAccessToken = null;
  activeCsrfToken = null;
  accessTokenExpiresAtMs = null;
  accessTokenLifetimeMs = 0;
  supersededAccessTokens.clear();
}

async function readProblemDetail(
  response: Response,
  fallbackPrefix: string,
): Promise<string> {
  const problem = (await response.json().catch(() => null)) as {
    detail?: string;
  } | null;
  return problem?.detail ?? `${fallbackPrefix} (${response.status})`;
}

async function parseResponse<T>(
  response: Response,
  fallbackPrefix = "Request failed",
): Promise<T> {
  if (!response.ok) {
    throw new Error(await readProblemDetail(response, fallbackPrefix));
  }
  return (await response.json()) as T;
}

function csrfTokenFromCookie(): string | null {
  if (typeof document === "undefined") return null;
  const entry = document.cookie
    .split("; ")
    .find((cookie) => cookie.startsWith("signalops_csrf="));
  return entry ? decodeURIComponent(entry.split("=")[1] ?? "") : null;
}

export async function login(
  email: string,
  password: string,
): Promise<TokenResponse> {
  const startEpoch = ++sessionEpoch;
  inFlightRefresh = null;
  const response = await fetch(`${apiBaseUrl}/auth/login`, {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  const session = await parseResponse<TokenResponse>(response);
  if (sessionEpoch !== startEpoch) {
    throw new Error("Login was superseded by logout");
  }
  applySession(session);
  return session;
}

export async function refreshSession(): Promise<TokenResponse | null> {
  if (inFlightRefresh && inFlightRefresh.epoch === sessionEpoch) {
    return inFlightRefresh.promise;
  }
  const epochAtStart = sessionEpoch;
  const promise = (async (): Promise<TokenResponse | null> => {
    let csrfToken = activeCsrfToken ?? csrfTokenFromCookie();
    if (!csrfToken) {
      const bootstrap = await fetch(`${apiBaseUrl}/auth/csrf`, {
        credentials: "include",
      });
      if (sessionEpoch !== epochAtStart) return null;
      if (!bootstrap.ok) return null;
      const value = (await bootstrap.json()) as { csrfToken: string };
      if (sessionEpoch !== epochAtStart) return null;
      csrfToken = value.csrfToken;
      activeCsrfToken = csrfToken;
    }
    if (!csrfToken) return null;
    const response = await fetch(`${apiBaseUrl}/auth/refresh`, {
      method: "POST",
      credentials: "include",
      headers: { "X-CSRF-Token": csrfToken },
    });
    if (sessionEpoch !== epochAtStart) return null;
    if (response.status === 401 || response.status === 403) {
      clearActiveSession({ clearCsrf: true });
      return null;
    }
    const session = await parseResponse<TokenResponse>(response);
    if (sessionEpoch !== epochAtStart) return null;
    applySession(session);
    return session;
  })();
  inFlightRefresh = { epoch: epochAtStart, promise };
  try {
    return await promise;
  } finally {
    if (inFlightRefresh?.promise === promise) {
      inFlightRefresh = null;
    }
  }
}

export async function logoutSession(): Promise<void> {
  const csrfToken = activeCsrfToken ?? csrfTokenFromCookie();
  sessionEpoch += 1;
  inFlightRefresh = null;
  clearActiveSession({ clearCsrf: true });
  if (!csrfToken) return;
  const response = await fetch(`${apiBaseUrl}/auth/logout`, {
    method: "POST",
    credentials: "include",
    headers: { "X-CSRF-Token": csrfToken },
  });
  if (!response.ok && response.status !== 401) {
    await parseResponse<never>(response);
  }
}

export async function authenticatedRequest<T>(
  path: string,
  token: string,
  options?: AuthenticatedRequestOptions,
): Promise<T> {
  const {
    errorPrefix = "Request failed",
    retryOnUnauthorized,
    headers: rawHeaders,
    method: rawMethod,
    ...fetchInit
  } = options ?? {};
  const method = (rawMethod ?? "GET").toUpperCase();
  const isSafeMethod = SAFE_REPLAY_METHODS.has(method);
  const canRetryUnauthorized = retryOnUnauthorized ?? isSafeMethod;

  let requestToken = token;
  const tracksCurrentSession =
    activeAccessToken !== null &&
    (token === activeAccessToken || supersededAccessTokens.has(token));
  if (tracksCurrentSession && activeAccessToken) {
    requestToken = activeAccessToken;
    if (isSessionNearExpiry()) {
      const epochBefore = sessionEpoch;
      const refreshed = await refreshSession();
      if (!refreshed || sessionEpoch !== epochBefore) {
        throw new Error("Session expired. Please sign in again.");
      }
      requestToken = refreshed.accessToken;
    }
  }

  const send = (bearerToken: string): Promise<Response> => {
    const headers = new Headers(rawHeaders);
    headers.set("Authorization", `Bearer ${bearerToken}`);
    if (fetchInit.body !== undefined && !headers.has("Content-Type")) {
      headers.set("Content-Type", "application/json");
    }
    return fetch(`${apiBaseUrl}${path}`, {
      ...fetchInit,
      method,
      headers,
    });
  };

  const firstResponse = await send(requestToken);
  if (firstResponse.status !== 401) {
    return parseResponse<T>(firstResponse, errorPrefix);
  }

  const epochBeforeRefresh = sessionEpoch;
  if (!canRetryUnauthorized) {
    const problemDetail = await readProblemDetail(firstResponse, errorPrefix);
    const refreshed = await refreshSession();
    if (!refreshed || sessionEpoch !== epochBeforeRefresh) {
      throw new Error(problemDetail);
    }
    throw new Error(
      "Session refreshed; the mutation was not retried automatically to avoid duplicate changes. Please try again.",
    );
  }

  const refreshed = await refreshSession();
  if (!refreshed || sessionEpoch !== epochBeforeRefresh) {
    throw new Error(await readProblemDetail(firstResponse, errorPrefix));
  }

  const retryResponse = await send(refreshed.accessToken);
  return parseResponse<T>(retryResponse, errorPrefix);
}

export async function getCurrentUser(
  accessToken: string,
): Promise<CurrentUser> {
  return authenticatedRequest<CurrentUser>("/me", accessToken, {
    credentials: "include",
    errorPrefix: "Request failed",
  });
}
