import type {
  RelatedIncident,
  RelationshipType,
  Runbook,
  RunbookInput,
  RunbookList,
  RunbookStatus,
} from "@/types/knowledge";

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
export function listRunbooks(
  token: string,
  filters: { query?: string; status?: RunbookStatus | ""; serviceId?: string },
) {
  const params = new URLSearchParams({ limit: "100" });
  if (filters.query?.trim()) params.set("query", filters.query.trim());
  if (filters.status) params.set("status", filters.status);
  if (filters.serviceId) params.set("serviceId", filters.serviceId);
  return request<RunbookList>(`/runbooks?${params}`, token);
}
export function getRunbook(token: string, id: string) {
  return request<Runbook>(`/runbooks/${id}`, token);
}
export function createRunbook(token: string, input: RunbookInput) {
  return request<Runbook>("/runbooks", token, {
    method: "POST",
    body: JSON.stringify(input),
  });
}
export function updateRunbook(
  token: string,
  runbook: Runbook,
  input: Partial<RunbookInput>,
) {
  return request<Runbook>(`/runbooks/${runbook.id}`, token, {
    method: "PATCH",
    headers: { "If-Match": `"${runbook.version}"` },
    body: JSON.stringify(input),
  });
}
export function listRelatedIncidents(token: string, incidentId: string) {
  return request<RelatedIncident[]>(`/incidents/${incidentId}/related`, token);
}
export function createRelatedIncident(
  token: string,
  incidentId: string,
  input: {
    relatedIncidentId: string;
    relationshipType: RelationshipType;
    note?: string;
  },
) {
  return request<RelatedIncident>(`/incidents/${incidentId}/related`, token, {
    method: "POST",
    body: JSON.stringify(input),
  });
}
