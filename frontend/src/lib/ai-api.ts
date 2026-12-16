import type { AIGeneration, IncidentArtifact } from "@/types/ai";
import { authenticatedRequest } from "@/lib/auth-api";

function request<T>(
  path: string,
  token: string,
  init?: RequestInit,
): Promise<T> {
  return authenticatedRequest<T>(path, token, {
    ...init,
    errorPrefix: "AI briefing request failed",
  });
}
export function requestBriefing(token: string, incidentId: string) {
  return request<AIGeneration>(`/incidents/${incidentId}/briefings`, token, {
    method: "POST",
  });
}
export function getGeneration(token: string, generationId: string) {
  return request<AIGeneration>(`/ai/generations/${generationId}`, token);
}
export function cancelGeneration(token: string, generationId: string) {
  return request<AIGeneration>(
    `/ai/generations/${generationId}/cancel`,
    token,
    { method: "POST" },
  );
}
export function acceptGeneration(token: string, generationId: string) {
  return request<IncidentArtifact>(
    `/ai/generations/${generationId}/accept`,
    token,
    { method: "POST" },
  );
}
export function listArtifacts(token: string, incidentId: string) {
  return request<IncidentArtifact[]>(
    `/incidents/${incidentId}/artifacts`,
    token,
  );
}
