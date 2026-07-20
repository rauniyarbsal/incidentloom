import type {
  CreateIncidentInput,
  Incident,
  IncidentList,
  IncidentStatus,
  Severity,
} from "@/types/incidents";

const apiBaseUrl =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1";
async function request<T>(
  path: string,
  token: string,
  init?: RequestInit,
): Promise<T> {
  const response = await fetch(`${apiBaseUrl}${path}`, {
    ...init,
    headers: {
      Authorization: `Bearer ${token}`,
      "Content-Type": "application/json",
      ...init?.headers,
    },
  });
  if (!response.ok) {
    const problem = (await response.json().catch(() => null)) as {
      detail?: string;
    } | null;
    throw new Error(problem?.detail ?? `Request failed (${response.status})`);
  }
  return (await response.json()) as T;
}
export function listIncidents(
  token: string,
  filters: {
    query: string;
    severity: Severity | "";
    status: IncidentStatus | "";
  },
) {
  const params = new URLSearchParams({ limit: "50" });
  if (filters.query.trim()) params.set("query", filters.query.trim());
  if (filters.severity) params.set("severity", filters.severity);
  if (filters.status) params.set("status", filters.status);
  return request<IncidentList>(`/incidents?${params}`, token);
}
export function getIncident(token: string, id: string) {
  return request<Incident>(`/incidents/${id}`, token);
}
export function createIncident(token: string, input: CreateIncidentInput) {
  return request<Incident>("/incidents", token, {
    method: "POST",
    body: JSON.stringify(input),
  });
}
export function transitionIncident(
  token: string,
  incident: Incident,
  status: IncidentStatus,
  reason?: string,
) {
  return request<Incident>(`/incidents/${incident.id}/transitions`, token, {
    method: "POST",
    headers: { "If-Match": `"${incident.version}"` },
    body: JSON.stringify({ status, reason }),
  });
}
