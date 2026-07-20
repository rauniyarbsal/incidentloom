import type {
  SearchMode,
  SearchResponse,
  SearchResultType,
} from "@/types/search";

const apiBaseUrl =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1";
export interface SearchFilters {
  query: string;
  type: SearchResultType | "";
  serviceId: string;
  incidentId: string;
  status: string;
  mode: SearchMode;
  fallback?: boolean;
}
export async function searchKnowledge(
  token: string,
  filters: SearchFilters,
): Promise<SearchResponse> {
  const params = new URLSearchParams({ limit: "50" });
  params.set("mode", filters.mode);
  if (filters.mode === "semantic") {
    params.set("fallback", String(filters.fallback ?? true));
  }
  if (filters.query.trim()) params.set("q", filters.query.trim());
  if (filters.type) params.set("type", filters.type);
  if (filters.serviceId) params.set("serviceId", filters.serviceId);
  if (filters.incidentId) params.set("incidentId", filters.incidentId);
  if (filters.status.trim()) params.set("status", filters.status.trim());
  const response = await fetch(`${apiBaseUrl}/search?${params}`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!response.ok) {
    const problem = (await response.json().catch(() => null)) as {
      detail?: string;
    } | null;
    throw new Error(problem?.detail ?? `Search failed (${response.status})`);
  }
  return (await response.json()) as SearchResponse;
}
