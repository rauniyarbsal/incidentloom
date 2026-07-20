import type { CurrentUser, TokenResponse } from "@/types/auth";

const apiBaseUrl =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1";
let activeCsrfToken: string | null = null;

async function parseResponse<T>(response: Response): Promise<T> {
  if (!response.ok) {
    const problem = (await response.json().catch(() => null)) as {
      detail?: string;
    } | null;
    throw new Error(problem?.detail ?? `Request failed (${response.status})`);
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
  const response = await fetch(`${apiBaseUrl}/auth/login`, {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  const session = await parseResponse<TokenResponse>(response);
  activeCsrfToken = session.csrfToken;
  return session;
}

export async function refreshSession(): Promise<TokenResponse | null> {
  let csrfToken = activeCsrfToken ?? csrfTokenFromCookie();
  if (!csrfToken) {
    const bootstrap = await fetch(`${apiBaseUrl}/auth/csrf`, {
      credentials: "include",
    });
    if (!bootstrap.ok) return null;
    const value = (await bootstrap.json()) as { csrfToken: string };
    csrfToken = value.csrfToken;
    activeCsrfToken = csrfToken;
  }
  if (!csrfToken) return null;
  const response = await fetch(`${apiBaseUrl}/auth/refresh`, {
    method: "POST",
    credentials: "include",
    headers: { "X-CSRF-Token": csrfToken },
  });
  if (response.status === 401 || response.status === 403) return null;
  const session = await parseResponse<TokenResponse>(response);
  activeCsrfToken = session.csrfToken;
  return session;
}

export async function logoutSession(): Promise<void> {
  const csrfToken = activeCsrfToken ?? csrfTokenFromCookie();
  if (!csrfToken) return;
  const response = await fetch(`${apiBaseUrl}/auth/logout`, {
    method: "POST",
    credentials: "include",
    headers: { "X-CSRF-Token": csrfToken },
  });
  if (!response.ok && response.status !== 401)
    await parseResponse<never>(response);
  activeCsrfToken = null;
}

export async function getCurrentUser(
  accessToken: string,
): Promise<CurrentUser> {
  const response = await fetch(`${apiBaseUrl}/me`, {
    credentials: "include",
    headers: { Authorization: `Bearer ${accessToken}` },
  });
  return parseResponse<CurrentUser>(response);
}
