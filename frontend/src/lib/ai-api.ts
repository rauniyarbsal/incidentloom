import type { AIGeneration, IncidentArtifact } from "@/types/ai";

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
    throw new Error(
      problem?.detail ?? `AI briefing request failed (${response.status})`,
    );
  }
  return (await response.json()) as T;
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
