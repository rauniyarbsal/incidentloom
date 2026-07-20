import type { HealthResponse } from "@/types/health";
export async function getReadiness(
  signal?: AbortSignal,
): Promise<HealthResponse> {
  const response = await fetch("/api/health", { signal, cache: "no-store" });
  if (!response.ok)
    throw new Error(`Health request failed (${response.status})`);
  return (await response.json()) as HealthResponse;
}
