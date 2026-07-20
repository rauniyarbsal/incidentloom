import type {
  CreateEvidenceInput,
  EvidenceItem,
  TimelineEvent,
  TimelineEventKind,
} from "@/types/investigation";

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
export function listTimeline(token: string, incidentId: string) {
  return request<TimelineEvent[]>(`/incidents/${incidentId}/timeline`, token);
}
export function addTimelineEvent(
  token: string,
  incidentId: string,
  kind: Extract<TimelineEventKind, "note" | "decision">,
  message: string,
) {
  return request<TimelineEvent>(`/incidents/${incidentId}/timeline`, token, {
    method: "POST",
    body: JSON.stringify({ kind, message }),
  });
}
export function listEvidence(token: string, incidentId: string) {
  return request<EvidenceItem[]>(`/incidents/${incidentId}/evidence`, token);
}
export function addEvidence(
  token: string,
  incidentId: string,
  input: CreateEvidenceInput,
) {
  return request<EvidenceItem>(`/incidents/${incidentId}/evidence`, token, {
    method: "POST",
    body: JSON.stringify(input),
  });
}
