import type {
  CreateIncidentInput,
  Incident,
  IncidentList,
  IncidentStatus,
  Severity,
} from "@/types/incidents";
import { authenticatedRequest } from "@/lib/auth-api";

function request<T>(
  path: string,
  token: string,
  init?: RequestInit,
): Promise<T> {
  return authenticatedRequest<T>(path, token, {
    ...init,
    errorPrefix: "Request failed",
  });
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
