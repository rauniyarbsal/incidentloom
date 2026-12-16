import type {
  CreateEvidenceInput,
  EvidenceItem,
  TimelineEvent,
  TimelineEventKind,
} from "@/types/investigation";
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
